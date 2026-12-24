# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""``ola.channel_call``: a call on one channel of an instrument that has several, down to the
commands of the supplies of the library."""

import pytest

from ola.call_planner import plan_call
from ola.channel_call import call_on_channel, channel_calls
from ola.instrument import Instrument
from ola.instrument_handle import InstrumentHandle
from ola.library import Library
from ola.sim import SimTransport

from .conftest import LIBRARY_PATH, needs_library

SELECT_2 = ("select_channel", {"channel_number": 2})


@pytest.mark.parametrize(
    "name,args,channel,arguments,can_select,expected",
    [
        ("output_on", {}, None, (), True, [("output_on", {})]),  # no channel: as it is
        ("output_on", {}, 2, (), True, [SELECT_2, ("output_on", {})]),
        ("output_on", {}, 2, (), False, [("output_on", {})]),  # one output: nothing to choose
        ("set_voltage", {"value": 5}, 2, ("channel_number", "value"), True,
         [("set_voltage", {"channel_number": 2, "value": 5})]),
        # a channel written in the call of the file wins
        ("output_off", {"channel_number": 2}, 1, (), True, [SELECT_2, ("output_off", {})]),
        ("select_channel", {}, 2, ("channel_number",), True, [SELECT_2]),
    ],
)  # fmt: skip
def test_the_calls_that_reach_a_channel(name, args, channel, arguments, can_select, expected):
    given = dict(args)
    assert channel_calls(name, args, channel, arguments, can_select) == expected
    assert args == given  # the arguments of the file are not changed


class Plain:
    """A handle that cannot tell the arguments of a call (a manual instrument)."""

    def __init__(self):
        self.calls = []

    def call(self, name, **args):
        self.calls.append((name, args))
        return "done"


def test_a_manual_instrument_gets_the_plain_call():
    handle = Plain()
    assert call_on_channel(handle, "output_on", 1) == "done"
    assert handle.calls == [("output_on", {})]


def supplies():
    """The supplies of the library with more than one output."""
    if LIBRARY_PATH is None:
        return []
    library = Library.load(LIBRARY_PATH)
    return [
        model["id"]
        for series in library.categories["power_supplies_series"]
        for model in series["models"]
        if (model.get("capabilities") or {}).get("number_of_channels", 1) > 1
    ]


@needs_library
@pytest.mark.parametrize("model", supplies())
def test_the_output_of_every_supply_with_several_is_selected_before_the_switch(model):
    library = Library.load(LIBRARY_PATH)
    wire = SimTransport(lambda cmd: "1" if cmd.endswith("?") else None)
    handle = InstrumentHandle("PSU", library, model, Instrument("PSU", wire))
    call_on_channel(handle, "output_on", 1)
    assert call_on_channel(handle, "output_state_query", 2) is True
    call_on_channel(handle, "output_off", 2)

    def sent(name, **args):
        return [step["text"] for step in plan_call(library, model, name, args).steps]

    first, second = (sent("select_channel", channel_number=n) for n in (1, 2))
    assert first != second
    assert wire.log == [
        *first, *sent("output_on"), *second, *sent("output_state_query"),
        *second, *sent("output_off"),
    ]  # fmt: skip
