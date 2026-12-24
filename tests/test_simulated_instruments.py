# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The simulated instruments that answer the commands on the wire (``ola.sim_scpi``,
``ola.sim_rack``), the simulated campaign (``scripts/simulated_campaign.py``: every scenario) and
the tour of the windows (``scripts/simulated_screenshots.py``: every part).

The longest ones have the marker ``campaign``: in the CI they are left to the job *Simulated
bench*, which runs the two scripts."""

import re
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
import simulated_screenshots as tour  # noqa: E402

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
def scenarios():
    """Every scenario. Two of each measurement, all those with a known defect and all those that
    had one run in every job of the CI; the others have the marker ``campaign``."""
    listed, seen = [], {}
    for name in campaign.SCENARIOS:
        module = name.split(":")[0]
        always = name in campaign.KNOWN or name in campaign.SOLVED
        if not always:
            seen[module] = seen.get(module, 0) + 1
        quick = always or seen[module] <= 2
        listed.append(pytest.param(name, id=name, marks=[] if quick else pytest.mark.campaign))
    return listed


def test_the_campaign_covers_every_measurement():
    modules = {name.split(":")[0] for name in campaign.SCENARIOS}
    assert modules == {info.id for info in default_registry(user_dir="/nonexistent").list()}


def test_the_known_problems_are_scenarios_with_an_issue():
    assert not set(campaign.KNOWN) & set(campaign.SOLVED)
    assert set(campaign.KNOWN) | set(campaign.SOLVED) <= set(campaign.SCENARIOS)
    issues = [issue for issue, *_texts in campaign.KNOWN.values()]
    issues += [*campaign.SOLVED.values(), *(issue for issue, _text in tour.KNOWN.values())]
    assert all(issue.startswith("#") and issue[1:].isdigit() for issue in issues)
    assert all(len(known) > 1 and all(known) for known in campaign.KNOWN.values())


def test_a_known_defect_does_not_hide_another_one(monkeypatch):
    name, other, *_rest = campaign.SCENARIOS
    text = "a text of the defect"
    monkeypatch.setattr(campaign, "KNOWN", {name: ("#1", text)})
    assert campaign.verdict(name, [f"... {text} ..."]) == "known"
    assert campaign.verdict(name, [text, "the output 1 was left on"]) == "LOOK"
    assert campaign.verdict(name, []) == "FIXED"
    assert campaign.verdict(other, []) == "ok"
    assert campaign.verdict(other, [text]) == "LOOK"


@needs_library
@pytest.mark.parametrize("name", scenarios())
def test_scenario(name, tmp_path):
    """A scenario finds nothing, or still shows the defect of its issue and nothing else."""
    problems = campaign.run_scenario(name, tmp_path)["problems"]
    verdict = campaign.verdict(name, problems)
    assert verdict != "FIXED", (
        f"{campaign.KNOWN[name][0]} is solved: move the scenario from KNOWN to SOLVED"
    )
    assert verdict in ("ok", "known"), problems


# ---- the tour of the windows --------------------------------------------------------------------
def test_the_tour_tells_what_is_not_known(monkeypatch):
    step, issue, text = "editor_bode", "#1", "a text of the defect"
    monkeypatch.setattr(tour, "KNOWN", {step: (issue, text)})
    assert tour.news([step], {step: f"Traceback\nSpecError: {text}"}, [], {}) == []
    assert tour.news([step], {step: "Traceback\nKeyError: 'x'"}, [], {}) == [
        f"{step} failed: KeyError: 'x'"
    ]
    assert issue in tour.news([step], {}, [], {})[0]  # the defect is gone
    assert tour.news(["main"], {}, [], {}) == []  # the step of the defect was not done
    assert "KeyError" in tour.news(["main"], {"main": "Traceback\nKeyError: 'x'"}, [], {})[0]
    vna = ("run_cable", "warning", "Project | not calibrated [MEAS-003]")
    assert tour.news(["run_cable"], {}, [vna], {}) == []
    for box in (("run_cable", "critical", vna[2]), ("run_cable", "warning", "[TRN-003]"),
                ("run_bode", "warning", vna[2])):  # fmt: skip
        assert len(tour.news([box[0]], {}, [box], {})) == 1
    assert "FOO" in tour.news([], {}, [], {"PSU1": ["FOO 1"]})[0]
    faint = [f"run_tab0: QTableWidget '{text}': contrast 1.06" for text in (1, 2)]
    (told,) = tour.news([], {}, [], {}, faint)  # one line for each picture
    assert "run_tab0" in told and "1 more" in told


TOUR = {  # the parts of the tour that run together, with the windows they show at least
    "main,remote,tools,files": 30,
    "editors": 30,
    "wiring": 14,
    "runs,results": 80,
}


def test_every_part_of_the_tour_is_run():
    assert {part for parts in TOUR for part in parts.split(",")} == set(tour.PARTS)


@needs_library
@pytest.mark.gui
@pytest.mark.parametrize(
    "parts", [pytest.param(p, marks=pytest.mark.campaign if "runs" in p else []) for p in TOUR]
)
def test_the_tour_of_the_windows(parts, tmp_path):
    """The program itself, on simulated instruments, in its own process."""
    pytest.importorskip("PyQt6")
    done = subprocess.run(
        [sys.executable, f"{REPO}/scripts/simulated_screenshots.py", str(tmp_path / "out"),
         "--parts", parts, "--scale", "1", "--no-pictures"],
        capture_output=True, text=True, timeout=300,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout + done.stderr
    windows = int(re.search(r"^(\d+) windows", done.stdout, re.M).group(1))
    assert windows >= TOUR[parts], done.stdout


@needs_library
@pytest.mark.gui
def test_the_tour_saves_its_pictures(tmp_path):
    pytest.importorskip("PyQt6")
    done = subprocess.run(
        [sys.executable, f"{REPO}/scripts/simulated_screenshots.py", str(tmp_path / "out"),
         "--parts", "wiring", "--only", "ripple", "--scale", "1"],
        capture_output=True, text=True, timeout=100,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout + done.stderr
    assert len(list((tmp_path / "out").glob("*.png"))) == 1
