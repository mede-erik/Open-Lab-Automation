# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Tests of the run window with the simulated lab (no screen needed, see conftest.py)."""

import glob
import json
import os
import re
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QMouseEvent  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel, QMessageBox  # noqa: E402

from frontend.core.Translator import Translator  # noqa: E402
from frontend.ui import RunWindow as run_module  # noqa: E402
from frontend.ui.efficiency_widgets import text_color  # noqa: E402
from frontend.ui.plot_widget import LinePlot  # noqa: E402
from frontend.ui.RunWindow import QuestionDialog, RunWindow  # noqa: E402
from frontend.ui.theme_utils import changing_the_look  # noqa: E402
from frontend.ui.trace_plot import TracePlot  # noqa: E402
from ola.demo_lab import INSTRUMENTS, DemoHandle, DemoLab, demo_params  # noqa: E402
from ola.registry import default_registry  # noqa: E402
from ola.runner import Runner  # noqa: E402
from ola.runs import RunWriter  # noqa: E402

LANG_DIR = os.path.join(os.path.dirname(run_module.__file__), "..", "lang", "modules", "run")


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def make(lab=None, listeners=(), **runner_kw):
    lab = lab or DemoLab()
    m = default_registry(user_dir="/nonexistent").create("efficiency", demo_params(interval_s=0.02))
    handles = [DemoHandle(n, lab) for n in INSTRUMENTS]
    return Runner(m, {"instruments": handles}, listeners=listeners, **runner_kw), lab


