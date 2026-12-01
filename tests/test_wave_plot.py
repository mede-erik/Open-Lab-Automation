# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The waveform plot and the simple line plot: the numbers (range, zoom, read-out, cursors) and the
mouse (the wheel zooms, a drag pans, a click puts a cursor, a double click shows everything), and
the drawing in every state, with the mouse over the plot and away from it."""

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtCore = pytest.importorskip("PyQt6.QtCore")
QtGui = pytest.importorskip("PyQt6.QtGui")
QtTest = pytest.importorskip("PyQt6.QtTest")
pytest.importorskip("pytestqt")

from frontend.ui.plot_widget import LinePlot, format_tick  # noqa: E402
from frontend.ui.WavePlot import WavePlot  # noqa: E402

T = np.linspace(0.0, 1e-3, 1000)
SINE = np.sin(2 * np.pi * 5e3 * T)


def picture(widget):
    widget.resize(640, 420)
    image = widget.grab().toImage()
    colours = {
        image.pixel(x, y) for x in range(0, image.width(), 7) for y in range(0, image.height(), 7)
    }
    return len(colours)


@pytest.fixture
def wave(qtbot):
    widget = WavePlot()
    qtbot.addWidget(widget)
    widget.show()
    return widget


def move(widget, point):
    """A mouse move delivered to the widget itself (QTest.mouseMove goes through the cursor and
    the window system, and misses when other windows are around)."""
    event = QtGui.QMouseEvent(
        QtCore.QEvent.Type.MouseMove, QtCore.QPointF(point),
        QtCore.QPointF(widget.mapToGlobal(point)), QtCore.Qt.MouseButton.NoButton,
        QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier,
    )  # fmt: skip
    widget.mouseMoveEvent(event)


def wheel(widget, point, delta, modifiers=QtCore.Qt.KeyboardModifier.NoModifier):
    event = QtGui.QWheelEvent(
        QtCore.QPointF(point), QtCore.QPointF(widget.mapToGlobal(point)), QtCore.QPoint(),
        QtCore.QPoint(0, delta), QtCore.Qt.MouseButton.NoButton, modifiers,
        QtCore.Qt.ScrollPhase.NoScrollPhase, False,
    )  # fmt: skip
    widget.wheelEvent(event)


def centre(widget):
    picture(widget)  # draws once: the plot area is known
    return widget._plot.center().toPoint()


# ----- the numbers -----------------------------------------------------------------------------
def test_nothing_to_show_has_no_range_and_still_draws(wave):
    assert wave.full_range() is None and wave.current_view() is None
    wave.empty_text = "No waveform"
    assert picture(wave) >= 2
    wave.set_curves([("a", np.array([]), np.array([]))])
    assert wave.full_range() is None  # a curve without samples


def test_the_full_range_is_padded_and_a_flat_line_gets_a_height(wave):
    wave.set_curves([("a", T, SINE)])
    x0, x1, y0, y1 = wave.full_range()
    assert (x0, x1) == (0.0, 1e-3) and y0 < -1 < 1 < y1  # 5% above and below
    wave.set_curves([("flat", T, np.zeros_like(T))])
    _x0, _x1, y0, y1 = wave.full_range()
    assert y0 < 0 < y1  # not a zero-height box
    wave.set_curves([("one", np.array([2.0]), np.array([3.0]))])
    x0, x1, _y0, _y1 = wave.full_range()
    assert x1 > x0  # a single sample still has a width


def test_the_value_at_a_time_is_the_nearest_sample_and_the_readout_names_each_curve(wave):
    wave.set_curves([("a", T, SINE), ("b", T, 2 * SINE)])
    index = 250
    assert wave.value_at(0, T[index] + 1e-9) == pytest.approx(SINE[index])
    assert wave.value_at(0, -1.0) == pytest.approx(SINE[0])  # before the first sample
    assert wave.value_at(0, 1.0) == pytest.approx(SINE[-1])  # after the last one
    lines = wave.readout(T[index])
    assert [line.split(":")[0] for line in lines] == ["a", "b"]
    wave.set_curves([("one", np.array([1.0]), np.array([4.0]))])
    assert wave.value_at(0, 5.0) == 4.0
    wave.curves = [("none", np.array([]), np.array([]))]
    assert wave.value_at(0, 0.0) is None and wave.readout(0.0) == []


def test_the_cursor_text_is_the_difference_of_the_two(wave):
    assert wave.cursor_text() == ""
    wave.cursors = [(1e-6, 1.0)]
    assert wave.cursor_text() == ""  # one cursor: no difference yet
    wave.cursors = [(1e-6, 1.0), (3e-6, 4.0)]
    assert "dt = 2" in wave.cursor_text() and "dV = 3" in wave.cursor_text()


def test_keeping_the_view_or_not_when_the_curves_change(wave):
    wave.set_curves([("a", T, SINE)])
    wave.view = [0.0, 1e-4, -1.0, 1.0]
    wave.cursors = [(1e-5, 0.0)]
    wave.set_curves([("a", T, SINE)])  # same plot, new data: the zoom stays
    assert wave.view == [0.0, 1e-4, -1.0, 1.0] and wave.cursors
    wave.set_curves([("a", T, SINE)], keep_view=False)
    assert wave.view is None and wave.cursors == []
    wave.view = [0, 1, 0, 1]
    wave.set_curves([])  # nothing left: the zoom goes
    assert wave.view is None
    wave.reset_view()


# ----- the mouse -------------------------------------------------------------------------------
def test_the_wheel_zooms_the_time_axis_and_with_control_the_voltage_axis(wave):
    wave.set_curves([("a", T, SINE)])
    point = centre(wave)
    before = wave.current_view()
    wheel(wave, point, 120)  # in
    inside = wave.current_view()
    assert inside[1] - inside[0] < before[1] - before[0] and inside[2:] == before[2:]
    wheel(wave, point, -120)  # out
    assert wave.current_view()[1] - wave.current_view()[0] > inside[1] - inside[0]
    wheel(wave, point, 120, QtCore.Qt.KeyboardModifier.ControlModifier)
    assert wave.current_view()[3] - wave.current_view()[2] < before[3] - before[2]
    wheel(wave, QtCore.QPoint(1, 1), 120)  # outside the plot: nothing
    empty = WavePlot()
    wheel(empty, QtCore.QPoint(5, 5), 120)  # no curves: nothing, no crash


def test_a_drag_pans_and_a_click_puts_cursors_that_a_third_click_replaces(wave):
    wave.set_curves([("a", T, SINE)])
    point = centre(wave)
    wheel(wave, point, 120)
    wheel(wave, point, 120)  # zoomed: there is room to pan
    start = wave.current_view()
    QtTest.QTest.mousePress(wave, QtCore.Qt.MouseButton.LeftButton, pos=point)
    move(wave, point + QtCore.QPoint(40, 0))
    QtTest.QTest.mouseRelease(
        wave, QtCore.Qt.MouseButton.LeftButton, pos=point + QtCore.QPoint(40, 0)
    )
    assert wave.current_view()[0] < start[0]  # dragged right: the view moved left
    assert wave.cursors == []  # a drag is not a click
    for n in (1, 2, 3):
        QtTest.QTest.mouseClick(
            wave, QtCore.Qt.MouseButton.LeftButton, pos=point + QtCore.QPoint(n * 10, 0)
        )
    assert len(wave.cursors) == 1  # the third click started over
    QtTest.QTest.mouseClick(wave, QtCore.Qt.MouseButton.LeftButton, pos=point)
    assert len(wave.cursors) == 2 and wave.cursor_text()
    assert picture(wave) >= 3  # drawn with both cursors and their difference


def test_a_double_click_shows_everything_and_removes_the_cursors(wave):
    wave.set_curves([("a", T, SINE)])
    point = centre(wave)
    wheel(wave, point, 120)
    wave.cursors = [(5e-4, 0.0)]
    QtTest.QTest.mouseDClick(wave, QtCore.Qt.MouseButton.LeftButton, pos=point)
    assert wave.view is None and wave.cursors == []


def test_the_readout_follows_the_pointer_and_goes_when_it_leaves(wave):
    wave.set_curves([("a", T, SINE), ("b", T, SINE * 0.5)])
    point = centre(wave)
    move(wave, point)
    assert wave._hover is not None and picture(wave) >= 3
    move(wave, QtCore.QPoint(1, 1))
    assert wave._hover is None
    wave._hover = 5e-4
    wave.leaveEvent(None)
    assert wave._hover is None
    wave.set_curves([])
    move(wave, point)  # nothing drawn: nothing read
    assert wave._hover is None


@pytest.mark.parametrize("zoom", [False, True])
def test_the_drawing_with_few_and_many_samples(wave, zoom):
    long_t = np.linspace(0, 1, 500_000)
    wave.set_curves([("a", long_t, np.sin(long_t * 400)), ("nan", long_t, np.where(
        long_t > 0.5, np.nan, 0.1))])  # fmt: skip
    if zoom:
        wave.view = [0.5, 0.5001, -1.0, 1.0]  # zoomed in so far that the samples themselves show
    assert picture(wave) >= 3


# ----- the simple line plot --------------------------------------------------------------------
@pytest.fixture
def line(qtbot):
    widget = LinePlot()
    qtbot.addWidget(widget)
    widget.show()
    return widget


def test_a_tick_is_a_short_number():
    assert format_tick(0.5) == "0.5" and format_tick(1.5e-6) == "1.5e-06"
    assert format_tick(12) == "12"


def test_the_line_plot_has_a_range_only_with_data(line):
    assert line.ranges() is None
    line.set_series([("a", [], [])])
    assert line.ranges() is None
    line.set_series([("a", [1, 2, 3], [4, 5, 9]), ("b", [0, 5], [-1, 2])])
    assert line.ranges() == (0, 5, -1, 9)


@pytest.mark.parametrize("variant", ["empty", "labels", "flat", "many"])
def test_the_line_plot_draws_in_each_state(line, variant):
    if variant == "empty":
        line.empty_text = "No data"
    elif variant == "labels":
        line.set_series([("a", [0, 1, 2, 3], [1, 4, 2, 8])], xlabel="t [s]", ylabel="V")
    elif variant == "flat":
        line.set_series([("a", [1, 1, 1], [2, 2, 2])])  # no width, no height
    else:
        line.set_series([(f"s{n}", list(range(50)), [n * x for x in range(50)])
                         for n in range(10)], xlabel="x", ylabel="y")  # fmt: skip
    assert picture(line) >= 2
