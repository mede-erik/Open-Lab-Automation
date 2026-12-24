# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Tests of the project window with the simulated lab (no screen needed, see conftest.py)."""

import glob
import json
import os
import re
import time

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from frontend.core.Translator import Translator  # noqa: E402
from frontend.ui import ProjectWindow as project_module  # noqa: E402
from frontend.ui.ProjectWindow import (  # noqa: E402
    JsonParamsDialog,
    NewMeasurementDialog,
    ProjectWindow,
    demo_project,
)
from ola.demo_lab import DemoHandle, DemoLab  # noqa: E402
from ola.project import Project  # noqa: E402
from ola.registry import default_registry  # noqa: E402

LANG_DIR = os.path.join(
    os.path.dirname(project_module.__file__), "..", "lang", "modules", "project"
)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def pump(app, condition, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture(autouse=True)
def no_real_dialogs(monkeypatch):
    """A message box that nobody answers would block the test for ever: fail instead."""

    def refuse(*args, **kwargs):
        raise AssertionError(f"unexpected message box: {args[1:3]}")

    for name in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(refuse))


@pytest.fixture
def window(app, tmp_path):
    lab = DemoLab()
    w = ProjectWindow(
        demo_project(str(tmp_path)),
        connect=lambda name, cancel=None: DemoHandle(name, lab),
        registry=default_registry(user_dir="/nonexistent"),
    )
    yield w
    for r in w.run_windows:
        r.runner.stop()
        r.runner.join(5)
        r._timer.stop()
        r.model.state = "finished"
        r.close()
    w._timer.stop()
    w.run_windows.clear()
    w.close()


def _catalogs():
    out = {}
    for path in sorted(glob.glob(os.path.join(LANG_DIR, "*.json"))):
        with open(path, encoding="utf-8") as f:
            out[os.path.basename(path)[:-5]] = json.load(f)
    return out


# ---- translations -----------------------------------------------------------------------------
def test_languages_have_the_same_keys_and_placeholders():
    catalogs = _catalogs()
    assert set(catalogs) >= {"en", "it", "fr", "es", "de"}
    for lang, data in catalogs.items():
        assert set(data) == set(catalogs["en"]), lang
        for key, text in data.items():
            assert set(re.findall(r"\{(\w+)\}", text)) == set(
                re.findall(r"\{(\w+)\}", catalogs["en"][key])
            ), (lang, key)


def test_every_key_used_by_the_window_exists():
    source = open(project_module.__file__, encoding="utf-8").read()
    used = set(re.findall(r'"(prj_[a-z_0-9]+)"', source))
    used |= {f"prj_state_{s}" for s in ("finished", "stopped", "failed", "interrupted")}
    assert sorted(used - set(_catalogs()["en"])) == []


# ---- the window -------------------------------------------------------------------------------
def test_lists_the_measurements_of_the_project(window):
    assert window.table.rowCount() == 1
    assert window.table.item(0, 0).text() == "Demo converter"
    assert window.table.item(0, 2).text().endswith(".eff")
    assert window.table.item(0, 3).text() == "OK"
    assert "Demo" in window.header.text()


def test_buttons_follow_the_selection_and_the_state_of_the_file(window):
    window.table.selectRow(0)
    assert window.buttons["prj_run"].isEnabled() and window.buttons["prj_edit"].isEnabled()
    window.session.path(window.session.project.measurements[0]).unlink()
    window._refresh()
    window.table.selectRow(0)
    assert "missing" in window.table.item(0, 3).text()
    assert not window.buttons["prj_run"].isEnabled()
    assert window.buttons["prj_remove"].isEnabled()  # a broken entry can still be removed