def pump(app, condition, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def windows(app):
    opened = []
    yield opened
    for w in opened:
        w.runner.stop()
        w.runner.join(5)
        w._timer.stop()
        w.model.state = "finished"  # so that closing does not ask
        w.close()


def window(windows, runner, **kw):
    w = RunWindow(runner, **kw)
    windows.append(w)
    return w


# ---- translations -----------------------------------------------------------------------------
def _catalogs():
    out = {}
    for path in sorted(glob.glob(os.path.join(LANG_DIR, "*.json"))):
        with open(path, encoding="utf-8") as f:
            out[os.path.basename(path)[:-5]] = json.load(f)
    return out


def test_languages_have_the_same_keys_and_placeholders():
    catalogs = _catalogs()
    assert set(catalogs) >= {"en", "it", "fr", "es", "de"}
    for lang, data in catalogs.items():
        assert set(data) == set(catalogs["en"]), lang
        for key, text in data.items():
            assert text.strip(), (lang, key)
            assert set(re.findall(r"\{(\w+)\}", text)) == set(
                re.findall(r"\{(\w+)\}", catalogs["en"][key])
            ), (lang, key)


def test_every_key_used_by_the_window_exists():
    source = open(run_module.__file__, encoding="utf-8").read()
    used = set(re.findall(r'"(run_[a-z_0-9]+)"', source))
    states = ["idle", "running", "paused", "waiting", "stopping", "finished", "stopped", "failed"]
    used |= {f"run_state_{s}" for s in states}
    used |= {f"run_q_{k}_title" for k in ("verify", "outputs_on", "calibration", "generic")}
    used |= {f"run_choice_{c}" for c in ("retry", "abort", "skip", "continue")}
    assert sorted(used - set(_catalogs()["en"])) == []


# ---- a whole run ------------------------------------------------------------------------------
def test_a_run_fills_table_plot_and_log(app, windows, tmp_path):
    runner, _ = make()
    path = tmp_path / "run.jsonl"
    runner.add_listener(RunWriter(path, RunWriter.header_for(runner)))
    w = window(windows, runner, run_file=str(path), auto_start=True)
    assert pump(app, lambda: w.model.finished)
    assert w.model.state == "finished"
    assert w.table.rowCount() == 9 and len(w.model.points) == 9
    assert w.table.columnCount() == len(w.model.columns) + 1
    assert w.progress.value() == 1000
    assert "9" in w.banner.text()
    assert not w.start_btn.isEnabled() and not w.stop_btn.isEnabled()
    assert w.export_btn.isEnabled()
    w.tabs.setCurrentIndex(1)
    w._plot_dirty = True
    w._tick()
    assert (w.x_box.currentData(), w.y_box.currentData()) == ("vin", "efficiency")
    assert len(w.plot.series) == 3  # one line for each iout
    from ola.measurement import Event

    w.model.apply(Event("log", {"level": "warning", "message": "careful <b>"}))
    w._update_log()
    assert "WARNING" in w.log_view.toPlainText() and "careful <b>" in w.log_view.toPlainText()


def test_an_impossible_efficiency_opens_a_popup_and_the_skipped_point_is_a_red_cross(
    app, windows, monkeypatch
):
    monkeypatch.setattr("ola.demo_lab.EFFICIENCY", 1.25)  # the input current is read too low
    runner, _ = make()
    w = window(windows, runner, auto_start=True)
    assert pump(app, lambda: w._dialog is not None)
    first = w._dialog
    assert first.windowTitle() == w._t("run_q_efficiency_title") != "run_q_efficiency_title"
    texts = " ".join(label.text() for label in first.findChildren(QLabel))
    assert "125 %" in texts and "iin@daq (channel 102)" in texts
    assert [b.text() for b in first.buttons.values()] == [
        w._t(f"run_choice_{c}") for c in ("remeasure", "skip_point", "abort")
    ]
    assert not any(b.text().startswith("run_") for b in first.buttons.values())
    first.buttons["remeasure"].click()
    assert pump(app, lambda: w._dialog not in (None, first))
    texts = " ".join(label.text() for label in w._dialog.findChildren(QLabel))
    assert w._t("run_q_efficiency_found", n=2, values="125 %; 125 %") in texts
    monkeypatch.setattr("ola.demo_lab.EFFICIENCY", 0.9)  # the next points are good
    w._dialog.buttons["skip_point"].click()
    assert pump(app, lambda: w.model.finished)
    assert w.model.state == "finished" and w.model.points_in_error == 1
    assert w._t("run_points_in_error", n=1) in w.banner.text()
    column = w.model.columns.index("efficiency") + 1
    assert w.table.item(0, column).text() == "125"  # what was measured is there, in red
    assert w.table.item(0, column).foreground().color().name() == text_color("error", w)
    assert w.table.item(1, column).foreground().color().name() != text_color("error", w)
    assert "[MEAS-011]" in w.log_view.toPlainText()
    # the plot: a cross apart from the lines
    w.tabs.setCurrentIndex(1)
    assert sum(len(xs) for _label, xs, _ys in w.plot.series) == 8
    ((x, y, text),) = w.plot.crosses.items
    assert x == w.model.points[0]["vin"] and y == pytest.approx(125)
    assert text[0] == "#1: efficiency 125 % >= 100 %" and "Efficiency = 125" in text[1]


@pytest.mark.parametrize("lang,words", [("it", "uscite spente (vin)"), ("de", "(vin)")])
def test_the_popup_says_that_the_outputs_were_switched_off(app, windows, monkeypatch, lang, words):
    monkeypatch.setattr("ola.demo_lab.EFFICIENCY", 1.25)
    p = demo_params(interval_s=0.0)
    p["variables"][0]["output"] = {
        "on": {"instrument": "psu1", "call": "output_on"},
        "off": {"instrument": "psu1", "call": "output_off"},
    }
    p["startup"], p["shutdown"] = [], []
    p["timing"]["answer_timeout_min"] = 0.01
    lab = DemoLab()
    module = default_registry(user_dir="/nonexistent").create("efficiency", p)
    runner = Runner(module, {"instruments": [DemoHandle(n, lab) for n in INSTRUMENTS]})
    w = window(windows, runner, translator=Translator(default_lang=lang), auto_start=True)
    assert pump(app, lambda: w._dialog is not None)
    popup = w._dialog
    assert popup.idle_label is None
    assert pump(app, lambda: popup.idle_label is not None and popup.idle_label.isVisible())
    assert w._dialog is popup  # the same question, still open
    text = popup.idle_label.text()
    assert text == w._t("run_q_idle", minutes="0.01", names="vin") and words in text
    for label in popup.findChildren(QLabel):  # no text is cut
        assert label.height() >= label.heightForWidth(label.width()), label.text()
    monkeypatch.setattr("ola.demo_lab.EFFICIENCY", 0.9)
    popup.buttons["remeasure"].click()
    assert pump(app, lambda: w.model.finished)
    assert w.model.state == "finished" and w.model.points_in_error == 0
    log = w.log_view.toPlainText()
    assert "nobody answered" not in log and "0.01 min" in log  # in the language of the window


def cross_plot(app, crosses, series=(("a", [1, 2, 3], [90, 91, 92]),)):
    plot = LinePlot()
    plot.resize(500, 300)
    plot.set_series(series, "iout", "efficiency", crosses=crosses)
    plot.grab()  # draws it
    return plot


def move(plot, pos, click=False):
    kind = QEvent.Type.MouseButtonPress if click else QEvent.Type.MouseMove
    button = Qt.MouseButton.LeftButton if click else Qt.MouseButton.NoButton
    event = QMouseEvent(kind, pos, plot.mapToGlobal(pos), button, button,
                        Qt.KeyboardModifier.NoModifier)  # fmt: skip
    (plot.mousePressEvent if click else plot.mouseMoveEvent)(event)


def assert_on_paper(plot, image):
    """The box of the text has the colour of the paper, not the one of a curve or of the grid."""
    box = plot.crosses.box
    assert QRectF(plot.rect()).contains(box)
    corner = QColor(image.pixel(int(box.left()) + 4, int(box.top()) + 3))  # above the text
    assert corner == plot.palette().base().color()


@pytest.mark.parametrize("x", [1.0, 3.0])
def test_the_text_of_a_cross_goes_where_there_is_room(app, x):
    """On its right, or on its left near the right edge of the plot."""
    plot = cross_plot(app, [(x, 120.0, ["#2: 120 %"])])
    move(plot, plot.crosses.places[0])
    image = plot.grab().toImage()
    box, (place,) = plot.crosses.box, plot.crosses.places
    assert box.left() > place.x() if x == 1.0 else box.right() < place.x()
    assert_on_paper(plot, image)


@pytest.mark.parametrize("kind", ["run", "comparison"])
def test_a_cross_shows_its_text_under_the_mouse_and_keeps_it_after_a_click(app, kind):
    crosses = [(2.0, 120.0, ["#2: efficiency 120 % >= 100 %", "iout = 2"])]
    if kind == "run":
        plot = cross_plot(app, crosses)
    else:
        plot = TracePlot()
        plot.resize(500, 300)
        plot.set_curves([("a", [1, 2, 3], [90, 91, 92])], "iout", "efficiency", crosses=crosses)
    without = plot.grab().toImage()
    (place,) = plot.crosses.places
    red = QColor(without.pixel(place.toPoint()))
    assert red.red() > 180 and red.green() < 120  # the middle of the X
    move(plot, place + QPointF(4, 3))
    text = plot.grab().toImage()
    assert plot.crosses.hover == 0 and text != without  # the text is there
    assert_on_paper(plot, text)
    move(plot, place + QPointF(60, 0))
    plot.grab()
    assert plot.crosses.hover is None and plot.crosses.box is None
    move(plot, place, click=True)
    move(plot, place + QPointF(60, 0))
    assert plot.crosses.selected == 0
    move(plot, place + QPointF(60, 0), click=True)  # elsewhere: it goes away
    assert plot.crosses.selected is None


def test_a_cross_near_the_line_is_in_the_scale_and_a_far_one_is_at_the_edge(app):
    near = cross_plot(app, [(2.0, 120.0, ["x"])])
    assert near.ranges() == (1, 3, 90, 121.5)  # a little room above the cross
    assert near.crosses.places[0].y() > 14 + near.crosses.SIZE  # where it is, not at the edge
    far = cross_plot(app, [(4.0, 5000.0, ["x"])])
    _x0, x1, _y0, y1 = far.ranges()
    assert x1 == 4.0 and y1 < 150  # the line is not flattened
    assert far.crosses.places[0].y() < 40  # the top of the plot


@pytest.mark.parametrize("plot_type", ["run", "comparison"])
def test_a_plot_with_only_points_in_error_has_their_crosses(app, plot_type):
    crosses = [(1.0, 120.0, ["x"]), (2.0, 125.0, ["y"])]
    if plot_type == "run":
        plot = cross_plot(app, crosses, series=())
    else:
        plot = TracePlot()
        plot.set_curves([], "a", "b", crosses=crosses)
        plot.grab()
    assert len(plot.crosses.places) == 2 and plot.ranges() == (1.0, 2.0, 119.75, 125.25)


def test_a_run_with_no_point_in_error_says_nothing_of_it(app, windows):
    runner, _ = make()
    w = window(windows, runner, auto_start=True)
    assert pump(app, lambda: w.model.finished)
    assert w.model.points_in_error == 0 and "span" not in w.banner.text()


def test_pause_and_resume(app, windows):
    lab = DemoLab(delay_s=0.02)
    runner, _ = make(lab)
    w = window(windows, runner, auto_start=True)
    assert pump(app, lambda: w.model.state == "running")
    w.toggle_pause()
    assert pump(app, lambda: w.model.state == "paused")
    assert w.pause_btn.text() == w._t("run_resume")
    w.toggle_pause()
    assert pump(app, lambda: w.model.state == "running")
    w.stop()
    assert pump(app, lambda: w.model.finished)
    assert w.model.state == "stopped"


def test_cannot_start_shows_the_reason_and_sends_nothing(app, windows, monkeypatch):
    m = default_registry(user_dir="/nonexistent").create("efficiency", demo_params())
    runner = Runner(m, {})  # no instruments bound
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: shown.append(a[2])))
    w = window(windows, runner)
    w.start()
    assert shown and "instruments" in shown[0]
    assert w.model.state == "idle" and w.start_btn.isEnabled()


