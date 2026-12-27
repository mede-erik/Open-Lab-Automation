# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The pulse on an electronic load as a measurement: parameters, the power checks (no Qt), and a
run with a simulated load: the calls, the readings, and the load switched off at the end."""

import time

import pytest

from ola.efficiency_spec import Problem
from ola.library import Library
from ola.pulse_load import (
    REQUIRED_CALLS,
    SLEW_RATE,
    check_params,
    default_params,
    duty_percent,
    edge_times,
    limits_of,
    load_limits,
    missing_edges,
    power_of,
    pulse_profile,
)
from ola.pulse_power import corrected_parameter
from ola.registry import default_registry
from ola.runner import Runner, RunState
from tests.conftest import LIBRARY_PATH
from tests.measurement_helpers import FakeHandle, run_to_end


@pytest.fixture(scope="module")
def registry():
    return default_registry(user_dir="/nonexistent")


class Load(FakeHandle):
    """A simulated electronic load; ``limits`` are what the library gives for its model."""

    is_manual = True  # handle_characteristics reads ``limits`` of such a handle

    def __init__(self, limits=None, answers=None, fail_on=None, missing=()):
        super().__init__("load", {"read_voltage": 12.0, "read_current": 1.0, **(answers or {})},
                         fail_on)  # fmt: skip
        self.limits = limits or {}
        self.missing = set(missing)

    def supports(self, name):
        return name not in self.missing


def params(**extra):
    base = {"duration_s": 0.3, "read_interval_s": 0.1, "voltage_v": 12.0,
            "rise_time_us": 10.0, "fall_time_us": 10.0}  # fmt: skip
    return {**default_params(), **base, **extra}


def names(load):
    return [c[0] for c in load.calls]


def problems(p):
    return {x.path for x in check_params(p) if x.severity == "error"}


# ---- the parameters -----------------------------------------------------------------------------
def test_a_new_file_is_valid(registry):
    assert check_params(default_params()) == []
    assert registry.create("pulse_load", default_params()).validate() == []
    assert registry.get("pulse_load").extension == ".pls"


@pytest.mark.parametrize(
    "change,path",
    [
        ({"amplitude_a": -1}, "amplitude_a"),
        ({"base_level_a": "x"}, "base_level_a"),
        ({"width_us": 0}, "width_us"),
        ({"width_us": 2000}, "width_us"),  # 2000 us does not fit in 1 kHz
        ({"frequency_hz": 0}, "frequency_hz"),
        ({"rise_time_us": 0}, "rise_time_us"),
        ({"voltage_v": -5}, "voltage_v"),
        ({"duration_s": 0}, "duration_s"),
        ({"read_interval_s": 0.001}, "read_interval_s"),
    ],
)
def test_each_wrong_parameter_is_at_its_field(change, path):
    assert path in problems({**default_params(), **change})


def test_a_current_above_the_load_is_a_problem():
    out = check_params({**default_params(), "amplitude_a": 8}, max_current=5)
    assert [p.path for p in out] == ["amplitude_a"] and isinstance(out[0], Problem)


def test_the_duty_cycle_and_the_shape():
    assert duty_percent(100, 1000) == pytest.approx(10.0)
    times, currents = pulse_profile(2.0, 0.5, 100, 1000, 10, 10)
    assert times[0] == 0 and currents[0] == pytest.approx(0.5)
    assert max(currents) == pytest.approx(2.0) and min(currents) == pytest.approx(0.5)
    assert times[-1] == pytest.approx(0.002)  # two periods of 1 kHz, in seconds


def test_the_edges_are_those_of_the_file_or_the_fastest_of_the_load():
    p = {"amplitude_a": 5.0, "base_level_a": 1.0}
    assert edge_times(p, 0.5) == (8.0, 8.0)  # 4 A at 0.5 A/us
    assert edge_times({**p, "fall_time_us": 20.0}, 0.5) == (8.0, 20.0)
    assert edge_times({"amplitude_a": 1.0, "base_level_a": 5.0}, 0.5) == (8.0, 8.0)
    assert edge_times(p, None) == (None, None)
    assert edge_times({**p, "rise_time_us": 3.0}, None) == (3.0, None)
    times, currents = pulse_profile(1.0, 1.0, 100, 1000, *edge_times(
        {"amplitude_a": 1.0, "base_level_a": 1.0}, 0.5))  # fmt: skip
    assert set(currents) == {1.0}  # no step, no edge: and no division by zero


def test_an_edge_is_required_only_if_the_load_does_not_say_how_fast_it_is():
    p = default_params()
    assert "rise_time_us" not in p and "fall_time_us" not in p
    assert missing_edges(p, 0.5) == []
    assert [x.path for x in missing_edges(p, None)] == ["rise_time_us", "fall_time_us"]
    assert [x.path for x in missing_edges({**p, "rise_time_us": 5}, None)] == ["fall_time_us"]
    assert problems({**p, "fall_time_us": "x"}) == {"fall_time_us"}  # one that is there is checked


@pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available")
def test_the_slew_rate_comes_from_the_library():
    library = Library.load(LIBRARY_PATH)
    keysight = load_limits(library, "EL_Keysight_EL4913A")
    assert keysight[SLEW_RATE] == pytest.approx(0.01)  # 10 A/ms
    assert keysight["max_current"] == 40 and keysight["max_power"] == 2000
    assert load_limits(library, "EL_Siglent_SDL1030X_E")[SLEW_RATE] == pytest.approx(2.5)
    assert SLEW_RATE not in load_limits(library, "EL_Chroma_6330A")  # it depends on the module
    assert load_limits(library, "nothing") == {} and load_limits(None, "x") == {}

    class Handle:
        pass

    Handle.library, Handle.model_id = library, "EL_Keysight_EL4913A"
    assert limits_of(Handle()) == keysight


def test_the_power_of_a_pulse():
    assert power_of({**default_params(), "amplitude_a": 2.0}, 10.0, 15.0).exceeded == ["peak"]
    assert power_of({**default_params(), "amplitude_a": 2.0}, 10.0, 25.0).exceeded == []


@pytest.mark.parametrize("last,param", [("amplitude", "amplitude"), ("voltage", "amplitude"),
                                        ("width", "width"), ("base_level", "base_level"),
                                        ("frequency", "frequency")])  # fmt: skip
def test_the_parameter_changed_last_is_the_one_corrected(last, param):
    name, value = corrected_parameter(last, 5.0, 1.0, 400.0, 1000.0, 20.0, 50.0)
    assert name == param and value > 0


# ---- a run --------------------------------------------------------------------------------------
def test_a_run_makes_the_pulse_reads_the_load_and_switches_it_off(registry):
    load = Load({"max_power": 100.0, "max_current": 5.0})
    runner = run_to_end(Runner(registry.create("pulse_load", params()), {"load": [load]}))
    assert runner.state is RunState.FINISHED, runner.error
    called = names(load)
    start = called.index("set_dynamic_level_high")
    assert called[start:start + 5] == [
        "set_dynamic_level_high", "set_dynamic_level_low", "set_dynamic_timing",
        "enable_dynamic_mode", "load_on",
    ]  # fmt: skip
    assert called[-2:] == ["load_off", "disable_dynamic_mode"]
    assert ("set_dynamic_timing", {"frequency": 1000.0, "duty": pytest.approx(10.0)}) in load.calls
    events = runner.drain()
    rows = [e.data["values"] for e in events if e.kind == "point"]
    assert len(rows) >= 2 and rows[0]["voltage_v"] == 12.0 and rows[0]["current_a"] == 1.0
    assert rows[0]["power_w"] == pytest.approx(12.0)
    traces = [e.data for e in events if e.kind == "trace"]
    assert [t["name"] for t in traces] == ["profile"]  # the shape, drawn in the run window


def without_edges(**extra):
    return {k: v for k, v in params(**extra).items() if k not in ("rise_time_us", "fall_time_us")}


def test_the_edges_left_out_are_the_fastest_of_the_load(registry):
    load = Load({"max_power": 100.0, SLEW_RATE: 0.05})
    p = without_edges(amplitude_a=2.0, base_level_a=0.0, width_us=100.0)  # 2 A: 40 us
    runner = run_to_end(Runner(registry.create("pulse_load", p), {"load": [load]}))
    assert runner.state is RunState.FINISHED, runner.error
    events = runner.drain()
    (trace,) = [e.data for e in events if e.kind == "trace"]
    flat = [t for t, i in zip(trace["x"], trace["y"]) if i == 2.0 and t < 0.001]
    assert flat[0] == pytest.approx(40e-6, abs=3e-6)
    assert flat[-1] == pytest.approx(140e-6, abs=3e-6)
    logs = [e.data["message"] for e in events if e.kind == "log"]
    assert any("rise 40 us, fall 40 us" in m and "0.05 A/us" in m for m in logs)
    assert not any("slew" in name for name in names(load))  # the drawing only


def test_the_edges_left_out_are_refused_if_the_library_does_not_have_the_slew_rate(registry):
    load = Load({"max_power": 100.0})
    runner = run_to_end(Runner(registry.create("pulse_load", without_edges()), {"load": [load]}))
    assert runner.state is RunState.FAILED
    message = runner.error["message"]
    assert "rise_time_us" in message and "fall_time_us" in message and "slew rate" in message
    assert load.calls == []


def test_a_pulse_above_the_power_limit_is_refused_before_anything_is_switched_on(registry):
    load = Load({"max_power": 100.0})
    p = params(amplitude_a=5.0, voltage_v=30.0)  # 150 W
    runner = run_to_end(Runner(registry.create("pulse_load", p), {"load": [load]}))
    assert runner.state is RunState.FAILED
    assert "150" in runner.error["message"] and "100" in runner.error["message"]
    assert not {"set_dynamic_level_high", "enable_dynamic_mode", "load_on", "load_off",
                "disable_dynamic_mode"} & set(names(load))  # fmt: skip


def test_the_voltage_read_from_the_load_counts_too(registry):
    load = Load({"max_power": 100.0}, answers={"read_voltage": 40.0})
    p = params(amplitude_a=5.0, voltage_v=0.0)  # 200 W at the voltage of the load
    runner = run_to_end(Runner(registry.create("pulse_load", p), {"load": [load]}))
    assert runner.state is RunState.FAILED and "load_on" not in names(load)


def test_a_power_limit_with_no_known_voltage_is_refused(registry):
    load = Load({"max_power": 100.0}, answers={"read_voltage": 0.0})
    runner = run_to_end(Runner(registry.create("pulse_load", params(voltage_v=0.0)),
                               {"load": [load]}))  # fmt: skip
    assert runner.state is RunState.FAILED and "voltage" in runner.error["message"]
    assert "load_on" not in names(load)


def test_a_current_above_the_maximum_of_the_load_is_refused(registry):
    load = Load({"max_power": 1000.0, "max_current": 3.0})
    runner = run_to_end(Runner(registry.create("pulse_load", params(amplitude_a=4.0)),
                               {"load": [load]}))  # fmt: skip
    assert runner.state is RunState.FAILED and "amplitude_a" in runner.error["message"]
    assert "load_on" not in names(load)


def test_a_load_without_the_dynamic_calls_is_refused(registry):
    load = Load(missing=("set_dynamic_timing", "enable_dynamic_mode"))
    runner = run_to_end(Runner(registry.create("pulse_load", params()), {"load": [load]}))
    assert runner.state is RunState.FAILED
    assert "set_dynamic_timing" in runner.error["message"] and "load_on" not in names(load)
    assert set(REQUIRED_CALLS) >= {"set_dynamic_timing", "enable_dynamic_mode"}


def test_the_load_is_switched_off_after_an_error(registry):
    load = Load({"max_power": 1000.0}, fail_on="read_current")
    runner = run_to_end(Runner(registry.create("pulse_load", params()), {"load": [load]}))
    assert runner.state is RunState.FAILED
    assert names(load)[-2:] == ["load_off", "disable_dynamic_mode"]


def test_the_load_is_switched_off_after_a_stop(registry):
    load = Load({"max_power": 1000.0})
    p = {k: v for k, v in params().items() if k != "duration_s"}  # until Stop
    runner = Runner(registry.create("pulse_load", p), {"load": [load]})
    runner.start()
    deadline = time.time() + 5
    while "load_on" not in names(load) and time.time() < deadline:
        time.sleep(0.01)
    runner.stop()
    assert runner.join(5)
    assert runner.state is RunState.STOPPED
    assert names(load)[-2:] == ["load_off", "disable_dynamic_mode"]


@pytest.mark.parametrize("failing,calls", [
    ("load_off", ["load_off", "disable_dynamic_mode", "load_off"]),  # once more, in static mode
    ("disable_dynamic_mode", ["load_off", "disable_dynamic_mode"]),
])  # fmt: skip
def test_a_failing_switch_off_does_not_stop_the_other(registry, failing, calls):
    load = Load({"max_power": 1000.0}, fail_on=failing)
    runner = run_to_end(Runner(registry.create("pulse_load", params()), {"load": [load]}))
    assert names(load)[names(load).index("load_off"):] == calls
    assert any(e.kind == "log" and failing in e.data["message"] for e in runner.drain())