def test_start_measurement_opens_the_run_window_and_lists_the_run(app, window):
    window.table.selectRow(0)
    window.run_measurement()
    assert len(window.run_windows) == 1
    run = window.run_windows[0]
    assert pump(app, lambda: run.model.finished)
    assert run.model.state == "finished" and len(run.model.points) == 9
    window._refresh_runs()  # (also done by a timer every second)
    assert window.runs_table.rowCount() == 1
    assert window.runs_table.item(0, 2).text() == "9"
    assert window.export_btn.isEnabled() is False  # nothing selected yet
    window.runs_table.selectRow(0)
    assert window.export_btn.isEnabled()


def test_cannot_start_without_instruments_shows_why(window, monkeypatch):
    window.session.connect = None
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: shown.append(a[2])))
    window.table.selectRow(0)
    window.run_measurement()
    assert shown and "not connected" in shown[0]
    assert not window.run_windows


def test_opening_an_old_format_project_shows_the_reason(app, tmp_path, monkeypatch):
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"project_name": "Old", "eff_files": ["a.eff"]}))
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: shown.append(a[2])))
    w = ProjectWindow(registry=default_registry(user_dir="/nonexistent"))
    try:
        assert not w.open_path(str(old))
        assert shown and "not supported" in shown[0]
        assert w.session is None
    finally:
        w._timer.stop()
        w.close()


def test_without_a_project_nothing_can_be_done(app):
    w = ProjectWindow(registry=default_registry(user_dir="/nonexistent"))
    try:
        assert not w.buttons["prj_new"].isEnabled()
        assert not w.buttons["prj_run"].isEnabled()
        w.new_measurement()  # does nothing, no crash
    finally:
        w._timer.stop()
        w.close()


def test_project_file_stays_in_the_new_format(window):
    window.session.create("efficiency", "Second")
    window._refresh()
    assert window.table.rowCount() == 2
    assert Project.load(window.session.project.path).measurements[1].name == "Second"


# ---- the JSON editor of the types without an editor of their own -------------------------------
def test_json_editor_validates_and_saves(window, monkeypatch):
    ref = window.session.create("time_log", "Log")
    dialog = JsonParamsDialog(window.session, ref, window.tr_)
    dialog.edit.setPlainText("{ not json")
    assert "JSON" in dialog.message.text()
    dialog.edit.setPlainText("[1, 2]")
    assert "object" in dialog.message.text()
    good = {"interval_s": 1, "samples": 3, "reads": [{"instrument": "x", "call": "read_voltage"}]}
    dialog.edit.setPlainText(json.dumps(good))
    # the module judges the content: whatever it says is shown; saving asks if it sees problems
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    )
    dialog.save()
    assert window.session.load(ref).params["samples"] == 3
    # text that is not JSON is never written
    before = window.session.load(ref).params
    dialog2 = JsonParamsDialog(window.session, ref, window.tr_)
    dialog2.edit.setPlainText("{ not json")
    dialog2.save()
    assert window.session.load(ref).params == before


# ---- inside the main window ---------------------------------------------------------------------
def test_the_window_can_be_a_tab_of_the_main_window(app, tmp_path):
    from PyQt6.QtWidgets import QTabWidget

    from frontend.ui.ProjectWindow import not_connected

    tabs = QTabWidget()
    panel = ProjectWindow(
        demo_project(str(tmp_path)),
        connect=not_connected,
        registry=default_registry(user_dir="/nonexistent"),
    )
    try:
        tabs.addTab(panel, panel.tr_.t("prj_tab"))
        tabs.show()
        assert tabs.tabText(0) == "Measurements"
        assert panel.table.rowCount() == 1
    finally:
        panel._timer.stop()
        tabs.close()


def test_not_connected_gives_a_readable_reason_and_sends_nothing(window, monkeypatch):
    from frontend.ui.ProjectWindow import not_connected

    shown = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: shown.append(a[2])))
    window.session.connect = not_connected
    window.table.selectRow(0)
    window.run_measurement()
    assert shown and "cannot reach instrument" in shown[0] and "not available" in shown[0]
    assert not window.run_windows and not window.session.run_dir.exists()