# ---- pop-ups ----------------------------------------------------------------------------------
def test_a_mismatch_opens_a_popup_and_the_answer_goes_to_the_run(app, windows):
    lab = DemoLab(vin_error=0.2)
    lab.errors_left = 2  # two wrong readings, then fine
    runner, _ = make(lab)
    w = window(windows, runner, auto_start=True)
    assert pump(app, lambda: w._dialog is not None)
    dialog = w._dialog
    assert isinstance(dialog, QuestionDialog)
    assert set(dialog.buttons) == {"retry", "abort", "skip"}
    assert dialog.buttons["abort"].isDefault()  # the safe choice is the default
    assert w.model.state in ("waiting", "running")
    while not w.model.finished:  # the logger is wrong for two readings: answer every question
        if w._dialog is not None:
            w._dialog.buttons["retry"].click()
        pump(app, lambda: w.model.finished or w._dialog is not None, timeout=5)
    assert w.model.state == "finished"
    assert w.model.answers and w.model.answers[0]["choice"] == "retry"


def test_abort_in_the_popup_stops_the_run(app, windows):
    runner, lab = make(DemoLab(vin_error=0.2))
    w = window(windows, runner, auto_start=True)
    assert pump(app, lambda: w._dialog is not None)
    w._dialog.buttons["abort"].click()
    assert pump(app, lambda: w.model.finished)
    assert w.model.state == "stopped"


def test_stopping_closes_the_popup_by_itself(app, windows):
    runner, _ = make(DemoLab(vin_error=0.2))
    w = window(windows, runner, auto_start=True)
    assert pump(app, lambda: w._dialog is not None)
    w.stop()
    assert pump(app, lambda: w._dialog is None and w.model.finished)
    assert w.model.state == "stopped"


def test_the_popup_cannot_be_dismissed_without_an_answer(app):
    q = {
        "id": "q",
        "text": "Sure?",
        "choices": ["continue", "abort"],
        "default": "abort",
        "data": {},
    }
    from frontend.ui.module_translator import CatalogTranslator

    d = QuestionDialog(q, CatalogTranslator("run", lang="en"))
    d.show()
    d.reject()  # Escape
    d.close()  # the X of the window
    assert d.isVisible() and d.chosen is None
    d.close_now()
    assert not d.isVisible()


def test_closing_while_running_asks_first(app, windows, monkeypatch):
    runner, _ = make(DemoLab(delay_s=0.02))
    w = window(windows, runner, auto_start=True)
    assert pump(app, lambda: w.model.state == "running")
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No)
    )
    assert not w.close()
    assert not runner.stop_event.is_set()
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    )
    assert w.close()
    assert runner.stop_event.is_set()


# ---- curves -------------------------------------------------------------------------------------
import cmath  # noqa: E402
import math  # noqa: E402

from ola.measurement import Role  # noqa: E402
from tests.measurement_helpers import Scripted  # noqa: E402

FREQ = [1e6 * 10 ** (k / 20) for k in range(0, 61)]  # 1 MHz .. 1 GHz, logarithmic


def cable_s21(loss_per_ghz_db=1.0, delay_s=5e-9):
    return [
        cmath.rect(10 ** (-loss_per_ghz_db * math.sqrt(f / 1e9) / 20), -2 * math.pi * f * delay_s)
        for f in FREQ
    ]


def trace_runner(limits=None, kind="complex"):
    """A measurement that only produces curves: S21 of a cable and S11 of an antenna."""

    def run(ctx):
        meta = {"xlabel": "Frequency", "x_unit": "Hz", "log_x": True}
        if limits:
            meta["limits"] = limits
        ctx.emit_trace("S21", FREQ, cable_s21(), kind="complex", **meta)
        s11 = [cmath.rect(0.1 + 0.8 * k / 60, -k / 8) for k in range(61)]
        ctx.emit_trace("S11", FREQ, s11, kind="complex", x_unit="Hz")
        ctx.emit_trace("temperature", FREQ, [20.0 + k / 10 for k in range(61)], x_unit="Hz")

    return Runner(Scripted(run, roles=(Role("instruments", "any", required=False),)), {})


def test_curves_appear_in_their_tab_and_switch_view(app, windows):
    runner = trace_runner()
    w = window(windows, runner, auto_start=True)
    assert pump(app, lambda: w.model.finished)
    w._tick()
    assert w.trace_list.count() == 3
    assert w.tabs.currentIndex() == 2  # a measurement of curves only: its curves are shown
    assert w.log_x_box.isChecked()  # the module asked for a logarithmic axis
    assert [w.view_box.itemData(i) for i in range(w.view_box.count())][0] == "magnitude_db"
    assert len(w.trace_plot.curves) == 3 and w.trace_plot.log_x
    # only S21 is shown: untick the others
    for i in (1, 2):
        w.trace_list.item(i).setCheckState(Qt.CheckState.Unchecked)
    assert [c[0] for c in w.trace_plot.curves] == ["S21"]
    w.view_box.setCurrentIndex(w.view_box.findData("loss_db"))
    w._draw_traces()
    assert w.trace_plot.ylabel == "Loss (dB)"
    assert all(y > 0 for y in w.trace_plot.curves[0][2])  # a loss is positive
    w.view_box.setCurrentIndex(w.view_box.findData("smith"))
    w._draw_traces()
    assert w.trace_stack.currentWidget() is w.smith and len(w.smith.curves) == 1


def test_a_real_trace_alone_has_one_view(app, windows):
    runner = trace_runner()
    w = window(windows, runner, auto_start=True)
    assert pump(app, lambda: w.model.finished)
    w._tick()
    for i in (0, 1):
        w.trace_list.item(i).setCheckState(Qt.CheckState.Unchecked)
    assert w.view_box.count() == 1 and w.view_box.itemData(0) == "value"


def test_limits_from_the_measurement_are_drawn_when_the_view_matches(app, windows):
    limits = {"view": "loss_db", "max": [[1e6, 0.5], [1e9, 1.5]]}
    w = window(windows, trace_runner(limits), auto_start=True)
    assert pump(app, lambda: w.model.finished)
    w._tick()
    assert w.trace_plot.limits == []  # the view is magnitude: not the one the limit is for
    w.view_box.setCurrentIndex(w.view_box.findData("loss_db"))
    w._draw_traces()
    assert len(w.trace_plot.limits) == 1 and w.trace_plot.limits[0][2] == [0.5, 1.5]


