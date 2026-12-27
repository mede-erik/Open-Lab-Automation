#!/usr/bin/env python3
# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Run every measurement on simulated instruments, in many configurations, with no hardware.

The instruments answer the commands of the real models (``ola/sim_scpi.py``,
``ola/sim_rack.py``), so a run goes through everything a run on the bench does: the project, the
instrument file, the library, the call planner, the runner and the run file. Every scenario knows
what the simulated circuit really is and compares it with what the measurement says; it also looks
at what is left switched on, at the commands an instrument did not understand and at how a fault
is told.

A scenario that shows a defect already described in an issue is in ``KNOWN`` and is told as
``known``; the exit code is 1 when another one finds something, or a known one something else
(``LOOK``), and when a known defect is gone (``FIXED``).

A simulated run is not a hardware test: it does not tick a box of the test status in ``README.md``.

Examples:
    python3 scripts/simulated_campaign.py                     # everything, 4 at a time
    python3 scripts/simulated_campaign.py --only bode,ripple  # some measurements
    python3 scripts/simulated_campaign.py --list
    python3 scripts/simulated_campaign.py --keep /tmp/runs --report /tmp/campaign.md
"""

import argparse
import cmath
import importlib
import json
import math
import sys
import tempfile
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT, ROOT / "frontend"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from ola import sim_bode  # noqa: E402
from ola.connection import ProjectConnector  # noqa: E402
from ola.library import Library  # noqa: E402
from ola.measurement import MeasurementError  # noqa: E402
from ola.project import MeasurementFile, Project  # noqa: E402
from ola.project_session import ProjectSession  # noqa: E402
from ola.registry import default_registry  # noqa: E402
from ola.rf import read_touchstone  # noqa: E402
from ola.runs import export_touchstone, read_run  # noqa: E402
from ola.sim_rack import Converter, Network, SimRack  # noqa: E402
from ola.sim_vna import SimAmplifier, SimComponent, SimCrystal, SimVna  # noqa: E402

SCENARIOS = {}  # "module: title" -> function(lab)
LIBRARY = ROOT / "Instruments_LIB" / "instruments_lib.json"


def scenario(module, title, **options):
    """Register a scenario (``options`` are given to the function: one function, more cases)."""

    def register(function):
        SCENARIOS[f"{module}: {title}"] = (function, options)
        return function

    return register


class Result:
    """What a run did: the state, the rows, the log, the questions, the error and where the
    progress bar was left (``done`` and ``total``)."""

    progress = None

    def __init__(self, state, run, error, seconds, questions):
        self.state, self.error, self.seconds = state, error or "", seconds
        self.points = [p["values"] for p in run["points"]]
        self.tables = {n: [p["values"] for p in rows] for n, rows in run["tables"].items()}
        self.traces, self.questions = run["traces"], questions
        self.logs = [(e.get("level", ""), e.get("message", "")) for e in run["logs"]]

    @property
    def summary(self):
        """The last row of the main table (the figures of most measurements)."""
        return self.points[-1] if self.points else {}

    def logged(self, text, level=None):
        """True if a message of the log has ``text``."""
        return any(text.lower() in m.lower() and level in (None, lv) for lv, m in self.logs)

    def trace(self, name):
        """The last curve called ``name``."""
        found = [t for t in self.traces if t.get("name") == name]
        return found[-1] if found else None


class Lab:
    """A project folder with simulated instruments; the scenarios write what they find in
    ``problems``."""

    def __init__(self, folder: Path):
        from core.LoadInstruments import LoadInstruments

        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.library = Library.load(str(LIBRARY))
        catalog = LoadInstruments()
        catalog.load_instruments(str(LIBRARY))
        self.rack = SimRack(self.library, catalog)
        self.problems, self.notes, self.runs = [], [], []
        self.prompts = []
        self._number = 0

    def add(self, name, model_id, **options):
        """A simulated instrument of the project."""
        return self.rack.add(name, model_id, **options)

    # ----- running ------------------------------------------------------------------------
    def run(self, module, params, bindings, answer="continue", stop_when=None, timeout=60,
            was=None):  # fmt: skip
        """Run a measurement of the project to its end and read its run file. ``answer`` is the
        choice (or a function of the question that gives it); ``stop_when(lab)`` presses Stop when
        it is true; ``was`` is a scope settings file of the project. A measurement that does not
        start gives the state ``not started``."""
        self._number += 1
        registry = default_registry(user_dir="/nonexistent")
        folder = self.folder / f"project{self._number}"
        folder.mkdir(parents=True)
        project = Project.new("Simulated", folder)
        self.rack.write_inst(folder / "bench.inst")
        project.inst_file = "bench.inst"
        project.save()
        connector = ProjectConnector(
            self.library, lambda: folder / "bench.inst", prompt=self._prompt,
            opener=self.rack.opener, timeout_ms=300,
        )  # fmt: skip
        session = ProjectSession(project, registry, connect=connector)
        ref = session.create(module, module)
        if was is not None:
            (folder / "scope.was").write_text(json.dumps(was), encoding="utf-8")
            project.add_scope_file("scope.was")
            project.save()
        MeasurementFile(type=module, role_bindings=bindings, params=params).save(session.path(ref))
        begun, questions = time.monotonic(), []
        empty = {"points": [], "tables": {}, "traces": [], "logs": []}
        try:
            runner, path = session.build_runner(ref, keep_failed=True)
            progress = []
            runner.add_listener(lambda e: progress.append(e.data) if e.kind == "progress" else None)
            runner.start()
        except MeasurementError as exc:
            result = Result("not started", empty, str(exc), 0, [])
            self.runs.append(result)
            return result
        stopped = False
        while not runner.join(0.01):
            for question in runner.pending_questions:
                questions.append(question)
                choice = answer(question) if callable(answer) else answer
                runner.answer(question["id"], choice if choice in question["choices"]
                              else question["default"])  # fmt: skip
            if stop_when is not None and not stopped and stop_when(self):
                runner.stop()
                stopped = True
            if time.monotonic() - begun > timeout:
                self.problems.append(f"the run did not end in {timeout} s")
                runner.stop()
                runner.join(10)
                break
        connector.close()
        run = read_run(path) if path.exists() else empty
        error = f"{runner.error['type']}: {runner.error['message']}" if runner.error else ""
        result = Result(runner.state.value, run, error, time.monotonic() - begun, questions)
        result.progress = progress[-1] if progress else None
        self.runs.append(result)
        return result

    def _prompt(self, request, cancel=None):
        self.prompts.append(request)
        return True

    # ----- checking -----------------------------------------------------------------------
    def expect(self, condition, text):
        """Write a problem if ``condition`` is false."""
        if not condition:
            self.problems.append(text)
        return bool(condition)

    def finished(self, result):
        """The run must have finished, with the bar at 100 % and every command understood."""
        ok = self.expect(result.state == "finished", f"{result.state}: {result.error}")
        bar = result.progress or {}
        if ok and bar.get("total") is not None:
            self.expect(bar["done"] == bar["total"],
                        f"it ended at {bar['done']:g} of {bar['total']:g}")  # fmt: skip
        for name, errors in self.rack.errors().items():
            self.problems.append(f"{name} did not understand: {', '.join(errors[:3])}")
        return ok

    def near(self, what, value, truth, rel=0.01, absolute=0.0):
        """``value`` must be ``truth`` within the tolerance."""
        if not isinstance(value, (int, float)):
            return self.expect(False, f"{what}: no value (it is {truth:.6g})")
        error = abs(value - truth)
        return self.expect(
            error <= abs(truth) * rel + absolute, f"{what}: {value:.6g}, it is {truth:.6g}"
        )

    def told(self, result, *words, state=("failed", "not started")):
        """The run must end in one of ``state`` with an error that has all the ``words``."""
        self.expect(result.state in state, f"{result.state} instead of {state[0]}")
        for word in words:
            self.expect(word.lower() in result.error.lower(),
                        f"the error does not say {word!r}: {result.error[:200]}")  # fmt: skip

    def all_off(self):
        """Nothing may be left switched on: supplies, loads and generators."""
        for name, device in self.rack.devices.items():
            for number, output in (getattr(device, "outputs", None) or {}).items():
                on = output["on"] if isinstance(output, dict) else output.on
                self.expect(not on, f"{name}: the output {number} was left on")
            if getattr(device, "input_on", False):
                self.expect(False, f"{name}: the load was left on")


# ----- efficiency -------------------------------------------------------------------------------
def out(instrument, on, off, state=None, mode="keep_on"):
    """The ``output`` block of a parameter."""
    block = {"on": {"instrument": instrument, "call": on},
             "off": {"instrument": instrument, "call": off}, "mode": mode}  # fmt: skip
    if state:
        block["state"] = {"instrument": instrument, "call": state}
    return block


def daq(channel, scale=1.0, name="DAQ1", range_="AUTO"):
    """The reading of a channel of the datalogger."""
    return {"instrument": name, "call": "measure_dc_voltage", "scale": scale,
            "args": {"range": range_, "resolution": "DEF", "channels": str(channel)}}  # fmt: skip


def efficiency_params(channel=None, vins=(9, 12, 15), iouts=(0.5, 1.0, 2.0), **timing):
    """An efficiency file: supply PSU1, load LOAD1, four channels of the datalogger DAQ1."""
    at = {"args": {"channel_number": channel}} if channel else {}
    return {
        "variables": [
            {"name": "iout", "set": {"instrument": "LOAD1", "call": "set_current_level"},
             "sweep": {"values": list(iouts)},
             "reads": {"load": {"instrument": "LOAD1", "call": "read_current"},
                       "daq": daq(104, 100)},
             "output": out("LOAD1", "load_on", "load_off", "query_input_state")},
            {"name": "vin", "set": {"instrument": "PSU1", "call": "set_voltage", **at},
             "sweep": {"values": list(vins)},
             "reads": {"psu": {"instrument": "PSU1", "call": "read_voltage", **at},
                       "daq": daq(101)},
             "verify": {"read": "daq", "tol_rel": 0.02, "tol_abs": 0.05},
             "output": out("PSU1", "output_on", "output_off", "output_state_query")},
            {"name": "iin", "reads": {"daq": daq(102, 100)}},
            {"name": "vout", "reads": {"daq": daq(103)}},
        ],
        "timing": {"settle_s": 0.0, "samples": 2, "interval_s": 0.0, **timing},
        "power_order": ["vin", "iout"],
        "derived": {"pin": "vin@daq * iin@daq", "pout": "vout@daq * iout@daq",
                    "efficiency": "100 * pout / pin"},
        "startup": [{"instrument": "LOAD1", "call": "set_mode", "args": {"mode": "CC"}}],
    }  # fmt: skip


def converter_lab(lab, supply="PSU_TDK_GEN80_19", load="EL_Siglent_SDL1030X_E",
                  meter="DL_Agilent_34970A", output=1, limit_a=5.0, **physics):  # fmt: skip
    """A converter with a supply PSU1, a load LOAD1 and a datalogger DAQ1 around it."""
    c = Converter(**physics)
    psu = lab.add("PSU1", supply, limit_a=limit_a)
    c.supply(psu.outputs[output])
    if load:
        c.connect_load(lab.add("LOAD1", load))
    if meter:
        nodes = (c.vin, c.shunt_in, c.vout, c.shunt_out, c.temperature)
        lab.add("DAQ1", meter).sources.update({101 + k: node for k, node in enumerate(nodes)})
    return c


INSTRUMENTS = {"instruments": ["PSU1", "LOAD1", "DAQ1"]}


def check_efficiency(lab, c, result, count):
    """Every point against the circuit."""
    if not lab.finished(result):
        return
    lab.expect(len(result.points) == count, f"{len(result.points)} points instead of {count}")
    for row in result.points:
        vin, iout = row["vin"], row["iout"]
        vout = c.vout_v + (vin - 12) * c.line_mv_per_v / 1000 - iout * c.rout_ohm
        truth = 100 * vout * iout / (vout * iout / c.efficiency + c.p0_w)
        what = f"efficiency at {vin} V {iout} A"
        lab.near(what, row.get("efficiency"), truth, 0.002)


for _psu, _channel in (("PSU_TDK_GEN80_19", None), ("PSU_Keysight_E36312A", 2),
                       ("PSU_Rohde_Schwarz_HMP4040", 1), ("PSU_OWON_ODP3033", 1)):  # fmt: skip
    for _load in ("EL_Siglent_SDL1030X_E", "EL_Keysight_EL4913A", "EL_Chroma_6330A"):

        @scenario("efficiency", f"{_psu[4:]} + {_load[3:]}", psu=_psu, channel=_channel, load=_load)
        def efficiency_models(lab, psu, channel, load):
            meter = "DL_Keysight_DAQ970A" if "Keysight" in psu else "DL_Agilent_34970A"
            c = converter_lab(lab, psu, load, meter, output=channel or 1)
            result = lab.run("efficiency", efficiency_params(channel), INSTRUMENTS)
            check_efficiency(lab, c, result, 9)
            lab.all_off()


@scenario("efficiency", "supply first (fast), logarithmic load, noise")
def efficiency_order(lab):
    c = converter_lab(lab)
    lab.rack.devices["DAQ1"].noise = 1e-4
    params = efficiency_params()
    params["variables"][0]["sweep"] = {"start": 0.1, "stop": 3, "points": 5, "scale": "log"}
    params["variables"][:2] = params["variables"][1::-1]
    result = lab.run("efficiency", params, INSTRUMENTS)
    check_efficiency(lab, c, result, 15)
    lab.expect([r["vin"] for r in result.points[:3]] == [9, 12, 15], "the first is not the fastest")


@scenario("efficiency", "cooldown between the sweeps")
def efficiency_cooldown(lab):
    c = converter_lab(lab)
    params = efficiency_params(cooldown_s=0.1)
    for variable in params["variables"][:2]:
        variable["output"]["mode"] = "off_during_cooldown"
    result = lab.run("efficiency", params, INSTRUMENTS)
    check_efficiency(lab, c, result, 9)
    log = lab.rack.devices["PSU1"].log
    lab.expect(log.count("OUTPut:STATe OFF") == 3, f"{log.count('OUTPut:STATe OFF')} switch-offs")
    lab.all_off()


def two_outputs(lab, psu, mode="keep_on", **timing):
    """``vin`` on output 2 of PSU1 and an auxiliary voltage, switched on first, on its output 1."""
    c = converter_lab(lab, psu, output=2)
    supply = lab.rack.devices["PSU1"]
    c.supply(supply.outputs[1], aux=True)
    params = efficiency_params(2, **timing)
    vaux = {"name": "vaux", "value": 5,
            "set": {"instrument": "PSU1", "call": "set_voltage", "args": {"channel_number": 1}},
            "output": out("PSU1", "output_on", "output_off", "output_state_query", mode)}
    params["variables"].append(vaux)
    params["power_order"] = ["vaux", "vin", "iout"] if mode != "always_on" else ["vin", "iout"]
    return c, supply, params


def switched(supply):
    """What the supply was told to switch, in order: ``["1 ON", "2 ON", "2 OFF", ...]``."""
    done, selected = [], 0
    for text in supply.log:
        words = text.upper().split()
        if words[0].startswith("INST"):
            selected = int(words[1][-1])
        elif words[0].startswith("OUTP") and len(words) == 2:
            done.append(f"{selected} {words[1]}")
    return done


@scenario("efficiency", "two outputs of the same supply (vin and vaux)", psu="PSU_Keysight_E36312A")
@scenario("efficiency", "two outputs of the same R&S HMP4040", psu="PSU_Rohde_Schwarz_HMP4040")
def efficiency_two_outputs(lab, psu):
    c, supply, params = two_outputs(lab, psu)
    check_efficiency(lab, c, lab.run("efficiency", params, INSTRUMENTS), 9)
    lab.expect(switched(supply) == ["1 ON", "2 ON", "2 OFF", "1 OFF"], f"{switched(supply)}")
    lab.all_off()


@scenario("efficiency", "two outputs of a supply with one switch for all (OWON ODP3033)")
def efficiency_one_switch(lab):
    c, _, params = two_outputs(lab, "PSU_OWON_ODP3033")
    check_efficiency(lab, c, lab.run("efficiency", params, INSTRUMENTS), 9)
    lab.all_off()


@scenario("efficiency", "an output always on and one switched, of the same supply",
          psu="PSU_Keysight_E36312A")  # fmt: skip
@scenario("efficiency", "an output always on and one switched, of the same R&S HMP4040",
          psu="PSU_Rohde_Schwarz_HMP4040")  # fmt: skip
def efficiency_always_on_output(lab, psu):
    c, supply, params = two_outputs(lab, psu, "always_on")
    check_efficiency(lab, c, lab.run("efficiency", params, INSTRUMENTS), 9)
    lab.expect(switched(supply) == ["1 ON", "2 ON", "2 OFF"], f"{switched(supply)}")
    lab.expect(supply.outputs[1].on, "the output that is always on was switched off")
    lab.expect(not supply.outputs[2].on, "the output of vin was left on")


@scenario("efficiency", "cooldown of one of the two outputs of a supply")
def efficiency_cooldown_output(lab):
    c, supply, params = two_outputs(lab, "PSU_Keysight_E36312A", cooldown_s=0.05)
    params["variables"][1]["output"]["mode"] = "off_during_cooldown"
    check_efficiency(lab, c, lab.run("efficiency", params, INSTRUMENTS), 9)
    lab.expect(switched(supply) == ["1 ON"] + ["2 ON", "2 OFF"] * 3 + ["1 OFF"],
               f"{switched(supply)}")  # fmt: skip
    lab.all_off()


@scenario("efficiency", "auxiliary supply always on, on its own supply")
def efficiency_always_on(lab):
    c = converter_lab(lab)
    aux = lab.add("PSU2", "PSU_TDK_GEN80_19")
    c.supply(aux.outputs[1], aux=True)
    params = efficiency_params()
    params["variables"].append({
        "name": "vaux", "value": 5, "set": {"instrument": "PSU2", "call": "set_voltage"},
        "output": out("PSU2", "output_on", "output_off", "output_state_query", "always_on"),
    })  # fmt: skip
    names = {"instruments": ["PSU1", "PSU2", "LOAD1", "DAQ1"]}
    check_efficiency(lab, c, lab.run("efficiency", params, names), 9)
    lab.expect(aux.outputs[1].on, "the always-on supply was switched off")
    lab.expect(not lab.rack.devices["PSU1"].outputs[1].on, "PSU1 left on")


@scenario("efficiency", "the channels ticked in the window of the instruments")
def efficiency_ticked(lab):
    c = converter_lab(lab, "PSU_Keysight_E36312A", output=2)
    lab.rack.enable_channels()
    check_efficiency(lab, c, lab.run("efficiency", efficiency_params(2), INSTRUMENTS), 9)


@scenario("efficiency", "the datalogger is overloaded (9.9E37)")
def efficiency_overload(lab):
    converter_lab(lab)
    params = efficiency_params(vins=[12], iouts=[1.0])
    params["variables"][3]["reads"]["daq"] = daq(103, range_=1)  # 5 V on the 1 V range
    result = lab.run("efficiency", params, INSTRUMENTS)
    row = result.summary
    empty = row.get("vout@daq") is None and row.get("efficiency") is None
    lab.expect(empty and result.logged("DAQ1, vout@daq (channel 103): overload"),
               f"an overload is taken as a value: vout = {row.get('vout@daq')}, "
               f"efficiency = {row.get('efficiency')}")  # fmt: skip
    lab.all_off()


@scenario("efficiency", "the input ammeter has an offset: the points of 100 % or more are skipped")
def efficiency_impossible(lab):
    converter_lab(lab)
    params = efficiency_params(vins=[12])
    params["variables"][2]["reads"]["daq"]["offset"] = -0.06  # it matters at the light loads only
    result = lab.run("efficiency", params, INSTRUMENTS, answer="skip_point")
    if lab.finished(result):
        found = [(r["iout"], r.get("efficiency"), r.get("point_error")) for r in result.points]
        lab.expect([f[0] for f in found if f[2]] == [0.5, 1.0], f"points in error: {found}")
        lab.expect(all((f[1] >= 100) == bool(f[2]) for f in found),
                   f"an efficiency of 100 % or more is taken as a result: {found}")  # fmt: skip
        lab.expect(len(result.questions) == 2, f"{len(result.questions)} questions instead of 2")
        lab.expect(result.logged("DAQ1, iin@daq (channel 102)", "error"),
                   "the log does not say which readings gave it")  # fmt: skip
    lab.all_off()


@scenario("efficiency", "a disturbance gives 100 % or more: the point is measured again")
def efficiency_disturbed(lab):
    c = converter_lab(lab)
    sources = lab.rack.devices["DAQ1"].sources
    good = sources[102]
    sources[102] = lambda: good() * 0.5  # the input current, until the operator answers

    def answer(_question):
        sources[102] = good
        return "remeasure"

    result = lab.run("efficiency", efficiency_params(), INSTRUMENTS, answer)
    lab.expect(len(result.questions) == 1, f"{len(result.questions)} questions instead of 1")
    lab.expect(not any(r.get("point_error") for r in result.points), "a point is still in error")
    check_efficiency(lab, c, result, 9)
    lab.all_off()


@scenario("efficiency", "nobody answers: load and supply off, then on again with the answer")
def efficiency_unanswered(lab):
    c = converter_lab(lab)
    sources, psu, load = (lab.rack.devices[n] for n in ("DAQ1", "PSU1", "LOAD1"))
    good, off = sources.sources[102], []
    sources.sources[102] = lambda: good() * 0.5  # the input current, until the operator answers

    def answer(_question):
        end = time.monotonic() + 10
        while (psu.outputs[1].on or load.input_on) and time.monotonic() < end:
            time.sleep(0.01)
        off.append(not psu.outputs[1].on and not load.input_on)
        sources.sources[102] = good
        return "remeasure"

    params = efficiency_params(answer_timeout_min=0.005)
    result = lab.run("efficiency", params, INSTRUMENTS, answer)
    lab.expect(off == [True], f"load and supply were not switched off: {off}")
    lab.expect(result.logged("outputs switched off (vin, iout)", "warning"),
               "the log does not say that the outputs were switched off")  # fmt: skip
    check_efficiency(lab, c, result, 9)
    lab.all_off()


@scenario("efficiency", "the supply is in current limit")
def efficiency_limit(lab):
    converter_lab(lab, limit_a=0.5)
    params = efficiency_params(vins=[12], iouts=[0.5, 2.0])
    result = lab.run("efficiency", params, INSTRUMENTS, answer="abort")
    lab.expect(result.questions, "the input voltage fell and nobody was asked")
    lab.all_off()


@scenario("efficiency", "Stop in the middle")
def efficiency_stop(lab):
    converter_lab(lab)
    params = efficiency_params(settle_s=0.05)
    seen = lab.rack
    result = lab.run("efficiency", params, INSTRUMENTS,
                     stop_when=lambda lab: len(seen.devices["LOAD1"].log) > 15)  # fmt: skip
    lab.expect(result.state == "stopped", f"{result.state} after a Stop: {result.error}")
    lab.all_off()


for _name, _command in (("PSU1", "VOLT 12"), ("LOAD1", "MEAS:CURR"), ("DAQ1", "MEAS")):

    @scenario("efficiency", f"{_name} stops answering", name=_name, command=_command)
    def efficiency_fault(lab, name, command):
        converter_lab(lab)
        lab.rack.devices[name].fail(command, after=0 if name == "PSU1" else 3)
        result = lab.run("efficiency", efficiency_params(), INSTRUMENTS)
        lab.told(result, name, state=("failed",))
        for other in ("PSU1", "LOAD1"):
            device = lab.rack.devices[other]
            on = device.outputs[1].on if other == "PSU1" else device.input_on
            lab.expect(other == name or not on, f"{other} was left on")


for _scope in ("OSC_Siglent_SDS824X_HD", "OSC_GWInstek_GDS1104B"):

    @scenario("efficiency", f"waveforms with {_scope[4:]}", model=_scope)
    def efficiency_waveforms(lab, model):
        c = converter_lab(lab)
        scope = lab.add("SCOPE1", model)
        scope.signals[1] = c.ripple
        params = efficiency_params(vins=[12], iouts=[0.5, 1.0])
        params["scope_capture"] = {"instruments": ["SCOPE1"], "every": 1, "wait_s": 0.05,
                                   "channels": [1]}  # fmt: skip
        was = {"settings": {"time_per_div": 2e-6}, "channels": [
            {"channel_id": "CH1", "enabled": True, "volt_per_div": "2V"}]}  # fmt: skip
        result = lab.run("efficiency", params, {**INSTRUMENTS, "scope": ["SCOPE1"]}, was=was)
        check_efficiency(lab, c, result, 2)
        files = [f for f in lab.folder.glob("project*/runs/**/*")
                 if f.is_file() and f.suffix != ".jsonl"]  # fmt: skip
        lab.expect(files, "no waveform was saved")


@scenario("efficiency", "a call the instrument has not")
def efficiency_unknown_call(lab):
    converter_lab(lab)
    params = efficiency_params()
    params["variables"][3]["reads"]["daq"]["call"] = "read_voltage"
    result = lab.run("efficiency", params, INSTRUMENTS)
    lab.told(result, "read_voltage")
    lab.expect(not any("ON" in c for c in lab.rack.devices["PSU1"].log),
               "the supply was switched on before the check of the calls")  # fmt: skip


@scenario("efficiency", "channels with integration time, range and zero")
def efficiency_channel_settings(lab):
    c = converter_lab(lab)
    logger = lab.rack.devices["DAQ1"]
    shorted = {"on": False}
    logger.sources[102] = lambda: 25e-6 + (0.0 if shorted["on"] else c.shunt_in())
    lab.rack.entry("DAQ1")["slots"] = [{"slot_number": 1, "module_id": "34901A", "channels": [
        {"name": "iin", "channel_id": "102", "enabled": True, "meas_type": "VOLT:DC",
         "range": 0.1, "nplc": 10, "zero": True},
        {"name": "vout", "channel_id": "103", "enabled": True, "meas_type": "VOLT:DC",
         "range": 10, "nplc": 10}]}]  # fmt: skip

    def answer(question):
        shorted["on"] = (question.get("data") or {}).get("step") == "short"
        return "continue"

    result = lab.run("efficiency", efficiency_params(), INSTRUMENTS, answer=answer)
    check_efficiency(lab, c, result, 9)


# ----- efficiency with resistors ----------------------------------------------------------------
def resistive_params(mode="manual", instrument="", loads=None):
    """A resistive efficiency file with PSU1 and DAQ1."""
    switching = {"mode": mode, "settle_s": 0.0}
    if instrument:
        switching["instrument"] = instrument
    return {
        "variables": [
            {"name": "vin", "set": {"instrument": "PSU1", "call": "set_voltage"},
             "sweep": {"values": [9, 12]}, "reads": {"daq": daq(101)},
             "output": out("PSU1", "output_on", "output_off", "output_state_query")},
            {"name": "rload", "load": {
                "loads": loads or [
                    {"name": "10R", "r_ohm": 10, "tol_pct": 1, "power_w": 10, "channel": "101"},
                    {"name": "5R", "parallel": [
                        {"r_ohm": 10, "tol_pct": 1, "power_w": 10, "channel": "101"},
                        {"r_ohm": 10, "tol_pct": 1, "power_w": 10, "channel": "102"}]}],
                "switching": switching, "vout": "vout@daq", "max_vout_v": 6}},
            {"name": "iin", "reads": {"daq": daq(102, 100)}},
            {"name": "vout", "reads": {"daq": daq(103)}},
        ],
        "timing": {"settle_s": 0.0, "samples": 2, "interval_s": 0.0},
        "derived": {"pin": "vin@daq * iin@daq", "pout": "vout@daq * vout@daq / rload",
                    "efficiency": "100 * pout / pin"},
    }  # fmt: skip


def check_resistive(lab, c, result, count):
    """Every point against the circuit."""
    if not lab.finished(result):
        return
    lab.expect(len(result.points) == count, f"{len(result.points)} points instead of {count}")
    for row in result.points:
        r = row["rload"]
        if not isinstance(r, (int, float)) or not math.isfinite(r):
            continue
        vout = (c.vout_v + (row["vin"] - 12) * c.line_mv_per_v / 1000) / (1 + c.rout_ohm / r)
        power = vout * vout / r
        truth = 100 * power / (power / c.efficiency + c.p0_w)
        lab.near(f"efficiency at {row['vin']} V, {r} ohm", row.get("efficiency"), truth, 0.003)


@scenario("resistive_efficiency", "resistors connected by hand")
def resistive_manual(lab):
    c = converter_lab(lab, load=None)
    ohms = {"10R": 10.0, "5R": 5.0, "open": 0.0}
    params = resistive_params()
    params["variables"][1]["load"]["loads"].append({"name": "open", "open": True})

    def answer(question):
        name = question["data"]["load"]
        c.fixed_ohm = ohms[name]
        on = lab.rack.devices["PSU1"].outputs[1].on
        lab.expect(not on, f"asked to connect {name} with the supply on")
        return "continue"

    result = lab.run("resistive_efficiency", params, {"instruments": ["PSU1", "DAQ1"]}, answer)
    check_resistive(lab, c, result, 6)
    lab.all_off()


for _switch in ("DL_Agilent_3499A", "DL_Agilent_34970A"):

    @scenario("resistive_efficiency", f"resistors on the relays of {_switch[3:]}", model=_switch)
    def resistive_mux(lab, model):
        c = converter_lab(lab, load=None)
        switch = lab.add("SW1", model)
        c.connect_resistors(switch, {101: 10.0, 102: 10.0})
        params = resistive_params("mux", "SW1")
        names = {"instruments": ["PSU1", "DAQ1", "SW1"]}
        check_resistive(lab, c, lab.run("resistive_efficiency", params, names), 4)
        lab.expect(not switch.closed, f"the relays {sorted(switch.closed)} were left closed")
        lab.all_off()


@scenario("resistive_efficiency", "a resistor too small for the power")
def resistive_power(lab):
    converter_lab(lab, load=None)
    params = resistive_params(loads=[{"name": "1R", "r_ohm": 1, "tol_pct": 1, "power_w": 2}])
    result = lab.run("resistive_efficiency", params, {"instruments": ["PSU1", "DAQ1"]})
    lab.told(result, "dissipates")
    lab.expect("OUTPut:STATe ON" not in lab.rack.devices["PSU1"].log, "the supply was switched on")


@scenario("resistive_efficiency", "the resistor is not the one in the file (100 % or more)")
def resistive_wrong(lab):
    c = converter_lab(lab, load=None)
    params = resistive_params(loads=[{"name": "5R", "r_ohm": 5, "tol_pct": 1, "power_w": 20}])

    def answer(_question):
        c.fixed_ohm = 10.0  # half the power that the file computes
        return "continue"  # the load is connected; an efficiency that cannot be: its default

    result = lab.run("resistive_efficiency", params, {"instruments": ["PSU1", "DAQ1"]}, answer)
    if lab.finished(result):
        found = [(r.get("efficiency"), r.get("point_error")) for r in result.points]
        lab.expect(len(found) == 2 and all(e > 100 and why for e, why in found),
                   f"an efficiency of 100 % or more is taken as a result: {found}")  # fmt: skip
    lab.all_off()


# ----- regulation -------------------------------------------------------------------------------
def regulation_params(**changes):
    """Line and load regulation."""
    params = {
        "device": {"label": "sim"},
        "output_reading": {"call": "measure_dc_voltage",
                           "args": {"range": "AUTO", "resolution": "DEF", "channels": "103"}},
        "line_test": {"vin_v": {"start": 9, "stop": 15, "points": 4}, "load_a": 1.0},
        "load_test": {"i_a": {"start": 0, "stop": 2, "points": 5}, "vin_v": 12},
        "timing": {"settle_s": 0.0, "samples": 2, "interval_s": 0.0}, "confirm_setup": True,
    }  # fmt: skip
    params.update(changes)
    return params


ROLES = {"supply": ["PSU1"], "load": ["LOAD1"], "meter": ["DAQ1"]}


def check_regulation(lab, c, result):
    """The two figures against the circuit."""
    if not lab.finished(result):
        return
    text = json.dumps(result.tables) + json.dumps(result.points)
    rows = [r for r in result.points + sum(result.tables.values(), []) if isinstance(r, dict)]
    line = next((r for r in rows if "line_regulation_mv_per_v" in r), None)
    load = next((r for r in rows if "output_resistance_mohm" in r), None)
    if lab.expect(line and load, f"no summary in the results: {text[:200]}"):
        lab.near("line regulation (mV/V)", line["line_regulation_mv_per_v"], c.line_mv_per_v, 0.01)
        lab.near("output resistance", load["output_resistance_mohm"], c.rout_ohm * 1000, 0.01)


@scenario("regulation", "TDK + SDL1030X-E + 34970A")
def regulation_plain(lab):
    c = converter_lab(lab)
    result = lab.run("regulation", regulation_params(), ROLES)
    check_regulation(lab, c, result)
    lab.all_off()


for _psu, _channel in (("PSU_Keysight_E36312A", 2), ("PSU_Rohde_Schwarz_HMP4040", 3)):

    @scenario("regulation", f"output {_channel} of {_psu[4:]}, input read by the supply",
              psu=_psu, channel=_channel)  # fmt: skip
    def regulation_channel(lab, psu, channel):
        c = converter_lab(lab, psu, output=channel)
        params = regulation_params(supply_channel=channel, input_reading={"role": "supply"})
        check_regulation(lab, c, lab.run("regulation", params, ROLES))
        lab.all_off()


@scenario("regulation", "only the output of the converter is switched, on the E36312A")
def regulation_one_output(lab):
    c = converter_lab(lab, "PSU_Keysight_E36312A", output=2)
    supply = lab.rack.devices["PSU1"]
    supply.outputs[1].on = True  # it feeds something else
    check_regulation(lab, c, lab.run("regulation", regulation_params(supply_channel=2), ROLES))
    lab.expect(switched(supply) == ["2 ON", "2 OFF"], f"{switched(supply)}")
    lab.expect(supply.outputs[1].on, "the other output was switched off")


@scenario("regulation", "a supply with more outputs and no channel in the file")
def regulation_no_channel(lab):
    converter_lab(lab, "PSU_Keysight_E36312A")
    result = lab.run("regulation", regulation_params(), ROLES)
    lab.told(result, "channel")
    if result.state != "finished":
        lab.expect("supply_channel" in result.error,
                   f"the error does not say to give supply_channel: {result.error}")  # fmt: skip


@scenario("regulation", "multimeter 34401A as the voltmeter")
def regulation_multimeter(lab):
    c = converter_lab(lab, meter=None)
    lab.add("DMM1", "MTR_Agilent_34401A", source=c.vout)
    reading = {"call": "measure_dc_voltage", "args": {"range": 10, "resolution": 0.0001}}
    roles = {**ROLES, "meter": ["DMM1"]}
    result = lab.run("regulation", regulation_params(output_reading=reading), roles)
    check_regulation(lab, c, result)


for _meter in ("MTR_Agilent_34401A", "DL_Agilent_34970A"):

    @scenario("regulation", f"the starting parameters of the editor with {_meter[3:].strip('_')}",
              meter=_meter)  # fmt: skip
    def regulation_default(lab, meter):
        from ola.modules.regulation.measurement import default_params

        c = converter_lab(lab, meter=None)
        device = lab.add("METER", meter)
        if meter.startswith("MTR"):
            device.source = c.vout
        else:
            device.sources[101] = c.vout
        params = default_params()
        params["timing"] = {"settle_s": 0.0, "samples": 1}
        roles = {**ROLES, "meter": ["METER"]}
        if meter.startswith("DL"):  # nobody can guess its channel: the field, before the question
            result = lab.run("regulation", params, roles)
            lab.expect("output_reading.args" in result.error and "'channels'" in result.error
                       and not result.questions,
                       f"the field is not named: {result.error}")  # fmt: skip
            params["output_reading"]["args"]["channels"] = "101"
        check_regulation(lab, c, lab.run("regulation", params, roles))


@scenario("regulation", "the converter gives no output")
def regulation_dead(lab):
    converter_lab(lab, vout_v=0.0, line_mv_per_v=0.0)
    for device, limits in (({}, {}), ({"nominal_v": 5.0}, {"max_line_pct": 1, "max_load_pct": 1})):
        params = regulation_params(device=device, limits=limits)
        result = lab.run("regulation", params, ROLES)
        if lab.finished(result):
            lab.expect(result.logged("is the converter on"), "nothing says that there is no output")
            rows = result.tables.get("summary", [])
            lab.expect(len(result.points) == 9 and len(rows) == 2, f"rows lost: {result.tables}")
            lab.expect(all(r.get("verdict") is None for r in rows), f"a verdict with 0 V: {rows}")
    lab.all_off()


@scenario("regulation", "the supply is in current limit")
def regulation_limit(lab):
    converter_lab(lab, limit_a=0.7)
    params = regulation_params(input_reading={"role": "supply"})
    result = lab.run("regulation", params, ROLES)
    if lab.finished(result):
        lab.expect(result.logged("current limit"),
                   "the input voltage fell to half and no message says it")  # fmt: skip
    lab.all_off()


@scenario("regulation", "the link of the load breaks when it is switched on")
def regulation_load_gone(lab):
    converter_lab(lab)
    lab.rack.devices["LOAD1"].fail("^MEAS|^INP", after=0, how="closed")
    result = lab.run("regulation", regulation_params(), ROLES)
    lab.told(result, state=("failed",))
    lab.expect(not lab.rack.devices["PSU1"].outputs[1].on, "PSU1 was left on")


@scenario("regulation", "PSU1 is switched on but the answer is lost", name="PSU1")
@scenario("regulation", "LOAD1 is switched on but the answer is lost", name="LOAD1")
def regulation_lost(lab, name):
    converter_lab(lab)
    device = lab.rack.devices[name]
    device.fail(r"^:?(OUT|INP)\S* (ON|1)$", how="lost")
    result = lab.run("regulation", regulation_params(), ROLES)
    lab.told(result, name, state=("failed",))
    lab.all_off()


@scenario("regulation", "the datalogger is overloaded (9.9E37)")
def regulation_overload(lab):
    converter_lab(lab)
    params = regulation_params()
    params["output_reading"]["args"]["range"] = 1
    result = lab.run("regulation", params, ROLES)
    rows = [r.get("vout_v") for r in result.points if "vout_v" in r]
    empty = set(rows) == {None} and not result.tables.get("summary")
    lab.expect(empty and result.logged("DAQ1, output voltage (channel 103): overload"),
               f"an overload is taken as a voltage: {rows[:1]}")  # fmt: skip
    lab.all_off()


@scenario("regulation", "Stop in the middle")
def regulation_stop(lab):
    converter_lab(lab)
    params = regulation_params(timing={"settle_s": 0.1, "samples": 1})
    result = lab.run("regulation", params, ROLES,
                     stop_when=lambda lab: len(lab.rack.devices["DAQ1"].log) > 3)  # fmt: skip
    lab.expect(result.state == "stopped", f"{result.state} after a Stop: {result.error}")
    lab.all_off()


# ----- pulse on an electronic load --------------------------------------------------------------
def pulse_params(**changes):
    """A short pulse."""
    params = {"amplitude_a": 2.0, "base_level_a": 0.5, "width_us": 250.0, "frequency_hz": 1000.0,
              "rise_time_us": 10.0, "fall_time_us": 10.0, "voltage_v": 5.0, "duration_s": 0.4,
              "read_interval_s": 0.1}  # fmt: skip
    params.update(changes)
    return params


for _load in ("EL_Siglent_SDL1030X_E", "EL_Chroma_6330A", "EL_Keysight_EL4913A"):

    @scenario("pulse_load", _load[3:], model=_load)
    def pulse_models(lab, model):
        c = converter_lab(lab, load=model, meter=None)
        supply, load = lab.rack.devices["PSU1"].outputs[1], lab.rack.devices["LOAD1"]
        supply.volts, supply.on = 12.0, True
        seen = {}
        respond = load.respond

        def spy(command):
            answer = respond(command)
            if command.upper().startswith("MEAS:CURR") and load.dynamic:
                seen.update(load.pulse, on=load.input_on)
            return answer

        load.respond = spy
        result = lab.run("pulse_load", pulse_params(), {"load": ["LOAD1"]})
        if "Keysight" in model:  # its library entry has no dynamic mode
            lab.told(result, "calls")
        elif lab.finished(result):
            lab.expect(seen.get("on"), "the pulse never ran")
            for key, truth in (("high", 2.0), ("low", 0.5), ("t_high", 250e-6), ("t_low", 750e-6)):
                lab.near(f"pulse {key}", seen.get(key), truth, 0.001)
            lab.near("voltage", result.summary.get("voltage_v"), c.vout(), 0.05)
            lab.near("average current", result.summary.get("current_a"), 0.875, 0.01)
        lab.expect(not load.input_on, "the load was left on")


@scenario("pulse_load", "the optional edges left out")
def pulse_edges(lab):
    converter_lab(lab, load="EL_Chroma_6330A", meter=None)
    supply = lab.rack.devices["PSU1"].outputs[1]
    supply.volts, supply.on = 12.0, True
    params = pulse_params()
    del params["rise_time_us"], params["fall_time_us"]
    result = lab.run("pulse_load", params, {"load": ["LOAD1"]})
    # how fast this load is depends on its modules, the library does not say it: enter the times
    lab.told(result, "rise_time_us", "fall_time_us", "slew rate", state=("failed",))
    lab.expect(not lab.rack.devices["LOAD1"].input_on, "the load was switched on")


@scenario("pulse_load", "the optional edges left out, the fastest of the load are drawn")
def pulse_fastest_edges(lab):
    converter_lab(lab, load="EL_Siglent_SDL1030X_E", meter=None)
    supply = lab.rack.devices["PSU1"].outputs[1]
    supply.volts, supply.on = 12.0, True
    params = pulse_params()
    del params["rise_time_us"], params["fall_time_us"]
    result = lab.run("pulse_load", params, {"load": ["LOAD1"]})
    if lab.finished(result):  # 1.5 A at 2.5 A/us
        lab.expect(result.logged("rise 0.6 us, fall 0.6 us"),
                   "the edges are not the ones of the slew rate of the load")  # fmt: skip
    lab.expect(not lab.rack.devices["LOAD1"].input_on, "the load was left on")


@scenario("pulse_load", "more power than the load takes")
def pulse_power(lab):
    converter_lab(lab, meter=None)
    params = pulse_params(amplitude_a=20.0, voltage_v=60.0, width_us=900.0)
    lab.told(lab.run("pulse_load", params, {"load": ["LOAD1"]}), "W")


@scenario("pulse_load", "Stop with no duration")
def pulse_stop(lab):
    converter_lab(lab, meter=None)
    supply = lab.rack.devices["PSU1"].outputs[1]
    supply.volts, supply.on = 12.0, True
    params = pulse_params()
    del params["duration_s"]
    result = lab.run("pulse_load", params, {"load": ["LOAD1"]},
                     stop_when=lambda lab: len(lab.rack.devices["LOAD1"].log) > 14)  # fmt: skip
    lab.expect(result.state == "stopped", f"{result.state}: {result.error}")
    lab.expect(not lab.rack.devices["LOAD1"].input_on, "the load was left on")


@scenario("pulse_load", "the load stays at its old static level while it is switched off")
def pulse_static(lab):
    converter_lab(lab, meter=None)
    supply, load = lab.rack.devices["PSU1"].outputs[1], lab.rack.devices["LOAD1"]
    supply.volts, supply.on = 12.0, True
    load.levels["CC"] = 10.0  # what somebody set before, with the input off
    worst, respond = [0.0], load.respond

    def spy(command):
        answer = respond(command)
        worst[0] = max(worst[0], 0.0 if load.dynamic else load.measured_current())
        return answer

    load.respond = spy
    lab.finished(lab.run("pulse_load", pulse_params(), {"load": ["LOAD1"]}))
    lab.expect(worst[0] <= 2.0, f"the load drew {worst[0]:g} A, the pulse is of 2 A")


# ----- time log ---------------------------------------------------------------------------------
def scan_channels(range_=100):
    """Two voltages and a temperature of the datalogger."""
    return [
        {"name": "temp", "channel_id": "105", "meas_type": "TEMP", "probe_type": "TCouple",
         "sensor_type": "K"},
        {"name": "vout", "channel_id": "103", "meas_type": "VOLT:DC"},
        {"name": "vin", "channel_id": "101", "meas_type": "VOLT:DC", "range": range_},
    ]  # fmt: skip


for _meter in ("DL_Agilent_34970A", "DL_Keysight_34972A", "DL_Keysight_DAQ970A"):

    @scenario("time_log", f"scan of {_meter[3:]}, supply and load", meter=_meter)
    def log_models(lab, meter):
        c = converter_lab(lab, "PSU_Keysight_E36312A", meter=meter, output=2)
        supply, load = lab.rack.devices["PSU1"].outputs[2], lab.rack.devices["LOAD1"]
        supply.volts, supply.on, load.input_on = 12.0, True, True
        load.levels["CC"] = 1.0
        params = {"sources": [
            {"name": "daq", "instrument": "DAQ1", "interval_s": 0.05, "samples": 6, "scan": True,
             "channels": scan_channels()},
            {"name": "psu", "instrument": "PSU1", "interval_s": 0.1, "samples": 3, "readings": [
                {"name": "v", "call": "read_voltage", "channel": 2},
                {"name": "i", "call": "read_current", "channel": 2}]},
            {"name": "load", "instrument": "LOAD1", "interval_s": 0.1, "samples": 3,
             "readings": [{"name": "i", "call": "read_current"}]}]}  # fmt: skip
        result = lab.run("time_log", params, INSTRUMENTS)
        if lab.finished(result):
            rows = {name: result.tables.get(name, []) for name in ("daq", "psu", "load")}
            lab.expect([len(r) for r in rows.values()] == [6, 3, 3], "samples are missing")
            last = rows["daq"][-1]
            for key, truth in (("temp", c.temperature()), ("vout", c.vout()), ("vin", 12.0)):
                lab.near(key, last.get(key), truth, 1e-4)
            lab.near("supply current", rows["psu"][-1].get("i"), c.iin(), 1e-3)


@scenario("time_log", "a range written as text, as in docs/time-log.md")
def log_text_range(lab):
    converter_lab(lab)
    params = {"sources": [{"name": "daq", "instrument": "DAQ1", "interval_s": 0.05, "samples": 2,
                           "scan": True, "channels": scan_channels("10")}]}  # fmt: skip
    lab.finished(lab.run("time_log", params, {"instruments": ["DAQ1"]}))


@scenario("time_log", "an instrument stops answering in the middle")
def log_fault(lab):
    converter_lab(lab)
    lab.rack.devices["LOAD1"].fail("MEAS:CURR", after=2)
    params = {"sources": [
        {"name": "daq", "instrument": "DAQ1", "interval_s": 0.05, "samples": 20, "scan": True,
         "channels": scan_channels()},
        {"name": "load", "instrument": "LOAD1", "interval_s": 0.05, "samples": 20,
         "readings": [{"name": "i", "call": "read_current"}]}]}  # fmt: skip
    result = lab.run("time_log", params, INSTRUMENTS)
    rows = result.tables.get("daq", [])
    lab.expect(result.state == "failed" or len(rows) == 20, f"{result.state} with {len(rows)} rows")
    lab.expect("LOAD1" in result.error or result.logged("LOAD1"),
               f"nobody says which instrument it was: {result.error}")  # fmt: skip


@scenario("time_log", "the earlier format, with a multimeter")
def log_old(lab):
    c = converter_lab(lab)
    supply = lab.rack.devices["PSU1"].outputs[1]
    supply.volts, supply.on = 12.0, True
    lab.add("DMM1", "MTR_Agilent_34401A", source=c.vout)
    params = {"interval_s": 0.05, "samples": 5, "channels": [
        {"name": "vout", "instrument": "DMM1", "call": "measure_dc_voltage",
         "args": {"range": 10, "resolution": 0.001}},
        {"name": "vin", "instrument": "PSU1", "call": "read_voltage"}]}  # fmt: skip
    result = lab.run("time_log", params, {"instruments": ["PSU1", "DMM1"]})
    if lab.finished(result):
        lab.expect(len(result.points) == 5, f"{len(result.points)} rows")
        lab.near("vout", result.summary.get("vout"), c.vout(), 1e-4)


@scenario("time_log", "an open thermocouple (9.9E37)")
def log_overload(lab):
    converter_lab(lab)
    lab.rack.devices["DAQ1"].sources[105] = lambda: 9.9e37
    params = {"sources": [{"name": "daq", "instrument": "DAQ1", "interval_s": 0.05, "samples": 2,
                           "scan": True, "channels": scan_channels()}]}  # fmt: skip
    result = lab.run("time_log", params, {"instruments": ["DAQ1"]})
    if lab.finished(result):
        row = (result.tables.get("daq") or [{}])[-1]
        lab.expect(row.get("temp") is None and result.logged("DAQ1, temp (channel 105): overload"),
                   f"an open thermocouple is logged as {row.get('temp')} degrees")  # fmt: skip
        lab.expect(row.get("vout") is not None, "the other channels have no value either")


# ----- ripple -----------------------------------------------------------------------------------
def defaults(module, **changes):
    """The starting parameters of the editor, with some groups or values changed."""
    params = importlib.import_module(f"ola.modules.{module}.measurement").default_params()
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(params.get(key), dict):
            params[key] = {**params[key], **value}
        else:
            params[key] = value
    return params


def ripple_lab(lab, model, **physics):
    """A converter that runs at 1 A with an oscilloscope SCOPE1 on its output."""
    c = converter_lab(lab, meter=None, **physics)
    supply, load = lab.rack.devices["PSU1"].outputs[1], lab.rack.devices["LOAD1"]
    supply.volts, supply.on, load.input_on = 12.0, True, True
    load.levels["CC"] = 1.0
    lab.add("SCOPE1", model).signals[1] = c.ripple
    return c


def check_ripple(lab, c, result, spread=0.05):
    """The rms and the frequency against the triangle of the circuit."""
    if not lab.finished(result):
        return
    row = result.summary
    lab.near("ripple rms", row.get("rms_v"), c.ripple_pp_v / math.sqrt(12), spread)
    lab.near("ripple frequency", row.get("ripple_frequency_hz"), c.fsw_hz, 0.005)
    lab.expect(row["pp_v"] >= c.ripple_pp_v * 0.95, f"peak-to-peak {row['pp_v']}")


FINE = {"volts_per_div": 0.01, "time_per_div": 1e-5}
SCOPES = {"SDS824X HD": "OSC_Siglent_SDS824X_HD", "GDS-1104B": "OSC_GWInstek_GDS1104B"}

for _name, _model in SCOPES.items():
    for _title, _changes in (("AC", {}), ("AC, 200 MHz", {"bandwidth_limit_hz": 0}),
                             ("DC with an offset", {"coupling": "DC", "offset_v": -5.0}),
                             ("probe x10", {"probe_attenuation": 10})):  # fmt: skip

        @scenario("ripple", f"{_name}, {_title}", model=_model, changes=_changes)
        def ripple_models(lab, model, changes):
            c = ripple_lab(lab, model)
            result = lab.run("ripple", defaults("ripple", scope={**FINE, **changes}),
                             {"oscilloscope": ["SCOPE1"]})  # fmt: skip
            check_ripple(lab, c, result, 0.1)


@scenario("ripple", "SDS824X HD, 16 bit words, four captures, limits")
def ripple_bits(lab):
    c = ripple_lab(lab, SCOPES["SDS824X HD"])
    params = defaults("ripple", scope={**FINE, "bits": 16}, captures=4, limits={"max_pp_v": 0.005})
    result = lab.run("ripple", params, {"oscilloscope": ["SCOPE1"]})
    check_ripple(lab, c, result)
    lab.expect(result.summary.get("verdict") == "FAIL", "20 mV of ripple passed a limit of 5 mV")


@scenario("ripple", "at three load currents")
def ripple_load(lab):
    c = ripple_lab(lab, SCOPES["SDS824X HD"])
    params = defaults("ripple", scope=FINE, conditions={"currents_a": [0, 1, 2], "settle_s": 0.0})
    result = lab.run("ripple", params, {"oscilloscope": ["SCOPE1"], "load": ["LOAD1"]})
    check_ripple(lab, c, result)
    lab.expect(not lab.rack.devices["LOAD1"].input_on, "LOAD1 was left on")


@scenario("ripple", "no volts per division in the file, the scope is at 1 V/div")
def ripple_coarse(lab):
    c = ripple_lab(lab, SCOPES["SDS824X HD"])
    result = lab.run("ripple", defaults("ripple"), {"oscilloscope": ["SCOPE1"]})
    seen = result.summary.get("pp_v")
    warned = result.logged("levels") or result.state == "failed"
    lab.expect(warned, f"{c.ripple_pp_v} V measured as {seen} V, no warning")


for _given in (True, False):
    _title = "volts_per_div in the file" if _given else "volts_per_div only on the scope"

    @scenario("ripple", f"the signal goes off the screen, {_title}", given=_given)
    def ripple_clip(lab, given):
        c = ripple_lab(lab, SCOPES["SDS824X HD"], ripple_pp_v=0.4)
        scope = dict(FINE)
        if not given:
            del scope["volts_per_div"]
            lab.rack.devices["SCOPE1"].channels[1].scale = 0.01
        result = lab.run("ripple", defaults("ripple", scope=scope), {"oscilloscope": ["SCOPE1"]})
        lab.expect(result.logged("touches the edge of the screen"),
                   f"{c.ripple_pp_v} V measured as {result.summary.get('pp_v'):.3g} V, and "
                   "nothing says that the signal is cut")  # fmt: skip


@scenario("ripple", "an oscilloscope with no read_waveform (Rigol DHO804)")
def ripple_rigol(lab):
    ripple_lab(lab, "OSC_Rigol_DHO804")
    params = defaults("ripple", scope=FINE, conditions={"currents_a": [1], "settle_s": 0.0})
    result = lab.run("ripple", params, {"oscilloscope": ["SCOPE1"], "load": ["LOAD1"]})
    lab.told(result, "read_waveform")
    lab.expect(not result.questions, "the operator was asked before the check of the calls")


@scenario("ripple", "the channels ticked in the window of the instruments")
def ripple_ticked(lab):
    c = ripple_lab(lab, SCOPES["SDS824X HD"])
    lab.rack.enable_channels()
    result = lab.run("ripple", defaults("ripple", scope=FINE), {"oscilloscope": ["SCOPE1"]})
    check_ripple(lab, c, result)


@scenario("regulation", "a multimeter with its channel ticked")
def regulation_ticked(lab):
    c = converter_lab(lab, meter=None)
    lab.add("DMM1", "MTR_Agilent_34401A", source=c.vout)
    lab.rack.entry("DMM1")["channels"][0]["enabled"] = True
    reading = {"call": "measure_dc_voltage", "args": {"range": 10, "resolution": 0.0001}}
    roles = {**ROLES, "meter": ["DMM1"]}
    result = lab.run("regulation", regulation_params(output_reading=reading), roles)
    check_regulation(lab, c, result)


@scenario("ripple", "the file gives a slow time base (100 ms/div)")
def ripple_slow(lab):
    c = ripple_lab(lab, SCOPES["SDS824X HD"], fsw_hz=100.0)
    scope = {"volts_per_div": 0.01, "time_per_div": 0.1}
    result = lab.run("ripple", defaults("ripple", scope=scope), {"oscilloscope": ["SCOPE1"]})
    check_ripple(lab, c, result, 0.1)
    row = result.summary
    seconds = row.get("samples", 0) / row.get("sample_rate_hz", 1)
    lab.expect(seconds > 0.9, f"the record is of {seconds:.2f} s and not of 1 s")


@scenario("ripple", "the scope is at 50 ms/div and the file does not say it")
def ripple_slow_scope(lab):
    c = ripple_lab(lab, SCOPES["SDS824X HD"], fsw_hz=100.0)
    lab.rack.devices["SCOPE1"].timebase = 0.05
    params = defaults("ripple", scope={"volts_per_div": 0.01}, capture_wait_s=0.1)
    result = lab.run("ripple", params, {"oscilloscope": ["SCOPE1"]})
    check_ripple(lab, c, result, 0.1)
    lab.expect(not lab.rack.devices["SCOPE1"].short_captures and not result.logged("short"),
               "the scope was read before the end of the screen")  # fmt: skip


@scenario("ripple", "a memory depth the scope has not (20000)")
def ripple_depth(lab):
    ripple_lab(lab, SCOPES["SDS824X HD"])
    params = defaults("ripple", scope={**FINE, "memory_depth": 20000})
    result = lab.run("ripple", params, {"oscilloscope": ["SCOPE1"]})
    if result.state != "finished":
        lab.told(result, "memory_depth")
        lab.expect(not result.questions, "it fails only after the operator has made the setup")


@scenario("ripple", "the converter is off: no ripple at all")
def ripple_dead(lab):
    ripple_lab(lab, SCOPES["SDS824X HD"], vout_v=0.0)
    result = lab.run("ripple", defaults("ripple", scope=FINE), {"oscilloscope": ["SCOPE1"]})
    lab.finished(result)


# ----- frequency response -----------------------------------------------------------------------
GENERATORS = {"DG1062Z": "FGEN_Rigol_DG1062Z", "33120A": "FGEN_Agilent_33120A"}


def bode_lab(lab, plant, generator="DG1062Z", scope="SDS824X HD", source=1):
    """A network between a generator GEN1 and a scope SCOPE1."""
    gen = lab.add("GEN1", GENERATORS.get(generator, generator))
    osc = lab.add("SCOPE1", SCOPES.get(scope, scope))
    Network(plant).connect(gen, osc, source=source)
    return gen, osc


def bode_params(**changes):
    """A short sweep with a signal that fills some divisions."""
    given = {"sweep": {"start_hz": 1000, "stop_hz": 100000, "points": 9, "scale": "log"},
             "source": {"amplitude_vpp": 1.0}, "settle_s": 0.0, "capture_wait_s": 0.02}  # fmt: skip
    for key, value in changes.items():
        given[key] = {**given[key], **value} if key in given and isinstance(value, dict) else value
    return defaults("bode", **given)


BODE = {"generator": ["GEN1"], "oscilloscope": ["SCOPE1"]}


def check_bode(lab, plant, result, count, db=0.15, degrees=1.5):
    """Gain and phase of every point against the network."""
    if not lab.finished(result):
        return
    rows = [r for r in result.points if "gain_db" in r]
    rows = rows or next((t for t in result.tables.values() if t and "gain_db" in t[0]), [])
    lab.expect(len(rows) == count, f"{len(rows)} points instead of {count}")
    for row in rows:
        f = row["frequency_hz"]
        h = plant(f)
        lab.near(f"gain at {f:.4g} Hz", row["gain_db"], 20 * math.log10(abs(h)), 0, db)
        off = (row["phase_deg"] - math.degrees(cmath.phase(h)) + 180) % 360 - 180
        lab.near(f"phase error at {f:.4g} Hz", off, 0.0, 0, degrees)


for _generator in GENERATORS:
    for _scope in SCOPES:

        @scenario("bode", f"{_generator} + {_scope}, low-pass", generator=_generator, scope=_scope)
        def bode_models(lab, generator, scope):
            plant = sim_bode.second_order(1.0, 2e4, 0.707)
            gen, _osc = bode_lab(lab, plant, generator, scope)
            check_bode(lab, plant, lab.run("bode", bode_params(), BODE), 9)
            left = gen.outputs[1]
            lab.expect(generator == "33120A" or not left["on"], "the generator was left on")


@scenario("bode", "second output of the generator, probes x10, averages, linear sweep")
def bode_options(lab):
    plant = sim_bode.second_order(2.0, 3e4, 2.0)
    bode_lab(lab, plant, source=2)
    params = bode_params(source={"channel": 2}, scope={"probe_attenuation": 10}, averages=3,
                         sweep={"scale": "linear", "points": 5})  # fmt: skip
    check_bode(lab, plant, lab.run("bode", params, BODE), 5)


@scenario("bode", "loop gain with its margins")
def bode_loop(lab):
    plant = sim_bode.integrator_with_pole(1e4, 3e4)
    bode_lab(lab, plant)
    params = bode_params(loop=True, sweep={"points": 21})
    result = lab.run("bode", params, BODE)
    check_bode(lab, plant, result, 21, db=0.3, degrees=2)
    low, high = 1e3, 1e5
    for _ in range(60):
        middle = math.sqrt(low * high)
        low, high = (middle, high) if abs(plant(middle)) > 1 else (low, middle)
    row = {k: v for t in [result.points, *result.tables.values()] for r in t for k, v in r.items()}
    lab.near("crossover", row.get("crossover_hz"), low, 0.03)
    lab.near("phase margin", row.get("phase_margin_deg"),
             180 + math.degrees(cmath.phase(plant(low))), 0, 3)  # fmt: skip


for _wait in (0.3, 2.6):

    @scenario("bode", f"low frequencies (2 to 50 Hz), capture_wait_s {_wait:g}", wait=_wait)
    def bode_low(lab, wait):
        plant = sim_bode.second_order(1.0, 20.0, 0.707)
        _gen, scope = bode_lab(lab, plant)
        params = bode_params(sweep={"start_hz": 2, "stop_hz": 50, "points": 3},
                             capture_wait_s=wait)  # fmt: skip
        result = lab.run("bode", params, BODE)
        check_bode(lab, plant, result, 3, db=0.3, degrees=3)
        lab.expect(not scope.short_captures and not result.logged("short"),
                   f"{scope.short_captures} captures were stopped before the end of the screen")


@scenario("bode", "the generator is not connected")
def bode_open(lab):
    _gen, scope = bode_lab(lab, lambda f: 1.0)
    scope.signals.clear()
    result = lab.run("bode", bode_params(), BODE)
    lab.expect("ZeroDivision" not in result.error and "math domain" not in result.error,
               f"{result.state}: {result.error}")  # fmt: skip
    lab.expect(not lab.rack.devices["GEN1"].outputs[1]["on"], "the generator was left on")


@scenario("bode", "the output of the circuit is dead")
def bode_dead(lab):
    bode_lab(lab, lambda f: 0.0)
    result = lab.run("bode", bode_params(), BODE)
    lab.expect("Error" not in result.error, f"{result.state}: {result.error}")
    lab.expect(not lab.rack.devices["GEN1"].outputs[1]["on"], "the generator was left on")


@scenario("bode", "an oscilloscope with no read_waveform (Rigol DHO804)")
def bode_rigol(lab):
    gen, _scope = bode_lab(lab, lambda f: 1.0, scope="OSC_Rigol_DHO804")
    result = lab.run("bode", bode_params(), BODE)
    lab.told(result, "read_waveform")
    lab.expect(not result.questions, "the operator was asked before the check of the calls")
    lab.expect(not any(":OUTPut" in c and "ON" in c for c in gen.log),
               "the generator was switched on before the check of the calls")  # fmt: skip


@scenario("bode", "Stop in the middle")
def bode_stop(lab):
    gen, _scope = bode_lab(lab, lambda f: 1.0)
    params = bode_params(sweep={"points": 101}, capture_wait_s=0.05)
    result = lab.run("bode", params, BODE, stop_when=lambda lab: len(gen.log) > 20)
    lab.expect(result.state == "stopped", f"{result.state}: {result.error}")
    lab.expect(not gen.outputs[1]["on"], "the generator was left on")


# ----- network analyzer -------------------------------------------------------------------------
ANALYZERS = {"SNA5004A": "VNA_Siglent_SNA5004A", "ZVL6": "VNA_RS_ZVL6"}
VNA = {"vna": ["VNA1"]}
BAND = {"start_hz": 700e6, "stop_hz": 1050e6, "points": 351, "scale": "linear"}


def on_every_vna(module, title):
    """The same scenario on every simulated network analyzer."""

    def register(function):
        for name, model in ANALYZERS.items():
            scenario(module, f"{name}, {title}", model=model)(function)
        return function

    return register


def measure(lab, module, model, device, answer="continue", options=None, **changes):
    """A run of a VNA measurement of ``device``."""
    lab.add("VNA1", model, device=device, **(options or {}))
    return lab.run(module, defaults(module, **changes), VNA, answer=answer)


@on_every_vna("cable", "through, 2.5 m")
def cable_through(lab, model):
    device = SimVna(length_m=2.5)
    result = measure(lab, "cable", model, device, cable={"label": "a", "length_m": 2.5})
    if lab.finished(result):
        row = result.summary
        lab.near("loss at 3 GHz", row["max_loss_db"], device.one_way_loss_db(3e9), 0.01)
        lab.near("velocity factor", row["velocity_factor"], 0.66, 0.002)


@on_every_vna("cable", "one end only, short, logarithmic sweep")
def cable_short(lab, model):
    device = SimVna(length_m=0.5, termination="short")
    result = measure(lab, "cable", model, device, mode="reflection", termination="short",
                     cable={"label": "b", "length_m": 0.5}, sweep={"scale": "log"})  # fmt: skip
    if lab.finished(result):
        lab.near("loss at 3 GHz", result.summary["max_loss_db"], device.one_way_loss_db(3e9), 0.02)
        lab.near("velocity factor", result.summary["velocity_factor"], 0.66, 0.01)


@on_every_vna("return_loss", "antenna, with a limit")
def return_loss(lab, model):
    result = measure(lab, "return_loss", model, SimVna(termination="antenna"), sweep=BAND)
    if lab.finished(result):
        lab.near("resistance", result.summary["z_real_ohm"], 55.0, 0.01)
        lab.near("best frequency", result.summary["best_at_hz"], 868e6, 0.002)


@scenario("return_loss", "a perfect match and a total reflection")
def return_loss_extremes(lab):
    for number, gamma in enumerate((0.0, 1.0)):
        device = SimVna()
        device.reflection = lambda f, g=gamma: complex(g)
        device.antenna_gamma = device.reflection
        lab.add(f"VNA{number}", ANALYZERS["ZVL6"], device=device)
        result = lab.run("return_loss", defaults("return_loss"), {"vna": [f"VNA{number}"]})
        lab.finished(result)


@on_every_vna("antenna", "868 MHz")
def antenna(lab, model):
    result = measure(lab, "antenna", model, SimVna(termination="antenna"), sweep=BAND)
    if lab.finished(result):
        lab.near("resonance", result.summary["series_resonance_hz"], 868e6, 0.001)
        lab.near("resistance", result.summary["series_resonance_r_ohm"], 55.0, 0.01)


for _type, _span in (("lowpass", (1e6, 1e9)), ("highpass", (1e6, 1e9)),
                     ("bandpass", (50e6, 150e6)), ("bandstop", (50e6, 150e6))):  # fmt: skip

    @scenario("filter", f"SNA5004A, {_type}", kind=_type, span=_span, model="SNA5004A")
    @scenario("filter", f"ZVL6, {_type}", kind=_type, span=_span, model="ZVL6")
    def filters(lab, kind, span, model):
        scale = "log" if span[1] / span[0] > 100 else "linear"
        sweep = {"start_hz": span[0], "stop_hz": span[1], "points": 801, "scale": scale}
        device = SimVna(filter_type=kind)
        result = measure(lab, "filter", ANALYZERS[model], device, sweep=sweep,
                         filter={"type": kind})  # fmt: skip
        if lab.finished(result):
            row = result.summary
            lab.near("insertion loss", row.get("insertion_loss_db"), 0.5, 0.05)
            if kind in ("lowpass", "highpass"):
                cut = row.get("f_high_hz") or row.get("f_low_hz") or row.get("cutoff_hz")
                lab.near("cut-off", cut, 100e6, 0.01)
            else:
                lab.near("bandwidth", row.get("bandwidth_hz"), 20e6, 0.02)


@on_every_vna("attenuator", "20 dB with a slope")
def attenuator(lab, model):
    device = SimVna(attenuator_db=20, attenuator_slope_db_per_ghz=0.2)
    result = measure(lab, "attenuator", model, device,
                     attenuator={"nominal_db": 20, "tolerance_db": 1})  # fmt: skip
    if lab.finished(result):
        lab.near("slope", result.summary["slope_db_per_ghz"], 0.2, 0.02)
        lab.expect(result.summary["verdict"] == "PASS", f"verdict {result.summary['verdict']}")


@scenario("attenuator", "a nominal value with no tolerance")
def attenuator_nominal(lab):
    params = defaults("attenuator")
    params["attenuator"] = {"label": "", "nominal_db": 4}
    lab.add("VNA1", ANALYZERS["ZVL6"], device=SimVna(attenuator_db=2.0))
    result = lab.run("attenuator", params, VNA)
    if lab.finished(result):
        row = result.summary
        lab.expect("verdict" not in row, f"{row.get('verdict')} with no tolerance in the file")
        lab.near("deviation", row["mean_deviation_db"], -2.0, 0, 0.05)


@on_every_vna("amplifier", "gain, band and compression")
def amplifier(lab, model):
    device = SimAmplifier()
    result = measure(
        lab, "amplifier", model, device, sweep={**BAND, "power_dbm": -30},
        compression={"frequency_hz": 868e6, "start_dbm": -40, "stop_dbm": -5, "step_db": 1},
    )  # fmt: skip
    if lab.finished(result):
        row = result.summary
        lab.near("peak gain", row["peak_gain_db"], 20.0, 0, 0.1)
        lab.near("output P1dB", row["p1db_output_dbm"], device.p1db_output_dbm, 0, 0.2)
        power = lab.rack.devices["VNA1"].settings["power"]
        lab.expect(power == -30, f"the source was left at {power} dBm")


@scenario("amplifier", "compression with no power in the sweep")
def amplifier_power(lab):
    params = defaults("amplifier", sweep=BAND, compression={
        "frequency_hz": 868e6, "start_dbm": -40, "stop_dbm": 0, "step_db": 2})  # fmt: skip
    params["sweep"].pop("power_dbm", None)
    vna = lab.add("VNA1", ANALYZERS["SNA5004A"], device=SimAmplifier())
    vna.settings["power"] = before = -20.0
    result = lab.run("amplifier", params, VNA)
    if lab.finished(result):
        left = vna.settings["power"]
        lab.expect(left <= before, f"the source was at {before} dBm, it is left at {left} dBm")
        lab.expect(result.logged("lowest power"), "the log does not say where the source is left")


@scenario("amplifier", "an attenuator of 20 dB at the input")
def amplifier_attenuator(lab):
    amp = SimAmplifier()
    result = measure(lab, "amplifier", ANALYZERS["SNA5004A"], amp, input_attenuation_db=20,
                     sweep={**BAND, "power_dbm": -10})  # fmt: skip
    if lab.finished(result):  # the simulated analyzer is calibrated with the attenuator in place
        lab.notes.append(f"gain {result.summary['peak_gain_db']:.2f} dB")


@scenario("amplifier", "the passband of the file is not where the gain is")
def amplifier_passband(lab):
    result = measure(lab, "amplifier", ANALYZERS["SNA5004A"], SimAmplifier(), sweep=BAND,
                     passband={"from_hz": 700e6, "to_hz": 760e6})  # fmt: skip
    if lab.finished(result):
        at = result.summary["peak_at_hz"]
        lab.notes.append(f"peak at {at / 1e6:.0f} MHz")


for _kind, _values in (("inductor", {"l_h": 100e-9, "r_ohm": 0.5, "cp_f": 0.2e-12}),
                       ("capacitor", {"c_f": 100e-12, "r_ohm": 0.1, "l_h": 1e-9}),
                       ("resistor", {"r_ohm": 100.0})):  # fmt: skip
    for _method in ("series", "shunt", "reflection"):

        @scenario("component", f"{_kind}, {_method}", kind=_kind, values=_values, method=_method)
        def component(lab, kind, values, method):
            result = measure(lab, "component", ANALYZERS["SNA5004A"],
                             SimComponent(method, **values), method=method)  # fmt: skip
            if lab.finished(result):
                row = result.summary
                lab.expect(row.get("kind") == kind, f"taken as a {row.get('kind')}")


@on_every_vna("crystal", "10 MHz with a load capacitance")
def crystal(lab, model):
    device = SimCrystal(fs_hz=9.9995e6)
    result = measure(lab, "crystal", model, device,
                     nominal_frequency_hz=10e6, tolerance_ppm=30)  # fmt: skip
    if lab.finished(result):
        lab.near("series resonance", result.summary["fs_hz"], 9.9995e6, 1e-6)
        lab.near("series resistance", result.summary["rm_ohm"], 20.0, 0.05)
        lab.expect(result.summary.get("verdict") == "FAIL", "50 ppm passed a tolerance of 30 ppm")


@on_every_vna("tdr", "a fault at 2 m of 5 m, open end")
def tdr(lab, model):
    device = SimVna(length_m=5.0, termination="open", fault_at_m=2.0, fault_gamma=0.15)
    result = measure(lab, "tdr", model, device)
    if lab.finished(result):
        lab.near("the fault", result.summary["first_reflection_m"], 2.0, 0.01)
        lab.near("the end", result.summary["last_reflection_m"], 5.0, 0.01)


@scenario("tdr", "one fault, far end matched, with a limit")
def tdr_matched(lab):
    device = SimVna(length_m=5.0, mismatch=0.0, fault_at_m=2.0, fault_gamma=0.3)
    limits = {"max_fault_reflection": 0.1}
    for known, verdict in (({}, None), ({"expected_length_m": 5.0}, "FAIL")):
        result = measure(lab, "tdr", ANALYZERS["ZVL6"], device, limits=limits, **known)
        if lab.finished(result):
            lab.expect(result.summary.get("verdict") == verdict,
                       f"a fault with reflection {result.summary.get('first_reflection'):.2f} and "
                       f"a limit of 0.1, {known}: {result.summary.get('verdict')}")  # fmt: skip
            lab.expect(result.logged("expected_length_m"), f"the reason is not said, {known}")


def _touchstone(run, path):
    export_touchstone(run, path)
    return read_touchstone(path)[:2]


@on_every_vna("sparameters", "the four parameters, three sweeps, a mask")
def sparameters(lab, model):
    params = {"sparameters": ["S11", "S21", "S12", "S22"], "sweeps": 3}
    result = measure(lab, "sparameters", model, SimVna(), **params)
    if lab.finished(result):
        lab.near("S21 at 1 GHz", result.summary["S21_min_db"], -0.65, 0.01)
        path = next(lab.folder.glob("project*/runs/*.jsonl"))
        frequencies, data = _touchstone(path, lab.folder / "out.s2p")
        lab.expect(len(frequencies) == 201 and len(data) == 4, "the Touchstone file is not whole")


@scenario("sparameters", "more points than the analyzer takes")
def sparameters_points(lab):
    result = measure(lab, "sparameters", ANALYZERS["ZVL6"], SimVna(), options={"max_points": 1001},
                     sweep={"points": 5001})  # fmt: skip
    # not lab.finished(): the analyzer refuses the number of points, that is the fault
    if lab.expect(result.state == "finished", f"{result.state}: {result.error}"):
        lab.expect(result.logged("measured 201 points, not the 5001 asked", "warning"),
                   "fewer points than asked, and nothing says it")  # fmt: skip


@on_every_vna("sparameters", "a frequency above those the analyzer takes")
def sparameters_stop(lab, model):
    result = measure(lab, "sparameters", model, SimVna(), options={"band": (9e3, 3e9)},
                     sweep={"start_hz": 1e6, "stop_hz": 8e9})  # fmt: skip
    lab.told(result, "from 1 MHz to 3 GHz, not from 1 MHz to 8 GHz", state=("failed",))


@on_every_vna("cable", "a limit up to a frequency the analyzer does not take")
def cable_band(lab, model):
    limits = {"bands": [{"from": 1e6, "to": 8e9, "max": 3.0}]}
    result = measure(lab, "cable", model, SimVna(length_m=0.5), options={"band": (9e3, 3e9)},
                     cable={"label": "a", "length_m": 0.5}, limits=limits,
                     sweep={"start_hz": 1e6, "stop_hz": 8e9})  # fmt: skip
    lab.told(result, "3 GHz", "8 GHz", state=("failed",))
    lab.expect(not result.points, "a verdict on a part of the band only")


@scenario("sparameters", "an analyzer that is not calibrated")
def sparameters_uncalibrated(lab):
    result = measure(lab, "sparameters", ANALYZERS["SNA5004A"], SimVna(),
                     options={"calibrated": False})  # fmt: skip
    if lab.finished(result):
        lab.expect(result.logged("calibrat"), "nothing says that there is no calibration")


@scenario("sparameters", "the operator refuses the setup")
def sparameters_abort(lab):
    result = measure(lab, "sparameters", ANALYZERS["ZVL6"], SimVna(), answer="abort")
    lab.expect(result.state == "stopped", f"{result.state}: {result.error}")


# The scenarios that show a defect of the program: the issue that describes it and the text of what
# they find. The campaign (and its test) complains when another scenario finds something, when one
# of these finds something **else** and when one does not find it any more: move it to SOLVED with
# the change that solves it.
KNOWN = {}

# The scenarios that found a defect, now solved: the test suite always runs them.
SOLVED = {
    "efficiency: the channels ticked in the window of the instruments": "#180",
    "ripple: the channels ticked in the window of the instruments": "#180",
    "regulation: a multimeter with its channel ticked": "#180",
    "efficiency: two outputs of the same supply (vin and vaux)": "#182",
    "efficiency: two outputs of the same R&S HMP4040": "#182",
    "efficiency: an output always on and one switched, of the same supply": "#182",
    "efficiency: an output always on and one switched, of the same R&S HMP4040": "#182",
    "efficiency: cooldown of one of the two outputs of a supply": "#182",
    "regulation: only the output of the converter is switched, on the E36312A": "#182",
    "amplifier: compression with no power in the sweep": "#187",
    "efficiency: the datalogger is overloaded (9.9E37)": "#183",
    "regulation: the datalogger is overloaded (9.9E37)": "#183",
    "time_log: an open thermocouple (9.9E37)": "#183",
    "efficiency: a call the instrument has not": "#184",
    "ripple: an oscilloscope with no read_waveform (Rigol DHO804)": "#184",
    "ripple: a memory depth the scope has not (20000)": "#184",
    "bode: an oscilloscope with no read_waveform (Rigol DHO804)": "#184",
    "pulse_load: the load stays at its old static level while it is switched off": "#193",
    "regulation: output 2 of Keysight_E36312A, input read by the supply": "#186",
    "regulation: output 3 of Rohde_Schwarz_HMP4040, input read by the supply": "#186",
    "regulation: a supply with more outputs and no channel in the file": "#186",
    "regulation: the starting parameters of the editor with Agilent_34401A": "#186",
    "regulation: the starting parameters of the editor with Agilent_34970A": "#186",
    "tdr: one fault, far end matched, with a limit": "#188",
    "regulation: the converter gives no output": "#185",
    "ripple: the signal goes off the screen, volts_per_div only on the scope": "#191",
    "ripple: the file gives a slow time base (100 ms/div)": "#190",
    "bode: low frequencies (2 to 50 Hz), capture_wait_s 0.3": "#190",
    "efficiency: PSU1 stops answering": "#194",
    "efficiency: LOAD1 stops answering": "#194",
    "efficiency: DAQ1 stops answering": "#194",
    "time_log: an instrument stops answering in the middle": "#194",
    "attenuator: a nominal value with no tolerance": "#189",
    "sparameters: more points than the analyzer takes": "#196",
    "pulse_load: the optional edges left out": "#192",
    "time_log: a range written as text, as in docs/time-log.md": "#195",
}


def verdict(name, problems):
    """``ok``, ``known`` (only the defect of its issue), ``LOOK`` (something new) or ``FIXED`` (a
    known defect is gone)."""
    if name not in KNOWN:
        return "LOOK" if problems else "ok"
    texts = KNOWN[name][1:]
    if not problems:
        return "FIXED"
    return "known" if all(any(t in p for t in texts) for p in problems) else "LOOK"


def run_scenario(name, folder):
    """Run one scenario; returns what the report needs."""
    function, options = SCENARIOS[name]
    begun = time.monotonic()
    lab = Lab(folder)
    try:
        function(lab, **options)
    except Exception as exc:  # of the scenario or of the program: both are to be looked at
        where = traceback.extract_tb(exc.__traceback__)[-1]
        lab.problems.append(f"{type(exc).__name__}: {exc} ({where.filename}:{where.lineno})")
    states = ", ".join(r.state for r in lab.runs)
    return {"name": name, "problems": lab.problems, "notes": lab.notes, "states": states,
            "seconds": round(time.monotonic() - begun, 2)}  # fmt: skip


def _job(args):
    name, folder = args
    return run_scenario(name, Path(folder))


def report_text(results):
    """The report as Markdown."""
    marks = [verdict(r["name"], r["problems"]) for r in results]
    new = marks.count("LOOK") + marks.count("FIXED")
    lines = ["# Simulated campaign", "",
             f"{len(results)} scenarios: {marks.count('ok')} ok, {marks.count('known')} with a "
             f"known problem, **{new} to look at**.", "",
             "| | Scenario | Run | Issue | Result |", "|---|---|---|---|---|"]  # fmt: skip
    rank = {"LOOK": 0, "FIXED": 1, "known": 2, "ok": 3}
    for mark, r in sorted(zip(marks, results), key=lambda x: rank[x[0]]):  # the news come first
        first = r["problems"][0].splitlines()[0][:160].replace("|", "/") if r["problems"] else ""
        issue = KNOWN.get(r["name"], ("",))[0]
        lines.append(f"| {mark} | {r['name']} | {r['states']} | {issue} | {first} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default="", help="the measurements to run, separated by commas")
    parser.add_argument("--match", default="", help="only the scenarios with this text")
    parser.add_argument("--list", action="store_true", help="list the scenarios and stop")
    parser.add_argument("--jobs", type=int, default=4, help="how many at a time")
    parser.add_argument("--keep", type=Path, help="keep the projects and the runs in this folder")
    parser.add_argument("--report", type=Path, help="write a report (Markdown) in this file")
    args = parser.parse_args(argv)
    modules = [m.strip() for m in args.only.split(",") if m.strip()]
    names = [n for n in SCENARIOS if (not modules or n.split(":")[0] in modules)
             and args.match.lower() in n.lower()]  # fmt: skip
    if args.list:
        print("\n".join(names))
        return 0
    with tempfile.TemporaryDirectory() as temporary:
        base = args.keep or Path(temporary)
        jobs = [(n, str(base / f"{i:03d}")) for i, n in enumerate(names)]
        with ProcessPoolExecutor(max_workers=max(args.jobs, 1)) as pool:
            results = list(pool.map(_job, jobs))
    by_mark = {"ok": [], "known": [], "LOOK": [], "FIXED": []}
    for r in results:
        issue, mark = KNOWN.get(r["name"], ("",))[0], verdict(r["name"], r["problems"])
        by_mark[mark].append(r["name"])
        print(f"{mark:5s} {r['seconds']:6.1f} s  {r['name']}{f' ({issue})' if issue else ''}")
        for problem in r["problems"]:
            print("        - " + problem.strip().replace("\n", "\n          "))
    new, solved = by_mark["LOOK"], by_mark["FIXED"]
    print(f"{len(results)} scenarios: {len(by_mark['known'])} with a known problem, "
          f"{len(new)} to look at")  # fmt: skip
    if solved:
        print("these work now, move them from KNOWN to SOLVED: " + "; ".join(solved))
    if args.report:
        args.report.write_text(report_text(results), encoding="utf-8")
    return 1 if new or solved else 0


if __name__ == "__main__":
    raise SystemExit(main())