def test_main_window_uses_the_project_tab():
    """main_window.py is not instantiated here (it opens a database); check the wiring."""
    path = os.path.join(os.path.dirname(project_module.__file__), "main_window.py")
    source = open(path, encoding="utf-8").read()
    assert (
        "ProjectWindow(" in source and "connector_factory=lambda session: make_connector(" in source
    )
    assert "Funzionalità in arrivo" not in source


def test_without_the_engine_or_library_the_connector_explains(window, tmp_path):
    """make_connector never raises: with no usable library it gives a function that says why."""
    from frontend.ui.connector_setup import make_connector

    connect = make_connector(window.session, str(tmp_path / "missing_library.json"))
    with pytest.raises(RuntimeError, match="library cannot be used"):
        connect("PSU", None)
    connect = make_connector(window.session, None)
    with pytest.raises(RuntimeError, match="library cannot be used"):
        connect("PSU", None)


def test_the_window_closes_the_connector_of_the_previous_project(app, tmp_path):
    closed = []

    class Connector:
        def __call__(self, name, cancel=None):
            raise RuntimeError("no")

        def close(self):
            closed.append(True)

    w = ProjectWindow(
        demo_project(str(tmp_path / "a")),
        connector_factory=lambda session: Connector(),
        registry=default_registry(user_dir="/nonexistent"),
    )
    try:
        assert isinstance(w.session.connect, Connector)
        w.set_project(demo_project(str(tmp_path / "b")))  # another project: the old one is closed
        assert closed == [True]
    finally:
        w._timer.stop()
        w.close()
    assert closed == [True, True]


def test_the_calibration_button_says_why_it_cannot_open(window, monkeypatch):
    """The demo project has no instrument library behind its connector, so there is nothing to
    calibrate: the user is told, no window opens."""
    seen = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: seen.append(a[2])))
    assert window.buttons["cal_button"].isEnabled()
    window.buttons["cal_button"].click()
    assert len(seen) == 1 and "library" in seen[0]


def test_the_user_decides_when_an_instrument_has_less_than_before(window, monkeypatch):
    """Cancel stops the run before anything starts; Continue goes on and keeps the differences."""
    from PyQt6.QtWidgets import QDialog

    from frontend.ui.CompatibilityDialog import CompatibilityDialog
    from ola.compat import Finding

    found = [Finding("dmm", "NEW", "max_voltage", 100.0, 200.0, "OLD", 39.6)]
    ref = window.session.project.measurements[0]
    window.connector = type("C", (), {"characteristics": staticmethod(lambda name: {})})()
    monkeypatch.setattr(window.session, "compatibility", lambda r, f, a=None: found)
    answers = []

    def fake_exec(self):
        answers.append(self.table.item(0, 3).text())
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(CompatibilityDialog, "exec", fake_exec)
    assert window._check_compatibility(ref) == (False, None)
    assert answers == ["100 V"]
    monkeypatch.setattr(CompatibilityDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    assert window._check_compatibility(ref) == (True, found)
    monkeypatch.setattr(window.session, "compatibility", lambda r, f, a=None: [])
    assert window._check_compatibility(ref) == (True, None)  # nothing to say: no pop-up


def test_a_failing_comparison_never_stops_a_run(window, monkeypatch):
    ref = window.session.project.measurements[0]
    window.connector = type("C", (), {"characteristics": staticmethod(lambda name: {})})()

    def boom(r, f, a=None):
        raise RuntimeError("cannot compare")

    monkeypatch.setattr(window.session, "compatibility", boom)
    assert window._check_compatibility(ref) == (True, None)


def test_a_sweep_the_vna_cannot_do_stops_the_run_and_nothing_can_be_accepted(window, monkeypatch):
    from PyQt6.QtWidgets import QDialog

    from frontend.ui.CompatibilityDialog import CompatibilityDialog
    from ola.compat import Finding

    found = [Finding("vna", "LITE", "frequency_max_hz", 6.3e9, 4.5e9, "OLD", 8e9, True)]
    ref = window.session.project.measurements[0]
    window.connector = type("C", (), {"characteristics": staticmethod(lambda name: {})})()
    monkeypatch.setattr(window.session, "compatibility", lambda r, f, a=None: found)
    seen = []

    def fake_exec(self):
        seen.append((self.blocking, hasattr(self, "continue_button")))
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(CompatibilityDialog, "exec", fake_exec)
    assert window._check_compatibility(ref) == (False, None)
    assert seen == [(True, False)]  # only Close: there is no button that goes on


def test_mapping_instruments_says_when_there_is_nothing_to_map(window, monkeypatch):
    told = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: told.append(a[2])))
    window.map_instruments(quiet=True)  # when a project is opened: silent
    assert told == []
    window.map_instruments()  # from the menu: it says so
    assert told == ["All the instruments the measurements name are in your instrument file."]


