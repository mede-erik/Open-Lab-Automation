# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Window that runs a measurement and shows it live.

A thin layer over ``ola.run_view.RunModel`` (which decides what is shown and is tested without a
screen) and a ``Runner``. A timer takes the runner's events every 100 ms; the window shows:

* the state, a progress bar, time elapsed and left, and the buttons Start / Pause / Stop;
* *Results*: the table of points, growing while the measurement runs. A run with more tables (the
  sources of a time log, the readings averaged into each point, the reflections of a TDR) has a box
  to choose which one is shown, plotted and exported;
* *Plot*: any column against any other, one line per value of a third (for example efficiency
  against ``vin``, one line for each ``iout``);
* *Log*: messages, warnings and errors.

When the measurement asks something (a reading does not match the setpoint; an output that is
already on will be switched off) a **pop-up** shows the question with one button per choice; the
measurement waits until it is answered, and the pop-up closes by itself if the run is stopped.

Strings: ``frontend/lang/modules/run/<lang>.json``. Try it: ``python -m frontend.ui.RunWindow``
(simulated instruments; ``--fault`` makes the data logger disagree to see the pop-up).
"""

import html
import logging
import os
import sys
import time
from typing import Any, Callable, Dict, Optional

from PyQt6.QtCore import QByteArray, QEvent, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFontDatabase, QImage, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QCheckBox,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QStackedWidget,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from frontend.ui.efficiency_widgets import text_color
from frontend.ui.layout_utils import clamp_to_screen
from frontend.ui.module_translator import CatalogTranslator
from frontend.ui.plot_widget import LinePlot
from frontend.ui.trace_plot import SmithChart, TracePlot
from ola import bench as ola_bench
from ola.efficiency_check import in_error
from ola.measurement import MeasurementError
from ola.run_view import (
    QUESTION_CALIBRATION,
    QUESTION_EFFICIENCY,
    QUESTION_LOAD,
    QUESTION_OUTPUTS_ON,
    QUESTION_VERIFY,
    QUESTION_ZERO,
    VIEW_SMITH,
    RunModel,
    axis_key,
    format_si,
    question_kind,
    same_x,
    smith_compatible,
    trace_views,
    trace_xy,
)
from ola.runner import Runner
from ola.runs import MAIN_TABLE, csv_name, export_points_csv, export_touchstone, export_trace_csv
from frontend.core.errorhandler import show_problem
from frontend.ui.run_titles import (
    SENTENCES, axis_title, column_title, table_title, trace_title, value_text,
)  # fmt: skip

POLL_MS = 100
TIMEOUT_CLOSE_S = 15  # how long closing the window waits for the run to stop
NO_GROUP = ""


def own_text(data: Dict[str, Any], t: Callable[..., str]) -> str:
    """The text that the measurement gives as a translation key with its arguments; "" if there is
    none, or if the key is not in the catalog: the English text of the engine is shown then."""
    key = data.get("text_key")
    text = t(key, **(data.get("text_args") or {})) if key else ""
    return "" if text == key else text


def failure_text(error) -> str:
    """The message of a failed run with its code (ERROR_CODES.md): the code of the error when it
    has one (CALL-xxx, TRN-xxx...), else MEAS-006."""
    message = str(error.get("message", "")) if error else ""
    code = (error or {}).get("code") or "MEAS-006"
    code = str(code).strip("[]")
    return message if f"[{code}]" in message else f"[{code}] {message}"

# The messages of a run are also logged, so that the log panel of the main window shows them.
RUN_LOGGER = logging.getLogger("frontend.run")
RUN_LEVELS = {"error": logging.ERROR, "warning": logging.WARNING}  # any other level: INFO

class QuestionDialog(QDialog):
    """Pop-up with a question of the measurement and one button per choice.

    It cannot be dismissed with the window's close button: an answer is needed (the default choice
    is the safe one, for example *abort*). ``close_now()`` closes it without an answer, used when
    the run was stopped meanwhile."""

    def __init__(self, question: Dict[str, Any], tr: CatalogTranslator, parent=None):
        super().__init__(parent)
        self.question, self.chosen = question, None
        self._force = False
        t = tr.t
        kind = question_kind(question)
        self.setWindowTitle(t(f"run_q_{kind}_title"))
        self.setModal(True)
        layout = QVBoxLayout(self)
        data = question.get("data") or {}
        # the question is translated here (the engine's sentence is English, for the log)
        text = QLabel(self._main_text(question, kind, data, t))
        text.setWordWrap(True)
        text.setMinimumWidth(460)
        layout.addWidget(text)
        details = self._details(kind, data, t)
        if kind == QUESTION_CALIBRATION:
            connect = self._connect_sentence(data, t)
            if connect:
                then = html.escape(t("run_q_calibration_then"))
                details = f"{details}<br>{html.escape(connect)} {then}"
        if details:
            label = QLabel(details)
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setWordWrap(True)
            label.setMinimumWidth(460)  # the same width as the question: its height is the text's
            layout.addWidget(label)
        picture = self._picture(question.get("data") or {})
        if picture is not None:
            label = QLabel()
            label.setPixmap(picture)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(label)
        row = QHBoxLayout()
        row.addStretch(1)
        self.buttons: Dict[str, QPushButton] = {}
        for choice in question["choices"]:
            label = t(f"run_choice_{choice}")
            button = QPushButton(choice if label == f"run_choice_{choice}" else label)
            if choice == question.get("default"):
                button.setDefault(True)
                font = button.font()
                font.setBold(True)
                button.setFont(font)
            button.clicked.connect(lambda _c=False, c=choice: self._choose(c))
            self.buttons[choice] = button
            row.addWidget(button)
        layout.addLayout(row)
        self._t = t
        self.idle_label: Optional[QLabel] = None  # what was done because nobody answered
        self.show_idle(question.get("idle"))
        # the window is as tall as its text: the wrapped sentences need the layout to know their
        # height first, or they were cut
        layout.activate()

    @staticmethod
    def _main_text(question: Dict[str, Any], kind: str, data: Dict[str, Any], t) -> str:
        """The first sentence of the question, in the language of the application: the
        translation key the measurement gives (with its arguments), the plan of the loads from its
        table, or the calibration question; the engine's English text only when there is none."""
        if kind == QUESTION_CALIBRATION:
            return t("run_q_calibration_question")
        if data.get("kind") == "plan":
            return QuestionDialog._plan_text(data, t)
        return own_text(data, t) or question.get("text", "")

    @staticmethod
    def _plan_text(data: Dict[str, Any], t) -> str:
        """The loads planned again for the converter's voltages, one line per point."""
        lines = [t("run_q_plan_head")]
        for row in data.get("rows") or []:
            if row.get("combination") == "open":
                lines.append(t("run_q_plan_open", volts=f"{row.get('vout_v', 0.0):.3g}"))
            else:
                lines.append(t(
                    "run_q_plan_row",
                    target=f"{row['target_a']:.3g}",
                    combination=row["combination"],
                    ohm=f"{row['r_ohm']:.4g}",
                    current=f"{row['current_a']:.3g}",
                    volts=f"{row['vout_v']:.3g}",
                    changes=row.get("changes", 0),
                ))
        lines.append(t("run_q_plan_continue"))
        return "\n".join(lines)

    @staticmethod
    def _connect_sentence(data: Dict[str, Any], t) -> str:
        """How to connect the device for a VNA sweep, translated from the key the measurement
        gives (``data["connect_key"]``, with its arguments), and what stays in between
        (``data["fixture_key"]``); '' if it gives none."""
        key = data.get("connect_key") or ""
        if not key:
            return ""
        args = dict(data.get("connect_args") or {})
        if "far" in args:
            args["far"] = t(f"run_far_{args['far']}")
        text = t(key)
        if text == key:  # no translation: nothing to show rather than a key
            return ""
        try:
            text = text.format(**args)
        except (KeyError, IndexError, ValueError):
            pass
        fixture = data.get("fixture_key") or ""  # the cables or pads that the correction takes out
        return f"{text} {t(fixture)}" if fixture else text

    @staticmethod
    def _details(kind: str, data: Dict[str, Any], t) -> str:
        if kind == QUESTION_VERIFY:
            if data.get("read_value") is None:  # in overload: the question says all there is
                return ""
            return t(
                "run_q_verify_details",
                variable=data.get("variable", "?"),
                reading=data.get("reading", "?"),
                set_value=value_text("", data.get("set_value"), t),
                read_value=value_text("", data.get("read_value"), t),
                error=value_text("", data.get("error_abs"), t),
                tol_abs=value_text("", data.get("tol_abs"), t),
                tol_rel=value_text("", (data.get("tol_rel") or 0) * 100, t),
            )
        if kind == QUESTION_CALIBRATION:
            return t(
                "run_q_calibration_details",
                start=format_si(data.get("start_hz", 0), "Hz"),
                stop=format_si(data.get("stop_hz", 0), "Hz"),
                points=data.get("points", "?"),
            )
        if kind == QUESTION_ZERO:
            offset = data.get("offset")
            return t(
                "run_q_zero_back" if data.get("step") == "reconnect" else "run_q_zero_short",
                channel=data.get("channel", "?"),
                name=data.get("name", ""),
                offset="" if offset is None else f"{offset:+.6g}",
            )
        if kind == QUESTION_LOAD:
            return t(
                "run_q_load_details",
                load=data.get("load", "?"),
                description=str(data.get("formula") or data.get("description", "")),
            )
        if kind == QUESTION_EFFICIENCY:
            lines = [
                f"{html.escape(name)} = <b>{html.escape(value)}</b>"
                for name, value in (data.get("readings") or {}).items()
            ]
            found = data.get("found") or []
            if len(found) > 1:  # it was measured again: do the values change?
                values = html.escape("; ".join(found))
                lines = [t("run_q_efficiency_found", n=len(found), values=values), "", *lines]
            return "<br>".join(lines)
        if kind == QUESTION_OUTPUTS_ON:
            names = ", ".join(
                f"{o.get('variable')} ({o.get('instrument')})" for o in data.get("outputs", [])
            )
            return t("run_q_outputs_on_details", outputs=names)
        return ""

    @staticmethod
    def _picture(data: Dict[str, Any]) -> Optional[QPixmap]:
        """The drawing a question carries (``data["svg"]``: the schematic of a load to connect), on
        a white background, at most 560 pixels wide; None if there is none or it cannot be read."""
        svg = data.get("svg")
        if not isinstance(svg, str) or not svg:
            return None
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        if not renderer.isValid():
            return None
        size = renderer.defaultSize()
        if size.width() <= 0 or size.height() <= 0:
            return None
        scale = min(560 / size.width(), 4.0)
        image = QImage(
            round(size.width() * scale), round(size.height() * scale), QImage.Format.Format_ARGB32
        )
        image.fill(Qt.GlobalColor.white)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        return QPixmap.fromImage(image)

    def show_idle(self, note: Optional[Dict[str, Any]]) -> None:
        """Nobody answered for too long: say what the measurement did meanwhile (the outputs
        switched off). The question stays open."""
        text = own_text(note or {}, self._t)
        if not text or self.idle_label is not None:
            return
        self.idle_label = QLabel(text)
        self.idle_label.setWordWrap(True)
        self.idle_label.setMinimumWidth(460)
        self.idle_label.setStyleSheet(f"font-weight: bold; color: {text_color('warning', self)};")
        layout = self.layout()
        layout.insertWidget(layout.count() - 1, self.idle_label)  # above the buttons
        self.idle_label.show()  # (a hidden label has no height for the layout)
        layout.activate()
        if self.isVisible():  # as tall as its text, or the readings above would be cut
            self.resize(self.width(), max(self.height(), layout.totalHeightForWidth(self.width())))

    def _choose(self, choice: str) -> None:
        self.chosen = choice
        self._force = True
        self.done(QDialog.DialogCode.Accepted)

    def close_now(self) -> None:
        """Close without an answer (the question is no longer open)."""
        self._force = True
        self.done(QDialog.DialogCode.Rejected)

    def reject(self) -> None:  # Escape or the window's X: not an answer
        if self._force:
            super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if self._force:
            event.accept()
        else:
            event.ignore()