def test_export_of_curves(app, windows, tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QFileDialog

    from ola import rf

    runner = trace_runner()
    path = tmp_path / "run.jsonl"
    runner.add_listener(RunWriter(path, RunWriter.header_for(runner)))
    w = window(windows, runner, run_file=str(path), auto_start=True)
    assert pump(app, lambda: w.model.finished)
    w._tick()
    assert w.touchstone_btn.isEnabled()
    csv_path, s2p = str(tmp_path / "s21.csv"), str(tmp_path / "cable.s2p")
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (csv_path, ""))
    )
    w.trace_list.setCurrentRow(0)  # S21
    w.export_trace()
    assert open(csv_path).readline().strip() == "x,re,im,magnitude_db,phase_deg"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (s2p, "")))
    w.export_touchstone_file()
    freq, params, _ = rf.read_touchstone(s2p)
    assert len(freq) == 61 and set(params) == {"S11", "S21", "S12", "S22"}
    assert "Saved" in w.banner.text()


def test_the_smith_chart_reads_impedance_under_the_mouse(app):
    from frontend.ui.trace_plot import SmithChart

    chart = SmithChart()
    chart.set_curves([("S11", [0.0, 1 / 3], [0.0, 0.0])])
    assert "Z = 50 + j0 ohm" in chart.readout(0.01, 0.0)
    assert "Z = 100 + j0 ohm" in chart.readout(0.33, 0.0)
    assert SmithChart().readout(0, 0) is None


def test_the_trace_plot_reads_values_and_ignores_a_log_axis_with_zero(app):
    from frontend.ui.trace_plot import TracePlot

    plot = TracePlot()
    plot.set_curves([("a", [1e6, 2e6], [1.0, 2.0])], x_unit="Hz", log_x=True)
    assert plot.log_x and plot.readout(1.9e6) == ["a: 2  @ 2 MHz"]
    plot.set_curves([("a", [0.0, 2e6], [1.0, 2.0])], x_unit="Hz", log_x=True)
    assert not plot.log_x  # zero cannot be on a logarithmic axis


def test_a_cable_run_in_the_window_shows_the_loss_and_asks_about_calibration(app, windows):
    """The whole path: the cable measurement, its question pop-up, and the curves it makes."""
    from ola.registry import default_registry
    from ola.sim_vna import SimVna
    from tests.test_cable import PARAMS

    p = dict(PARAMS, confirm_setup=True, limits={"max": 3.0}, also_s11=True)
    m = default_registry(user_dir="/nonexistent").create("cable", p)
    w = window(windows, Runner(m, {"vna": [SimVna(length_m=2.0)]}), auto_start=True)
    assert pump(app, lambda: w._dialog is not None)
    from PyQt6.QtWidgets import QLabel

    labels = [lab.text() for lab in w._dialog.findChildren(QLabel)]
    assert any("calibrated" in text for text in labels)  # the question of the measurement
    assert any("Sweep:" in text and "1 MHz" in text for text in labels)  # the structured summary
    w._dialog.buttons["continue"].click()
    assert pump(app, lambda: w.model.finished)
    w._tick()
    assert w.model.state == "finished"
    shown = [c[0] for c in w.trace_plot.curves]
    assert shown == ["Loss (dB)"]  # the raw S-parameters and the delay start hidden
    assert len(w.trace_plot.limits) == 1  # the limit of the measurement is drawn
    assert w.trace_list.count() >= 5 and w.touchstone_btn.isEnabled() is False  # no run file here
    row = w.model.points[0]
    assert row["verdict"] == "PASS" and row["cable"] == "RG58 #3"


def test_a_filter_run_shows_s21_in_db_with_its_mask(app, windows):
    """The filter's S21 is the visible curve, in dB, with the mask dashed on top of it."""
    from ola.registry import default_registry
    from ola.sim_vna import SimVna

    p = {
        "filter": {"type": "lowpass", "label": "LPF"},
        "sweep": {"start_hz": 1e6, "stop_hz": 400e6, "points": 200, "scale": "linear"},
        "limits": {"bands": [{"from": 250e6, "to": 400e6, "max": -30}]},
        "confirm_setup": False,
    }
    m = default_registry(user_dir="/nonexistent").create("filter", p)
    w = window(
        windows,
        Runner(m, {"vna": [SimVna(filter_type="lowpass", filter_f0_hz=100e6)]}),
        auto_start=True,
    )
    assert pump(app, lambda: w.model.finished)
    w._tick()
    assert w.model.state == "finished"
    assert w.view_box.currentData() == "magnitude_db"
    assert [c[0] for c in w.trace_plot.curves] == ["S21"]
    assert len(w.trace_plot.limits) == 1 and w.trace_plot.ylabel == "Magnitude (dB)"
    assert w.model.points[0]["verdict"] == "PASS" and "cutoff_hz" in w.model.points[0]


def test_an_antenna_run_opens_on_the_smith_chart(app, windows):
    """The antenna measurement asks for the Smith chart: the window opens on it."""
    from ola.registry import default_registry
    from ola.sim_vna import SimVna

    p = {
        "sweep": {"start_hz": 800e6, "stop_hz": 950e6, "points": 200, "scale": "linear"},
        "confirm_setup": False,
    }
    m = default_registry(user_dir="/nonexistent").create("antenna", p)
    w = window(windows, Runner(m, {"vna": [SimVna(termination="antenna")]}), auto_start=True)
    assert pump(app, lambda: w.model.finished)
    w._tick()
    assert w.view_box.currentData() == "smith" and w.trace_stack.currentWidget() is w.smith
    assert [c[0] for c in w.smith.curves] == ["S11"] and len(w.smith.curves[0][1]) == 200
    w.view_box.setCurrentIndex(w.view_box.findData("magnitude_db"))  # the user can still change it
    w._draw_traces()
    assert w.view_box.currentData() == "magnitude_db"


def test_the_compression_curve_of_an_amplifier_can_be_shown_on_its_own(app, windows):
    """Gain against input power shares no axis with the frequency curves: select it alone."""
    from ola.registry import default_registry
    from ola.sim_vna import SimAmplifier

    p = {
        "sweep": {
            "start_hz": 800e6,
            "stop_hz": 940e6,
            "points": 71,
            "scale": "linear",
            "power_dbm": -30,
        },
        "compression": {"frequency_hz": 868e6, "start_dbm": -40, "stop_dbm": -5, "step_db": 1},
        "confirm_setup": False,
    }
    m = default_registry(user_dir="/nonexistent").create("amplifier", p)
    w = window(windows, Runner(m, {"vna": [SimAmplifier()]}), auto_start=True)
    assert pump(app, lambda: w.model.finished)
    w._tick()
    assert w.model.state == "finished" and w.model.points[0]["p1db_input_dbm"] < -10
    names = [curve_of(w.trace_list.item(i)) for i in range(w.trace_list.count())]
    assert "gain_vs_power_db" in names
    for i, name in enumerate(names):
        w.trace_list.item(i).setCheckState(
            Qt.CheckState.Checked if name == "gain_vs_power_db" else Qt.CheckState.Unchecked
        )
    assert [c[0] for c in w.trace_plot.curves] == ["Gain vs power (dB)"]
    assert w.trace_plot.xlabel == "Input power (dBm)" and w.trace_plot.ylabel == "Gain (dB)"
    assert not w.trace_plot.log_x


