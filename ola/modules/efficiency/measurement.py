# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Efficiency measurement (see ``ola/efficiency_spec.py`` for the parameters, ``docs/efficiency.md``
for the user guide).

Before touching anything: if an output that this measurement will switch off at the end is already
on (it needs a ``state`` call to know), the user is asked -- continue, or stop to change the file.
If the user stops here nothing has been touched and nothing is switched off.

Start (before the first point): every parameter is set; the outputs marked ``always_on`` are
checked and switched on only if they are off (an output that is already on is left alone); then the
other outputs are switched on in the ``power_order``; then the ``startup`` calls.

For every point of the sweep:

1. set the parameters that changed, in the order of the list (the first one first);
2. wait ``settle_s``;
3. take ``samples`` readings of every reading, ``interval_s`` apart (scheduled from the first one,
   so a slow instrument does not shift the others); each one is stored in the ``samples`` table;
4. the point is the **average** of each reading; the formulas are computed on the averages and the
   row goes to the ``points`` table.

Cooldown: each time the innermost sweep has done its whole run and an outer parameter advances
(never between the points of the innermost sweep), if ``cooldown_s`` is set, the outputs marked
``off_during_cooldown`` are switched off, the measurement waits ``cooldown_s`` (a stop interrupts
it), then those parameters are set again and switched on again.

A parameter with ``verify`` is compared with the setpoint on every sample; if it is off by more
than the tolerance the measurement stops and asks (retry / abort / skip), or only warns, or fails,
depending on ``on_fail``. *Skip* is remembered while the setpoint stays the same (the points are
still flagged ``verify_skipped``); a new setpoint is checked and asked about again.

An efficiency of 100 % or more is impossible (``ola/efficiency_check.py``): the measurement asks,
at that point, whether to measure it again (as many times as wanted), to skip it, or to stop. A
point that is skipped is saved with its values, marked ``point_error``.

These questions wait with the outputs on. If nobody answers for ``answer_timeout_min`` the outputs
are switched off (load first, as at the end) and the question stays open; with the answer they are
set and switched on again, and the measurement goes on from that point (see ``_ask_powered``).

At the end, and after any error or stop, the ``shutdown`` calls are made and the outputs are
switched off in the reverse ``power_order`` -- except those marked ``always_on``, which this
measurement never switches off (for example an auxiliary supply that keeps a microcontroller
without non-volatile memory alive).

Resistive load (only when ``allow_load`` is set, the ``.rfe`` measurement): a parameter that is a
``load`` steps through resistors instead of setting an instrument. Every time the load changes the
outputs the program manages are switched off, the load is connected (the operator is asked, with a
drawing, or the relays of a multiplexer are closed), the measurement waits ``settle_s`` and the
outputs are switched on again. Every reading of the output voltage is used to check the power in
the resistors: if one is above its rating the measurement stops. The relays are opened at the end.

Waveforms (``scope_capture``, ``ola/scope_capture.py``): at every step, every *N* steps, or when a
quantity of the step goes beyond a limit, after the readings of the step, the oscilloscopes bound
to the role ``scope`` take one capture for each scope settings file of the project that is on, in
order; they are binary files next to the run file.

