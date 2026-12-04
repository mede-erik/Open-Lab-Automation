# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The live log panel at the bottom of the main window: the colours of the levels in both themes
(and their WCAG contrast against the panel background), the handler that carries the records of
any thread to the window, the level filter, the full traceback, the limit of lines, collapsing,
pausing, clearing and copying, the saved level, and the panel in the main window, the settings
and the run window."""

import logging
import os
import threading
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtCore = pytest.importorskip("PyQt6.QtCore")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
pytest.importorskip("pytestqt")

from frontend.ui.LogPanel import (  # noqa: E402
    DEFAULT_LEVEL,
    LEVELS,
    LOG_THEMES,
    MAX_LINES,
    MIN_CONTRAST,
    LogEntry,
    LogPanel,
    QtLogHandler,
    contrast_ratio,
    format_record,
    level_number,
    luminance,
    saved_level,
)
from tests.conftest import REPO  # noqa: E402

EXAMPLE = Path(REPO) / "examples" / "test-dcdc-project"


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    for var in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(var, str(home))
    for fmt in (QtCore.QSettings.Format.NativeFormat, QtCore.QSettings.Format.IniFormat):
        QtCore.QSettings.setPath(fmt, QtCore.QSettings.Scope.UserScope, str(home / "settings"))
    QtCore.QSettings("LabAutomation", "App").clear()
    yield


@pytest.fixture
def panel(qtbot):
    widget = LogPanel(install=False)
    qtbot.addWidget(widget)
    widget.show()
    return widget


def entry(level, text="message"):
    return LogEntry(level_number(level), level, f"{level}: {text}")


def colour_of_line(panel, number):
    """The colour and the weight of the text of a line of the view."""
    block = panel.body.document().findBlockByNumber(number)
    fmt = block.begin().fragment().charFormat()
    return fmt.foreground().color().name(), fmt.fontWeight()


# ----- the colours -----------------------------------------------------------------------------
def test_the_contrast_formula_matches_the_wcag_extremes():
    assert contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0)
    assert contrast_ratio("#777777", "#777777") == pytest.approx(1.0)
    assert luminance("#ffffff") == pytest.approx(1.0) and luminance("#000000") == 0.0


@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("level", list(LEVELS) + ["text"])
def test_every_colour_reads_against_the_panel_background(theme, level):
    tokens = LOG_THEMES[theme]
    ratio = contrast_ratio(tokens[level], tokens["background"])
    assert ratio >= MIN_CONTRAST, f"{theme} {level}: {ratio:.2f}:1 is below WCAG AA (4.5:1)"


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_the_levels_have_their_colours_in_both_themes(theme):
    tokens = LOG_THEMES[theme]

    def hue(colour):
        r, g, b = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
        return r, g, b

    for level in ("ERROR", "CRITICAL"):  # red: the red channel leads
        r, g, b = hue(tokens[level])
        assert r > g and r > b, (theme, level)
    r, g, b = hue(tokens["WARNING"])  # yellow (amber on white): red and green high, blue low
    assert r > b and g > b and abs(r - g) < 120, theme
    r, g, b = hue(tokens["INFO"])  # green
    assert g > r and g > b, theme
    r, g, b = hue(tokens["DEBUG"])  # grey
    assert max(r, g, b) - min(r, g, b) < 12, theme
    assert len({tokens[level] for level in LEVELS}) == 5  # five different colours


def test_the_lines_are_drawn_with_the_colour_of_their_level_and_critical_is_bold(panel):
    for level in LEVELS:
        panel.add_entry(entry(level))
    panel.set_level("DEBUG")
    tokens = LOG_THEMES["dark"]
    for number, level in enumerate(LEVELS):
        colour, weight = colour_of_line(panel, number)
        assert colour == tokens[level], level
        assert (weight >= 700) is (level == "CRITICAL"), level  # only CRITICAL is bold
    panel.apply_theme(False)  # the lines already shown change with the theme
    for number, level in enumerate(LEVELS):
        assert colour_of_line(panel, number)[0] == LOG_THEMES["light"][level]
    assert "#ffffff" in panel.body.styleSheet()


# ----- the records -----------------------------------------------------------------------------
def make_record(message="hello", level=logging.WARNING, name="LabAutomation", exc_info=None):
    return logging.LogRecord(name, level, __file__, 1, message, None, exc_info)


def test_a_record_is_written_as_in_the_log_file_with_its_code():
    plain = format_record(make_record("hello"))
    assert plain.levelname == "WARNING" and plain.text.endswith("WARNING--hello")
    coded = format_record(make_record("[VISA-001]: no answer", logging.ERROR))
    assert coded.text.endswith("ERROR-VISA-001-no answer") and coded.levelno == logging.ERROR
    other = format_record(make_record("x", name="ola.runner"))
    assert other.text.endswith("WARNING--ola.runner: x")  # the name of a module logger is kept


def test_the_whole_traceback_is_in_the_record():
    def inner():
        raise ValueError("deep problem")

    def middle():
        inner()

    try:
        middle()
    except ValueError:
        import sys

        text = format_record(make_record("failed", logging.ERROR, exc_info=sys.exc_info())).text
    for part in ("Traceback (most recent call last)", "in middle", "in inner"):
        assert part in text
    assert "ValueError: deep problem" in text
    stack = format_record(
        logging.LogRecord("x", 30, __file__, 1, "m", None, None, sinfo="Stack (most recent call)")
    )
    assert "Stack (most recent call)" in stack.text
    cached = make_record("m")
    cached.exc_text = "cached traceback text"
    assert format_record(cached).text.endswith("cached traceback text")


def test_level_numbers_and_the_saved_level():
    assert level_number("DEBUG") == 10 and level_number("CRITICAL") == 50
    assert level_number("nonsense") == logging.WARNING
    assert saved_level() == DEFAULT_LEVEL == "WARNING"
    QtCore.QSettings("LabAutomation", "App").setValue("log_panel_level", "bogus")
    assert saved_level() == "WARNING"  # a damaged value falls back


# ----- the panel -------------------------------------------------------------------------------
def test_the_level_filters_what_is_shown_and_applies_at_once(panel):
    assert panel.level() == "WARNING"
    for level in LEVELS:
        panel.add_entry(entry(level))
    panel.flush()
    assert [panel.body.document().findBlockByNumber(n).text()[:4] for n in range(3)] == [
        "WARN", "ERRO", "CRIT"
    ]
    assert panel.lines_shown() == 3
    panel.set_level("DEBUG")  # lines that arrived below the level come back at once
    assert panel.lines_shown() == 5
    panel.set_level("CRITICAL")
    assert panel.lines_shown() == 1
    panel.set_level("bogus")  # not a level: the default
    assert panel.level() == "WARNING"


def test_the_level_is_saved_and_restored(panel, qtbot):
    panel.set_level("ERROR")
    assert saved_level() == "ERROR"
    again = LogPanel(install=False)
    qtbot.addWidget(again)
    assert again.level() == "ERROR"  # as the program found it at its next start
    emitted = []
    again.level_changed.connect(emitted.append)
    again.set_level("INFO", save=False)
    assert emitted == ["INFO"] and saved_level() == "ERROR"  # shown, not saved


def test_the_view_keeps_the_last_lines_only(panel):
    panel.set_level("DEBUG")
    for n in range(MAX_LINES + 500):
        panel.add_entry(entry("INFO", f"line {n}"))
    panel.flush()
    assert panel.lines_shown() == MAX_LINES
    assert panel.toPlainText().splitlines()[-1].endswith(f"line {MAX_LINES + 499}")
    assert panel.toPlainText().splitlines()[0].endswith("line 500")  # the oldest were dropped
    assert len(panel._entries) == MAX_LINES


def test_a_multi_line_record_is_one_entry_with_all_its_lines(panel):
    panel.add_entry(LogEntry(logging.ERROR, "ERROR", "first line\nsecond line\nthird line"))
    panel.flush()
    assert panel.toPlainText().splitlines() == ["first line", "second line", "third line"]
    assert [colour_of_line(panel, n)[0] for n in range(3)] == [LOG_THEMES["dark"]["ERROR"]] * 3


def test_clear_and_copy(panel):
    panel.add_entry(entry("ERROR", "one"))
    panel.add_entry(entry("ERROR", "two"))
    panel.copy()
    assert QtWidgets.QApplication.clipboard().text() == "ERROR: one\nERROR: two"
    panel.clear()
    assert panel.lines_shown() == 0 and panel.toPlainText() == "" and len(panel._entries) == 0
    panel.set_level("DEBUG")  # what was cleared does not come back
    assert panel.lines_shown() == 0
    panel.add_entry(entry("ERROR", "three"))
    panel.flush()
    assert panel.toPlainText() == "ERROR: three"


def test_the_panel_collapses_to_one_line_and_is_never_hidden(panel, qtbot):
    panel.add_entry(entry("ERROR"))
    panel.flush()
    full = panel.height()
    panel.toggle_btn.click()
    assert panel.is_collapsed() and panel.body.isHidden() and panel.isVisible()
    assert panel.maximumHeight() == panel.header_height() < 60  # one line
    assert panel.pause_btn.isVisible() and panel.clear_btn.isVisible()  # the buttons stay
    assert "▸" in panel.toggle_btn.text()
    assert QtCore.QSettings("LabAutomation", "App").value("log_panel_collapsed", False, type=bool)
    panel.toggle_btn.click()
    assert not panel.is_collapsed() and panel.body.isVisible() and panel.maximumHeight() > 1000
    assert panel.toPlainText() == "ERROR: message" and full > 0


def test_a_collapsed_panel_stays_collapsed_at_the_next_start(panel, qtbot):
    panel.set_collapsed(True)
    again = LogPanel(install=False)
    qtbot.addWidget(again)
    assert again.is_collapsed()


def test_pausing_keeps_the_view_where_it_is_and_following_goes_to_the_end(panel):
    panel.set_level("DEBUG")
    panel.resize(500, 300)
    for n in range(300):
        panel.add_entry(entry("INFO", f"line {n}"))
    panel.flush()
    bar = panel.body.verticalScrollBar()
    assert bar.value() == bar.maximum() > 0  # following the newest line
    bar.setValue(10)
    panel.pause_btn.click()
    assert "Follow" in panel.pause_btn.text()
    for n in range(300, 400):
        panel.add_entry(entry("INFO", f"line {n}"))
    panel.flush()
    assert bar.value() == 10 and panel.lines_shown() == 400  # paused: lines arrive, the view stays
    panel.pause_btn.click()
    assert bar.value() == bar.maximum() and "Pause" in panel.pause_btn.text()
    panel.set_paused(True)
    assert panel.pause_btn.isChecked()


def test_a_paused_view_keeps_its_place_when_the_level_or_the_theme_changes(panel):
    panel.set_level("DEBUG")
    panel.resize(500, 300)
    for n in range(300):
        panel.add_entry(entry("INFO", f"line {n}"))
    panel.flush()
    bar = panel.body.verticalScrollBar()
    panel.set_paused(True)
    bar.setValue(bar.maximum() // 2)
    middle = bar.value()
    panel.set_level("INFO")  # the same lines are drawn again
    assert bar.value() == middle
    panel.apply_theme(False)
    assert bar.value() == middle
    panel.set_paused(False)
    panel.set_level("DEBUG")
    assert bar.value() == bar.maximum()  # following: still the newest line


def test_the_panel_and_the_log_file_write_a_record_the_same_way():
    from frontend.core.logger import StructuredFormatter, split_code

    formatter = StructuredFormatter(datefmt="%H:%M:%S")
    for text in ("[VISA-001]: no answer", "[FILE-002] - cannot read", "plain message"):
        record = make_record(text, logging.ERROR, name="LabAutomation")
        assert format_record(record).text == formatter.format(record)
    assert split_code("[CALL-003] bad value") == ("CALL-003", "bad value")
    assert split_code("no code [here]") == ("", "no code [here]")


def test_warnings_of_the_modules_still_reach_the_console(listening, capsys):
    logging.getLogger("ola.x").warning("a module warning")
    logging.getLogger("frontend.y").error("a frontend error")
    logging.getLogger("ola.x").info("not on the console")  # lastResort is for WARNING and above
    err = capsys.readouterr().err
    assert "a module warning" in err and "a frontend error" in err
    assert "not on the console" not in err
    assert err.count("a module warning") == 1


# ----- the loggers and the threads -------------------------------------------------------------
@pytest.fixture
def listening(qtbot):
    """A panel that listens to the loggers; the handler is taken off when the test ends."""
    root = logging.getLogger()
    widget = LogPanel()
    qtbot.addWidget(widget)
    widget.show()
    widget.set_level("DEBUG")
    handler = widget._handler
    assert handler in root.handlers
    yield widget
    widget.uninstall()
    assert handler not in root.handlers  # (other windows of other tests come and go meanwhile)


def test_a_message_logged_in_the_program_reaches_the_panel(listening):
    from frontend.core.logger import Logger

    Logger().error("something failed", error_code="VISA-001")
    logging.getLogger("ola.engine").warning("from a module")
    logging.getLogger("frontend.errors").info("a frontend message")
    listening.flush()
    text = listening.toPlainText()
    assert "ERROR-VISA-001-something failed" in text
    assert "ola.engine: from a module" in text and "frontend.errors: a frontend message" in text
    assert text.count("something failed") == 1  # once, not once for each logger it passes through


def test_a_message_logged_from_another_thread_appears_in_the_panel(listening, qtbot):
    log = logging.getLogger("ola.runner")

    def worker():
        for n in range(200):
            log.warning("from the worker %d", n)

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()
    qtbot.waitUntil(lambda: listening.lines_shown() == 200, timeout=5000)
    assert "from the worker 199" in listening.toPlainText()


def test_many_messages_do_not_freeze_the_window(listening, qtbot):
    log = logging.getLogger("ola.runner")

    def worker():
        for n in range(20000):
            log.warning("burst %d", n)

    ticks = []
    timer = QtCore.QTimer()
    timer.timeout.connect(lambda: ticks.append(time.time()))
    timer.start(20)  # a heartbeat of the window: it must keep beating while the burst arrives
    thread = threading.Thread(target=worker)
    thread.start()
    qtbot.waitUntil(lambda: not thread.is_alive(), timeout=30000)  # the event loop runs meanwhile
    qtbot.waitUntil(
        lambda: any("burst 19999" in e.text for e in list(listening._entries)[-5:]), timeout=20000
    )
    timer.stop()
    gaps = [b - a for a, b in zip(ticks, ticks[1:])]
    assert ticks and max(gaps, default=0) < 2.0  # no pause of seconds: the window did not freeze
    assert listening.lines_shown() <= MAX_LINES


def test_the_logging_thread_does_not_wait_for_the_window(qtbot):
    """The signal is queued: ``emit`` returns at once even when the window thread is busy."""
    panel = LogPanel(install=False)
    qtbot.addWidget(panel)
    handler = QtLogHandler(panel._bridge)
    done = []

    def worker():
        started = time.time()
        for n in range(2000):
            handler.emit(make_record(f"m{n}"))
        done.append(time.time() - started)

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(5)  # the GUI thread is not processing events here: the worker still finishes
    assert not thread.is_alive() and done and done[0] < 4
    del panel


def test_a_handler_whose_panel_is_gone_does_nothing(qtbot):
    panel = LogPanel(install=False)
    handler = QtLogHandler(panel._bridge)
    panel.deleteLater()
    del panel._bridge
    import gc

    gc.collect()
    QtWidgets.QApplication.processEvents()
    handler.emit(make_record("nobody listens"))  # no error


def test_the_handler_is_removed_when_the_panel_goes(qtbot):
    root = logging.getLogger()
    widget = LogPanel()
    handler = widget._handler
    assert handler in root.handlers
    widget.close()
    assert handler not in root.handlers
    widget.uninstall()  # twice is fine


# ----- the main window, the settings and the run window ----------------------------------------
@pytest.fixture
def window(qtbot, monkeypatch):
    from frontend.ui.main_window import MainWindow

    box = QtWidgets.QMessageBox
    for kind in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(box, kind, staticmethod(lambda *a, **k: box.StandardButton.Yes))
    win = MainWindow()
    qtbot.addWidget(win)
    win.resize(1200, 800)
    win.show()
    yield win
    win.log_panel.uninstall()
    timer = getattr(getattr(win, "remote_tab", None), "measurement_timer", None)
    if timer is not None:
        timer.stop()


def test_the_panel_is_at_the_bottom_of_the_window_across_its_full_width(window, qtbot):
    panel = window.log_panel
    qtbot.waitUntil(lambda: panel.isVisible() and panel.height() > 60, timeout=3000)
    central = window.centralWidget()
    top_left = panel.mapTo(central, QtCore.QPoint(0, 0))
    assert top_left.x() == 0 and panel.width() == central.width()  # the full width
    assert top_left.y() + panel.height() == central.height()  # at the bottom
    tabs_bottom = window.tabs.mapTo(central, QtCore.QPoint(0, window.tabs.height())).y()
    assert tabs_bottom <= top_left.y()  # under the tabs and the file list, not over them
    panel.toggle_btn.click()  # one line: still visible, still at the bottom
    qtbot.waitUntil(lambda: panel.height() <= panel.header_height() + 2, timeout=3000)
    bottom = panel.mapTo(central, QtCore.QPoint(0, 0)).y() + panel.height()
    assert panel.isVisible() and bottom == central.height()
    panel.toggle_btn.click()
    qtbot.waitUntil(lambda: panel.height() > 60, timeout=3000)


def test_the_window_theme_sets_the_colours_of_the_log(window):
    window.apply_theme("light")
    assert window.log_panel._theme == "light" and "#ffffff" in window.log_panel.body.styleSheet()
    window.apply_theme("dark")
    assert window.log_panel._theme == "dark" and "#1e1e1e" in window.log_panel.body.styleSheet()


def test_the_level_in_the_settings_applies_on_apply_and_is_saved(window, qtbot):
    from frontend.ui.SettingsDialog import SettingsDialog

    window.open_settings()
    dialog = window.settings_dialog
    assert isinstance(dialog, SettingsDialog)
    combo = dialog.log_level_combo
    assert [combo.itemText(i) for i in range(combo.count())] == list(LEVELS)
    assert combo.currentData() == "WARNING" and window.log_panel.level() == "WARNING"
    logging.getLogger("ola.settings").info("an info line")
    logging.getLogger("ola.settings").warning("a warning line")
    window.log_panel.flush()
    shown = window.log_panel.toPlainText()
    assert "a warning line" in shown and "an info line" not in shown  # WARNING: no INFO
    combo.setCurrentIndex(combo.findData("INFO"))  # not applied before Apply
    assert window.log_panel.level() == "WARNING" and saved_level() == "WARNING"
    dialog.apply_settings()
    assert window.log_panel.level() == "INFO" and saved_level() == "INFO"
    assert "an info line" in window.log_panel.toPlainText()
    window.open_settings()
    combo.setCurrentIndex(combo.findData("ERROR"))
    dialog.apply_settings()
    assert "a warning line" not in window.log_panel.toPlainText()


def test_a_level_closed_without_apply_is_dropped(window, qtbot):
    window.open_settings()
    dialog = window.settings_dialog
    combo = dialog.log_level_combo
    combo.setCurrentIndex(combo.findData("DEBUG"))
    dialog.close()  # the window has no Cancel button: closing it is the cancel
    assert window.log_panel.level() == "WARNING" and saved_level() == "WARNING"
    window.open_settings()  # shown again: the saved level, not the dropped choice
    assert dialog.log_level_combo.currentData() == "WARNING"
    dialog.close()


def test_the_saved_level_is_shown_in_the_settings_and_in_the_panel_at_the_next_start(
    window, qtbot, monkeypatch
):
    from frontend.ui.main_window import MainWindow

    window.set_log_level("DEBUG")
    window.open_settings()
    window.settings_dialog.load_settings()
    assert window.settings_dialog.log_level_combo.currentData() == "DEBUG"
    window.settings_dialog.close()
    second = MainWindow()
    qtbot.addWidget(second)
    try:
        assert second.log_panel.level() == "DEBUG"  # as it was left
    finally:
        second.log_panel.uninstall()


def test_the_panel_texts_follow_the_language(window):
    panel = window.log_panel
    window.translator.set_language("en")
    window.update_translations()
    assert (panel.title.text(), panel.clear_btn.text(), panel.copy_btn.text()) == (
        "Log", "Clear", "Copy"
    )
    window.translator.set_language("it")
    window.update_translations()
    assert (panel.title.text(), panel.clear_btn.text(), panel.copy_btn.text()) == (
        "Registro", "Svuota", "Copia"
    )
    assert "Livello" in panel.level_label.text()
    window.translator.set_language("en")


def test_the_messages_of_a_run_window_also_reach_the_main_panel(window, qtbot):
    from ola.demo_lab import INSTRUMENTS, DemoHandle, DemoLab, demo_params
    from ola.measurement import Event
    from ola.registry import default_registry
    from ola.runner import Runner
    from frontend.ui.RunWindow import RunWindow

    lab = DemoLab()
    module = default_registry(user_dir="/nonexistent").create("efficiency", demo_params())
    runner = Runner(module, {"instruments": [DemoHandle(n, lab) for n in INSTRUMENTS]})
    run = RunWindow(runner, title="Run A")
    qtbot.addWidget(run)
    try:
        window.set_log_level("INFO")
        run.model.apply(Event("log", {"level": "warning", "message": "supply is hot"}))
        run.model.apply(Event("log", {"level": "info", "message": "step done"}))
        run._update_log()
        assert "supply is hot" in run.log_view.toPlainText()  # the run window keeps its own log
        window.log_panel.flush()
        shown = window.log_panel.toPlainText()
        assert "Run A: supply is hot" in shown and "Run A: step done" in shown
        runner.replay = True  # a replayed run is old news: not logged again
        run.model.apply(Event("log", {"level": "warning", "message": "old news"}))
        run._update_log()
        window.log_panel.flush()
        assert "old news" in run.log_view.toPlainText()
        assert "old news" not in window.log_panel.toPlainText()
    finally:
        run._timer.stop()
        run.model.state = "finished"
        run.close()


def test_a_window_started_with_the_log_reduced_shows_one_line(qtbot, monkeypatch):
    from frontend.ui.main_window import MainWindow

    box = QtWidgets.QMessageBox
    for kind in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(box, kind, staticmethod(lambda *a, **k: box.StandardButton.Yes))
    QtCore.QSettings("LabAutomation", "App").setValue("log_panel_collapsed", True)
    win = MainWindow()
    qtbot.addWidget(win)
    win.resize(1000, 700)
    win.show()
    try:
        panel = win.log_panel
        qtbot.waitUntil(lambda: panel.isVisible() and panel.height() > 0, timeout=3000)
        assert panel.is_collapsed() and panel.body.isHidden()
        assert panel.height() <= panel.header_height() + 2
        central = win.centralWidget()
        assert panel.mapTo(central, QtCore.QPoint(0, 0)).y() + panel.height() == central.height()
    finally:
        panel.uninstall()
        timer = getattr(getattr(win, "remote_tab", None), "measurement_timer", None)
        if timer is not None:
            timer.stop()