def test_the_question_of_a_load_shows_its_description_and_its_schematic(app):
    """The manual question of the resistive-efficiency measurement carries a drawing of the load."""
    from PyQt6.QtGui import QPixmap
    from PyQt6.QtWidgets import QLabel

    from frontend.ui.module_translator import CatalogTranslator
    from ola.labels import render_svg
    from ola.resistors import describe, parse_load, schematic

    load = parse_load(
        {
            "name": "10+(22||47)",
            "series": [
                {"r_ohm": 10, "tol_pct": 1, "power_w": 5},
                {"parallel": [{"r_ohm": 22}, {"r_ohm": 47}]},
            ],
        }
    )
    question = {
        "id": "q1",
        "text": "Connect the load '10+(22||47)'",
        "choices": ["continue", "abort"],
        "default": "abort",
        "data": {
            "kind": "load",
            "load": load.name,
            "r_ohm": load.resistance()[0],
            "description": describe(load),
            "svg": render_svg(schematic(load)),
        },
    }
    d = QuestionDialog(question, CatalogTranslator("run", lang="en"))
    assert d.windowTitle() == "Connect the load"
    labels = d.findChildren(QLabel)
    details = [x.text() for x in labels if "10+(22||47)" in x.text() and "<b>" in x.text()]
    assert details and "in parallel with" in details[0] and "ground" in details[0]
    pictures = [x.pixmap() for x in labels if x.pixmap() is not None and not x.pixmap().isNull()]
    assert len(pictures) == 1 and isinstance(pictures[0], QPixmap)
    assert 100 < pictures[0].width() <= 560 * 4 and pictures[0].height() > 50
    assert set(d.buttons) == {"continue", "abort"}
    # a damaged drawing is not shown, and does not break the question
    question["data"]["svg"] = "not a drawing"
    broken = QuestionDialog(question, CatalogTranslator("run", lang="en"))
    assert not [x for x in broken.findChildren(QLabel) if x.pixmap() and not x.pixmap().isNull()]
    d.close_now()
    broken.close_now()


# ---- benchmark tab ----------------------------------------------------------------------------
def _tab_names(w):
    return [w.tabs.tabText(i) for i in range(w.tabs.count())]


def test_a_benchmarked_run_gets_a_benchmark_tab_with_the_report(app, windows):
    runner, _ = make(bench=True)
    w = window(windows, runner, auto_start=True)
    assert pump(app, lambda: w.model.finished and w._bench_view is not None)
    assert "Benchmark" in _tab_names(w)
    text = w._bench_view.toPlainText()
    assert "Measurement thread" in text and "Phases" in text
    assert w.tabs.currentWidget() is w._bench_view  # the user did not pick a tab: show it
    assert w.model.bench["run_id"] == runner.run_id


def test_a_run_without_the_benchmark_has_no_such_tab(app, windows):
    runner, _ = make(bench=False)
    w = window(windows, runner, auto_start=True)
    assert pump(app, lambda: w.model.finished)
    app.processEvents()
    assert "Benchmark" not in _tab_names(w) and w._bench_view is None and w.model.bench is None


# ---- results table, several y scales, Smith chart only for complex data -----------------------
def curve_of(item):
    """The name in the run of a curve of the list, which shows a title."""
    return item.data(Qt.ItemDataRole.UserRole)


def cable_window(windows):
    from ola.registry import default_registry
    from ola.sim_vna import SimVna
    from tests.test_cable import PARAMS

    p = dict(PARAMS, confirm_setup=True, also_s11=True)
    m = default_registry(user_dir="/nonexistent").create("cable", p)
    w = window(windows, Runner(m, {"vna": [SimVna(length_m=2.0)]}), auto_start=True)
    assert pump(app_instance(), lambda: w._dialog is not None)
    w._dialog.buttons["continue"].click()
    assert pump(app_instance(), lambda: w.model.finished)
    w._tick()
    return w


def app_instance():
    return QApplication.instance()


def test_the_headers_of_the_results_are_translated(app, windows):
    w = cable_window(windows)
    headers = [w.table.horizontalHeaderItem(c).text() for c in range(w.table.columnCount())]
    assert "Max loss (dB)" in headers and "Mean delay (ns)" in headers
    assert "Velocity factor" in headers
    assert not any("_" in h for h in headers)  # no raw column names
    tips = [w.table.horizontalHeaderItem(c).toolTip() for c in range(1, w.table.columnCount())]
    assert "max_loss_db" in tips  # the name in the files is in the tip


def test_column_titles_in_every_language_and_for_unknown_columns():
    import json

    for lang, expected in (("it", "Perdita max (dB)"), ("de", "Max. Verlust (dB)")):
        with open(os.path.join(LANG_DIR, f"{lang}.json"), encoding="utf-8") as f:
            catalog = json.load(f)
        assert run_module.column_title("max_loss_db", lambda k: catalog.get(k, k)) == expected
    en = json.load(open(os.path.join(LANG_DIR, "en.json"), encoding="utf-8"))
    t = lambda k: en.get(k, k)  # noqa: E731
    assert run_module.column_title("peak_gain_db", t) == "Peak gain (dB)"
    assert run_module.column_title("peak_power_w", t) == "Peak power (W)"  # built from words
    assert run_module.column_title("line_regulation_mv_per_v", t) == "Line regulation (mV/V)"
    assert run_module.column_title("zzz_hz", t) == "Zzz (Hz)"  # unknown word: kept, capitalised


def test_the_window_grows_for_a_wide_table_but_stays_on_the_screen(app, windows, monkeypatch):
    from PyQt6.QtCore import QSize

    from frontend.ui import layout_utils

    monkeypatch.setattr(layout_utils, "available_size", lambda _w: QSize(2600, 1000))
    w = cable_window(windows)
    w.resize(500, 600)
    w.show()
    w._table_columns = []  # draw the header again, in a window that is too narrow
    w._update_table()
    pump(app, lambda: False, timeout=0.2)
    assert w.width() > 500  # it grew to show the columns
    w.tabs.setCurrentIndex(0)
    pump(app, lambda: False, timeout=0.2)
    assert w.table.horizontalScrollBar().maximum() == 0  # and nothing is cut
    monkeypatch.setattr(layout_utils, "available_size", lambda _w: QSize(600, 800))
    w.resize(500, 600)
    w._table_columns = []
    w._update_table()
    pump(app, lambda: False, timeout=0.2)
    assert w.width() <= 600  # never wider than the screen: then the table scrolls


def test_a_frequency_in_a_column_name_is_written_as_such():
    assert run_module.column_title("loss_433mhz_db", lambda k: k) == "Loss 433 MHz (dB)"
    assert run_module.column_title("loss_2.4GHz_db", lambda k: k) == "Loss 2.4 GHz (dB)"


