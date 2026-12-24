# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The windows follow the language of the application.

Found going through the windows with the interface in Italian: the Measurements tab was built
before the saved language was applied (so it stayed English), the instrument-file dialog made a
translator of its own (always English).
"""

import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
QtCore = pytest.importorskip("PyQt6.QtCore")
pytest.importorskip("pytestqt")

from tests.conftest import LIBRARY_PATH, REPO  # noqa: E402

pytestmark = [
    pytest.mark.gui,
    pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available"),
]

EXAMPLE_INST = os.path.join(REPO, "examples", "test-dcdc-project", "test_instruments.inst")


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """A temporary HOME and settings (the language is set by each test)."""
    home = tmp_path / "home"
    home.mkdir()
    for var in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(var, str(home))
    QSettings = QtCore.QSettings
    for fmt in (QSettings.Format.NativeFormat, QSettings.Format.IniFormat):
        QSettings.setPath(fmt, QSettings.Scope.UserScope, str(home / "settings"))
    QSettings("LabAutomation", "App").clear()
    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self: 0)
    yield
    QtCore.QSettings("LabAutomation", "App").clear()  # the next test is not in this language


def window(qtbot, lang):
    from frontend.ui.main_window import MainWindow

    QtCore.QSettings("LabAutomation", "App").setValue("language", lang)
    main = MainWindow()
    qtbot.addWidget(main)
    return main


def stop_timers(main):
    timer = getattr(getattr(main, "remote_tab", None), "measurement_timer", None)
    if timer is not None:
        timer.stop()


def test_measurements_tab_starts_in_the_saved_language(qtbot):
    main = window(qtbot, "it")
    try:
        index = main.tabs.indexOf(main.project_tab)
        assert main.tabs.tabText(index) == main.project_tab.tr_.t("prj_tab") != "Measurements"
        headers = [
            main.project_tab.table.horizontalHeaderItem(c).text()
            for c in range(main.project_tab.table.columnCount())
        ]
        assert "Name" not in headers and "Nome" in headers
    finally:
        stop_timers(main)


def test_measurements_tab_follows_a_language_change(qtbot):
    main = window(qtbot, "en")
    try:
        index = main.tabs.indexOf(main.project_tab)
        assert main.tabs.tabText(index) == "Measurements"
        main.translator.set_language("it")
        main.update_translations()
        assert main.tabs.tabText(index) == "Misure"
        headers = [
            main.project_tab.table.horizontalHeaderItem(c).text()
            for c in range(main.project_tab.table.columnCount())
        ]
        assert "Nome" in headers
        assert main.project_tab.buttons["prj_new"].text() != "New measurement..."
    finally:
        stop_timers(main)


def test_instrument_file_dialog_uses_the_language_of_the_application(qtbot, tmp_path):
    from frontend.ui.InstrumentConfigDialog import InstrumentConfigDialog

    main = window(qtbot, "it")
    try:
        work = tmp_path / "instruments.inst"
        shutil.copy(EXAMPLE_INST, work)
        dialog = InstrumentConfigDialog(str(work), main.load_instruments, main)
        qtbot.addWidget(dialog)
        english = main.translator.__class__()  # a translator that was never told the language
        assert dialog.translator is main.translator
        assert dialog.translator.t("inst_add") != english.t("inst_add")
    finally:
        stop_timers(main)


def test_language_box_shows_the_names_of_the_languages(qtbot):
    from frontend.core.Translator import Translator
    from frontend.ui.SettingsDialog import SettingsDialog

    translator = Translator()
    translator.set_language("it")
    dialog = SettingsDialog(translator=translator)
    qtbot.addWidget(dialog)
    names = [dialog.lang_combo.itemText(i) for i in range(dialog.lang_combo.count())]
    assert "Italiano" in names and "English" in names and "it" not in names
    assert dialog.lang_combo.currentData() == "it"


def test_the_settings_keep_the_failed_runs_only_when_asked(qtbot):
    from PyQt6.QtCore import QSettings

    from frontend.core.Translator import Translator
    from frontend.ui.SettingsDialog import SettingsDialog

    settings = QSettings("LabAutomation", "App")
    settings.remove("keep_failed_runs")
    settings.setValue("show_experimental_instruments", True)  # opening the window must not reset it
    try:
        dialog = SettingsDialog(translator=Translator())
        qtbot.addWidget(dialog)
        assert not dialog.keep_failed_checkbox.isChecked()  # the default: not kept
        dialog.keep_failed_checkbox.setChecked(True)
        dialog.save_settings()
        assert settings.value("keep_failed_runs", False, type=bool) is True
        again = SettingsDialog(translator=Translator())
        qtbot.addWidget(again)
        assert again.keep_failed_checkbox.isChecked()
        assert again.keep_failed_checkbox.text()
        assert again.experimental_checkbox.isChecked()  # kept, and not reset by opening the window
        assert settings.value("show_experimental_instruments", False, type=bool) is True
    finally:
        settings.remove("keep_failed_runs")
        settings.remove("show_experimental_instruments")


QT_BUTTONS = {
    "en": ("&Yes", "Cancel"), "it": ("&Sì", "Annulla"), "fr": ("&Oui", "Annuler"),
    "es": ("&Sí", "Cancelar"), "de": ("&Ja", "Abbrechen"),
}  # fmt: skip


@pytest.mark.parametrize("lang", QT_BUTTONS)
def test_the_buttons_of_qt_are_in_the_language_of_the_program(qtbot, lang):
    """*Yes*, *No* and *Cancel* of a question come from Qt, not from the catalogs."""
    main = window(qtbot, lang)

    def buttons():
        Buttons = QtWidgets.QMessageBox.StandardButton
        box = QtWidgets.QMessageBox(main)
        box.setStandardButtons(Buttons.Yes | Buttons.Cancel)
        return tuple(box.button(b).text() for b in (Buttons.Yes, Buttons.Cancel))

    def same(shown, expected):  # the letter of the shortcut may be another one
        return [t.replace("&", "") for t in shown] == [t.replace("&", "") for t in expected]

    try:
        assert same(buttons(), QT_BUTTONS[lang])
        main.translator.set_language("en")
        main.update_translations()
        assert same(buttons(), QT_BUTTONS["en"])
    finally:
        stop_timers(main)


def test_the_window_about_the_program_is_in_the_language_of_the_program(qtbot, monkeypatch):
    shown = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "exec", lambda self: shown.append(self.text()) or 0)
    main = window(qtbot, "it")
    try:
        main.show_software_info()
        assert "Versione: " in shown[0] and "Autore: " in shown[0] and "Codice sorgente" in shown[0]
    finally:
        stop_timers(main)
