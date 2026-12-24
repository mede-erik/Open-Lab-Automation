# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The tools and menus of the main window: the themes, the about box, the settings window, the
registries (cables and devices, DUTs, kits of resistors), the editors opened from the file list, the
upgrade questions of an old project and the context menu of the file list with the oscilloscope
settings. Dialogs that would block are replaced; boxes are recorded with their error code."""

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.conftest import REPO

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
QtCore = pytest.importorskip("PyQt6.QtCore")
pytest.importorskip("pytestqt")

EXAMPLE = Path(REPO) / "examples" / "test-dcdc-project"
pytestmark = pytest.mark.gui


@pytest.fixture
def seen(monkeypatch, tmp_path):
    """Temporary settings and registries; every box recorded: ``("problem", code)``."""
    folder = tmp_path / "home"
    folder.mkdir()
    for var in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(var, str(folder))
    for fmt in (QtCore.QSettings.Format.NativeFormat, QtCore.QSettings.Format.IniFormat):
        QtCore.QSettings.setPath(fmt, QtCore.QSettings.Scope.UserScope, str(folder / "settings"))
    QtCore.QSettings("LabAutomation", "App").clear()
    from frontend.ui import main_window as module

    boxes = []
    monkeypatch.setattr(
        module, "show_problem",
        lambda parent, title, text, code=None, exception=None, level="warning": boxes.append(
            ("problem", code)
        ),
    )
    box = QtWidgets.QMessageBox
    monkeypatch.setattr(
        box, "information", staticmethod(lambda *a, **k: boxes.append(("information", a[2])) or 0)
    )
    for kind in ("critical", "warning"):
        monkeypatch.setattr(box, kind, staticmethod(lambda *a, **k: 0))
    return boxes


@pytest.fixture
def window(qtbot, seen):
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


def item(window, name):
    widget = window.project_files_list
    return next(widget.item(i) for i in range(widget.count()) if widget.item(i).text() == name)


def listed(window):
    widget = window.project_files_list
    return [widget.item(i).text() for i in range(widget.count())]


# ----- about, settings, themes -----------------------------------------------------------------
def test_the_about_box_shows_name_version_and_repository(window, monkeypatch):
    shown = []
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "exec", lambda self: shown.append(self.text()) or 0
    )
    window.appinfo = {"app_name": "OLA", "version": "9.9", "author": "Me", "repository": "http://r"}
    window.show_software_info()
    assert "OLA" in shown[0] and "9.9" in shown[0] and "http://r" in shown[0]
    assert window.translator.t("about_repository") in shown[0]
    window.appinfo = {"app_name": "OLA", "version": "1", "author": "x"}
    window.show_software_info()
    assert window.translator.t("about_repository") not in shown[1]


def test_the_settings_window_is_made_once_and_shown_again(window, monkeypatch):
    from frontend.ui import main_window as module

    made = []

    class Fake:
        def __init__(self, *args):
            made.append(args)
            self.shown = 0

        def show(self):
            self.shown += 1

    monkeypatch.setattr(module, "SettingsDialog", Fake)
    window.settings_dialog = None
    window.open_settings()
    window.open_settings()
    assert len(made) == 1 and window.settings_dialog.shown == 2


@pytest.mark.parametrize("theme, dark", [("dark", True), ("light", False), ("surprise", True)])
def test_a_theme_is_applied_and_remembered(window, theme, dark):
    window.apply_theme(theme)
    app = QtWidgets.QApplication.instance()
    assert app.styleSheet()  # of the application: the windows with no parent have it too
    assert app.property("ola_dark_theme") is dark
    assert QtCore.QSettings("LabAutomation", "App").value("theme") == theme


def test_the_system_theme_follows_the_color_scheme(window, monkeypatch):
    from PyQt6.QtGui import QGuiApplication

    for scheme, dark in ((QtCore.Qt.ColorScheme.Dark, True), (QtCore.Qt.ColorScheme.Light, False)):
        monkeypatch.setattr(
            type(QGuiApplication.styleHints()), "colorScheme", lambda self, s=scheme: s
        )
        window.apply_theme("system")
        assert QtWidgets.QApplication.instance().property("ola_dark_theme") is dark


def test_a_missing_or_unreadable_theme_file_leaves_no_style(window):
    window.apply_theme("dark")
    window.load_theme_file("no_such_theme.qss")
    app = QtWidgets.QApplication.instance()
    assert app.styleSheet() == ""
    assert app.property("ola_dark_theme") is None  # the palette of the system decides


# ----- the registries and tools ----------------------------------------------------------------
def test_the_registry_tools_open_their_windows(window, seen):
    window.open_assets_tool()
    window.open_duts_tool()
    window.open_resistor_kits_tool()
    for name in ("_assets_tool", "_duts_tool", "_resistors_tool"):
        assert getattr(window, name).isVisible(), name
        getattr(window, name).close()
    assert seen == []


def test_a_damaged_registry_is_reported_with_its_code(window, seen, monkeypatch):
    window.assets = None
    window.duts = None
    window.open_assets_tool()
    window.open_duts_tool()
    assert seen == [("problem", "AST-003"), ("problem", "AST-003")]
    import ola.resistor_kits as kits

    class Broken:
        def __init__(self):
            raise kits.KitError("damaged")

    monkeypatch.setattr(kits, "KitRegistry", Broken)
    window.open_resistor_kits_tool()
    assert seen[-1] == ("problem", "CFG-006")


def test_the_compare_and_gpib_tools_open_and_the_gpib_one_is_not_opened_twice(window, monkeypatch):
    from frontend.ui import main_window as module

    window.open_compare_tool()
    assert window._compare_tool.isVisible()
    window._compare_tool.close()
    made = []

    class Gpib:
        def __init__(self, **kwargs):
            made.append(kwargs)
            self.raised = 0

        def show(self):
            pass

        def isVisible(self):  # noqa: N802
            return True

        def raise_(self):
            self.raised += 1

        def activateWindow(self):  # noqa: N802
            pass

    monkeypatch.setattr(module, "GpibAdapterDialog", Gpib)
    window.open_gpib_adapter_tool()
    window.open_gpib_adapter_tool()
    assert len(made) == 1 and window._gpib_tool.raised == 1


def test_the_library_and_converter_dialogs_are_opened(window, monkeypatch):
    from frontend.ui import main_window as module

    opened = []

    class Fake:
        def __init__(self, *args, **kwargs):
            opened.append(type(self).__name__)

        def exec(self):
            return 0

    for name in ("InstrumentLibraryDialog", "HexDecConverterDialog"):
        monkeypatch.setattr(module, name, type(name, (Fake,), {}))
    window.open_instrument_library_dialog()
    window.open_hexdec_converter()
    assert opened == ["InstrumentLibraryDialog", "HexDecConverterDialog"]


def test_the_wiring_preference_is_on_until_it_is_switched_off(window):
    assert window._wiring_preference() is True
    window._save_wiring_preference(False)
    assert window._wiring_preference() is False
    window._save_wiring_preference(True)
    assert window._wiring_preference() is True


# ----- the instruments of the remote tab and the editors ---------------------------------------
def test_the_remote_tab_reloads_the_instruments_of_the_project(window, project, monkeypatch):
    loaded = []
    monkeypatch.setattr(window.remote_tab, "load_instruments", loaded.append)
    window.reload_remote_tab_instruments()
    assert loaded == [str(project / "test_instruments.inst")]
    window.current_project_data["inst_file"] = "gone.inst"
    window.reload_remote_tab_instruments()  # the file is not there
    window.current_project_data["inst_file"] = None
    window.reload_remote_tab_instruments()  # no instruments file
    window.current_project_dir = None
    window.reload_remote_tab_instruments()  # no project
    assert len(loaded) == 1


def test_the_editors_of_the_file_list_open_by_file_type(window, project, seen, monkeypatch):
    from frontend.ui import main_window as module

    opened = []

    class Fake:
        def __init__(self, *args, **kwargs):
            opened.append((type(self).__name__, args[0]))

        def exec(self):
            return 0

    monkeypatch.setattr(module, "WasFileDialog", type("WasFileDialog", (Fake,), {}))
    monkeypatch.setattr(
        module, "InstrumentConfigDialog", type("InstrumentConfigDialog", (Fake,), {})
    )
    window.edit_project_file(item(window, "osc1.was"))
    window.edit_project_file(item(window, "test_instruments.inst"))
    assert [o[0] for o in opened] == ["WasFileDialog", "InstrumentConfigDialog"]
    window.load_instruments = None
    window.edit_project_file(item(window, "test_instruments.inst"))
    assert seen == [("problem", "LIB-001")]
    window.current_project_dir = None
    window.edit_project_file(item(window, "osc1.was"))
    assert len(opened) == 2


# ----- the questions about an old project ------------------------------------------------------
@pytest.mark.parametrize("button, expected", [("Yes", True), ("No", False)])
def test_the_upgrade_question_is_answered_by_the_user(
    window, monkeypatch, tmp_path, button, expected
):
    answer = getattr(QtWidgets.QMessageBox.StandardButton, button)
    asked = []
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "exec", lambda self: asked.append(self.text()) or answer
    )
    old = tmp_path / "Old.json"
    old.write_text("{}", encoding="utf-8")
    assert window.confirm_project_upgrade(old) is expected
    assert "Old.json" in asked[0] and "bkp" in asked[0]


def test_the_upgrade_report_lists_each_file_with_its_notes(window, seen):
    report = [
        SimpleNamespace(converted=True, file="a.eff", notes=["load kept"]),
        SimpleNamespace(converted=False, file="b.eff", notes=[]),
    ]
    window.show_upgrade_report(report)
    kind, text = seen[-1]
    assert kind == "information" and "a.eff" in text and "- load kept" in text and "b.eff" in text


# ----- the context menu of the file list -------------------------------------------------------
def choose(monkeypatch, window, key):
    """Make the context menu answer with the action that has the text of a translation key."""
    wanted = window.translator.t(key)
    seen = []

    def fake_exec(self, *args):
        seen.append([a.text() for a in self.actions()])
        return next((a for a in self.actions() if a.text() == wanted), None)

    monkeypatch.setattr(QtWidgets.QMenu, "exec", fake_exec)
    return seen


def show_menu(window, name):
    widget = window.project_files_list
    pos = widget.visualItemRect(item(window, name)).center()
    window.show_file_context_menu(pos)


def test_the_menu_of_a_file_copies_its_name_or_does_nothing(window, project, monkeypatch):
    shown = choose(monkeypatch, window, "copy_file_name")
    show_menu(window, "osc1.was")
    assert QtWidgets.QApplication.clipboard().text() == "osc1.was"
    choose(monkeypatch, window, "no_such_key_so_no_action")
    show_menu(window, "osc1.was")  # closed without a choice
    window.show_file_context_menu(QtCore.QPoint(-50, -50))  # no item there
    assert shown and window.translator.t("delete_file") in shown[0]


def test_the_menu_of_a_scope_file_switches_moves_and_targets_it(window, project, monkeypatch):
    session = window.project_tab.session
    (project / "osc2.was").write_text("", encoding="utf-8")
    session.project.add_scope_file("osc2.was")
    window.save_project_json()
    window.refresh_project_files()
    shown = choose(monkeypatch, window, "scope_file_disable")
    show_menu(window, "osc1.was")
    first = next(e for e in session.project.scope_settings if e["file"] == "osc1.was")
    assert first["enabled"] is False
    assert window.translator.t("scope_file_target") in shown[0]
    choose(monkeypatch, window, "scope_file_down")
    show_menu(window, "osc1.was")
    assert session.project.scope_file_names() == ["osc2.was", "osc1.was"]
    choose(monkeypatch, window, "scope_file_up")
    show_menu(window, "osc1.was")
    assert session.project.scope_file_names() == ["osc1.was", "osc2.was"]
    choose(monkeypatch, window, "scope_file_target")
    monkeypatch.setattr(
        QtWidgets.QInputDialog, "getItem",
        staticmethod(lambda *a, **k: (window.translator.t("scope_target_all"), True)),
    )
    show_menu(window, "osc1.was")
    assert session.project.scope_target("osc1.was") == ""
    window.choose_scope_target("not-a-scope-file.txt")  # not a scope file: nothing
    window.set_scope_target("not-a-scope-file.txt", "x")
    window.change_scope_file("not-a-scope-file.txt", "up")


def test_the_scope_target_can_be_one_oscilloscope(window, project, monkeypatch):
    session = window.project_tab.session
    names = list(session.instruments)
    assert names
    monkeypatch.setattr(
        QtWidgets.QInputDialog, "getItem", staticmethod(lambda *a, **k: (names[0], True))
    )
    window.choose_scope_target("osc1.was")
    assert session.project.scope_target("osc1.was") == names[0]
    monkeypatch.setattr(
        QtWidgets.QInputDialog, "getItem", staticmethod(lambda *a, **k: ("x", False))
    )
    window.choose_scope_target("osc1.was")  # cancelled: unchanged
    assert session.project.scope_target("osc1.was") == names[0]
    data = json.loads(Path(session.project.path).read_text(encoding="utf-8"))
    assert data["scope_settings"]  # saved with the project