def test_curves_of_different_units_get_their_own_y_scale(app, windows):
    w = cable_window(windows)
    for i in range(w.trace_list.count()):
        name = curve_of(w.trace_list.item(i))
        on = name in ("loss_db", "loss_db_per_m", "group_delay_ns", "return_loss_db")
        w.trace_list.item(i).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
    axes = w.trace_plot.y_axes()
    titles = [a[1] for a in axes]
    assert len(axes) == 3  # dB (loss, return loss), dB/m, ns
    assert "Loss (dB)" in titles and "Group delay (ns)" in titles
    shared = [a for a in axes if len(a[2]) == 2][0]
    assert shared[1] in ("Loss (dB)", "Return loss (dB)")
    w.trace_plot.resize(900, 500)
    w.trace_plot.grab()  # draws without raising


def test_one_unit_means_one_scale(app, windows):
    w = cable_window(windows)
    for i in range(w.trace_list.count()):
        w.trace_list.item(i).setCheckState(
            Qt.CheckState.Checked
            if curve_of(w.trace_list.item(i)) == "loss_db"
            else Qt.CheckState.Unchecked
        )
    assert len(w.trace_plot.y_axes()) == 1


def test_complex_curves_in_a_view_share_one_scale(app, windows):
    w = trace_window(windows)
    axes = w.trace_plot.y_axes()
    assert [a[2] for a in axes] == [[0, 1], [2]]  # S21 and S11 together, the real one apart
    assert axes[0][1] == "Magnitude (dB)"


def trace_window(windows):
    w = window(windows, trace_runner(), auto_start=True)
    assert pump(app_instance(), lambda: w.model.finished)
    w._tick()
    return w


def test_the_smith_chart_is_not_selectable_with_incompatible_data(app, windows):
    w = cable_window(windows)
    for i in range(w.trace_list.count()):  # a real trace (the loss) with a complex one (S21)
        w.trace_list.item(i).setCheckState(
            Qt.CheckState.Checked
            if curve_of(w.trace_list.item(i)) in ("loss_db", "S21")
            else Qt.CheckState.Unchecked
        )
    item = w.view_box.model().item(w.view_box.findData("smith"))
    assert not item.isEnabled() and item.toolTip()  # greyed out, with the reason
    # only S-parameters (complex): it can be chosen
    for i in range(w.trace_list.count()):
        name = curve_of(w.trace_list.item(i))
        w.trace_list.item(i).setCheckState(
            Qt.CheckState.Checked if name in ("S21", "S11") else Qt.CheckState.Unchecked
        )
    assert w.view_box.model().item(w.view_box.findData("smith")).isEnabled()
    w.view_box.setCurrentIndex(w.view_box.findData("smith"))
    w._draw_traces()
    assert w.trace_stack.currentWidget() is w.smith
    # a real trace joins: back to a plain view, Smith greyed out again
    for i in range(w.trace_list.count()):
        if curve_of(w.trace_list.item(i)) == "loss_db":
            w.trace_list.item(i).setCheckState(Qt.CheckState.Checked)
    assert w.trace_stack.currentWidget() is w.trace_plot
    assert w.view_box.currentData() != "smith"
    assert not w.view_box.model().item(w.view_box.findData("smith")).isEnabled()


def test_the_axis_and_smith_rules_of_the_model():
    from ola.run_view import axis_key, smith_compatible

    real = {"name": "x", "kind": "real", "meta": {"ylabel": "Loss (dB/m)"}}
    cplx = {"name": "S21", "kind": "complex", "meta": {}}
    assert axis_key(real, "value") == "dB/m"
    assert axis_key({"name": "n", "kind": "real", "meta": {"ylabel": "VSWR"}}, "value") == "VSWR"
    assert axis_key({"name": "n", "kind": "real", "meta": {}}, "value") == "n"
    assert axis_key(cplx, "phase_deg") == "view:phase_deg"
    assert smith_compatible([cplx]) and not smith_compatible([cplx, real])
    assert not smith_compatible([])


def test_a_run_that_failed_and_was_not_kept_has_nothing_to_export(app, windows, tmp_path):
    from ola.measurement import Event

    runner, _ = make()
    path = tmp_path / "run.jsonl"  # the file is never written: it was deleted when the run ended
    w = window(windows, runner, run_file=str(path))
    assert not w.file_kept()
    w.model.apply(Event("point", {"values": {"a": 1}, "table": "points", "index": 0}))
    w.model.state = "failed"
    w._refresh()
    assert not w.export_btn.isEnabled()
    assert "not saved" in w.file_label.text()
    path.write_text("{}\n")  # a kept run: the file is there
    assert w.file_kept()
    w._refresh()
    assert w.export_btn.isEnabled()


def test_the_question_of_a_reading_in_overload_has_no_difference_to_show(app):
    from PyQt6.QtWidgets import QLabel

    from frontend.ui.module_translator import CatalogTranslator

    question = {
        "id": 1, "text": "english", "choices": ["retry", "abort", "skip"], "default": "abort",
        "data": {"variable": "vin", "reading": "daq", "set_value": 9.0, "read_value": None,
                 "error_abs": None, "error_rel": None, "tol_abs": 0.1, "tol_rel": 0.0,
                 "text_key": "run_q_verify_overload",
                 "text_args": {"variable": "vin", "reading": "daq", "set": "9"}},
    }  # fmt: skip
    d = QuestionDialog(question, CatalogTranslator("run", lang="en"))
    assert d.windowTitle() == "The reading does not match" and set(d.buttons) == {
        "retry", "abort", "skip"
    }
    assert [x.text() for x in d.findChildren(QLabel)] == [
        "'vin' read by daq is in overload: it cannot be compared with the set value (9)"
    ]


# ---- more than one table ------------------------------------------------------------------------
class FedRunner:
    """A runner whose events are given by the test."""

    pending_questions: list = []
    replay = True

    def __init__(self):
        self.events = []

    def drain(self):
        events, self.events = self.events, []
        return events

    def stop(self):
        pass

    def join(self, _timeout=None):
        return True


def sample(table, t, **values):
    from ola.measurement import Event

    return Event("point", {"table": table, "index": 0, "elapsed_s": t, "values": values}, t)


def shown_rows(w):
    return [[w.table.item(r, c).text() for c in range(w.table.columnCount())]
            for r in range(w.table.rowCount())]  # fmt: skip


