# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The guided calibration of scripts/instrument_shell.py beyond the path that
test_vna_calibration_flow.py walks: restoring a saved calibration, a model that is not an analyzer,
wrong answers, giving up, a measurement that fails and is tried again, the kit read from a file or
typed with its losses (and saved), the electronic calibration unit and a project file that cannot be
updated."""

from __future__ import annotations

import importlib.util
import os

import pytest

from ola import tester
from ola import vna_calibration_flow as flow
from ola.call_errors import StepFailedError
from ola.library import Library
from ola.sim import SimTransport
from ola.tester import make_handle
from tests.conftest import LIBRARY_PATH, REPO
from tests.litevna_sim import SimLiteVna

needs_library = pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available")
SWEEP = {"start": 1e6, "stop": 2e6, "points": 21}
LITE = "VNA_Zenko_LiteVNA67"


@pytest.fixture(autouse=True)
def in_a_temporary_folder(tmp_path, monkeypatch):
    """A calibration without a project is saved in the current folder: not in the repository."""
    monkeypatch.chdir(tmp_path)


@pytest.fixture(scope="module")
def shell_module():
    path = os.path.join(REPO, "scripts", "instrument_shell.py")
    spec = importlib.util.spec_from_file_location("instrument_shell_calibration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def library():
    return Library.load(LIBRARY_PATH)


class Console:
    """What the operator types (a list, or a function of the question) and what the shell says."""

    def __init__(self, answers=(), reply=None):
        self.answers, self.reply, self.out, self.asked = list(answers), reply, [], []

    def ask(self, question=""):
        self.asked.append(question)
        if self.reply is not None:
            self.reply(question)  # the operator connects what the question says
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)

    def say(self, text=""):
        self.out.append(str(text))

    @property
    def text(self):
        return "\n".join(self.out)


def lite_shell(shell_module, library, console, sim=None):
    sim = sim or SimLiteVna()
    sim.e00, sim.e11, sim.t = 0j, 0j, 1 + 0j
    shell = shell_module.Shell(library, console.ask, console.say)
    shell.model_id = LITE
    shell.handle = make_handle(library, LITE, sim, "vna")
    return shell, sim


def connect_standard(sim):
    def reply(question):
        for standard, gamma in (("OPEN", 1), ("SHORT", -1), ("50 ohm LOAD", 0)):
            if standard in question:
                sim.connect(gamma)

    return reply


# ----- the ways out ----------------------------------------------------------------------------
@needs_library
def test_a_model_that_is_not_an_analyzer_has_no_calibration(shell_module, library):
    console = Console()
    psu = tester.models_of(library, "power_supplies_series")[0][0]
    shell = shell_module.Shell(library, console.ask, console.say)
    shell.model_id = psu
    shell.handle = make_handle(library, psu, tester.open_simulated("1"), psu)
    shell.calibrate([])
    assert "not a network analyzer" in console.text


@needs_library
def test_a_saved_calibration_is_restored_or_the_error_is_shown(shell_module, library, tmp_path):
    console = Console()
    shell, sim = lite_shell(shell_module, library, console)
    session = flow.CalibrationSession(shell.handle, "ONE_PORT", 1, None, SWEEP)
    session.start()
    for step, gamma in zip(session.steps, (1, -1, 0)):
        sim.connect(gamma)
        session.measure(step)
    session.finish()
    path = flow.save_record(session.record("vna", LITE), tmp_path)
    shell.calibrate(["restore", str(path)])
    assert "calibration restored" in console.text
    shell.calibrate(["restore", str(tmp_path / "nothing.json")])
    assert console.text.count("calibration restored") == 1 and len(console.out) >= 2


@needs_library
def test_a_wrong_kind_or_kit_choice_stops_the_calibration(shell_module, library):
    console = Console(["9"])  # no such kind
    shell, _sim = lite_shell(shell_module, library, console)
    shell.calibrate([])
    assert "not a valid choice" in console.text
    console = Console(["1", "", "1M", "2M", "21", "7"])  # kind, port, sweep, a kit that is not
    shell, _sim = lite_shell(shell_module, library, console)
    shell.calibrate([])
    assert "not a valid choice" in console.text and "calibration done" not in console.text


@needs_library
def test_q_at_a_standard_cancels_and_clears_the_instrument(shell_module, library):
    answers = ["1", "", "1M", "2M", "21", "1", "q"]  # ideal kit, then q at the first standard
    console = Console(answers)
    shell, _sim = lite_shell(shell_module, library, console)
    cleared = []
    original = shell.handle.call

    def call(name, **kwargs):
        cleared.append(name)
        return original(name, **kwargs)

    shell.handle.call = call
    shell.calibrate([])
    assert "calibration cancelled" in console.text and "calibration_clear" in cleared


@needs_library
def test_a_failed_measurement_can_be_tried_again_or_given_up(shell_module, library, monkeypatch):
    original = flow.CalibrationSession.measure
    failures = []

    def flaky(self, step):
        if not failures:
            failures.append(step)
            raise StepFailedError("calibration_measure", 0, OSError("no sweep"))
        return original(self, step)

    monkeypatch.setattr(flow.CalibrationSession, "measure", flaky)
    # kind, port, sweep, ideal kit; Enter (fails), Enter again at the retry question, then the
    # three standards
    sim = SimLiteVna()
    console = Console(["1", "", "1M", "2M", "21", "1", "", "", "", "", ""], connect_standard(sim))
    shell, _ = lite_shell(shell_module, library, console, sim)
    shell.calibrate([])
    assert "no sweep" in console.text and "calibration done" in console.text
    failures.clear()
    console = Console(["1", "", "1M", "2M", "21", "1", "", "n"], connect_standard(SimLiteVna()))
    shell, _ = lite_shell(shell_module, library, console)
    shell.calibrate([])
    assert "no sweep" in console.text and "calibration done" not in console.text


# ----- the kit ---------------------------------------------------------------------------------
@needs_library
def test_the_kit_is_read_from_a_file_and_a_bad_file_stops(shell_module, library, tmp_path):
    kit_file = tmp_path / "kit.json"
    flow.save_kit(kit_file, {"open_c0": 40.0})
    console = Console(["2", str(kit_file)])
    shell = shell_module.Shell(library, console.ask, console.say)
    assert shell.ask_kit(flow) == {"open_c0": 40.0}
    bad = Console(["2", str(tmp_path / "missing.json")])
    shell = shell_module.Shell(library, bad.ask, bad.say)
    assert shell.ask_kit(flow) is False and len(bad.out) > 4  # the reason is shown
    # and a whole calibration with the kit of a file ends the same way when the file is bad
    whole = Console(["1", "", "1M", "2M", "21", "2", str(tmp_path / "missing.json")])
    shell, _ = lite_shell(shell_module, library, whole)
    shell.calibrate([])
    assert "calibration done" not in whole.text


@needs_library
def test_the_typed_kit_with_losses_is_saved_to_a_file(shell_module, library, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    kit_path = tmp_path / "mine.json"
    basic = len(flow.KIT_BASIC)
    advanced = len(flow.KIT_ADVANCED)
    values = ["50"] + [""] * (basic - 1) + ["75"] + [""] * (advanced - 1)  # C0 and one more
    console = Console(["3", "y", *values, str(kit_path)])
    shell = shell_module.Shell(library, console.ask, console.say)
    kit = shell.ask_kit(flow)
    assert kit["open_c0"] == 50.0 and len(kit) == 2 and kit_path.is_file()
    assert flow.load_kit(kit_path) == kit and "kit saved" in console.text
    ideal = shell_module.Shell(library, Console(["3", "n", *[""] * basic, ""]).ask, console.say)
    assert ideal.ask_kit(flow) is None  # every value left at 0: ideal standards
    assert shell_module.Shell(library, Console(["1"]).ask, console.say).ask_kit(flow) is None
    assert shell_module.Shell(library, Console(["8"]).ask, console.say).ask_kit(flow) is False


# ----- an SCPI analyzer and the project file ---------------------------------------------------
@needs_library
def test_an_electronic_unit_on_an_scpi_analyzer_keeps_the_calibration_inside(
    shell_module, library, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    model = "VNA_Siglent_SNA5002A"
    kinds = flow.supported_kinds(library, model)
    ecal = flow.ecal_kinds(library, model)
    if not ecal:
        pytest.skip("this analyzer has no electronic calibration in the library")
    number = str(kinds.index(ecal[0]) + 1)
    sim = SimTransport(lambda cmd: "1" if cmd == "*OPC?" else None)
    console = Console([number, "1", "2" if flow.needs_second_port(ecal[0]) else "", "1M", "2M",
                       "21", "y", *[""] * 8])  # fmt: skip
    # the second port is asked only for the kinds that need it: the list is long enough for both
    shell = shell_module.Shell(library, console.ask, console.say)
    shell.model_id = model
    shell.handle = make_handle(library, model, sim, "vna")
    shell.calibrate([])
    assert "calibration done" in console.text
    assert "keeps the calibration" in console.text  # no data kept by the program


@needs_library
def test_a_project_file_that_cannot_be_updated_is_reported(shell_module, library, tmp_path):
    sim = SimLiteVna()
    project = tmp_path / "p.json"
    project.write_text("not json", encoding="utf-8")  # cannot take the list of calibrations
    console = Console(["1", "", "1M", "2M", "21", "1", "", "", ""], connect_standard(sim))
    shell, _ = lite_shell(shell_module, library, console, sim)
    shell.calibrate([str(project)])
    assert "calibration done" in console.text and "the project file was not updated" in console.text
    assert (tmp_path / "calibrations").is_dir()