class RunWindow(QWidget):
    """Runs ``runner`` and shows it. Call ``start()`` (or pass ``auto_start=True``)."""

    def __init__(
        self,
        runner: Runner,
        translator: Any = None,
        run_file: Optional[str] = None,
        title: str = "",
        auto_start: bool = False,
        parent: Optional[QWidget] = None,
    ):
        """``run_file``: path of the run file written by a ``RunWriter`` listener (enables the
        CSV export of the results at the end). ``translator``: the application's translator."""
        super().__init__(parent)
        self.runner, self.run_file = runner, run_file
        self.tr_ = CatalogTranslator("run", translator)
        self._t = self.tr_.t
        self.model = RunModel()
        self._dialog: Optional[QuestionDialog] = None
        self._logs_shown = 0
        self._logs_told = 0  # how many went to the log of the application too
        self._rows_shown = 0
        self._table_columns: list = []
        self._table = MAIN_TABLE  # the table on show in Results and in Plot
        self._table_chosen = False  # the user picked it: do not change it by ourselves
        self._table_boxes: list = []  # its box, one for each of the two tabs
        self._plot_dirty = False
        self._axes_chosen = False
        self._traces_dirty = False
        self._pending_view = None  # a view the measurement asks to open with ("smith")
        self._x_axis: Optional[dict] = None  # the trace that gave the x axis of the curves
        self._tab_chosen = False  # the user picked a tab: do not switch tabs by ourselves
        self._bench_view = None  # the Benchmark tab, added when the report arrives
        self._waves_seen = 0
        self._wave_view = None  # the Waveforms tab, added when the first capture is written
        self.setWindowTitle(f"{self._t('run_title')} - {title}" if title else self._t("run_title"))
        self.resize(1000, 700)
        self._build_ui()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(POLL_MS)
        self._refresh()
        if auto_start:
            self.start()

    # ================================================================ building the window
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        self.state_label = QLabel()
        font = self.state_label.font()
        font.setBold(True)
        font.setPointSize(font.pointSize() + 2)
        self.state_label.setFont(font)
        self.start_btn = QPushButton(self._t("run_start"))
        self.pause_btn = QPushButton(self._t("run_pause"))
        self.stop_btn = QPushButton(self._t("run_stop"))
        self.export_btn = QPushButton(self._t("run_export"))
        self.start_btn.clicked.connect(self.start)
        self.pause_btn.clicked.connect(self.toggle_pause)
        self.stop_btn.clicked.connect(self.stop)
        self.export_btn.clicked.connect(self.export_csv)
        top.addWidget(self.state_label, 1)
        for button in (self.start_btn, self.pause_btn, self.stop_btn, self.export_btn):
            top.addWidget(button)
        root.addLayout(top)

        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        root.addWidget(self.progress)
        info = QHBoxLayout()
        self.message_label = QLabel()
        self.time_label = QLabel()
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        info.addWidget(self.message_label, 1)
        info.addWidget(self.time_label)
        root.addLayout(info)
        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setTextFormat(Qt.TextFormat.RichText)
        root.addWidget(self.banner)

        self.tabs = QTabWidget()
        self.table = QTableWidget(0, 0)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        results = QWidget()
        column = QVBoxLayout(results)
        column.setContentsMargins(0, 0, 0, 0)
        choice = self._table_choice()
        column.addWidget(choice)
        column.addWidget(self.table, 1)
        self.tabs.addTab(results, self._t("run_tab_results"))
        self.tabs.addTab(self._build_plot_tab(), self._t("run_tab_plot"))
        self.tabs.addTab(self._build_traces_tab(), self._t("run_tab_traces"))
        self.tabs.tabBarClicked.connect(lambda _i: setattr(self, "_tab_chosen", True))
        self.tabs.currentChanged.connect(self._tab_changed)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(5000)
        self.tabs.addTab(self.log_view, self._t("run_tab_log"))
        root.addWidget(self.tabs, 1)
        self.file_label = QLabel(self._t("run_file", path=self.run_file) if self.run_file else "")
        root.addWidget(self.file_label)

    def _table_choice(self) -> QWidget:
        """The box that chooses the table; hidden while there is only one."""
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, 0, 0)
        box = QComboBox()
        box.activated.connect(lambda _i, b=box: self.choose_table(b.currentData()))
        row.addWidget(QLabel(self._t("run_table")))
        row.addWidget(box, 1)
        bar.setVisible(False)
        self._table_boxes.append((bar, box))
        return bar

    def file_kept(self) -> bool:
        """True if the run file is there: a run that failed is deleted when it ends (``ola.runs``,
        unless the settings say to keep it), and then there is nothing to export or to read."""
        return bool(self.run_file) and os.path.isfile(self.run_file)

    def _build_plot_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(self._table_choice())
        row = QHBoxLayout()
        self.x_box, self.y_box, self.group_box = QComboBox(), QComboBox(), QComboBox()
        for label, box in (
            ("run_plot_x", self.x_box),
            ("run_plot_y", self.y_box),
            ("run_plot_group", self.group_box),
        ):
            row.addWidget(QLabel(self._t(label)))
            row.addWidget(box, 1)
            box.activated.connect(self._axes_changed)
        layout.addLayout(row)
        self.plot = LinePlot()
        self.plot.empty_text = self._t("plot_no_data")
        layout.addWidget(self.plot, 1)
        return page

    def _build_traces_tab(self) -> QWidget:
        """Curves (S-parameters, spectra, waveforms): which ones, how to show them, export."""
        page = QWidget()
        layout = QHBoxLayout(page)
        side = QVBoxLayout()
        self.trace_list = QListWidget()
        self.trace_list.setMaximumWidth(220)
        self.trace_list.itemChanged.connect(self._trace_choice_changed)
        self.view_box = QComboBox()
        self.view_box.activated.connect(lambda _i: self._draw_traces())
        self.log_x_box = QCheckBox(self._t("run_traces_log_x"))
        self.log_x_box.toggled.connect(lambda _on: self._draw_traces())
        self.csv_btn = QPushButton(self._t("run_traces_export_csv"))
        self.csv_btn.clicked.connect(self.export_trace)
        self.touchstone_btn = QPushButton(self._t("run_traces_export_touchstone"))
        self.touchstone_btn.clicked.connect(self.export_touchstone_file)
        side.addWidget(self.trace_list, 1)
        side.addWidget(QLabel(self._t("run_traces_view")))
        side.addWidget(self.view_box)
        side.addWidget(self.log_x_box)
        side.addWidget(self.csv_btn)
        side.addWidget(self.touchstone_btn)
        layout.addLayout(side)
        self.trace_plot = TracePlot()
        self.trace_plot.empty_text = self._t("plot_no_data")
        self.smith = SmithChart()
        self.trace_stack = QStackedWidget()
        self.trace_stack.addWidget(self.trace_plot)
        self.trace_stack.addWidget(self.smith)
        layout.addWidget(self.trace_stack, 1)
        return page

    # ================================================================ buttons
    def start(self) -> None:
        """Start the measurement. If it cannot start (missing instrument, invalid parameters) the
        reasons are shown and nothing is sent to any instrument."""
        try:
            self.runner.start()
        except MeasurementError as exc:
            show_problem(
                self,
                self._t("run_title"),
                self._t("run_cannot_start", errors=exc),
                code="MEAS-003",
                exception=exc,
                level="critical",
            )
        self._tick()

    def toggle_pause(self) -> None:
        if self.model.state == "paused":
            self.runner.resume()
        else:
            self.runner.pause()
        self._tick()

    def stop(self) -> None:
        self.runner.stop()
        self._tick()

    def export_csv(self) -> None:
        """Write the table on show (the points, or the one chosen) to a CSV file."""
        if not self.file_kept():
            return
        table = self._table
        name = "" if table == MAIN_TABLE else csv_name(self.run_file, table)
        path, _ = QFileDialog.getSaveFileName(self, self._t("run_export"), name, "CSV (*.csv)")
        if not path:
            return
        try:
            n = export_points_csv(self.run_file, path, table)
        except Exception as exc:
            show_problem(
                self,
                self._t("run_title"),
                self._t("run_export_failed", error=exc),
                code="MEAS-004",
                exception=exc,
                level="critical",
            )
            return
        self.banner.setText(self._t("run_export_done", n=n, path=path))

    # ================================================================ following the run
    def _tick(self) -> None:
        events = self.runner.drain()
        for event in events:
            self.model.apply(event)
        if self.model.bench is not None and self._bench_view is None:
            self._show_bench(self.model.bench)
        if self.file_kept() and self.model.tables.get("waves"):
            self._update_waves()
        if events:
            self._update_tables()
            self._update_table()
            self._update_log()
            self._plot_dirty = True
            if any(e.kind == "trace" for e in events):
                self._traces_dirty = True
        if self._plot_dirty and self.tabs.currentIndex() == 1:
            self._update_plot()
        if self._traces_dirty:
            self._update_traces()
        self._refresh()
        self._handle_questions()
        if self.model.finished and not events and self._dialog is None:
            self._timer.stop()  # nothing more can happen; the window stays as a record

    def _update_waves(self) -> None:
        """The Waveforms tab (``frontend/ui/WaveformView.py``): added at the first capture and
        refreshed when more arrive."""
        count = len(self.model.tables["waves"])
        if self._wave_view is None:
            from frontend.ui.WaveformView import WaveformView

            self._wave_view = WaveformView(
                self.run_file, self.tr_.base, lambda: self.model.points, self
            )
            self.tabs.insertTab(3, self._wave_view, self._t("run_tab_waves"))
        elif count != self._waves_seen:
            self._wave_view.refresh()
        self._waves_seen = count

    def _show_bench(self, report: Dict[str, Any]) -> None:
        """Add the Benchmark tab with the text of the timing report (see ``ola.bench``)."""
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        view.setPlainText(ola_bench.format_report(report, top=30))
        self._bench_view = view
        index = self.tabs.addTab(view, self._t("run_tab_bench"))
        if not self._tab_chosen:  # the user asked for the timing: show it at the end
            self.tabs.setCurrentIndex(index)

    def _refresh(self) -> None:
        m, state = self.model, self.model.state
        color = {
            "failed": text_color("error", self),
            "waiting": text_color("warning", self),
            "paused": text_color("warning", self),
            "finished": text_color("ok", self),
        }.get(state, text_color("muted", self))
        self.state_label.setText(
            f"<span style='color:{color}'>{self._t(f'run_state_{state}')}</span>"
        )
        running = state in ("running", "paused", "waiting", "stopping")
        self.start_btn.setEnabled(state == "idle")
        self.pause_btn.setEnabled(state in ("running", "paused"))
        self.pause_btn.setText(self._t("run_resume" if state == "paused" else "run_pause"))
        self.stop_btn.setEnabled(running and state != "stopping")
        self.export_btn.setEnabled(self.file_kept() and m.finished and bool(m.rows(self._table)))
        if m.finished and self.run_file and not self.file_kept():
            self.file_label.setText(self._t("run_file_not_kept"))
        fraction = m.fraction
        if fraction is None:
            self.progress.setRange(0, 0 if running else 1)
            self.progress.setValue(1 if m.state == "finished" else 0)  # no total: full when done
        else:
            self.progress.setRange(0, 1000)
            self.progress.setValue(int(fraction * 1000))
            self.progress.setFormat(f"{fraction * 100:.0f} %  ({m.done:g} / {m.total:g})")
        self.message_label.setText(own_text(m.message_data, self._t) or m.message)
        parts = [self._t("run_elapsed", time=m.format_duration(m.elapsed(time.time())))]
        remaining = m.remaining(time.time())
        if remaining is not None:
            parts.append(self._t("run_remaining", time=m.format_duration(remaining)))
        self.time_label.setText("   ".join(parts))
        if state == "failed" and m.error:
            reason = html.escape(self.tr_.engine(failure_text(m.error)), quote=False)
            self.banner.setText(
                f"<span style='color:{text_color('error', self)}'>"
                f"{self._t('run_failed_banner', message=reason)}</span>"
            )
        elif state in ("stopped", "finished"):
            tables = m.table_names()
            if tables and not m.points:  # a time log: the rows are in the tables of its sources
                rows = "; ".join(f"{table_title(n, self._t)}: {len(m.rows(n))}" for n in tables)
                text = self._t(f"run_{state}_rows", rows=html.escape(rows))
            else:
                text = self._t(f"run_{state}_banner", n=len(m.points))
            if m.points_in_error:
                errors = self._t("run_points_in_error", n=m.points_in_error)
                text += f" <span style='color:{text_color('error', self)}'>{errors}</span>"
            self.banner.setText(text)

    def _update_tables(self) -> None:
        """The tables the run has now: the boxes, and which one is on show. That is the main one,
        or the first of the others while (or if) the main one has no rows."""
        names = self.model.table_names()
        for bar, box in self._table_boxes:
            if [box.itemData(i) for i in range(box.count())] != names:
                box.clear()
                for name in names:
                    box.addItem(table_title(name, self._t), name)
                bar.setVisible(len(names) > 1)
        if not self._table_chosen and names:
            self._show_table(names[0])
        for _bar, box in self._table_boxes:
            box.setCurrentIndex(box.findData(self._table))

    def choose_table(self, name: str) -> None:
        """The user picked a table: it is shown, plotted and exported."""
        self._table_chosen = True
        self._show_table(name)
        self._update_tables()
        self._update_table()
        if self.tabs.currentIndex() == 1:
            self._update_plot()
        self._refresh()

    def _show_table(self, name: str) -> None:
        if name != self._table:
            self._table = name
            self._table_columns, self._rows_shown = [], 0
            self._axes_chosen, self._plot_dirty = False, True  # its columns are others

    def _column(self, name: str) -> str:
        return column_title(name, self._t)

    def _shown(self, name: str, value: Any) -> str:
        if name in SENTENCES and isinstance(value, str):
            return self.tr_.engine(value)
        return value_text(name, value, self._t)

    def _update_table(self) -> None:
        m = self.model
        rows, columns = m.rows(self._table), m.columns_of(self._table)
        if columns != self._table_columns:  # a new column appeared: draw the header again
            self._table_columns = list(columns)
            self.table.setColumnCount(len(columns) + 1)
            self.table.setHorizontalHeaderLabels(["#", *map(self._column, columns)])
            for place, name in enumerate(columns, 1):
                self.table.horizontalHeaderItem(place).setToolTip(name)
            self.table.horizontalHeader().setSectionResizeMode(
                QHeaderView.ResizeMode.ResizeToContents
            )
            self._rows_shown = 0
            self.table.setRowCount(0)
        bar = self.table.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 2
        self.table.setRowCount(len(rows))
        for row_index in range(self._rows_shown, len(rows)):
            row = rows[row_index]
            cells = [str(row_index + 1), *(self._shown(c, row.get(c)) for c in columns)]
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if in_error(row):  # an efficiency that cannot be
                    item.setForeground(QColor(text_color("error", self)))
                self.table.setItem(row_index, column, item)
        self._rows_shown = len(rows)
        if at_end:
            self.table.scrollToBottom()
        QTimer.singleShot(0, self._widen_for_table)  # after the table has laid out its columns

    def _widen_for_table(self) -> None:
        """Make the window as wide as the results table needs (never wider than the screen), so
        that the columns are not cut and there is no sideways scrolling when the screen allows.
        The width comes from the columns, not from the scroll bar: the table may be hidden behind
        another tab, and a hidden table has no up-to-date scroll bar."""
        header = self.table.horizontalHeader()
        needed = (
            sum(header.sectionSize(c) for c in range(self.table.columnCount()))
            + self.table.verticalHeader().width()
            + 2 * self.table.frameWidth()
            + 4  # slack for rounding
        )
        room = self.tabs.width() - 16  # the frame and margins of the tab page
        if needed <= room:
            return
        size = clamp_to_screen(self, QSize(self.width() + needed - room, self.height()))
        if size.width() > self.width():
            self.resize(size)
            QTimer.singleShot(0, self._widen_for_table)  # the tabs have their new width then

    def changeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().changeEvent(event)
        if event.type() == QEvent.Type.StyleChange and hasattr(self, "_timer"):
            self._recolour()

    def _recolour(self) -> None:
        """The theme changed: the coloured texts already written are written again."""
        self.log_view.clear()
        self._logs_shown = 0
        self._update_log()
        if self.model.points_in_error:
            self._rows_shown = 0
            self._update_table()
        self._refresh()

    def _update_log(self) -> None:
        colors = {"error": "error", "warning": "warning"}
        if not getattr(self.runner, "replay", False):  # a replayed run is not news
            for _stamp, level, message in self.model.logs[self._logs_told :]:
                # the main window shows it too, in its log panel
                level_no = RUN_LEVELS.get(level, logging.INFO)
                RUN_LOGGER.log(level_no, "%s: %s", self.windowTitle(), message)
            self._logs_told = len(self.model.logs)
        for stamp, level, message in self.model.logs[self._logs_shown :]:
            clock = time.strftime("%H:%M:%S", time.localtime(stamp))
            color = text_color(colors.get(level, "muted"), self)
            # the file of the run and the log of the program keep the English text
            safe = html.escape(self.tr_.engine(message), quote=False)
            word = self.tr_.engine(level.upper())
            self.log_view.appendHtml(
                f"<span style='color:{text_color('muted', self)}'>{clock}</span> "
                f"<span style='color:{color}'>{word:8s}</span> {safe}"
            )
        self._logs_shown = len(self.model.logs)

    # ================================================================ plot
    def _fill_box(self, box: QComboBox, names: list, none_label: Optional[str] = None) -> None:
        keep = box.currentData()
        box.blockSignals(True)
        box.clear()
        if none_label is not None:
            box.addItem(none_label, NO_GROUP)
        for name in names:
            box.addItem(self._column(name), name)
            box.setItemData(box.count() - 1, name, Qt.ItemDataRole.ToolTipRole)
        position = box.findData(keep)
        box.setCurrentIndex(position if position >= 0 else 0)
        box.blockSignals(False)

    def _tab_changed(self, index: int) -> None:
        """The plot is drawn when its tab is opened: the timer does not run after the end of the
        measurement, nor on a saved run."""
        if index == 1 and self._plot_dirty:
            self._update_plot()

    def _update_plot(self) -> None:
        self._plot_dirty = False
        names = self.model.numeric_columns(self._table)
        for box, none in (
            (self.x_box, None),
            (self.y_box, None),
            (self.group_box, self._t("run_plot_none")),
        ):
            if [d for d in map(box.itemData, range(box.count())) if d != NO_GROUP] != names:
                self._fill_box(box, names, none)
        if not self._axes_chosen and names:
            x, y, group = self.model.suggest_axes(self._table)
            for box, value in (
                (self.x_box, x),
                (self.y_box, y),
                (self.group_box, group or NO_GROUP),
            ):
                position = box.findData(value)
                if position >= 0:
                    box.setCurrentIndex(position)
        self._draw_plot()

    def _axes_changed(self, _index: int) -> None:
        self._axes_chosen = True
        self._draw_plot()

    def _draw_plot(self) -> None:
        x, y, group = (
            self.x_box.currentData(),
            self.y_box.currentData(),
            self.group_box.currentData(),
        )
        if x is None or y is None:
            self.plot.set_series([])
            return
        lines, table = [group] if group else None, self._table
        self.plot.set_series(
            self.model.series(x, y, lines, table, self._column, self._shown),
            self._column(x),
            self._column(y),
            crosses=self.model.crosses(x, y, lines, table, self._column, self._shown),
        )

    # ================================================================ curves
    def _update_traces(self) -> None:
        """A trace arrived: refresh the list, then draw. A new one is shown, unless it asks to be
        hidden or its x axis is not the one of the curves already shown (volts and amperes)."""
        self._traces_dirty = False
        m = self.model
        self.trace_list.blockSignals(True)
        have = [self._trace_of(self.trace_list.item(i)) for i in range(self.trace_list.count())]
        for name in m.trace_order:
            if name not in have:
                item = QListWidgetItem(trace_title(name, self._t))
                item.setData(Qt.ItemDataRole.UserRole, name)
                item.setToolTip(name)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                hidden = m.traces[name].get("meta", {}).get("hidden") or not all(
                    same_x(m.traces[name], other) for other in self._shown_traces()
                )
                item.setCheckState(Qt.CheckState.Unchecked if hidden else Qt.CheckState.Checked)
                self.trace_list.addItem(item)
                if not have and m.traces[name].get("meta", {}).get("default_view"):
                    self._pending_view = m.traces[name]["meta"]["default_view"]
                if not hidden:
                    self._use_axis_of(m.traces[name])
        self.trace_list.blockSignals(False)
        if not self._tab_chosen and len(m.points) <= 1:  # curves are the result: show them
            self.tabs.setCurrentIndex(2)
        self._draw_traces()

    @staticmethod
    def _trace_of(item: QListWidgetItem) -> str:
        """The name in the run of a curve of the list, which shows its title."""
        return item.data(Qt.ItemDataRole.UserRole)

    def _trace_choice_changed(self, item: QListWidgetItem) -> None:
        """A curve was ticked or unticked. One with another x axis takes the place of the others."""
        chosen = self.model.traces.get(self._trace_of(item))
        if chosen and item.checkState() == Qt.CheckState.Checked:
            self.trace_list.blockSignals(True)
            for i in range(self.trace_list.count()):
                other = self.trace_list.item(i)
                if not same_x(chosen, self.model.traces.get(self._trace_of(other), {})):
                    other.setCheckState(Qt.CheckState.Unchecked)
            self.trace_list.blockSignals(False)
            self._use_axis_of(chosen)
        self._draw_traces()

    def _use_axis_of(self, trace: dict) -> None:
        """When the x axis becomes that of ``trace``, it is logarithmic if the trace asks for it.
        As long as the axis stays the same, the choice of the user stays."""
        if self._x_axis is None or not same_x(self._x_axis, trace):
            self._x_axis = trace
            self.log_x_box.setChecked(bool(trace.get("meta", {}).get("log_x")))

    def _shown_traces(self) -> list:
        names = [
            self._trace_of(self.trace_list.item(i))
            for i in range(self.trace_list.count())
            if self.trace_list.item(i).checkState() == Qt.CheckState.Checked
        ]
        return [self.model.traces[n] for n in names if n in self.model.traces]

    def _draw_traces(self) -> None:
        shown = self._shown_traces()
        kinds = {t["kind"] for t in shown}
        views = trace_views("complex" if "complex" in kinds else "real")
        if [self.view_box.itemData(i) for i in range(self.view_box.count())] != views:
            keep = self.view_box.currentData()
            self.view_box.clear()
            for view in views:
                self.view_box.addItem(self._t(f"run_view_{view}"), view)
            position = self.view_box.findData(keep)
            self.view_box.setCurrentIndex(max(position, 0))
        self._gate_smith(shown)
        if self._pending_view:  # the first time: the view the measurement wants
            position = self.view_box.findData(self._pending_view)
            if position >= 0:
                self.view_box.setCurrentIndex(position)
            self._pending_view = None
        view = self.view_box.currentData() or views[0]
        if view == VIEW_SMITH and not smith_compatible(shown):
            self.view_box.setCurrentIndex(0)  # data the chart cannot show: back to a plain view
            view = self.view_box.currentData() or views[0]
        has_export = self.file_kept() and bool(self.model.traces)
        self.csv_btn.setEnabled(has_export and self.trace_list.currentRow() >= 0)
        self.touchstone_btn.setEnabled(has_export and self._touchstone_names() != {})
        if view == VIEW_SMITH:
            self.trace_stack.setCurrentWidget(self.smith)
            self.smith.set_curves(
                [(trace_title(t["name"], self._t), *trace_xy(t, view))
                 for t in shown if t["kind"] == "complex"]
            )
            return
        self.trace_stack.setCurrentWidget(self.trace_plot)
        curves, limits, meta = [], [], {}
        curve_axes, limit_axes, axis_labels = [], [], {}
        for t in shown:
            x, y = trace_xy(t, view if t["kind"] == "complex" else "value")
            curves.append((trace_title(t["name"], self._t), x, y))
            meta = meta or t.get("meta", {})
            key = axis_key(t, view)  # curves of the same kind share a y scale
            curve_axes.append(key)
            if t["kind"] == "complex":
                axis_labels.setdefault(key, self._t(f"run_view_{view}"))
            else:
                axis_labels.setdefault(key, self._axis(t) or trace_title(t["name"], self._t))
            wanted = t.get("meta", {}).get("limits") or {}
            if wanted.get("view") == view:
                for edge in ("min", "max"):
                    if wanted.get(edge):
                        xs, ys = zip(*wanted[edge])
                        limits.append((self._t("run_traces_limit"), list(xs), list(ys)))
                        limit_axes.append(key)
        ylabel = self._axis({"meta": meta}) if view == "value" else self._t(f"run_view_{view}")
        self.trace_plot.set_curves(
            curves,
            self._axis({"meta": meta}, "xlabel"),
            ylabel,
            limits,
            log_x=self.log_x_box.isChecked(),
            x_unit=meta.get("x_unit", ""),
            curve_axes=curve_axes,
            limit_axes=limit_axes,
            axis_labels=axis_labels,
        )

    def _axis(self, trace: dict, which: str = "ylabel") -> str:
        """The label that the measurement gives to an axis of ``trace``, translated ('' if none)."""
        return axis_title(trace.get("meta", {}).get(which) or "", self._t)

    def _gate_smith(self, shown: list) -> None:
        """The Smith chart can be chosen only if every shown trace is complex: otherwise its entry
        is greyed out, with the reason as a tip."""
        index = self.view_box.findData(VIEW_SMITH)
        if index < 0:
            return
        item = self.view_box.model().item(index)
        ok = smith_compatible(shown)
        item.setEnabled(ok)
        item.setToolTip("" if ok else self._t("run_view_smith_unavailable"))

    def _touchstone_names(self) -> dict:
        """The S-parameter traces of the run (complex traces called S11, S21, S12, S22)."""
        return {
            n: n
            for n in ("S11", "S21", "S12", "S22")
            if n in self.model.traces and self.model.traces[n]["kind"] == "complex"
        }

    def export_trace(self) -> None:
        """Write the selected trace to CSV."""
        item = self.trace_list.currentItem()
        if not self.file_kept() or item is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, self._t("run_traces_export_csv"), f"{self._trace_of(item)}.csv", "CSV (*.csv)"
        )
        if path:
            self._export(lambda: export_trace_csv(self.run_file, path, self._trace_of(item)), path)

    def export_touchstone_file(self) -> None:
        """Write the S-parameters of the run as a Touchstone file."""
        names = self._touchstone_names()
        if not self.file_kept() or not names:
            return
        ports = 2 if set(names) - {"S11"} else 1
        path, _ = QFileDialog.getSaveFileName(
            self,
            self._t("run_traces_export_touchstone"),
            f"result.s{ports}p",
            f"Touchstone (*.s{ports}p)",
        )
        if path:
            self._export(lambda: export_touchstone(self.run_file, path, names), path)

    def _export(self, action, path: str) -> None:
        try:
            action()
        except Exception as exc:
            show_problem(
                self,
                self._t("run_title"),
                self._t("run_export_failed", error=exc),
                code="MEAS-004",
                exception=exc,
                level="critical",
            )
            return
        self.banner.setText(self._t("run_traces_export_done", path=path))

    # ================================================================ questions
    def _handle_questions(self) -> None:
        """Show the oldest open question in a pop-up; close the pop-up if it is no longer open."""
        questions = self.runner.pending_questions
        if self._dialog is not None:
            shown = [q for q in questions if q["id"] == self._dialog.question["id"]]
            if shown:
                self._dialog.show_idle(shown[0].get("idle"))
                return
            self._dialog.close_now()
            self._dialog = None
        if not questions:
            return
        dialog = QuestionDialog(questions[0], self.tr_, self)
        dialog.finished.connect(lambda _r, d=dialog: self._answered(d))
        self._dialog = dialog
        dialog.open()

    def _answered(self, dialog: QuestionDialog) -> None:
        if dialog.chosen is not None:
            try:
                self.runner.answer(dialog.question["id"], dialog.chosen)
            except MeasurementError:
                pass  # it was closed meanwhile (the run was stopped)
        if self._dialog is dialog:
            self._dialog = None
        self._tick()

    # ================================================================ closing
    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if self.model.state in ("running", "paused", "waiting", "stopping"):
            answer = QMessageBox.question(self, self._t("run_title"), self._t("run_confirm_close"))
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.runner.stop()
            self.runner.join(TIMEOUT_CLOSE_S)
        self._timer.stop()
        event.accept()


def main(argv: Optional[list] = None) -> int:
    """Run the demo efficiency measurement on simulated instruments."""
    from ola.demo_lab import INSTRUMENTS, DemoHandle, DemoLab, demo_params
    from ola.registry import default_registry

    argv = list(sys.argv[1:] if argv is None else argv)
    app = QApplication.instance() or QApplication(sys.argv)
    lab = DemoLab(delay_s=0.05, vin_error=0.2 if "--fault" in argv else 0.0)
    lab.errors_left = 2 if "--fault" in argv else -1  # a few wrong readings, then fine
    registry = default_registry()
    measurement = registry.create("efficiency", demo_params(samples=3, interval_s=0.2))
    handles = [DemoHandle(name, lab) for name in INSTRUMENTS]
    runner = Runner(measurement, {"instruments": handles})
    window = RunWindow(runner, title="demo")
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