def test_the_tables_of_a_time_log_are_shown_drawn_and_chosen(app, windows, tmp_path):
    from ola.measurement import Event

    runner = FedRunner()
    path = tmp_path / "log.jsonl"
    path.write_text("{}")
    w = window(windows, runner, run_file=str(path))
    w.show()
    runner.events = [Event("state", {"state": "running", "run_id": "x"}, 0.0),
                     sample("daq", 0, vin=12.0, t_s=0.0), sample("daq", 1, vin=12.5, t_s=1.0)]
    w._tick()
    results, plot = (bar for bar, _box in w._table_boxes)
    assert results.isHidden() and plot.isHidden()  # one table only: nothing to choose
    assert shown_rows(w) == [["1", "0", "12"], ["2", "1", "12.5"]]
    runner.events = [sample("load", 2, iout=1.0, t_s=0.5), sample("daq", 2, vin=13.0, t_s=2.0)]
    w._tick()
    assert not results.isHidden() and len(shown_rows(w)) == 3
    box = w._table_boxes[0][1]
    assert [box.itemText(i) for i in range(box.count())] == ["daq", "load"]
    box.setCurrentIndex(1)
    box.activated.emit(1)
    assert shown_rows(w) == [["1", "0.5", "1"]]
    assert w._table_boxes[1][1].currentData() == "load"  # the box of the plot follows
    runner.events = [sample("load", 3, iout=2.0, t_s=1.5), sample("daq", 3, vin=14.0, t_s=3.0),
                     Event("state", {"state": "finished"}, 3.0)]
    w._tick()
    assert [r[2] for r in shown_rows(w)] == ["1", "2"]  # the one chosen, still growing
    w.tabs.setCurrentIndex(1)
    assert (w.x_box.currentData(), w.y_box.currentData()) == ("t_s", "iout")
    w.choose_table("daq")
    assert (w.x_box.currentData(), w.y_box.currentData()) == ("t_s", "vin")
    assert w.plot.series == [("Vin", [0, 1, 2, 3], [12, 12.5, 13, 14])]
    assert "daq: 4; load: 2" in w.banner.text()
    assert w.export_btn.isEnabled()


def test_the_main_table_takes_the_place_of_the_readings_when_it_has_rows(app, windows):
    runner = FedRunner()
    w = window(windows, runner)
    runner.events = [sample("samples", 0, point=0, vin=11.9), sample("samples", 1, point=0, vin=12)]
    w._tick()
    assert len(shown_rows(w)) == 2
    runner.events = [sample("points", 2, vin=11.95, efficiency=90.0)]
    w._tick()
    assert shown_rows(w) == [["1", "11.95", "90"]]
    assert w._table_boxes[0][1].currentText() == w._t("run_table_points") != "run_table_points"


@pytest.mark.parametrize("name", ["daq", "bench/dmm 1"])
def test_the_table_on_show_is_the_one_exported(app, windows, tmp_path, monkeypatch, name):
    runner = FedRunner()
    path = tmp_path / "log_1.jsonl"
    lines = [{"kind": "run"}, *({"kind": "point", "table": t, "index": 0, "elapsed_s": 0.0,
                                 "values": v} for t, v in ((name, {"vin": 12, "t_s": 0}),
                                                           ("load", {"iout": 1, "t_s": 0})))]
    path.write_text("\n".join(json.dumps(line) for line in lines))
    w = window(windows, runner, run_file=str(path))
    runner.events = [sample(name, 0, vin=12.0, t_s=0.0), sample("load", 0, iout=1.0, t_s=0.0)]
    w._tick()
    asked = []

    def ask(_parent, _title, proposed, _filter):
        asked.append(proposed)
        return str(tmp_path / f"{len(asked)}.csv"), ""

    monkeypatch.setattr(run_module.QFileDialog, "getSaveFileName", staticmethod(ask))
    w.export_csv()
    w.choose_table("load")
    w.export_csv()
    assert asked == [{"daq": "log_1_daq.csv"}.get(name, "log_1_bench_dmm_1.csv"), "log_1_load.csv"]
    assert (tmp_path / "1.csv").read_text().splitlines()[0] == "index,elapsed_s,vin,t_s"
    assert (tmp_path / "2.csv").read_text().splitlines()[0] == "index,elapsed_s,iout,t_s"


def test_a_long_line_is_drawn_with_few_points_and_keeps_its_peaks():
    from frontend.ui.plot_widget import drawn_points

    xs, ys = list(range(50_000)), [0.0] * 50_000
    ys[31_234] = 9.0
    few_x, few_y = drawn_points(xs, ys, 600)
    assert len(few_x) == len(few_y) <= 1200 and max(few_y) == 9.0
    assert few_x[0] == 0 and few_x[-1] >= 49_900
    assert drawn_points(xs[:900], ys[:900], 100) == (xs[:900], ys[:900])
    same = [1.0] * 5000  # a column that does not change
    assert drawn_points(same, ys[:5000], 100) == (same, ys[:5000])


# ---- the theme ----------------------------------------------------------------------------------
def test_a_change_of_theme_changes_the_colours_already_on_the_window(app, windows, caplog):
    from ola.measurement import Event

    runner = FedRunner()
    runner.replay = False
    app.setProperty("ola_dark_theme", True)
    with changing_the_look():
        app.setStyleSheet("QWidget { color: #f0f0f0; background-color: #232629; }")
    w = window(windows, runner)
    w.show()
    bad = {"vin": 12, "efficiency": 120.0, "point_error": "efficiency 120 % >= 100 %"}
    runner.events = [Event("state", {"state": "running", "run_id": "x"}, 0.0),
                     Event("log", {"level": "warning", "message": "careful"}, 1.0),
                     sample("points", 1, **bad), Event("state", {"state": "finished"}, 2.0)]
    w._tick()
    dark = text_color("ok", w), text_color("warning", w), text_color("error", w)

    def colours():
        cell = w.table.item(0, 1).foreground().color().name()
        return [w.state_label.text().count(dark[0]), w.log_view.document().toHtml().count(dark[1]),
                cell == dark[2]]  # fmt: skip

    assert colours() == [1, 1, True]
    app.setProperty("ola_dark_theme", False)
    with changing_the_look():
        app.setStyleSheet("QWidget { color: #202020; background-color: #ffffff; }")
    assert colours() == [0, 0, False]
    assert text_color("ok", w) in w.state_label.text()
    assert w.log_view.toPlainText().count("careful") == 1
    told = [r for r in caplog.records if r.name == "frontend.run"]
    assert len(told) == 1  # not told again to the log of the application


# ---- curves with a different x axis -------------------------------------------------------------
def curve(name, **meta):
    from ola.measurement import Event

    data = {"name": name, "x": [1, 2, 3], "y": [4, 5, 6], "trace_kind": "real", "meta": meta}
    return Event("trace", data, 0.0)


def ticked(w):
    return [t["name"] for t in w._shown_traces()]


def tick(w, name, on=True):
    item = next(w.trace_list.item(i) for i in range(w.trace_list.count())
                if curve_of(w.trace_list.item(i)) == name)  # fmt: skip
    item.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)


