# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The simulated instruments that answer the commands on the wire (``ola.sim_scpi``,
``ola.sim_rack``) and a part of the simulated campaign (``scripts/simulated_campaign.py``)."""

import subprocess
import sys

import pytest

from ola.connection import ProjectConnector
from ola.library import Library
from ola.registry import default_registry
from ola.sim_rack import MODELS, Converter, SimRack
from ola.sim_scpi import (
    Datalogger,
    FunctionLoad,
    Multimeter,
    ScpiDevice,
    SelectSupply,
    SiglentScope,
    Supply,
    channel_list,
    compile_header,
    split_args,
)

from .conftest import LIBRARY_PATH, REPO, needs_library

sys.path.insert(0, f"{REPO}/scripts")
import simulated_campaign as campaign  # noqa: E402

IDN = "Maker,MODEL,SIM0001,1.0"


# ---- the commands -------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text,matches",
    [
        ("VOLT", True),
        ("VOLTAGE", True),
        ("SOUR:VOLT", True),
        ("source:voltage", True),
        ("SOUR:VOLT:LEV", True),
        ("VOLTA", False),  # neither the short nor the long form
        ("CURR", False),
    ],
)
def test_a_header_matches_its_short_and_long_forms(text, matches):
    header = compile_header("[SOURce:]VOLTage[:LEVel]")
    assert bool(header.fullmatch(text)) is matches


def test_arguments_and_channel_lists():
    assert split_args('1, "a,b", (@101,103)') == ["1", '"a,b"', "(@101,103)"]
    assert channel_list("(@101,103:105)") == [101, 103, 104, 105]


def test_an_unknown_command_is_an_error_and_an_unknown_query_has_no_answer():
    device = ScpiDevice(IDN)
    assert device.respond("*IDN?") == IDN
    device.respond("NOT:A:COMMAND 1")
    assert device.respond("NOT:A:QUERY?") is None
    assert device.errors == ["NOT:A:COMMAND 1", "NOT:A:QUERY?"]


def test_a_device_can_stop_answering_and_come_back():
    device = ScpiDevice(IDN)
    device.fail(r"\*IDN", after=1)
    assert device.respond("*IDN?") is not None
    assert device.respond("*IDN?") is None
    device.repair()
    assert device.respond("*IDN?") is not None


# ---- the instruments ----------------------------------------------------------------------------
def test_the_output_switch_acts_on_the_selected_output():
    supply = SelectSupply(IDN, channels=3)
    supply.respond("INST:SEL CH2")
    supply.respond("OUTP ON")
    assert [supply.outputs[n].on for n in (1, 2, 3)] == [False, True, False]
    supply.respond("INST:SEL CH1")
    assert float(supply.respond("OUTP?")) == 0


def test_a_supply_that_switches_its_outputs_together():
    supply = SelectSupply(IDN, channels=3, together=True)
    supply.respond("OUTP ON")
    assert all(output.on for output in supply.outputs.values())


def test_a_meter_beyond_its_range_reads_the_overload():
    meter = Multimeter(IDN, source=lambda: 5.0)
    assert float(meter.respond("MEAS:VOLT:DC? 10,0.001")) == pytest.approx(5.0)
    assert float(meter.respond("MEAS:VOLT:DC? 1,0.001")) == pytest.approx(9.9e37)


def test_a_datalogger_scans_its_channels():
    logger = Datalogger(IDN, {101: lambda: 1.5, 103: lambda: -2.0})
    reply = logger.respond("MEAS:VOLT:DC? 10,0.001,(@101,103)")
    assert [float(v) for v in reply.split(",")] == pytest.approx([1.5, -2.0])


def test_the_converter_draws_from_the_supply_what_its_load_takes():
    converter, supply, load = Converter(), Supply(IDN), FunctionLoad(IDN)
    converter.supply(supply.outputs[1])
    converter.connect_load(load)
    assert converter.vout() == 0
    supply.outputs[1].volts, supply.outputs[1].amps, supply.outputs[1].on = 12.0, 3.0, True
    load.respond("CURR 2")
    load.respond("INP ON")
    vin, iin, vout, iout = converter.solve()
    assert vin == pytest.approx(12.0) and iout == pytest.approx(2.0)
    assert 0.5 < vout * iout / (vin * iin) < 1


def test_the_scope_gives_the_signal_of_its_channel():
    scope = SiglentScope(IDN, noise_v=0.0)
    scope.signals[1] = lambda channel: lambda t: 0.5
    scope.channels[1].scale = 1.0
    assert scope.record(1, 0, 10) == pytest.approx([0.5] * 10, abs=0.05)


@needs_library
@pytest.mark.parametrize("model", sorted(MODELS))
def test_every_model_of_the_rack_is_reached_through_its_library_entry(model, tmp_path):
    rack = SimRack(Library.load(LIBRARY_PATH))
    options = {"device": campaign.SimAmplifier()} if model.startswith("VNA") else {}
    rack.add("X", model, **options)
    path = rack.write_inst(tmp_path / "bench.inst")
    connector = ProjectConnector(rack.library, lambda: path, opener=rack.opener, timeout_ms=300)
    assert connector.connect("X").identity
    assert rack.errors() == {}


# ---- the campaign -------------------------------------------------------------------------------
def quick():
    """Two scenarios without defects of every measurement, all those with a known one and all
    those that had one."""
    chosen, seen = [], {}
    for name in campaign.SCENARIOS:
        module = name.split(":")[0]
        if name not in {**campaign.KNOWN, **campaign.SOLVED} and seen.get(module, 0) < 2:
            seen[module] = seen.get(module, 0) + 1
            chosen.append(name)
    return chosen + list(campaign.KNOWN) + list(campaign.SOLVED)


def test_the_campaign_covers_every_measurement():
    modules = {name.split(":")[0] for name in campaign.SCENARIOS}
    assert modules == {info.id for info in default_registry(user_dir="/nonexistent").list()}


def test_the_known_problems_are_scenarios_with_an_issue():
    assert not set(campaign.KNOWN) & set(campaign.SOLVED)
    listed = {**campaign.KNOWN, **campaign.SOLVED}
    assert set(listed) <= set(campaign.SCENARIOS)
    assert all(issue.startswith("#") and issue[1:].isdigit() for issue in listed.values())


@needs_library
@pytest.mark.parametrize("name", quick())
def test_scenario(name, tmp_path):
    """A scenario finds nothing, or still shows the defect of its issue."""
    problems = campaign.run_scenario(name, tmp_path)["problems"]
    if name in campaign.KNOWN:
        assert problems, f"{campaign.KNOWN[name]} is solved: move the scenario from KNOWN to SOLVED"
    else:
        assert problems == []


@needs_library
@pytest.mark.gui
def test_the_screenshots_script_drives_the_program(tmp_path):
    pytest.importorskip("PyQt6")
    done = subprocess.run(
        [sys.executable, f"{REPO}/scripts/simulated_screenshots.py", str(tmp_path / "out"),
         "--parts", "wiring"],
        capture_output=True, text=True, timeout=120,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout + done.stderr
    assert len(list((tmp_path / "out").glob("*.png"))) >= 14
