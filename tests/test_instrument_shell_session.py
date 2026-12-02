# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""scripts/instrument_shell.py driven in the test process (the subprocess test of
test_scripts_cli.py does not count for coverage): the menus, the calls with and without a write
confirmation, the waveform commands, the settings of an oscilloscope file and the serial tools,
on the simulated instrument and with the serial helpers replaced."""

from __future__ import annotations

import importlib.util
import json
import os
import sys

import pytest

from ola import tester
from ola.library import Library
from tests.conftest import LIBRARY_PATH, REPO

needs_library = pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available")


@pytest.fixture(scope="module")
def shell_module():
    path = os.path.join(REPO, "scripts", "instrument_shell.py")
    spec = importlib.util.spec_from_file_location("instrument_shell_session", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def library():
    return Library.load(LIBRARY_PATH)


class Console:
    """The input of the shell from a list of lines (then end of file) and its output kept."""

    def __init__(self, lines=()):
        self.lines = list(lines)
        self.out = []

    def ask(self, prompt=""):
        if not self.lines:
            raise EOFError
        return self.lines.pop(0)

    def say(self, text=""):
        self.out.append(str(text))

    @property
    def text(self):
        return "\n".join(self.out)


def raises(error):
    """A function body that raises (for a lambda)."""
    raise error


def menu(items, wanted):
    return str([key for key, *_ in items].index(wanted) + 1)


def connected(shell_module, library, category="power_supplies_series", lines=()):
    model = tester.models_of(library, category)[0][0]
    console = Console(
        [
            menu(tester.categories(library), category),
            menu(tester.models_of(library, category), model),
            "1",  # the simulated instrument, the only interface of a simulated session
            "",  # what it answers to every query: the default, 1
            *lines,
        ]
    )
    shell = shell_module.Shell(library, console.ask, console.say, simulate=True, source="lib.json")
    assert shell.select_and_connect()
    return shell, console, model


# ----- the menus -------------------------------------------------------------------------------
@needs_library
def test_a_menu_repeats_until_the_choice_is_valid_and_q_quits(shell_module, library):
    console = Console(["x", "9", "0", "2"])
    shell = shell_module.Shell(library, console.ask, console.say)
    assert shell.choose("Pick:", [("a", "A"), ("b", "B")]) == "b"
    assert console.text.count("not a valid choice") == 3
    quitter = shell_module.Shell(library, Console(["Q"]).ask, console.say)
    assert quitter.choose("x", [("a", "A")]) is None


@needs_library
def test_quitting_in_the_menus_ends_the_session_without_a_connection(shell_module, library):
    shell = shell_module.Shell(library, Console(["q"]).ask, Console().say)
    assert shell.select_and_connect() is False
    category = tester.categories(library)[0][0]
    answers = Console([menu(tester.categories(library), category), "q"])
    second = shell_module.Shell(library, answers.ask, Console().say)
    assert second.select_and_connect() is False


@needs_library
def test_the_library_is_described(shell_module, library):
    console = Console()
    shell_module.Shell(library, console.ask, console.say, source="lib.json").describe_library()
    assert "lib.json" in console.text and "categories" in console.text and "models" in console.text


# ----- the calls -------------------------------------------------------------------------------
@needs_library
def test_a_read_call_shows_its_commands_and_its_result(shell_module, library):
    shell, console, _model = connected(shell_module, library)
    shell.run_call("identification_query", [])
    assert "commands:" in console.text and "result:" in console.text


@needs_library
def test_a_write_call_asks_before_sending(shell_module, library):
    shell, console, _model = connected(shell_module, library, lines=["n", "y"])
    shell.run_call("set_voltage", ["channel_number=1", "value=1.5"])
    assert "not sent" in console.text and "done" not in console.text
    shell.run_call("set_voltage", ["channel_number=1", "value=1.5"])
    assert console.text.rstrip().endswith("done")


@needs_library
def test_a_call_without_its_arguments_asks_for_them_and_a_plan_sends_nothing(shell_module, library):
    shell, console, _model = connected(shell_module, library, lines=["1", "2.5"])
    shell.run_call("set_voltage", [], dry=True)  # asks channel_number and value
    assert "commands:" in console.text and "2.5" in console.text
    shell.run_call("no_such_call", [])
    assert console.text.count("commands:") == 2  # the identification at connection, and this plan
    assert "CALL-001" in console.text  # the unknown call failed in the planner


@needs_library
def test_repl_runs_the_commands_and_answers_the_unknown_ones(shell_module, library):
    shell, console, model = connected(
        shell_module, library,
        lines=["", "help", "calls", "missing", "plan set_voltage channel_number=1 value=2",
               "readback identification_query", "identification_query", "test", "test writes all",
               "y", "y", "y", "y", "y", "y", "y", "y", "y", "y",
               "set_volage", "zzzz", "stats", "save x.csv", "raw", "call", "quit"],
    )  # fmt: skip
    shell.repl()
    text = console.text
    assert "Type 'help'" in text and "[M]" in text and "commands:" in text
    assert "ok," in text and "failed" in text and "skipped" in text and "ok," in text
    assert "unknown command" in text and "Did you mean" in text  # set_volage ~ set_voltage
    assert "no waveform" in text and "nothing to save" in text
    assert model in shell.model_id


@needs_library
def test_the_help_and_the_call_names_are_offered_for_completion(shell_module, library):
    shell, _console, _model = connected(shell_module, library)
    words = shell.completion_words()
    assert "help" in words and "identification_query" in words
    bare = shell_module.Shell(library, Console().ask, Console().say)
    assert bare.completion_words() == shell_module.COMMANDS
    bare.model_id = "NO_SUCH_MODEL"
    assert bare.completion_words() == shell_module.COMMANDS  # completion never breaks the shell


@needs_library
def test_a_number_is_asked_again_until_it_is_valid(shell_module, library):
    console = Console(["abc", ""])
    shell = shell_module.Shell(library, console.ask, console.say)
    assert shell.ask_number("count", 5) == 5 and "not a valid value" in console.text
    assert shell_module.Shell(library, Console(["2.5"]).ask, console.say).ask_number(
        "x", 1.0, parse=float
    ) == 2.5


# ----- waveforms -------------------------------------------------------------------------------
WAVE = {"time": [0.0, 1.0, 2.0, 3.0], "voltage": [0.0, 1.0, 0.0, -1.0]}


@needs_library
def test_a_waveform_is_summarised_and_saved_as_csv(shell_module, library, tmp_path):
    shell, console, _model = connected(shell_module, library)
    shell.last_result = WAVE
    shell.stats()
    assert "4 points" in console.text and "pk-pk 2 V" in console.text
    target = tmp_path / "wave.csv"
    shell.save(str(target), step=2)
    lines = target.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "time_s,voltage_V" and len(lines) == 3  # every second point
    assert "saved 2 points" in console.text


@needs_library
def test_the_whole_memory_of_a_channel_is_read_or_the_error_is_shown(shell_module, library):
    shell, console, _model = connected(shell_module, library)

    class Handle:
        def read_waveform_full(self, channel, bits=8):
            assert (channel, bits) == (2, 16)
            return WAVE

    shell.handle = Handle()
    shell.fullwave(["2", "bits=16"])
    assert shell.last_result == WAVE and "result:" in console.text
    shell.fullwave(["x"])  # not a channel
    shell.fullwave(["1", "bits"])  # not name=value
    assert "invalid literal" in console.text and "length 1" in console.text


# ----- oscilloscope settings -------------------------------------------------------------------
@needs_library
def test_the_settings_of_a_was_file_are_planned_and_sent_after_a_confirmation(
    shell_module, library, tmp_path
):
    category = "oscilloscopes_series"
    shell, console, _model = connected(shell_module, library, category, lines=["n", "y"])
    was = tmp_path / "scope.was"
    was.write_text(json.dumps({
        "oscilloscope": {"channels": [{"name": "CH1", "enabled": True, "scale": 1.0}]},
    }), encoding="utf-8")  # fmt: skip
    shell.apply_was(str(tmp_path / "missing.was"))
    assert "cannot read" in console.text
    shell.apply_was(str(was), dry=True)
    assert "calls from" in console.text
    shell.apply_was(str(was))  # answers n
    assert "not sent" in console.text
    shell.apply_was(str(was))  # answers y
    assert "ok " in console.text or "FAIL" in console.text


# ----- the serial tools ------------------------------------------------------------------------
class Connection:
    def __init__(self, peer="ASRL3::INSTR", answer="OK", fail=None):
        self.peer, self.answer, self.fail, self.closed, self.sent = peer, answer, fail, False, []

    def send(self, text):
        if self.fail:
            raise OSError(self.fail)
        self.sent.append(text)

    def read_line(self, timeout):
        return self.answer

    def close(self):
        self.closed = True


@needs_library
def test_raw_text_is_sent_as_typed_and_a_closed_connection_says_what_to_do(shell_module, library):
    shell, console, _model = connected(shell_module, library)
    shell.connection = Connection(answer="Hello")
    shell.raw("*IDN?")
    assert shell.connection.sent == ["*IDN?"] and "'Hello'" in console.text
    shell.connection = Connection(fail="port closed")
    shell.raw("x")
    assert "no answer" in console.text and "reconnect" in console.text


@needs_library
def test_reconnect_opens_the_connection_again_or_reports_why_not(
    shell_module, library, monkeypatch
):
    shell, console, model = connected(shell_module, library)
    shell.address = "ASRL3::INSTR"
    old = Connection()
    shell.connection = old
    monkeypatch.setattr(tester, "open_visa", lambda *a, **k: raises(OSError("busy")))
    shell.reconnect()
    assert old.closed and "cannot connect: OSError: busy" in console.text
    new = Connection()
    monkeypatch.setattr(tester, "open_visa", lambda *a, **k: new)
    monkeypatch.setattr(tester, "make_handle", lambda *a, **k: shell.handle)
    shell.reconnect()
    assert shell.connection is new and "reconnected" in console.text


@needs_library
def test_the_loopback_test_reports_a_good_or_a_bad_adapter(shell_module, library, monkeypatch):
    shell, console, _model = connected(shell_module, library)
    shell.address = "ASRL/dev/ttyUSB0::INSTR"
    shell.connection = Connection()
    monkeypatch.setattr(tester, "serial_port_from_address", lambda address: "/dev/ttyUSB0")
    monkeypatch.setattr(tester, "loopback_serial", lambda port: "hello")
    shell.loopback()
    assert "OK: 'hello' came back" in console.text and shell.connection.closed
    monkeypatch.setattr(tester, "loopback_serial", lambda port: "")
    shell.loopback()
    assert "NOT OK" in console.text
    monkeypatch.setattr(tester, "loopback_serial", lambda port: raises(OSError("denied")))
    shell.loopback()
    assert "cannot open /dev/ttyUSB0" in console.text


@needs_library
def test_the_probe_finds_the_serial_settings_or_lists_what_to_check(
    shell_module, library, monkeypatch
):
    shell, console, _model = connected(shell_module, library)
    shell.address = "ASRL/dev/ttyUSB0::INSTR"
    shell.connection = Connection()
    monkeypatch.setattr(tester, "serial_port_from_address", lambda address: "/dev/ttyUSB0")

    class Hit:
        answer, baud, flow_control, parity = "HP3478A", 9600, "xon_xoff", "E"

    monkeypatch.setattr(tester, "probe_serial", lambda port, parities, progress: [Hit()])
    shell.probe(every_parity=True)
    assert shell.serial_override == {"baud": 9600, "flow_control": "xon_xoff", "parity": "E",
                                     "data_bits": 7}  # fmt: skip
    assert "ANSWER: 'HP3478A'" in console.text
    monkeypatch.setattr(tester, "probe_serial", lambda port, parities, progress: [])
    shell.probe()
    assert "NO answer" in console.text
    monkeypatch.setattr(
        tester, "probe_serial", lambda port, parities, progress: raises(OSError("busy"))
    )
    shell.probe()
    assert "busy" in console.text


@needs_library
def test_main_refuses_a_missing_library_and_runs_a_session(
    shell_module, library, monkeypatch, tmp_path
):
    monkeypatch.setattr(sys, "argv", ["instrument_shell.py", "--library", str(tmp_path / "x.json")])
    with pytest.raises(SystemExit, match="library not found"):
        shell_module.main()
    ran = []
    monkeypatch.setattr(shell_module, "setup_line_editing", lambda words: ran.append("editing"))
    monkeypatch.setattr(shell_module.Shell, "run", lambda self: ran.append("run"))
    monkeypatch.setattr(sys, "argv", ["instrument_shell.py", "--library", LIBRARY_PATH, "--sim"])
    shell_module.main()
    assert ran == ["editing", "run"]
