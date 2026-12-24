# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The calls of a measurement are checked before anything is asked or sent (issue 184): what the
check says, that the run stops there, and that the calls a measurement declares are the ones it
makes."""

import sys

import pytest

from ola.call_errors import CallNotSupportedError
from ola.channel_setup import ONCE_CALLS, ConfiguredHandle, settings_of
from ola.instrument import Instrument
from ola.instrument_handle import InstrumentHandle
from ola.library import Library
from ola.manual_instrument import ManualInstrumentHandle
from ola.measurement import Measurement, Role
from ola.preflight import CallsRefusedError, PlannedCall, check_calls, planned_on_channel, refusal
from ola.registry import default_registry
from ola.runner import Runner, RunState
from ola.sim import SimTransport

from . import test_regulation
from .conftest import LIBRARY_PATH, REPO, needs_library
from .measurement_helpers import FakeHandle, run_to_end

sys.path.insert(0, f"{REPO}/scripts")
import simulated_campaign as campaign  # noqa: E402

SIGLENT, RIGOL = "OSC_Siglent_SDS824X_HD", "OSC_Rigol_DHO804"
SUPPLY, LOGGER = "PSU_Keysight_E36312A", "DL_Agilent_34970A"


@pytest.fixture(scope="module")
def library():
    return Library.load(LIBRARY_PATH)


def handle(library, name, model_id, driver=None):
    """A handle of a model of the library, and what is sent on its wire."""
    transport = SimTransport(lambda command: None)
    instrument = Instrument(name, transport=None if driver else transport, driver=driver)
    return InstrumentHandle(name, library, model_id, instrument), transport


# ----- one call -----------------------------------------------------------------------------------
@needs_library
@pytest.mark.parametrize(
    "model,call,args,code",
    [
        (SIGLENT, "set_acquisition_depth", {"depth": 20000}, "CALL-002"),
        (RIGOL, "read_waveform", {"channel_number": 1}, "CALL-001"),
        (LOGGER, "measure_dc_voltage", {"channels": "103"}, "CALL-003"),  # no range
        (SUPPLY, "set_voltage", {"value": 5.0}, "CALL-003"),  # which output?
        (SIGLENT, "set_acquisition_depth", {"depth": 100000}, None),
        (SUPPLY, "set_voltage", {"value": 5.0, "channel_number": 1}, None),
    ],
)
def test_a_model_of_the_library_refuses_what_it_cannot_do(library, model, call, args, code):
    instrument, transport = handle(library, "X", model)
    reason = refusal(instrument, call, args)
    assert (reason.code if reason else None) == code
    assert transport.log == []
    assert not instrument.observed  # a check is not a use


@needs_library
def test_a_driver_refuses_what_the_device_has_not(library):
    from .test_waveforms import driver

    device, dll = driver()
    scope, _ = handle(library, "AD2", "OSC_Digilent_AnalogDiscovery2", device)
    before = list(dll.calls)
    ac = {"channel_number": 1, "coupling_type": "AC"}
    assert refusal(scope, "set_channel_coupling", ac).code == "CALL-002"
    assert refusal(scope, "set_channel_coupling", {**ac, "coupling_type": "DC"}) is None
    # it is in the library because every scope must have it, but the device has no such filter
    limit = {"channel_number": 1, "bandwidth": 20e6}
    assert scope.supports("set_channel_bandwidth_limit")
    assert refusal(scope, "set_channel_bandwidth_limit", limit).code == "CALL-001"
    assert dll.calls == before  # the device was not reached


@needs_library
def test_a_manual_instrument_refuses_a_value_above_its_limits_and_asks_nobody(library):
    asked = []
    manual = ManualInstrumentHandle(
        "Vin", library, "power_supply", {"max_voltage": 30}, lambda r: asked.append(r) or True
    )
    assert refusal(manual, "set_voltage", {"value": 31.0}).code == "CALL-003"
    assert refusal(manual, "read_voltage", {}).code == "CALL-001"
    assert refusal(manual, "set_voltage", {"value": 12.0}) is None
    assert asked == [] and manual.observed == {}
    manual.call("set_voltage", value=12.0)
    assert len(asked) == 1 and manual.observed == {"max_voltage": 12.0}


@needs_library
def test_a_configured_channel_is_not_read_with_the_call_of_the_file(library):
    inner, _ = handle(library, "DAQ", LOGGER)
    channel = {"name": "vout", "channel_id": "103", "enabled": True, "meas_type": "VOLT:DC",
               "nplc": 10}  # fmt: skip
    configured = ConfiguredHandle(inner, [settings_of(channel)])
    assert refusal(configured, "measure_dc_voltage", {"channels": "103"}) is None  # its settings
    assert refusal(configured, "measure_dc_voltage", {"channels": "104"}).code == "CALL-003"
    assert refusal(configured, "read_voltage", {}).code == "CALL-001"


def test_a_handle_that_cannot_check_is_asked_if_it_has_the_call_or_trusted():
    class Asked(FakeHandle):
        def supports(self, name):
            return name == "read_voltage"

    assert refusal(Asked("a", {}), "read_voltage", {}) is None
    assert refusal(Asked("a", {}), "read_power", {}).code == "CALL-001"
    assert refusal(FakeHandle("b", {}), "anything", {}) is None


# ----- the list -----------------------------------------------------------------------------------
@needs_library
def test_the_message_names_the_instrument_its_model_the_field_and_the_value(library):
    scope, _ = handle(library, "SCOPE1", SIGLENT)
    supply, _ = handle(library, "PSU1", SUPPLY)
    calls = [
        PlannedCall(scope, "set_acquisition_depth", {"depth": d}, "scope.memory_depth")
        for d in (100000, 20000, 30000)
    ] + [PlannedCall(supply, "read_scan"), PlannedCall(supply, "output_on")]
    with pytest.raises(CallsRefusedError) as error:
        check_calls(calls)
    problems = error.value.problems
    assert len(problems) == 2  # the first value of the sweep, and the other instrument
    assert problems[0].startswith(f"SCOPE1 ({SIGLENT}), scope.memory_depth: [CALL-002]")
    assert "20000" in problems[0] and problems[1].startswith(f"PSU1 ({SUPPLY}): [CALL-001]")
    assert error.value.code == "CALL-002" and all(p in str(error.value) for p in problems)
    check_calls(calls[:1] + calls[-1:])
    check_calls([])


@needs_library
def test_the_selection_of_the_channel_is_checked_too(library):
    supply, _ = handle(library, "PSU1", SUPPLY)
    calls = planned_on_channel(supply, "output_on", 2, "supply_channel")
    assert [(c.call, c.args) for c in calls] == [
        ("select_channel", {"channel_number": 2}), ("output_on", {}),
    ]  # fmt: skip
    check_calls(calls)


# ----- a run --------------------------------------------------------------------------------------
class Declares(Measurement):
    """A measurement that says it will make a call and writes what the runner calls."""

    roles = (Role("x", "any"),)

    def __init__(self, params):
        super().__init__(params)
        self.phases = []

    def planned_calls(self, ctx):
        self.phases.append("planned")
        return [PlannedCall(ctx.instrument("x"), self.params["call"])]

    def setup(self, ctx):
        self.phases.append("setup")

    def run(self, ctx):
        self.phases.append("run")

    def teardown(self, ctx):
        self.phases.append("teardown")


class Prepared(FakeHandle):
    """A handle that asks the operator before the run, as a datalogger with a zero does."""

    prepared = False

    def supports(self, name):
        return name == "good"

    def prepare_run(self, ctx):
        self.prepared = True


def test_a_refused_run_asks_nothing_and_does_not_prepare_the_instruments():
    module, instrument = Declares({"call": "bad"}), Prepared("X", {})
    runner = run_to_end(Runner(module, {"x": [instrument]}))
    assert runner.state is RunState.FAILED and runner.error["code"] == "CALL-001"
    assert module.phases == ["planned", "teardown"]
    assert not instrument.prepared and instrument.calls == []


def test_the_calls_are_checked_before_the_instruments_are_prepared():
    module, instrument = Declares({"call": "good"}), Prepared("X", {})
    runner = run_to_end(Runner(module, {"x": [instrument]}))
    assert runner.state is RunState.FINISHED and instrument.prepared
    assert module.phases == ["planned", "setup", "run", "teardown"]


def test_a_regulation_refused_before_its_set_up_has_nothing_to_switch_off():
    p = test_regulation.params(confirm_setup=True)
    p["output_reading"]["call"] = "measure_ac_voltage"
    runner, bench = test_regulation.run(default_registry(user_dir="/nonexistent"), p)
    assert runner.state is RunState.FAILED and "measure_ac_voltage" in runner.error["message"]
    assert "output_reading" in runner.error["message"] and "also" not in runner.error
    assert bench.log == []


# ----- what the measurements declare --------------------------------------------------------------
# a call that depends on what was read (the next scale), or a block of a reading: by name only
BY_NAME = {"set_channel_scale", "read_waveform"}
# made only by a model that has them (``read_waveform_full``)
IF_THERE = {"stop_acquisition", "query_waveform_max_points"}

GUARDED = [
    "efficiency: cooldown of one of the two outputs of a supply",
    "efficiency: an output always on and one switched, of the same R&S HMP4040",
    "efficiency: channels with integration time, range and zero",
    "resistive_efficiency: resistors on the relays of Agilent_3499A",
    "regulation: TDK + SDL1030X-E + 34970A",
    "regulation: only the output of the converter is switched, on the E36312A",
    "ripple: SDS824X HD, DC with an offset",
    "ripple: at three load currents",
    "bode: DG1062Z + GDS-1104B, low-pass",
    "bode: second output of the generator, probes x10, averages, linear sweep",
]


@needs_library
@pytest.mark.parametrize("name", GUARDED)
def test_a_measurement_makes_only_the_calls_it_declared(name, tmp_path, monkeypatch):
    """A call that is made and was not declared is one that nobody checks: whoever adds it to a
    measurement adds it to its ``planned_calls`` too."""
    declared, made = [], []

    def check(calls):
        calls = list(calls)
        declared.extend(calls)
        check_calls(calls)

    call = InstrumentHandle.call

    def record(self, call_name, **args):
        if declared:  # from here on it is the measurement
            made.append((self.name, call_name, args))
        return call(self, call_name, **args)

    def prepare(self, ctx, plain=Runner._prepare_instruments):
        before = len(made)
        plain(self, ctx)
        del made[before:]  # the settings of the channels are checked by the handle itself

    monkeypatch.setattr("ola.runner.check_calls", check)
    monkeypatch.setattr(InstrumentHandle, "call", record)
    monkeypatch.setattr(Runner, "_prepare_instruments", prepare)
    result = campaign.run_scenario(name, tmp_path)
    assert result["problems"] == [] and declared and made
    known = {(c.handle.name, c.call) for c in declared}
    exact = [(c.handle.name, c.call, c.args) for c in declared]
    for instrument, call_name, args in made:
        # a datalogger reads through the scan list, each channel configured by its first reading
        # with the arguments of the declared measure_...
        if call_name in IF_THERE or call_name in ("select_channels", "read_scan"):
            continue
        if call_name in ONCE_CALLS.values():
            call_name = call_name.replace("configure_", "measure_")
        assert (instrument, call_name) in known, f"{instrument}.{call_name} is not declared"
        if call_name not in BY_NAME:
            assert (instrument, call_name, args) in exact, (instrument, call_name, args)


def test_the_error_is_a_call_error_of_the_catalogue():
    reason = refusal(Prepared("X", {}), "bad", {})
    assert isinstance(reason, CallNotSupportedError) and "X" in str(reason)