def test_a_window_destroyed_before_the_mapping_offer_does_not_fail(app, tmp_path, monkeypatch):
    """Opening a project schedules the offer to use your own instruments; if the window is
    destroyed before it fires, nothing must run on the dead window."""
    import sys

    from PyQt6 import sip

    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: errors.append(args))
    asked = []
    monkeypatch.setattr(
        ProjectWindow, "map_instruments", lambda self, quiet=False: asked.append(quiet)
    )
    w = ProjectWindow(
        demo_project(str(tmp_path)),
        connect=lambda name, cancel=None: DemoHandle(name, DemoLab()),
        registry=default_registry(user_dir="/nonexistent"),
    )
    w._timer.stop()
    sip.delete(w)  # destroyed now, before the event loop runs the timer
    app.processEvents()
    app.processEvents()
    assert errors == [] and asked == []  # the offer never ran: the window was gone first


def test_the_mapping_offer_runs_once_the_window_is_alive(window, app):
    window._mapping_timer.stop()  # (the fixture's window may already have asked)
    asked = []
    window.map_instruments = lambda quiet=False: asked.append(quiet)
    window._mapping_timer.start(0)
    assert pump(app, lambda: asked)
    assert asked == [True]  # quiet: nothing to say when there is nothing to map


def test_a_closed_window_does_not_offer_the_mapping(window, app):
    window.map_instruments = lambda quiet=False: (_ for _ in ()).throw(AssertionError("asked"))
    window.close()
    for _ in range(3):
        app.processEvents()
    assert not window._mapping_timer.isActive()


def test_a_time_log_opens_its_own_editor_with_the_project_instruments(window, monkeypatch):
    from frontend.ui.TimeLogEditorDialog import TimeLogEditorDialog

    ref = window.session.create("time_log", "Log")
    window._refresh()
    window._select(ref.id)
    opened = []
    monkeypatch.setattr(TimeLogEditorDialog, "exec", lambda self: opened.append(self) or 0)
    window.edit_measurement()
    assert len(opened) == 1 and opened[0].path.endswith(ref.file)
    assert set(opened[0].instruments) == set(window._inst_entries())
    assert isinstance(window._library_calls({"model": "no such model"}), list)
    assert window._library_calls({"model": "no such model"}) == []


def test_a_run_can_be_deleted_from_the_list_of_the_runs(app, window, monkeypatch):
    window.table.selectRow(0)
    window.run_measurement()
    run = window.run_windows[0]
    assert pump(app, lambda: run.model.finished)
    window._refresh_runs()
    assert not window.delete_btn.isEnabled()  # nothing selected
    window.runs_table.selectRow(0)
    assert window.delete_btn.isEnabled()
    path = window._selected_run()
    assert path.is_file()
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No)
    )
    window.delete_run()
    assert path.is_file()  # declined
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    )
    window.delete_run()
    assert not path.exists() and window.runs_table.rowCount() == 0


