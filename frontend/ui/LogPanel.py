# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The live log of the application, at the bottom of the main window.

``LogPanel`` shows what the application logs, as it happens: the messages of ``Logger``
(``frontend/core/logger.py``), of the other loggers of the program and the messages of the run
windows. Each line has the colour of its level; the full text of a record is shown, with its
traceback. The panel keeps the last ``MAX_LINES`` lines, can be collapsed to one line, paused (the
view stops following the newest line), cleared and copied.

Threads: a measurement logs from its own thread. ``QtLogHandler`` only turns the record into text
and emits a Qt signal (queued towards the window thread, so the logging thread never waits for
the window); the panel adds what arrives in batches, so a burst of messages does not freeze the
window.

The level setting (``log_panel_level`` in ``QSettings``, default ``WARNING``) filters only what the
panel shows: the log file keeps its own level.

Colours are tokens for each theme in ``LOG_THEMES``; the test checks their contrast against the
background of the panel (WCAG AA, at least 4.5:1).
"""

from __future__ import annotations

import collections
import logging
import time
import traceback
import weakref
from dataclasses import dataclass
from typing import Deque, Dict, List, Optional

from PyQt6.QtCore import QObject, QSettings, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from frontend.core.logger import split_code

LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
DEFAULT_LEVEL = "WARNING"
SETTINGS_KEY = "log_panel_level"
COLLAPSED_KEY = "log_panel_collapsed"
MAX_LINES = 5000
FLUSH_MS = 50  # what arrives within this time is added in one go
EXPANDED_HEIGHT = 170

# Colours of the log for each theme. ``background`` and ``text`` are those of the panel; each
# level is drawn on the background and must keep a contrast of at least 4.5:1 with it. The yellow
# of WARNING is a dark amber in the light theme (yellow text on white cannot be read).
LOG_THEMES: Dict[str, Dict[str, str]] = {
    "dark": {
        "background": "#1e1e1e",
        "text": "#e0e0e0",
        "DEBUG": "#9e9e9e",
        "INFO": "#66bb6a",
        "WARNING": "#ffd54f",
        "ERROR": "#ff6b6b",
        "CRITICAL": "#ff8a80",  # bold
    },
    "light": {
        "background": "#ffffff",
        "text": "#212121",
        "DEBUG": "#616161",
        "INFO": "#2e7d32",
        "WARNING": "#8a6100",
        "ERROR": "#c62828",
        "CRITICAL": "#b71c1c",  # bold
    },
}
MIN_CONTRAST = 4.5

# The texts, used when there is no translator.
_TEXTS = {
    "log_panel_title": "Log",
    "log_panel_pause": "Pause scrolling",
    "log_panel_resume": "Follow the log",
    "log_panel_clear": "Clear",
    "log_panel_copy": "Copy",
    "log_panel_collapse": "Reduce the log to one line",
    "log_panel_expand": "Show the log",
    "log_panel_level": "Level",
}


# ----- colours ---------------------------------------------------------------------------------
def _linear(channel: int) -> float:
    value = channel / 255
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def luminance(colour: str) -> float:
    """The relative luminance of ``#rrggbb`` (WCAG 2.1)."""
    r, g, b = (int(colour.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def contrast_ratio(foreground: str, background: str) -> float:
    """The WCAG contrast ratio of two colours, from 1 to 21."""
    a, b = luminance(foreground), luminance(background)
    light, dark = max(a, b), min(a, b)
    return (light + 0.05) / (dark + 0.05)


# ----- the records -----------------------------------------------------------------------------
@dataclass(frozen=True)
class LogEntry:
    """One record as the panel keeps it: its level and the whole text, traceback included."""

    levelno: int
    levelname: str
    text: str


def level_number(name: str) -> int:
    """The number of a level name (``WARNING`` -> 30); the default level for another name."""
    return getattr(logging, name if name in LEVELS else DEFAULT_LEVEL)


def format_record(record: logging.LogRecord) -> LogEntry:
    """The text of a record: ``[12:00:01] ERROR-VISA-001-message``, as in the log file, with the
    name of the logger for the loggers other than the application's, and the full traceback."""
    code, message = split_code(record.getMessage())
    if record.name != "LabAutomation":
        message = f"{record.name}: {message}"
    stamp = time.strftime("%H:%M:%S", time.localtime(record.created))
    text = f"[{stamp}] {record.levelname}-{code}-{message}"
    if record.exc_info and record.exc_info[0] is not None:
        text += "\n" + "".join(traceback.format_exception(*record.exc_info)).rstrip()
    elif record.exc_text:
        text += "\n" + record.exc_text
    if record.stack_info:
        text += "\n" + record.stack_info
    return LogEntry(record.levelno, record.levelname, text)


class LogBridge(QObject):
    """The signal that carries the records to the thread of the window."""

    record = pyqtSignal(object)


class QtLogHandler(logging.Handler):
    """Forwards each record to the window thread through a Qt signal. It never blocks the thread
    that logs: the signal is queued, and nothing here waits for the window."""

    def __init__(self, bridge: LogBridge):
        super().__init__(logging.DEBUG)
        self._bridge = weakref.ref(bridge)

    def emit(self, record: logging.LogRecord) -> None:  # noqa: A003 (logging name)
        bridge = self._bridge()
        if bridge is None:
            return  # the panel is gone
        try:
            bridge.record.emit(format_record(record))
        except RuntimeError:
            return  # the Qt object was deleted while the program closes
        except Exception:  # a failing log must not break the program
            self.handleError(record)


def saved_level() -> str:
    """The level of the panel saved in the settings (``WARNING`` when there is none)."""
    value = str(QSettings("LabAutomation", "App").value(SETTINGS_KEY, DEFAULT_LEVEL))
    return value if value in LEVELS else DEFAULT_LEVEL


class LogPanel(QWidget):
    """The log panel; see the module docstring. ``install=False`` makes a panel that is fed only
    through ``add_entry`` (it does not listen to the loggers)."""

    level_changed = pyqtSignal(str)
    collapsed_changed = pyqtSignal(bool)  # the window gives the space back, or takes it again

    def __init__(self, translator=None, install: bool = True, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.translator = translator
        self.setObjectName("logPanel")
        self._entries: Deque[LogEntry] = collections.deque(maxlen=MAX_LINES)
        self._pending: List[LogEntry] = []
        self._level = level_number(saved_level())
        self._level_name = saved_level()
        self._paused = False
        self._has_text = False
        self._theme = "dark"
        self._collapsed = bool(
            QSettings("LabAutomation", "App").value(COLLAPSED_KEY, False, type=bool)
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 4)
        layout.setSpacing(2)
        header = QHBoxLayout()
        self.toggle_btn = QPushButton()
        self.toggle_btn.setFlat(True)
        self.toggle_btn.clicked.connect(lambda: self.set_collapsed(not self._collapsed))
        self.title = QLabel()
        self.level_label = QLabel()
        self.pause_btn = QPushButton()
        self.pause_btn.setCheckable(True)
        self.pause_btn.toggled.connect(self.set_paused)
        self.clear_btn = QPushButton()
        self.clear_btn.clicked.connect(self.clear)
        self.copy_btn = QPushButton()
        self.copy_btn.clicked.connect(self.copy)
        header.addWidget(self.toggle_btn)
        header.addWidget(self.title)
        header.addWidget(self.level_label)
        header.addStretch(1)
        for button in (self.pause_btn, self.clear_btn, self.copy_btn):
            header.addWidget(button)
        layout.addLayout(header)
        self.body = QPlainTextEdit()
        self.body.setReadOnly(True)
        self.body.setMaximumBlockCount(MAX_LINES)
        self.body.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.body.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.body.setMinimumHeight(60)
        layout.addWidget(self.body, 1)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(FLUSH_MS)
        self._timer.timeout.connect(self._flush)
        self._bridge = LogBridge(self)
        self._bridge.record.connect(self.add_entry)
        self._handler: Optional[QtLogHandler] = None
        if install:
            self._install()
        self.retranslate()
        self.apply_theme(True)
        self.set_collapsed(self._collapsed, save=False)

    # ----- the loggers --------------------------------------------------------------------------
    def _install(self) -> None:
        """Listen to the root logger: the messages of ``Logger`` and of every module reach it.
        ``ola`` and ``frontend`` are asked for every level (the panel filters).

        With a handler on the root logger Python no longer prints the warnings that have no handler
        of their own (``logging.lastResort``); those two loggers get it back, so their warnings
        still reach the console. Not on the root: ``LabAutomation`` has its own console handler and
        would print twice."""
        self._handler = QtLogHandler(self._bridge)
        root = logging.getLogger()
        root.addHandler(self._handler)
        last = logging.lastResort
        for name in ("ola", "frontend"):
            logger = logging.getLogger(name)
            logger.setLevel(logging.DEBUG)
            if last is not None and last not in logger.handlers:
                logger.addHandler(last)  # WARNING and above, to stderr, as before the panel
        self.destroyed.connect(lambda *_a, h=self._handler: root.removeHandler(h))

    def uninstall(self) -> None:
        """Stop listening to the loggers."""
        if self._handler is not None:
            logging.getLogger().removeHandler(self._handler)
            self._handler = None

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self.uninstall()
        super().closeEvent(event)

    # ----- texts and colours --------------------------------------------------------------------
    def _t(self, key: str) -> str:
        translate = getattr(self.translator, "t", None)
        text = translate(key) if callable(translate) else key
        return _TEXTS.get(key, key) if text == key else text

    def retranslate(self) -> None:
        """Set the texts in the language of the application."""
        self.title.setText(self._t("log_panel_title"))
        self.level_label.setText(f"({self._t('log_panel_level')}: {self._level_name})")
        self.clear_btn.setText(self._t("log_panel_clear"))
        self.copy_btn.setText(self._t("log_panel_copy"))
        self._show_pause_text()
        self._show_toggle()

    def _show_pause_text(self) -> None:
        self.pause_btn.setText(
            self._t("log_panel_resume" if self._paused else "log_panel_pause")
        )

    def _show_toggle(self) -> None:
        self.toggle_btn.setText("▸" if self._collapsed else "▾")
        self.toggle_btn.setToolTip(
            self._t("log_panel_expand" if self._collapsed else "log_panel_collapse")
        )

    def apply_theme(self, dark: bool) -> None:
        """Use the colours of the dark or the light theme; the lines already shown are redrawn."""
        self._theme = "dark" if dark else "light"
        tokens = LOG_THEMES[self._theme]
        self.body.setStyleSheet(
            f"QPlainTextEdit {{ background-color: {tokens['background']}; "
            f"color: {tokens['text']}; }}"
        )
        self._render_all()

    def _format(self, entry: LogEntry) -> QTextCharFormat:
        tokens = LOG_THEMES[self._theme]
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(tokens.get(entry.levelname, tokens["text"])))
        bold = entry.levelname == "CRITICAL"
        fmt.setFontWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
        return fmt

    # ----- what is shown ------------------------------------------------------------------------
    def level(self) -> str:
        """The level of the panel (``WARNING``...): lines below it are not shown."""
        return self._level_name

    def set_level(self, name: str, save: bool = True) -> None:
        """Show only the lines of this level and above, at once; the choice is saved."""
        name = name if name in LEVELS else DEFAULT_LEVEL
        self._level_name, self._level = name, level_number(name)
        if save:
            QSettings("LabAutomation", "App").setValue(SETTINGS_KEY, name)
        self.level_label.setText(f"({self._t('log_panel_level')}: {name})")
        self._pending.clear()
        self._render_all()
        self.level_changed.emit(name)

    def add_entry(self, entry: LogEntry) -> None:
        """A record arrives (from the signal of the handler, or by hand): it is kept and, if its
        level is shown, added to the view within ``FLUSH_MS``."""
        self._entries.append(entry)
        if entry.levelno >= self._level:
            self._pending.append(entry)
            if not self._timer.isActive():
                self._timer.start()

    def flush(self) -> None:
        """Add what is waiting now (the timer does it in the program)."""
        self._timer.stop()
        self._flush()

    def _flush(self) -> None:
        if not self._pending:
            return
        entries, self._pending = self._pending, []
        self._append(entries)

    def _append(self, entries: List[LogEntry]) -> None:
        bar = self.body.verticalScrollBar()
        keep = bar.value()
        cursor = QTextCursor(self.body.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.beginEditBlock()
        for entry in entries:
            if self._has_text:
                cursor.insertBlock()
            cursor.insertText(entry.text, self._format(entry))
            self._has_text = True
        cursor.endEditBlock()
        bar.setValue(keep if self._paused else bar.maximum())

    def _render_all(self) -> None:
        """Draw the lines again from the ones kept (the level or the theme changed). A paused view
        keeps its place (the clear would put it at the top)."""
        bar = self.body.verticalScrollBar()
        keep = bar.value()
        self.body.clear()
        self._has_text = False
        self._append([e for e in self._entries if e.levelno >= self._level])
        if self._paused:
            bar.setValue(keep)

    def toPlainText(self) -> str:  # noqa: N802 (Qt name)
        """What is on show, for copying."""
        self.flush()
        return self.body.toPlainText()

    def lines_shown(self) -> int:
        """The number of lines of the view."""
        return self.body.blockCount() if self._has_text else 0

    # ----- the buttons --------------------------------------------------------------------------
    def set_paused(self, paused: bool) -> None:
        """Stop following the newest line (new lines still arrive) or follow it again."""
        self._paused = bool(paused)
        if self.pause_btn.isChecked() != self._paused:
            self.pause_btn.setChecked(self._paused)
        self._show_pause_text()
        if not self._paused:
            bar = self.body.verticalScrollBar()
            bar.setValue(bar.maximum())

    def clear(self) -> None:
        """Remove every line, from the view and from what the panel keeps."""
        self._entries.clear()
        self._pending.clear()
        self.body.clear()
        self._has_text = False

    def copy(self) -> None:
        """Put the text of the view on the clipboard."""
        QApplication.clipboard().setText(self.toPlainText())

    def is_collapsed(self) -> bool:
        """True when the panel is reduced to its one line."""
        return self._collapsed

    def set_collapsed(self, collapsed: bool, save: bool = True) -> None:
        """Reduce the panel to one line (the header stays: the panel is never hidden) or show the
        lines again."""
        changed = bool(collapsed) != self._collapsed
        self._collapsed = bool(collapsed)
        self.body.setVisible(not self._collapsed)
        self.setMaximumHeight(self.header_height() if self._collapsed else 16777215)
        if save:
            QSettings("LabAutomation", "App").setValue(COLLAPSED_KEY, self._collapsed)
        self._show_toggle()
        if changed:
            self.collapsed_changed.emit(self._collapsed)

    def header_height(self) -> int:
        """The height of the one line left when the panel is collapsed."""
        margins = self.layout().contentsMargins()
        return (
            max(b.sizeHint().height() for b in (self.toggle_btn, self.pause_btn, self.clear_btn))
            + margins.top()
            + margins.bottom()
        )

    def text_color_of(self, level: str) -> str:
        """The colour token of a level in the theme on show (for tests and for the window)."""
        return LOG_THEMES[self._theme][level]


__all__ = [
    "LEVELS", "DEFAULT_LEVEL", "LOG_THEMES", "MAX_LINES", "LogBridge", "LogEntry", "LogPanel",
    "QtLogHandler", "contrast_ratio", "format_record", "level_number", "luminance", "saved_level",
]  # fmt: skip