A load that is only the output left open (``{"open": true}``) is a point like any other: nothing is
connected for it (the operator is asked to disconnect, or the relays only open) and its resistance
is infinite. A load with ``plan.learn`` is planned in two steps: a quick sweep first (see
``_learn``) measures the output voltage at each current, the loads are planned again from it and
the user confirms, and then the measurement goes on with the new loads.
"""

import copy
import math
import statistics
import time

from ola.channel_call import call_on_channel
from ola.combinations import PlanError, loads_from_plan, plan_loads, targets_for, tree_text
from ola.efficiency_check import CODE, POINT_ERROR, evaluate
from ola.efficiency_spec import SpecError, parse_params, validate_params
from ola.golden import finish, recording
from ola.labels import render_svg
from ola.resistors import Open, describe, formula as load_formula, schematic
from ola.scope_capture import ScopeCapture
from ola.measurement import Measurement, MeasurementContext, MeasurementError, Stopped
from ola.overload import OverloadWatch, mean, reading_name
from ola.preflight import PlannedCall, planned_on_channel
from ola.sweep import iter_points


class Efficiency(Measurement):
    """Efficiency (or any quantity computed from set and read parameters) over a sweep."""

    allow_load = False  # True for the efficiency with a resistive load (.rfe)

    def validate(self):
        """Parameter problems that stop the measurement from starting, as text."""
        problems = validate_params(self.params, allow_load=self.allow_load)
        return [str(p) for p in problems if p.severity == "error"]

    def planned_calls(self, ctx: MeasurementContext):
        """Every value of every parameter, the readings, the outputs, the relays of the loads and
        the calls at the start and at the end (of the instruments that are bound: ``setup`` says
        which are not)."""
        spec = parse_params(self.params, allow_load=self.allow_load)
        handles = {h.name: h for h in ctx.instruments("instruments")}
        calls = []

        def add(call, where):  # a call of the file (a CallSpec)
            if call is not None and call.instrument in handles:
                handle = handles[call.instrument]
                calls.extend(
                    planned_on_channel(handle, call.call, call.channel, where, **call.args)
                )

        for var in spec.variables.values():
            where = f"variables.{var.name}"
            if var.set is not None and var.set.instrument in handles:
                s = var.set
                for value in var.axis or [var.value]:
                    args = {**s.args, s.value_arg: value}
                    calls.append(PlannedCall(handles[s.instrument], s.call, args, f"{where}.set"))
            for label, r in var.reads.items():
                if r.instrument in handles:
                    path = f"{where}.reads.{label}"
                    calls.append(PlannedCall(handles[r.instrument], r.call, dict(r.args), path))
            if var.output is not None:
                add(var.output.state, f"{where}.output.state")
                add(var.output.on, f"{where}.output.on")
                if var.output.mode != "always_on":
                    add(var.output.off, f"{where}.output.off")
            if var.load is not None and var.load.mode == "mux":
                relays = handles.get(var.load.instrument)
                channels = [c for c in (load.channels() for load in var.load.loads) if c]
                for name in ("close_channel", "open_channels") if relays is not None else ():
                    for numbers in channels:
                        args = {"channels": ",".join(numbers)}
                        calls.append(PlannedCall(relays, name, args, f"{where}.load"))
        for call in spec.startup:
            add(call, "startup")
        for call in spec.shutdown:
            add(call, "shutdown")
        return calls

    def setup(self, ctx: MeasurementContext) -> None:
        """Parse the parameters and find the instrument of every call, before touching anything."""
        try:
            self._spec = parse_params(self.params, allow_load=self.allow_load)
        except SpecError as exc:
            raise MeasurementError(str(exc)) from exc
        self._handles = {h.name: h for h in ctx.instruments("instruments")}
        self._touched = False  # becomes True when the first instrument is changed
        self._watch = OverloadWatch(ctx.log)  # a reading in overload is an empty value
        self._capture = ScopeCapture.from_params(
            self.params, ctx.instruments("scope"), getattr(self, "_run_path", None)
        )  # the waveforms asked for (None: no); an error here is before anything is touched
        self._connected = {}  # load parameter -> (Load, LoadSpec) connected now
        self._closed = {}  # load parameter -> relays of the multiplexer that are closed now
        used = set()
        for var in self._spec.variables.values():
            if var.load is not None:
                if var.load.unresolved:
                    raise MeasurementError(
                        "the resistors of a kit were not resolved: the project looks them up when "
                        "the measurement starts"
                    )
                if var.load.instrument:
                    used.add(var.load.instrument)
            if var.set:
                used.add(var.set.instrument)
            used.update(r.instrument for r in var.reads.values())
        for var in self._spec.variables.values():
            if var.output:
                used.update(
                    c.instrument for c in (var.output.on, var.output.off, var.output.state) if c
                )
        used.update(c.instrument for c in self._spec.startup + self._spec.shutdown)
        missing = sorted(used - set(self._handles))
        if missing:
            raise MeasurementError(
                f"these instruments are not bound to the measurement: {', '.join(missing)} "
                f"(bound: {', '.join(sorted(self._handles)) or 'none'})"
            )

    def set_run_path(self, path) -> None:
        """Where the results of this run are written (called by the project before the start): the
        waveform files go in a folder next to it."""
        self._run_path = path

    def derived(self, values):
        """The formulas of the ``derived`` section, computed on the averaged point (``None`` for
        one that cannot be computed). A point with an efficiency of 100 % or more has the reason
        in ``point_error`` (see ``ola.efficiency_check``)."""
        spec = getattr(self, "_spec", None)
        if spec is None:
            return {}
        out, impossible = evaluate(spec.derived, values)
        if impossible:
            out[POINT_ERROR] = "; ".join(i.text for i in impossible)
        return out

    def _ask_impossible(self, ctx, index, row, found):
        """If the efficiency of the point is 100 % or more, an error in the log with the readings it
        comes from, and the question: ``remeasure``, ``skip_point`` or ``abort`` (the answer; None
        if the point is good). ``found`` has the values of this point so far, and gets the new one:
        values that change are a disturbance, always the same one is a connection or a scale."""
        spec = self._spec
        impossible = evaluate(spec.derived, row)[1]
        where = ", ".join(f"{name} = {row[name]:g}" for name, _values in spec.axes)
        point = f"point {index + 1}{f' ({where})' if where else ''}"
        if not impossible:
            if found:
                ctx.log(f"{point}: measured again, now the efficiency is possible")
            return None
        found.append(", ".join(wrong.shown for wrong in impossible))
        readings = {}
        for wrong in impossible:
            for name, value in wrong.sources.items():
                var, _, label = name.partition("@")
                if label:
                    read = spec.variables[var].reads[label]
                    name = f"{read.instrument}, {reading_name(name, read.args)}"
                readings[name] = f"{value:.4g}"
        errors = "; ".join(wrong.text for wrong in impossible)
        listed = "; ".join(f"{name} = {value}" for name, value in readings.items())
        ctx.log(f"{CODE} {point}: {errors} (readings: {listed})", "error")
        data = {
            "kind": "efficiency", "point": index + 1, "found": list(found), "readings": readings,
            "text_key": "run_q_efficiency" if where else "run_q_efficiency_one",
            "text_args": {"point": index + 1, "where": where, "value": found[-1]},
        }  # fmt: skip
        choice = self._ask_powered(
            ctx,
            f"{point}: {errors}",
            ["remeasure", "skip_point", "abort"],
            "skip_point",  # also for a script with no user: the point is saved, and marked
            data,
        )
        if choice == "skip_point":
            ctx.log(f"{point}: skipped, it is saved as a point in error", "warning")
        return choice

    def _ask_powered(self, ctx, text, choices, default, data):
        """``ctx.ask`` for a question that comes with the outputs on. If nobody answers for
        ``timing.answer_timeout_min`` they are switched off, as at the end of the measurement, and
        the question stays open. They are then in ``self._down``: the sweep sets their parameters
        and switches them on again when it goes on. An output with no ``on`` call is left as it is
        (it could not be switched on again)."""
        minutes = self._spec.timing.answer_timeout_min
        managed = [self._spec.variables[name] for name in self._spec.power_order]
        outputs = [v for v in managed if v.output.off]

        def switch_off():
            self._down = outputs
            first_error = None
            for var in reversed(outputs):
                self._last.pop(var.name, None)  # set again before it is switched on again
                try:
                    self._outputs_off([var])
                except Exception as exc:  # keep going: the others must be switched off too
                    first_error = first_error or exc
            if first_error is not None:  # the run ends: the teardown tries again
                raise first_error
            names = ", ".join(v.name for v in outputs)
            ctx.log(
                f"nobody answered for {minutes:g} min: outputs switched off ({names}), the "
                "question stays open",
                "warning",
            )
            args = {"minutes": f"{minutes:g}", "names": names}
            return {"text_key": "run_q_idle", "text_args": args}

        return ctx.ask(
            text, choices, default=default, data=data,
            idle_s=minutes * 60, on_idle=switch_off if outputs else None,
        )  # fmt: skip

    # ----- the measurement ------------------------------------------------------------------
    def run(self, ctx: MeasurementContext) -> None:
        """Walk the sweep: set, settle, sample, average, publish; rest between the sweeps. With a
        load that learns, a quick first sweep measures the converter and the loads are planned
        again from it (see ``_learn``)."""
        # with a golden sample: the averaged points (with the derived columns) at the end
        ctx = recording(ctx, "efficiency", self.params, summary_row=False, derive=self.derived)
        spec = self._spec
        self._last = {}  # last value sent for every parameter
        self._down = []  # parameters whose output was switched off, to be switched on after setting
        self._started = False
        self._accepted = {}  # parameter -> setpoint whose mismatch the user chose to skip
        self._confirm_outputs_already_on(ctx)
        self._touched = True  # from here on teardown has things to put back
        learner = next((v for v in spec.variables.values() if v.load and v.load.learn), None)
        if learner is not None:
            spec = self._learn(ctx, spec, learner)
        self._sweep(ctx, spec)
        finish(ctx)

    def _sweep(self, ctx, spec, points="points", samples="samples", label=""):
        """The sweep of ``spec``: its points go to the table ``points`` (the readings to
        ``samples``). Returns the rows (the averaged points), in order."""
        self._spec = spec
        setters = [v for v in spec.variables.values() if v.set is not None]
        load_vars = [v for v in spec.variables.values() if v.load is not None]
        loads = {v.name: {load.resistance()[0]: load for load in v.load.loads} for v in load_vars}
        total = spec.point_count()
        last = self._last
        always_on = [
            v for v in spec.variables.values() if v.output and v.output.mode == "always_on"
        ]
        managed = [spec.variables[name] for name in spec.power_order]
        cooled = [v for v in managed if v.output.mode == "off_during_cooldown"]
        sweep_length = spec.sweep_length()
        rows = []
        for index, point in enumerate(iter_points(spec.axes)):
            ctx.checkpoint()
            if index and spec.cooldown_count() and index % sweep_length == 0:
                self._cooldown(ctx, cooled, last, index // sweep_length, total)
                off = {v.name for v in cooled + self._down}  # also those of a question
                self._down = [v for v in managed if v.name in off]
            targets = {v.name: point.get(v.name, v.value) for v in setters}
            changed = []
            for var in load_vars:
                load = loads[var.name][point[var.name]]
                targets[var.name] = point[var.name]
                targets[f"{var.name}_min"] = load.resistance()[1]
                targets[f"{var.name}_max"] = load.resistance()[2]
                held = self._connected.get(var.name)
                if held is None or held[0].name != load.name or held[0].root != load.root:
                    changed.append((var, load))
            if changed:
                self._down = self._change_loads(ctx, changed, managed, self._down, last)
            attempt, found, choice = 1, [], None
            while True:
                self._apply(setters, targets, last)
                if not self._started:
                    for var in always_on + managed:
                        self._ensure_on(ctx, var)
                    self._calls(spec.startup)
                    self._started = True
                elif self._down:
                    self._outputs_on(self._down)
                self._down = []  # every output is on
                ctx.sleep(spec.timing.settle_s)
                result = self._sample_point(ctx, index, attempt, targets, samples)
                if result is not None:
                    means, skipped = result
                    row = {**targets, **means, "n_samples": spec.timing.samples}
                    if points == "points":  # (the formulas are not computed while it learns)
                        try:
                            choice = self._ask_impossible(ctx, index, row, found)
                        except Stopped:  # Stop with the question open: the point is saved too
                            choice = "abort"
                    if choice != "remeasure":
                        break
                last.clear()  # retry: set every parameter again
                attempt += 1
            if sweep_length:
                row["sweep"] = index // sweep_length
            if skipped:
                row["verify_skipped"] = ",".join(sorted(skipped))
            ctx.emit_point(row, points)
            rows.append(row)
            if choice == "abort":  # the point is saved too: it is the reason of the stop
                raise Stopped()
            if self._capture is not None and points == "points":
                env = {**row, **self.derived(row)} if self._capture.when else row
                why = self._capture.due(index, env)
                if why and self._down:  # a question left without an answer
                    ctx.log(
                        f"point {index + 1}: no waveforms, the outputs are switched off", "warning"
                    )
                elif why:  # every N steps, or a quantity of the step beyond a limit
                    self._capture.capture(ctx, index, targets, why)
            ctx.progress(index + 1, total, f"{label}point {index + 1} of {total}",
                         "run_p_learning" if label else "run_p_point",
                         n=index + 1, m=total)  # fmt: skip
        return rows

    # ----- learning the converter -------------------------------------------------------------
    def _learn(self, ctx, spec, var):
        """A quick first sweep measures the output voltage of the converter (the table
        ``learning``), the loads are planned again with the voltage found at each current (the
        table ``plan``), the user confirms, and the returned spec has the new loads.

        The quick sweep has fewer loads, the input at its reference voltage, one reading per point
        and every other swept parameter at its first value."""
        plan = var.load.plan
        resistors = plan.get("resistors")
        if not resistors:
            raise MeasurementError(
                "learning needs the resistors of the kit '" + str(plan.get("kit")) + "': they "
                "are looked up when the measurement starts"
            )
        kind = plan.get("kind", "regulated")
        nominal = float(plan["vout_v"]) if kind == "regulated" else plan["ratio"] * plan["vin_v"]
        margin = float(plan.get("margin_pct", 80)) / 100
        i_min, i_max, points = float(plan["i_min"]), float(plan["i_max"]), int(plan["points"])
        quick = min(int(plan.get("learn_points") or max(3, (points + 1) // 2)), points)
        rounds = max(1, int(plan.get("learn_rounds") or 2))
        quick_targets = targets_for(i_min, i_max, quick)
        rows: list = []
        curve = None
        for number in range(rounds):
            # the first round plans at the nominal voltage; the next ones with the curve so far, so
            # that the quick loads reach the currents wanted even if the output sags
            volts = None if curve is None else [curve(t) for t in quick_targets]
            try:
                first = plan_loads(resistors, nominal, i_min, i_max, quick, margin, vouts=volts)
            except PlanError as exc:
                raise MeasurementError(f"learning: {exc}") from exc
            ctx.log(
                f"learning, round {number + 1} of {rounds}: "
                f"{len(first.points) + int(first.open_circuit)} loads at "
                f"{plan['vin_param']} = {plan['vin_v']:g}"
            )
            params = copy.deepcopy(self.params)
            for item in params["variables"]:
                if item["name"] == var.name:
                    item["load"]["loads"] = loads_from_plan(first, resistors)
                    item["load"]["plan"] = {**item["load"]["plan"], "learn": False}
                elif isinstance(item.get("load"), dict):  # another output: its first load only
                    item["load"]["loads"] = item["load"]["loads"][:1]
                elif item["name"] == plan["vin_param"]:
                    item.pop("sweep", None)
                    item["value"] = float(plan["vin_v"])
                elif "sweep" in item:  # any other sweep: its first value
                    item["value"] = spec.variables[item["name"]].axis[0]
                    item.pop("sweep")
            params["timing"] = {**(params.get("timing") or {}), "samples": 1}
            params.pop("golden", None)
            try:
                quick_spec = parse_params(params, allow_load=True)
            except SpecError as exc:
                raise MeasurementError(f"learning: {exc}") from exc
            label = f"learning {number + 1}/{rounds}: "
            rows += self._sweep(ctx, quick_spec, "learning", "learning_samples", label)
            curve = self._curve(var, rows)
        volts = [curve(t) for t in targets_for(i_min, i_max, points)]
        try:
            final = plan_loads(resistors, nominal, i_min, i_max, points, margin, vouts=volts)
        except PlanError as exc:
            raise MeasurementError(f"learning: {exc}") from exc
        names = [r["name"] for r in resistors]
        lines, table = [], []
        for p, v in zip(final.points, volts[1 if final.open_circuit else 0 :]):
            text = tree_text(p.tree, names)
            lines.append(
                f"{p.target_a:.3g} A: {text} = {p.r_ohm:.4g} ohm, {p.current_a:.3g} A at "
                f"{v:.3g} V, {p.changes} to move"
            )
            table.append(
                {"target_a": p.target_a, "combination": text, "r_ohm": p.r_ohm, "vout_v": v,
                 "current_a": p.current_a, "load_pct": p.load_pct, "changes": p.changes}
            )  # fmt: skip
        if final.open_circuit:
            lines.insert(0, f"0 A: nothing connected, {volts[0]:.3g} V")
            table.insert(0, {"target_a": 0.0, "combination": "open", "vout_v": volts[0]})
        for row in table:
            ctx.emit_point(row, "plan")
        answer = self._ask_powered(
            ctx,
            "The loads, planned again from the voltage the converter gave:\n"
            + "\n".join(lines)
            + "\nContinue with the measurement?",
            ["continue", "abort"],
            "abort",
            {"kind": "plan", "rows": table},
        )
        if answer == "abort":
            raise Stopped()
        params = copy.deepcopy(self.params)
        for item in params["variables"]:
            if item["name"] == var.name:
                item["load"]["loads"] = loads_from_plan(final, resistors)
        try:
            return parse_params(params, allow_load=True)
        except SpecError as exc:
            raise MeasurementError(f"learning: {exc}") from exc

    def _curve(self, var, rows):
        """The output voltage as a function of the current, from the rows of the quick sweep:
        straight lines between the points measured, the last line continued beyond the largest
        current (never below zero), the open-circuit voltage below the smallest."""
        label = self._vout_label(var.load)
        found = {}
        for row in rows:
            ohms = row[var.name]
            if row[label] is None:
                raise MeasurementError(
                    f"learning: the output voltage of the converter ({label}) was in overload: the "
                    "loads cannot be planned without it (is the range of the reading too low?)"
                )
            current = 0.0 if math.isinf(ohms) else row[label] / ohms
            found.setdefault(round(current, 9), []).append(row[label])
        known = sorted((i, statistics.fmean(v)) for i, v in found.items())

        def volts(current: float) -> float:
            if len(known) == 1 or current <= known[0][0]:
                return known[0][1]
            for (i0, v0), (i1, v1) in zip(known, known[1:]):
                if current <= i1:
                    return v0 + (v1 - v0) * (current - i0) / (i1 - i0)
            (i0, v0), (i1, v1) = known[-2], known[-1]
            return max(v1 + (v1 - v0) * (current - i1) / (i1 - i0), 0.05 * known[0][1])

        return volts

    def _vout_label(self, spec) -> str:
        """The reading that gives the output voltage (``vout@daq``)."""
        label = spec.vout
        if "@" not in label:
            label = f"{label}@{next(iter(self._spec.variables[label].reads))}"
        return label

    def teardown(self, ctx: MeasurementContext) -> None:
        """Make the ``shutdown`` calls, then switch the outputs off in reverse order.

        Every call is made even if an earlier one fails (the other outputs must still be switched
        off); the first error is raised at the end. Outputs marked ``always_on`` are never touched.
        """
        if not getattr(self, "_touched", False):
            return  # nothing was changed (set-up failed, or the user stopped at the first question)
        spec = self._spec
        handles = {h.name: h for h in ctx.instruments("instruments")}
        calls = list(spec.shutdown)
        for name in reversed(spec.power_order):
            output = spec.variables[name].output
            if output.mode != "always_on" and output.off:
                calls.append(output.off)
        # (outputs that have an 'off' call but no 'on' call are not in the power order)
        for var in reversed(list(spec.variables.values())):
            output = var.output
            if output and output.mode != "always_on" and output.off and not output.on:
                calls.append(output.off)
        first_error = None
        for call in calls:
            try:
                self._send(handles[call.instrument], call)
            except Exception as exc:  # keep going: the other outputs must still be switched off
                ctx.log(f"shutdown {call.instrument}.{call.call} failed: {exc}", "error")
                first_error = first_error or exc
        for name in list(self._closed):  # the converter is off now: the relays can be opened
            try:
                self._open_relays(name)
            except Exception as exc:
                ctx.log(f"could not open the relays of '{name}': {exc}", "error")
                first_error = first_error or exc
        if first_error is not None:
            raise first_error

    # ----- the resistive load -----------------------------------------------------------------
    def _change_loads(self, ctx, changed, managed, down, last):
        """Connect the loads that changed, with the managed outputs off; returns the outputs to
        switch on again.

        The converter is never powered while a load changes: the outputs that are on are switched
        off once, first (those already off for a cooldown are not touched twice)."""
        if self._connected:
            self._outputs_off([v for v in managed if v.name not in {d.name for d in down}])
        for var in managed:
            last.pop(var.name, None)  # set again before it is switched on again
        for var, load in changed:
            spec = var.load
            if spec.mode == "mux":
                self._open_relays(var.name)
                channels = load.channels()  # none for an open output: the relays only open
                if channels:
                    self._handles[spec.instrument].call(
                        "close_channel", channels=",".join(channels)
                    )
                    self._closed[var.name] = channels
                ctx.sleep(spec.settle_s)
            else:
                words = describe(load)
                is_open = isinstance(load.root, Open)
                text = (
                    f"Disconnect everything from the output of the converter ('{var.name}': "
                    f"'{load.name}', {words}). The converter is switched off. Then continue."
                    if is_open
                    else f"Connect the load '{load.name}' of '{var.name}': {words}, to the output "
                    "of the converter. The converter is switched off. Then continue."
                )
                data = {
                    "kind": "load",
                    "parameter": var.name,
                    "load": load.name,
                    "open": is_open,
                    "r_ohm": None if is_open else load.resistance()[0],
                    "description": words,
                    "svg": render_svg(schematic(load)),
                    "formula": load_formula(load),
                    "text_key": "run_q_load_open" if is_open else "run_q_load_connect",
                    "text_args": {
                        "parameter": var.name,
                        "load": load.name,
                        "formula": load_formula(load),
                    },
                }
                if ctx.ask(text, ["continue", "abort"], default="abort", data=data) == "abort":
                    raise Stopped()
                ctx.sleep(spec.settle_s)
            self._connected[var.name] = (load, spec)
        return list(managed)

    def _open_relays(self, name: str) -> None:
        channels = self._closed.get(name)
        if channels:
            instrument = self._connected[name][1].instrument
            self._handles[instrument].call("open_channels", channels=",".join(channels))
            self._closed.pop(name, None)

    def _guard(self, reading) -> None:
        """Stop if a resistor of a connected load is above its rating at the voltage read, or if it
        cannot be known because that reading is in overload."""
        for name, (load, spec) in self._connected.items():
            label = self._vout_label(spec)
            if reading[label] is None:
                rated, _fraction = load.most_loaded(0.0)
                if rated is not None:
                    raise MeasurementError(
                        f"the voltage on the load {load.name} ({name}) is not known, {label} is in "
                        "overload: the power of its resistors cannot be checked: stopped"
                    )
                continue
            resistor, fraction = load.most_loaded(reading[label])
            if resistor is not None and fraction > 1.0:
                raise MeasurementError(
                    f"the resistor {resistor.name} of the load {load.name} ({name}) dissipates "
                    f"{fraction * 100:.0f} % of its rating at {reading[label]:.4g} V: stopped"
                )

    # ----- steps of a point -------------------------------------------------------------------
    def _calls(self, calls) -> None:
        for call in calls:
            self._send(self._handles[call.instrument], call)

    @staticmethod
    def _send(handle, call):
        """Make a call of the file (a ``CallSpec``) on the output it is for."""
        return call_on_channel(handle, call.call, call.channel, **call.args)

    def _confirm_outputs_already_on(self, ctx) -> None:
        """Warn the user about outputs that are on now but will be switched off at the end.

        Only outputs with a ``state`` call can be checked. One question lists them all; the choices
        are ``continue`` or ``abort`` (to change the file). Nothing has been changed yet."""
        already = [
            var
            for var in self._spec.variables.values()
            if var.output
            and var.output.mode != "always_on"
            and var.output.off
            and var.output.state
            and self._is_on(var, var.output.state)
        ]
        if not already:
            return
        names = ", ".join(f"'{v.name}' ({v.output.off.instrument})" for v in already)
        text = (
            f"These outputs are already on and will be switched off when the measurement ends: "
            f"{names}. Continue, or stop to change the file?"
        )
        data = {
            "outputs": [
                {
                    "variable": v.name,
                    "instrument": v.output.off.instrument,
                    "off": v.output.off.call,
                }
                for v in already
            ],
            "text_key": "run_q_outputs_on_end",
            "text_args": {"names": names},
        }
        if ctx.ask(text, ["continue", "abort"], default="abort", data=data) == "abort":
            raise Stopped()

    def _outputs_on(self, variables) -> None:
        """Switch the outputs on, in the given order (no question asked)."""
        for var in variables:
            if var.output.on:
                self._calls([var.output.on])

    def _outputs_off(self, variables) -> None:
        """Switch the outputs off, in the reverse of the given order."""
        for var in reversed(variables):
            if var.output.off:
                self._calls([var.output.off])

    def _ensure_on(self, ctx, var) -> None:
        """Switch the output of ``var`` on, unless it is already on (if it can be asked)."""
        output = var.output
        if output.state is not None and self._is_on(var, output.state):
            ctx.log(f"output of '{var.name}' is already on: left as it is")
            return
        if output.on:
            self._calls([output.on])

    def _is_on(self, var, state_call) -> bool:
        """Ask an output whether it is on. Understands booleans, numbers and ON/OFF, 1/0 text."""
        value = self._send(self._handles[state_call.instrument], state_call)
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value != 0
        if isinstance(value, str) and value.strip().upper() in ("1", "ON", "TRUE"):
            return True
        if isinstance(value, str) and value.strip().upper() in ("0", "OFF", "FALSE"):
            return False
        raise MeasurementError(
            f"cannot tell if the output of '{var.name}' is on: {state_call.instrument}."
            f"{state_call.call} answered {value!r}"
        )

    def _cooldown(self, ctx, cooled, last, sweeps_done, total) -> None:
        """Rest between two sweeps: switch the cooled outputs off and wait (back on afterwards)."""
        seconds = self._spec.timing.cooldown_s
        ctx.log(f"cooldown of {seconds:g} s after sweep {sweeps_done} of the innermost parameter")
        self._outputs_off(cooled)
        for var in cooled:
            last.pop(var.name, None)  # set again before it is switched on again
        ctx.progress(self._done_points(sweeps_done), total, f"cooling down {seconds:g} s",
                     "run_p_cooling", seconds=f"{seconds:g}")  # fmt: skip
        ctx.sleep(seconds)

    def _done_points(self, sweeps_done) -> int:
        return sweeps_done * self._spec.sweep_length()

    def _apply(self, setters, targets, last) -> None:
        """Set the parameters whose value changed, in the order of the list."""
        for var in setters:
            value = targets[var.name]
            if var.name in last and last[var.name] == value:
                continue
            s = var.set
            self._handles[s.instrument].call(s.call, **{**s.args, s.value_arg: value})
            last[var.name] = value

    def _read_all(self) -> dict:
        reading = {}
        for var in self._spec.variables.values():
            for label, r in var.reads.items():
                raw = self._handles[r.instrument].call(r.call, **r.args)
                if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                    raise MeasurementError(
                        f"reading {var.name}@{label} ({r.instrument}.{r.call}): "
                        f"expected a number, got {raw!r}"
                    )
                name = f"{var.name}@{label}"
                value = self._watch.value(raw, r.instrument, reading_name(name, r.args))
                reading[name] = None if value is None else value * r.scale + r.offset
        return reading

    def _sample_point(self, ctx, index, attempt, targets, table="samples"):
        """Take the samples of one point. Returns ``(means, skipped)``, or ``None`` to take them
        again (retry, or the outputs were switched off while the question waited)."""
        timing = self._spec.timing
        samples, skipped = [], set()
        first = time.monotonic()
        for k in range(timing.samples):
            ctx.checkpoint()
            reading = self._read_all()
            self._guard(reading)
            samples.append(reading)
            ctx.emit_point(
                {"point": index, "attempt": attempt, "sample": k, **targets, **reading},
                table=table,
            )
            answer = self._verify(ctx, index, k, targets, reading, skipped)
            if answer == "retry" or self._down:  # (switched off while it waited: all the readings
                return None  # of the point again, so that they are taken in the same conditions)
            if k < timing.samples - 1:
                ctx.sleep(max(0.0, first + (k + 1) * timing.interval_s - time.monotonic()))
        means = {key: mean([s[key] for s in samples]) for key in samples[0]}
        return means, skipped

    def _verify(self, ctx, index, k, targets, reading, skipped):
        """Compare the verified parameters with their setpoint; ask / warn / stop if they differ, or
        if the reading is in overload (it cannot be said that the instrument did what was asked).
        """
        for var in self._spec.variables.values():
            v = var.verify
            if v is None or var.name in skipped:
                continue
            set_value, read_value = targets[var.name], reading[f"{var.name}@{v.read}"]
            error = None if read_value is None else abs(read_value - set_value)
            if error is not None and error <= v.tol_abs + v.tol_rel * abs(set_value):
                continue
            if self._accepted.get(var.name) == set_value:
                skipped.add(var.name)  # already skipped for this setpoint: flag it, do not ask
                continue
            args = {"variable": var.name, "reading": v.read, "set": f"{set_value:g}"}
            relative = None
            # the question is translated from the key and the arguments (the text is for the log)
            if error is None:
                text_key = "run_q_verify_overload"
                text = (
                    f"'{var.name}' read by {v.read} is in overload: it cannot be compared with the "
                    f"set value ({set_value:g})"
                )
            else:
                args.update(
                    read=f"{read_value:g}", tol_abs=f"{v.tol_abs:g}", tol_rel=f"{v.tol_rel * 100:g}"
                )
                if set_value:
                    relative = error / abs(set_value)
                    how, text_key = f"{relative * 100:.1f}%", "run_q_verify_pct"
                    args["pct"] = f"{relative * 100:.1f}"
                else:
                    how, text_key = f"{error:g} (set value 0)", "run_q_verify_zero"
                    args["error"] = f"{error:g}"
                text = (
                    f"'{var.name}' read by {v.read} ({read_value:g}) differs from the set value "
                    f"({set_value:g}) by {how}; allowed: {v.tol_abs:g} + {v.tol_rel * 100:g}%"
                )
            data = {
                "variable": var.name, "reading": v.read, "set_value": set_value,
                "read_value": read_value, "error_abs": error, "error_rel": relative,
                "tol_abs": v.tol_abs, "tol_rel": v.tol_rel, "point": index, "sample": k,
                "text_key": text_key, "text_args": args,
            }  # fmt: skip
            if v.on_fail == "stop":
                raise MeasurementError(text)
            if v.on_fail == "warn":
                ctx.log(text, "warning")
                skipped.add(var.name)
                continue
            choice = self._ask_powered(ctx, text, ["retry", "abort", "skip"], "abort", data)
            if choice == "retry":
                return "retry"
            if choice == "abort":
                raise Stopped()
            skipped.add(var.name)  # skip: carry on; ask again only if the setpoint changes
            self._accepted[var.name] = set_value
            if self._down:  # the readings are taken again: the other parameters are checked then
                return None
        return None
