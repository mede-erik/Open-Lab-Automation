# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The file commands of the main window: add a file or an existing one, delete a file from the
project (and from the disk when asked). Boxes are recorded with their error code, not shown."""

import json
import os
import shutil
from pathlib import Path

import pytest

from tests.conftest import REPO

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
QtCore = pytest.importorskip("PyQt6.QtCore")
pytest.importorskip("pytestqt")

EXAMPLE = Path(REPO) / "examples" / "test-dcdc-project"
LANG = Path(REPO) / "frontend" / "lang" / "modules"
YES, NO, DISCARD = "prj_remove_keep", "prj_cancel", "prj_remove_delete"
pytestmark = pytest.mark.gui


@pytest.fixture
def problems(monkeypatch, tmp_path):
    """Temporary settings; every message box is recorded: ``("problem", code)`` for the ones with
    an error code, ``("information", ...)`` for the others."""
    folder = tmp_path / "home"
    folder.mkdir()
    for var in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(var, str(folder))
    for fmt in (QtCore.QSettings.Format.NativeFormat, QtCore.QSettings.Format.IniFormat):
        QtCore.QSettings.setPath(fmt, QtCore.QSettings.Scope.UserScope, str(folder / "settings"))
    QtCore.QSettings("LabAutomation", "App").clear()
    seen = []
    from frontend.ui import main_window as module

    monkeypatch.setattr(
        module, "show_problem",
        lambda parent, title, text, code=None, exception=None, level="warning": seen.append(
            ("problem", code)
        ),
    )
    box = QtWidgets.QMessageBox
    monkeypatch.setattr(
        box, "information", staticmethod(lambda *a, **k: seen.append(("information", a[2])) or 0)
    )
    for kind in ("critical", "warning"):
        monkeypatch.setattr(box, kind, staticmethod(lambda *a, **k: 0))
    return seen


@pytest.fixture
def window(qtbot, problems):
    from frontend.ui.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    yield window
    timer = getattr(getattr(window, "remote_tab", None), "measurement_timer", None)
    if timer is not None:
        timer.stop()


@pytest.fixture
def project(window, tmp_path):
    folder = tmp_path / "p"
    shutil.copytree(EXAMPLE, folder)
    window._open_project_path(str(folder / "Test DC-DC Converter.json"))
    return folder


def listed(window):
    widget = window.project_files_list
    return [widget.item(i).text() for i in range(widget.count())]


def item(window, name):
    widget = window.project_files_list
    return next(widget.item(i) for i in range(widget.count()) if widget.item(i).text() == name)


def answer(monkeypatch, key):
    """Press the button of the next box that has the text of ``key`` (as the user reads it).
    Returns what the box said: the text, the buttons, the one of the Enter key."""
    texts = json.loads((LANG / "project" / "en.json").read_text(encoding="utf-8"))
    seen = {}

    def show(box):
        seen.update(text=box.text(), buttons=[b.text() for b in box.buttons()],
                    enter=box.defaultButton().text())  # fmt: skip
        next(b for b in box.buttons() if b.text() == texts[key]).click()
        return 0

    monkeypatch.setattr(QtWidgets.QMessageBox, "exec", show)
    return seen


def add_dialog(monkeypatch, kind, name, accept=True):
    from frontend.ui import main_window as module

    class Choice(module.AddFileDialog):
        def exec(self):
            self.type_combo.setCurrentIndex(self.type_combo.findData(kind))
            self.name_edit.setText(name)
            return (
                QtWidgets.QDialog.DialogCode.Accepted
                if accept
                else QtWidgets.QDialog.DialogCode.Rejected
            )

    monkeypatch.setattr(module, "AddFileDialog", Choice)


# ----- adding a file ---------------------------------------------------------------------------
def test_adding_a_file_without_a_project_says_so(window, problems):
    window.add_project_file()
    window.add_existing_file()  # nothing to say: it just does nothing
    assert problems == [("problem", "PROJ-009")]


def test_a_new_scope_settings_file_is_created_listed_and_not_overwritten(
    window, project, problems, monkeypatch
):
    add_dialog(monkeypatch, ".was", "bench")
    window.add_project_file()
    assert (project / "bench.was").is_file() and "bench.was" in listed(window)
    window.add_project_file()  # the same name again
    assert problems == [("problem", "FILE-005")]
    add_dialog(monkeypatch, ".was", "  ")  # no name: nothing happens
    window.add_project_file()
    add_dialog(monkeypatch, ".was", "x", accept=False)  # cancelled
    window.add_project_file()
    assert not (project / "x.was").exists() and problems == [("problem", "FILE-005")]


def test_adding_an_existing_measurement_or_scope_file_copies_it_in(
    window, project, problems, monkeypatch, tmp_path
):
    outside = tmp_path / "outside"
    outside.mkdir()
    source = next(project.glob("*.eff"))
    (outside / "other.eff").write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    (outside / "extra.was").write_text("", encoding="utf-8")
    pick = {}
    monkeypatch.setattr(
        QtWidgets.QFileDialog, "getOpenFileName",
        staticmethod(lambda *a, **k: (str(pick["path"]), "")),
    )  # fmt: skip
    pick["path"] = outside / "extra.was"
    window.add_existing_file()
    assert (project / "extra.was").is_file() and "extra.was" in listed(window)
    pick["path"] = outside / "other.eff"
    window.add_existing_file()
    assert (project / "other.eff").is_file() and "other.eff" in listed(window)
    pick["path"] = ""  # cancelled
    window.add_existing_file()
    assert problems == []


def test_an_existing_file_of_an_unknown_kind_is_refused(
    window, project, problems, monkeypatch, tmp_path
):
    odd = tmp_path / "notes.txt"
    odd.write_text("x", encoding="utf-8")
    monkeypatch.setattr(
        QtWidgets.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(odd), ""))
    )
    window.add_existing_file()
    assert problems == [("problem", "FILE-004")] and not (project / "notes.txt").exists()
    broken = tmp_path / "broken.cbl"
    broken.write_text('{"nothing": 1}', encoding="utf-8")  # the right extension, not a cable file
    monkeypatch.setattr(
        QtWidgets.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(broken), ""))
    )
    window.add_existing_file()
    assert problems[-1] == ("problem", "MEAS-010")


# ----- deleting a file -------------------------------------------------------------------------
def test_deleting_without_a_project_does_nothing(window, problems):
    window.delete_file(QtWidgets.QListWidgetItem("x"))
    assert problems == []


def test_no_keeps_the_file_in_the_project(window, project, monkeypatch):
    answer(monkeypatch, NO)
    window.delete_file(item(window, "osc1.was"))
    assert "osc1.was" in listed(window) and (project / "osc1.was").exists()


def test_the_buttons_of_the_question_say_what_they_do(window, project, monkeypatch):
    seen = answer(monkeypatch, NO)
    window.delete_file(item(window, "osc1.was"))
    assert "osc1.was" in seen["text"]
    assert set(seen["buttons"]) == {"Remove, keep the file", "Remove and delete the file", "Cancel"}
    assert seen["enter"] == "Cancel"


def test_yes_removes_a_scope_file_from_the_project_but_keeps_it_on_disk(
    window, project, problems, monkeypatch
):
    answer(monkeypatch, YES)
    window.delete_file(item(window, "osc1.was"))
    assert "osc1.was" not in listed(window) and (project / "osc1.was").exists()
    assert problems and problems[-1][0] == "information"
    data = json.loads((project / "Test DC-DC Converter.json").read_text(encoding="utf-8"))
    assert "osc1.was" not in json.dumps(data.get("scope_settings", []))


def test_discard_also_deletes_the_file_from_the_disk(window, project, problems, monkeypatch):
    answer(monkeypatch, DISCARD)
    window.delete_file(item(window, "test_instruments.inst"))
    assert "test_instruments.inst" not in listed(window)
    assert not (project / "test_instruments.inst").exists()
    assert problems[-1][0] == "information"


def test_a_file_that_is_already_gone_is_removed_quietly(window, project, problems, monkeypatch):
    (project / "osc1.was").unlink()
    answer(monkeypatch, DISCARD)
    window.delete_file(item(window, "osc1.was"))
    assert "osc1.was" not in listed(window) and problems == []


def test_a_file_that_cannot_be_deleted_is_reported(window, project, problems, monkeypatch):
    def refuse(path):
        raise PermissionError("read-only")

    monkeypatch.setattr(os, "remove", refuse)
    answer(monkeypatch, DISCARD)
    window.delete_file(item(window, "osc1.was"))
    assert ("problem", "FILE-002") in problems and (project / "osc1.was").exists()


def test_a_file_that_is_not_in_the_project_data_is_reported(window, project, problems, monkeypatch):
    stray = QtWidgets.QListWidgetItem("stray.txt")
    answer(monkeypatch, YES)
    window.delete_file(stray)
    assert problems == [("problem", "PROJ-007")]
