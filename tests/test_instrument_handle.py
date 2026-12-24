# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""InstrumentHandle: planner + executor + interpretation behind handle.call()."""

import pytest

from ola.call_errors import (
    CallError,
    CallNotSupportedError,
    InvalidArgumentError,
    ResponseNotRecognisedError,
    StepFailedError,
)
from ola.instrument import Instrument
from ola.instrument_handle import InstrumentHandle
from ola.library import Library
from ola.sim import SimTransport

SCHEMA = {
    "schema_version": 1,
    "category": "power_supplies_series",
    "types": {"bool": {"kind": "bool"}},
    "calls": {
        "set_voltage": {
            "requirement": "mandatory",
            "kind": "set",
            "args": {
                "channel_number": {"type": "int", "min": 1, "required": False},
                "value": {"type": "float"},
            },
        },
        "read_voltage": {
            "requirement": "mandatory",
            "kind": "query",
            "args": {"channel_number": {"type": "int", "min": 1, "required": False}},
            "result": {"type": "float"},
        },
        "output_state_query": {
            "requirement": "mandatory",
            "kind": "query",
            "result": {"type": "bool"},
        },
    },
}

SERIES = {
    "series_id": "S",
    "common_scpi_commands": {
        "set_voltage": {
            "set": {
                "steps": [
                    {"op": "write", "text": "INST:NSEL {channel_number}"},
                    {"op": "write", "text": "VOLT {value}"},
                ]
            },
            "query": {
                "steps": [
                    {"op": "write", "text": "INST:NSEL {channel_number}"},
                    {"op": "query", "text": "VOLT?", "returns": "float"},
                ]
            },
            "parameters": {"channel_number": {"type": "int"}, "value": {"type": "float"}},
        },
        "read_voltage": {
            "query": {
                "steps": [
                    {"op": "write", "text": "INST:NSEL {channel_number}"},
                    {"op": "query", "text": "MEAS:VOLT?", "returns": "float"},
                ],
                "return_type": "float",
            },
            "parameters": {"channel_number": {"type": "int"}},
        },
        "output_state_query": {
            "query": {
                "syntax": "OUTP?",
                "return_type": "string",
                "bool": {"true": ["1", "ON"], "false": ["0", "OFF"]},
            }
        },
    },
    "models": [{"id": "PSU1"}],
}


def make(responder=None):
    library = Library({"power_supplies_series": [SERIES]}, {"power_supplies_series": SCHEMA})
    sim = SimTransport(responder)
    return InstrumentHandle("psu", library, "PSU1", Instrument("psu", sim)), sim


def test_call_set_sends_all_steps():
    handle, sim = make()
    assert handle.call("set_voltage", channel_number=2, value=5) is None
    assert sim.log == ["INST:NSEL 2", "VOLT 5"]
    assert handle.name == "psu"


def test_call_query_returns_logical_value():
    handle, sim = make(lambda cmd: "3.25" if cmd == "MEAS:VOLT?" else None)
    assert handle.call("read_voltage", channel_number=1) == 3.25
    assert sim.log == ["INST:NSEL 1", "MEAS:VOLT?"]


def test_bool_result():
    handle, _ = make(lambda cmd: "ON" if cmd == "OUTP?" else None)
    assert handle.call("output_state_query") is True


def test_readback_of_a_set_call():
    handle, sim = make(lambda cmd: "5.0" if cmd == "VOLT?" else None)
    assert handle.readback("set_voltage", channel_number=2) == 5.0
    assert sim.log[-1] == "VOLT?"


def test_supports_and_errors():
    handle, _ = make()
    assert handle.supports("set_voltage") and not handle.supports("set_ovp_level")
    with pytest.raises(CallNotSupportedError):
        handle.call("set_ovp_level", value=1)
    with pytest.raises(InvalidArgumentError):
        handle.call("set_voltage", channel_number=1)


# ----- which instrument it was ----------------------------------------------------------------
@pytest.mark.parametrize(
    "answers,use,error,words",
    [
        (None, lambda h: h.call("read_voltage", channel_number=1), StepFailedError, "at step 1"),
        (None, lambda h: h.readback("set_voltage", channel_number=1), StepFailedError, "TRN-003"),
        (None, lambda h: h.call("set_ovp_level", value=1), CallNotSupportedError, "set_ovp_level"),
        ("maybe", lambda h: h.call("output_state_query"), ResponseNotRecognisedError, "maybe"),
    ],
)
def test_the_error_of_a_call_says_which_instrument_it_was(answers, use, error, words):
    handle, _ = make(lambda command: answers if command.endswith("?") else None)
    with pytest.raises(error) as caught:
        use(handle)
    exc = caught.value
    assert str(exc).startswith(f"[{error.code}] psu (PSU1): ") and words in str(exc)
    assert exc.instrument == "psu" and f"[{exc.code}] {exc.message}" == str(exc)
    assert exc.call  # the rest of what the error carries is as it was


def test_the_name_is_written_once_and_the_model_only_if_it_is_known():
    exc = CallError("no answer", call="read_voltage")
    assert str(exc) == "[CALL-000] no answer" and exc.instrument is None
    exc.name_instrument("LOAD1")
    exc.name_instrument("another", "MODEL")
    assert str(exc) == "[CALL-000] LOAD1: no answer" and exc.instrument == "LOAD1"