def test_the_progress_is_told_in_the_language_of_the_program(app, windows):
    from ola.measurement import Event

    runner = FedRunner()
    w = window(windows, runner, translator=Translator(default_lang="it"))
    told = {"done": 1, "total": 5, "message": "point 1 of 5", "text_key": "run_p_point",
            "text_args": {"n": 1, "m": 5}}  # fmt: skip
    for data, shown in [
        (told, "Punto 1 di 5"),
        ({**told, "text_key": "run_p_not_in_the_catalog"}, "point 1 of 5"),  # a newer engine
        ({"done": 2, "total": 5, "message": "my own text"}, "my own text"),  # a user module
    ]:
        runner.events = [Event("progress", data, 0.0)]
        w._tick()
        assert w.message_label.text() == shown


def test_curves_with_a_different_x_are_not_drawn_together(app, windows):
    runner = FedRunner()
    w = window(windows, runner)
    runner.events = [curve("line", xlabel="Input voltage", x_unit="V"),
                     curve("line2", xlabel="Input voltage", x_unit="V"),
                     curve("load", xlabel="Load current", x_unit="A"), curve("plain")]
    w._tick()
    assert ticked(w) == ["line", "line2", "plain"]  # what does not say its x is not judged
    tick(w, "load")
    assert ticked(w) == ["load", "plain"]
    assert (w.trace_plot.xlabel, w.trace_plot.x_unit) == ("Load current", "A")
    assert [c[0] for c in w.trace_plot.curves] == ["Load", "Plain"]
    tick(w, "line2")
    assert ticked(w) == ["line2", "plain"] and w.trace_plot.x_unit == "V"
    tick(w, "line2", on=False)
    assert ticked(w) == ["plain"]
    runner.events = [curve("load", xlabel="Load current", x_unit="A")]  # the same again
    w._tick()
    assert ticked(w) == ["plain"]  # what the user hid stays hidden


def test_the_logarithmic_axis_is_the_one_of_the_curve_on_show(app, windows):
    """The waveform of a ripple is not on a logarithmic axis because its spectrum, hidden, is."""
    runner = FedRunner()
    w = window(windows, runner)
    runner.events = [curve("waveform", xlabel="Time", x_unit="s"),
                     curve("spectrum", xlabel="Frequency", x_unit="Hz", log_x=True, hidden=True)]
    w._tick()
    assert ticked(w) == ["waveform"] and not w.log_x_box.isChecked()
    tick(w, "spectrum")
    assert ticked(w) == ["spectrum"] and w.trace_plot.log_x
    w.log_x_box.setChecked(False)  # the choice of the user stays with this axis
    tick(w, "spectrum", on=False)
    tick(w, "spectrum")
    assert not w.log_x_box.isChecked()
    tick(w, "waveform")
    tick(w, "spectrum")
    assert w.log_x_box.isChecked()


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_a_curve_that_is_not_ticked_has_a_box_that_can_be_seen(app, windows, theme):
    from collections import Counter

    from frontend.ui.LogPanel import contrast_ratio
    from frontend.ui.main_window import MainWindow

    MainWindow.load_theme_file(SimpleNamespace(), f"{theme}_theme.qss")  # (no main window here)
    runner = FedRunner()
    w = window(windows, runner)
    w.show()
    w.tabs.setCurrentIndex(2)
    runner.events = [curve("volts", x_unit="V"), curve("amperes", x_unit="A")]
    w._tick()
    app.processEvents()
    row = w.trace_list.visualItemRect(w.trace_list.item(1))
    image = w.trace_list.viewport().grab(row).toImage()
    side = range(1, row.height() - 2)  # the square on the left, without the line under the row
    left = [image.pixelColor(x, y).name() for x in side for y in side]
    behind = Counter(left).most_common(1)[0][0]
    assert max(contrast_ratio(c, behind) for c in left) >= 3  # WCAG AA for a control


@pytest.mark.parametrize("theme,system", [("dark", "#f7f7f7"), ("light", "#101010")])
def test_every_row_of_the_results_is_readable(app, windows, theme, system):
    """With the colours of the system the opposite of those of the theme."""
    from collections import Counter

    from PyQt6.QtGui import QPalette

    from frontend.ui.LogPanel import contrast_ratio
    from frontend.ui.main_window import MainWindow

    before = app.palette()
    palette = QPalette(before)
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(system))
    with changing_the_look():
        app.setPalette(palette)
    try:
        MainWindow.load_theme_file(SimpleNamespace(), f"{theme}_theme.qss")
        runner = FedRunner()
        w = window(windows, runner)
        w.show()
        runner.events = [sample("points", k, vin=12, vout=5) for k in range(4)]
        w._tick()
        app.processEvents()
        ratios = []
        for row in range(4):
            rect = w.table.visualItemRect(w.table.item(row, 1)).adjusted(4, 4, -4, -4)  # no border
            image = w.table.viewport().grab(rect).toImage()
            found = Counter(image.pixelColor(x, y).name() for x in range(image.width())
                            for y in range(image.height()))  # fmt: skip
            behind = found.most_common(1)[0][0]
            ratios.append(max(contrast_ratio(c, behind) for c in found))
        assert min(ratios) >= 4.5, ratios
    finally:
        with changing_the_look():
            app.setPalette(before)


# ---- a plot with many points --------------------------------------------------------------------
def test_a_noisy_line_is_drawn_quickly():
    """As one polyline a noisy line took seconds, and the window (with its Stop) waited."""
    import random

    from PyQt6.QtGui import QPainter, QPen, QPixmap, QPolygonF

    from frontend.ui.plot_widget import draw_line

    dice = random.Random(1)
    points = [QPointF(0.4 * i, 400 * dice.random()) for i in range(2000)]

    def seconds(draw):
        picture = QPixmap(900, 450)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("red"), 2))
        begun = time.perf_counter()
        draw(painter)
        painter.end()
        return time.perf_counter() - begun

    slow = seconds(lambda painter: painter.drawPolyline(QPolygonF(points)))
    quick = min(seconds(lambda painter: draw_line(painter, points)) for _ in range(3))
    assert quick < slow / 5, (quick, slow)


def test_the_mouse_draws_the_plot_again_only_for_a_cross(app):
    from frontend.ui.plot_widget import LinePlot

    class Counted(LinePlot):
        drawn = 0

        def paintEvent(self, event):  # noqa: N802
            self.drawn += 1
            super().paintEvent(event)

    plot = Counted()
    plot.resize(600, 400)
    plot.set_series([("a", [0, 1, 2], [0, 1, 0])], crosses=[(1, 2, ["120 %"])])
    plot.show()
    app.processEvents()

    def drawn_by(x, y):
        before = plot.drawn
        move(plot, QPointF(x, y))
        app.processEvents()
        return plot.drawn - before

    place = plot.crosses.places[0]
    far = QPointF(place.x() + 60, place.y() + 60)
    assert drawn_by(far.x(), far.y()) == 0 and drawn_by(far.x() + 5, far.y()) == 0
    assert drawn_by(place.x(), place.y()) == 1 and plot.crosses.hover == 0
    assert drawn_by(place.x() + 1, place.y()) == 0
    assert drawn_by(far.x(), far.y()) == 1 and plot.crosses.hover is None
    plot.close()