def test_a_failed_run_is_not_kept_unless_the_settings_say_so(app, window, monkeypatch):
    """The measurement of the demo fails when an instrument is missing a call: the run file is
    deleted when it ends (a failed run only fills the history), unless ``keep_failed_runs``."""
    from PyQt6.QtCore import QSettings

    seen = []
    real = window.session.build_runner

    def spy(ref, **kw):
        seen.append(kw.get("keep_failed"))
        return real(ref, **kw)

    monkeypatch.setattr(window.session, "build_runner", spy)
    settings = QSettings("LabAutomation", "App")
    settings.remove("keep_failed_runs")
    window.table.selectRow(0)
    window.run_measurement()
    assert seen == [False]  # the default: failed runs are not kept
    pump(app, lambda: window.run_windows[0].model.finished)
    settings.setValue("keep_failed_runs", True)
    try:
        window.run_measurement()
        assert seen == [False, True]
        pump(app, lambda: window.run_windows[-1].model.finished)
    finally:
        settings.remove("keep_failed_runs")


# ---- the export of a run ------------------------------------------------------------------------
@pytest.mark.parametrize("tables,pick,expected", [
    (["points", "samples"], None, "points"),  # the main table: nothing is asked
    (["daq"], None, "daq"),
    (["daq", "load", "waves"], "load", "load"),
    (["daq", "load"], "", None),  # the user gives up
])  # fmt: skip
def test_the_export_of_a_run_takes_its_table(
    window, tmp_path, monkeypatch, tables, pick, expected
):
    path = tmp_path / "log_20260101.jsonl"
    lines = [{"kind": "run"}] + [
        {"kind": "point", "table": t, "index": 0, "elapsed_s": 0, "values": {f"of_{t}": 1}}
        for t in tables
    ]
    path.write_text("\n".join(json.dumps(line) for line in lines))
    asked, proposed = [], []

    def choose(_parent, _title, _label, names, _current, _editable):
        asked.append(names)
        return pick, bool(pick)

    def save(_parent, _title, name, _filter):
        proposed.append(name)
        return str(tmp_path / "out.csv"), ""

    monkeypatch.setattr(project_module.QInputDialog, "getItem", staticmethod(choose))
    monkeypatch.setattr(project_module.QFileDialog, "getSaveFileName", staticmethod(save))
    monkeypatch.setattr(project_module.QMessageBox, "information", staticmethod(lambda *a: None))
    monkeypatch.setattr(window, "_selected_run", lambda: path)
    window.export_run()
    assert asked == ([] if pick is None else [["daq", "load"]])
    if expected is None:
        assert proposed == [] and not (tmp_path / "out.csv").exists()
        return
    assert (tmp_path / "out.csv").read_text().splitlines()[0] == f"index,elapsed_s,of_{expected}"
    name = "log_20260101.csv" if expected == "points" else f"log_20260101_{expected}.csv"
    assert proposed == [str(tmp_path / name)]


def test_the_list_of_the_runs_counts_the_rows_of_a_time_log():
    from ola.runs import row_count

    tables = {"daq": [1, 2], "load": [3], "waves": [4, 5]}
    assert row_count({"points": [], "tables": tables}) == 3
    assert row_count({"points": [1], "tables": tables}) == 1


def test_the_types_of_measurement_are_in_the_language_of_the_program(app, tmp_path):
    w = ProjectWindow(demo_project(str(tmp_path)), translator=Translator(default_lang="it"))
    try:
        kinds = [w.table.item(row, 1).text() for row in range(w.table.rowCount())]
        assert "Efficienza" in kinds and "Efficiency" not in kinds
        dialog = NewMeasurementDialog(w.session.module_types(), w.tr_, w)
        shown = [dialog.type_box.itemText(i) for i in range(dialog.type_box.count())]
        assert "Filtro  (.flt)" in shown and "Diagramma di Bode  (.bod)" in shown
        dialog.type_box.setCurrentIndex(shown.index("Filtro  (.flt)"))
        assert dialog.chosen() == ("filter", "Filtro")
        assert dialog.description.text().startswith("La risposta in frequenza di un filtro")
    finally:
        w._timer.stop()
        w._mapping_timer.stop()
        w.close()
