# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""A reading in overload (``9.9E+37``) is an empty value with a warning, in every measurement that
reads a number from an instrument, and what protects the bench still stops the run (issue 183)."""

import copy

import pytest

from ola import compat
from ola.golden import check_rows, run_from_result
from ola.overload import OverloadWatch, is_overload, mean, reading_name
from ola.registry import default_registry
from ola.runner import Runner, RunState
from ola.sim_bench import SimBench, SimResistiveBench
from tests import efficiency_lab, test_pulse_load, test_regulation, test_resistive_efficiency
from tests.measurement_helpers import FakeHandle, run_to_end

OVER = 9.9e37


@pytest.fixture(scope="module")
def registry():
    return default_registry(user_dir="/nonexistent")


class Overloaded:
    """The handle ``inner``, that answers an overload when ``when(call, args)`` says so."""

    def __init__(self, inner, when, answer=OVER):
        self.inner, self.when, self.answer = inner, when, answer

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def call(self, name, **args):
        value = self.inner.call(name, **args)
        return self.answer if self.when(name, args) else value


def finish(runner, seconds=60):
    """Run to the end; ``(tables, warnings)``."""
    if runner.state is RunState.IDLE:
        runner.start()
    assert runner.join(seconds)
    tables, warnings = {}, []
    for event in runner.drain():
        if event.kind == "point":
            tables.setdefault(event.data["table"], []).append(event.data["values"])
        elif event.kind == "log" and event.data["level"] == "warning":
            warnings.append(event.data["message"])
    return tables, warnings


# ----- the module ---------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "value,over",
    [
        (9.9e37, True), (-9.9e37, True), (9.91e37, True), (float("inf"), True),
        (float("nan"), True), (9.99999e9, True),  # the HP 3478A
        (0.0, False), (-1000.0, False), (9.99998e9, False), (1e12, False), (3, False),
        (True, False), (None, False), ("9.9E+37", False),
    ],
)  # fmt: skip
def test_which_answers_are_an_overload(value, over):
    assert is_overload(value) is over


def test_the_mean_is_missing_if_one_of_the_values_is():
    assert mean([1.0, 2.0, 3.0]) == 2.0
    assert mean([1.0, None, 3.0]) is None and mean([]) is None


def test_the_reading_is_named_with_its_channel():
    assert reading_name("vout", {"channels": "103", "range": 10}) == "vout (channel 103)"
    assert reading_name("v", {"channel_number": 2}) == "v (channel 2)"
    assert reading_name("v", {"range": 10}) == "v" == reading_name("v")


def test_the_log_says_an_overload_when_it_begins_and_when_it_ends():
    log = []
    watch = OverloadWatch(lambda message, level="info": log.append((level, message)))
    assert [watch.value(v, "DAQ1", "t (channel 105)") for v in (20.0, OVER, OVER, 21.0)] == [
        20.0, None, None, 21.0,
    ]  # fmt: skip
    assert watch.value(OVER, "DAQ1", "vout (channel 103)") is None  # another channel
    assert [level for level, _ in log] == ["warning", "info", "warning"]
    assert "DAQ1" in log[0][1] and "channel 105" in log[0][1] and "overload" in log[0][1]
    assert "after 2 reading(s)" in log[1][1] and "channel 103" in log[2][1]


# ----- the efficiency -----------------------------------------------------------------------------
def efficiency(when, change=None, **runner_kw):
    """The sweep of ``efficiency_lab`` with the datalogger in overload when ``when`` says so."""
    p = efficiency_lab.params()
    if change:
        change({v["name"]: v for v in p["variables"]})
    lab = efficiency_lab.Lab()
    handles = [efficiency_lab.Handle(n, lab) for n in ("psu1", "psu2", "load1")]
    handles.append(Overloaded(efficiency_lab.Handle("daq1", lab), when(lab)))
    module = default_registry(user_dir="/nonexistent").create("efficiency", p)
    return Runner(module, {"instruments": handles}, **runner_kw), lab


def channel(number, condition=lambda lab: True):
    """``when`` for a channel of the datalogger, if ``condition(lab)``."""
    return lambda lab: lambda call, args: args.get("channels") == number and condition(lab)


def test_a_point_in_overload_is_empty_and_no_efficiency_is_computed():
    runner, _ = efficiency(channel("103", lambda lab: lab.iout >= 2))
    tables, warnings = finish(runner)
    assert runner.state is RunState.FINISHED, runner.error
    over = [r for r in tables["points"] if r["iout"] >= 2]
    good = [r for r in tables["points"] if r["iout"] < 2]
    assert over and good
    assert all(r["vout@daq"] is None and r["iin@daq"] is not None for r in over)
    assert all(r["vout@daq"] == 5.0 for r in good)
    module = runner.measurement
    assert all(module.derived(r)["efficiency"] is None for r in over)
    assert all(module.derived(r)["efficiency"] == pytest.approx(90) for r in good)
    assert warnings and all("daq1" in w and "vout@daq (channel 103)" in w for w in warnings)


def test_the_scale_of_the_reading_does_not_hide_the_overload():
    runner, _ = efficiency(
        channel("103"), lambda v: v["vout"]["reads"]["daq"].update(scale=1e-3, offset=1.0)
    )
    tables, warnings = finish(runner)
    assert all(r["vout@daq"] is None for r in tables["points"] + tables["samples"])
    assert len(warnings) == 1  # once, not at every sample


def test_one_sample_in_overload_leaves_the_mean_empty():
    count = {"n": 0}

    def second(lab):
        count["n"] += 1
        return count["n"] == 2

    runner, _ = efficiency(channel("103", second))
    tables, _ = finish(runner)
    assert [s["vout@daq"] for s in tables["samples"][:2]] == [5.0, None]
    assert tables["points"][0]["vout@daq"] is None and tables["points"][1]["vout@daq"] == 5.0


def test_a_verified_reading_in_overload_is_asked_about():
    runner, lab = efficiency(channel("101"))
    given, _ = efficiency_lab.answer_questions(runner, ["abort"])
    runner.start()
    finish(runner)
    assert runner.state is RunState.STOPPED
    assert given == [("vin", ["retry", "abort", "skip"], "abort")]
    assert not any(lab.on.values())


@pytest.mark.parametrize("on_fail,state", [("stop", RunState.FAILED), ("warn", RunState.FINISHED)])
def test_a_verified_reading_in_overload_stops_or_warns(on_fail, state):
    runner, lab = efficiency(channel("101"), lambda v: v["vin"]["verify"].update(on_fail=on_fail))
    tables, warnings = finish(runner)
    assert runner.state is state
    said = runner.error["message"] if on_fail == "stop" else " ".join(warnings)
    assert "'vin' read by daq is in overload" in said and "e+37" not in said.split("'vin'")[1]
    if on_fail == "warn":
        assert all(r["verify_skipped"] == "vin" for r in tables["points"])
    assert not any(lab.on.values())


# ----- the resistors on the output ----------------------------------------------------------------
def resistive(registry, p, bench=None):
    lab = test_resistive_efficiency
    bench = bench or SimResistiveBench(channel_ohms=lab.OHMS)
    meter = Overloaded(bench.meter, lambda call, args: call == "measure_dc_voltage")
    handles = {"instruments": [bench.supply, meter, bench.switch]}
    return Runner(registry.create("resistive_efficiency", p), handles), bench


def test_resistors_with_a_rating_are_not_left_on_a_voltage_nobody_knows(registry):
    runner, bench = resistive(registry, test_resistive_efficiency.params())
    finish(runner)
    assert runner.state is RunState.FAILED
    assert "vout@daq is in overload" in runner.error["message"]
    assert "power of its resistors" in runner.error["message"] and not bench.supply_on


def test_resistors_without_a_rating_have_an_empty_point(registry):
    p = test_resistive_efficiency.params(loads=[{"name": "10R", "r_ohm": 10, "channel": "201"}])
    runner, _ = resistive(registry, p)
    tables, _ = finish(runner)
    assert runner.state is RunState.FINISHED, runner.error
    assert all(r["vout@daq"] is None for r in tables["points"])


# ----- the regulation -----------------------------------------------------------------------------
def regulation(registry, p, when):
    bench = SimBench()
    meter = Overloaded(bench.meter, lambda call, args: when(bench, args))
    roles = {"supply": [bench.supply], "meter": [meter], "load": [bench.load]}
    return Runner(registry.create("regulation", p), roles), bench


def test_a_regulation_with_a_point_in_overload_has_no_figure_of_that_test(registry):
    p = test_regulation.params(limits={"max_line_pct": 5, "max_load_pct": 5})
    runner, bench = regulation(registry, p, lambda bench, args: bench.setpoint_v > 14)
    runner.start()
    assert runner.join(60) and runner.state is RunState.FINISHED, runner.error
    traces, points, summary, logs = test_regulation.results(runner)
    over = [r for r in points if r["vin_set_v"] > 14]
    assert over and all(r["vout_v"] is None and r["vout_spread_mv"] is None for r in over)
    assert set(summary) == {"load"} and summary["load"]["verdict"] == "PASS"
    warned = [m for level, m in logs if level == "warning"]
    assert any("meter, output voltage (channel 103): overload" in m for m in warned), warned
    assert any("line regulation '5 V buck' not computed: 1 of 7" in m for m in warned), warned
    assert len(traces["vout_vs_vin"]["x"]) == 6 and None not in traces["vout_vs_vin"]["y"]
    assert not bench.supply_on and not bench.load_on


def test_the_input_of_a_regulation_in_overload_does_not_become_the_set_voltage(registry):
    reading = {"call": "measure_dc_voltage", "args": {"channels": "101"}}
    runner, _ = regulation(
        registry, test_regulation.params(input_reading=reading),
        lambda bench, args: args["channels"] == "101",
    )  # fmt: skip
    runner.start()
    assert runner.join(60) and runner.state is RunState.FINISHED, runner.error
    _, points, summary, _ = test_regulation.results(runner)
    assert all(r["vin_v"] is None and r["vin_drop_v"] is None for r in points)
    assert set(summary) == {"load"}  # against the current of the load: the input is not in it
    assert "max_vin_drop_v" not in summary["load"]


def test_a_missing_value_is_not_within_the_tolerance_of_the_golden_sample():
    good = [{"i": 1.0, "vout": 5.0}, {"i": 2.0, "vout": 4.9}, {"i": 3.0, "vout": None}]
    spec = {"match": ["i"], "columns": {"vout": 0.1}}
    golden = run_from_result("regulation", {}, {}, points=good)
    assert check_rows(golden, golden, spec)[0].passed  # empty in both: nothing to compare
    rows = copy.deepcopy(good)
    rows[1]["vout"] = None
    check = check_rows(run_from_result("regulation", {}, {}, points=rows), golden, spec)[0]
    assert not check.passed and "1 row(s) of the run have no value" in check.detail
    rows[0]["vout"] = None
    check = check_rows(run_from_result("regulation", {}, {}, points=rows), golden, spec)[0]
    assert not check.passed and "2 row(s) of the run have no value" in check.detail


# ----- the time log and the pulse -----------------------------------------------------------------
def test_an_open_thermocouple_is_an_empty_cell_and_one_line_of_the_log(registry):
    channels = [
        {"name": "temp", "channel_id": "105", "meas_type": "TEMP", "probe_type": "TCouple",
         "sensor_type": "K"},
        {"name": "vin", "channel_id": "106", "meas_type": "VOLT:DC", "attenuation": 100.0},
    ]  # fmt: skip
    p = {"sources": [
        {"name": "daq", "instrument": "daq", "interval_s": 0.01, "samples": 5, "scan": True,
         "channels": channels},
        {"name": "dmm", "instrument": "dmm", "interval_s": 0.01, "samples": 3,
         "readings": [{"name": "v", "call": "read_voltage"}]}]}  # fmt: skip
    daq = FakeHandle("daq", {"read_scan": lambda: [OVER, -OVER]})
    dmm = FakeHandle("dmm", {"read_voltage": OVER})
    runner = run_to_end(Runner(registry.create("time_log", p), {"instruments": [daq, dmm]}))
    tables, warnings = finish(runner)
    assert runner.state is RunState.FINISHED, runner.error
    assert all(r["temp"] is None and r["vin"] is None for r in tables["daq"])
    assert len(tables["daq"]) == 5 and all(r["v"] is None for r in tables["dmm"])
    said = [w for w in warnings if "overload" in w]
    assert len(said) == 3  # one for each reading
    assert any(w.startswith("daq, temp (channel 105)") for w in said)
    assert any(w.startswith("daq, vin (channel 106)") for w in said)


def test_the_power_of_a_pulse_is_not_computed_from_an_overload(registry):
    load = test_pulse_load.Load(answers={"read_voltage": OVER})
    module = registry.create("pulse_load", test_pulse_load.params())
    tables, warnings = finish(run_to_end(Runner(module, {"load": [load]})))
    assert tables["points"]
    assert all(r["voltage_v"] is None and r["power_w"] is None for r in tables["points"])
    assert all(r["current_a"] == 1.0 for r in tables["points"]) and len(warnings) == 1


def test_a_pulse_on_a_voltage_in_overload_is_refused(registry):
    # the working voltage of the file (12 V) is not a reason to go on: the load says it is more
    load = test_pulse_load.Load({"max_power": 1000.0}, answers={"read_voltage": OVER})
    module = registry.create("pulse_load", test_pulse_load.params(voltage_v=12.0))
    runner = run_to_end(Runner(module, {"load": [load]}))
    assert runner.state is RunState.FAILED and "overload" in runner.error["message"]
    assert "load_on" not in test_pulse_load.names(load)


# ----- what a measurement needs of an instrument --------------------------------------------------
def test_an_overload_is_not_the_voltage_an_instrument_must_have():
    seen = {}
    compat.observe(seen, "measure_dc_voltage", {}, 5.0)
    compat.observe(seen, "measure_dc_voltage", {}, OVER)
    assert seen == {"max_voltage": 5.0}
    old = {"end": {"observed": {"meter": [{"name": "m", "observed": {"max_voltage": OVER}}]}}}
    assert compat.role_need([old], "meter") == {}  # a run written before this was known
