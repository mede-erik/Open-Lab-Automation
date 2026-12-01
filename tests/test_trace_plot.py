# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The plot widgets: the numbers behind them (ranges, one or several y scales, the read-out, the
Smith chart point under the mouse) and the drawing in every state: empty, one scale, two scales
with limits and a logarithmic x axis, with the mouse over the plot and away from it."""

import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtCore = pytest.importorskip("PyQt6.QtCore")
QtGui = pytest.importorskip("PyQt6.QtGui")
pytest.importorskip("pytestqt")

from frontend.ui.trace_plot import SmithChart, TracePlot, tick_label  # noqa: E402

FREQ = [1e6, 1e7, 1e8, 1e9]


def move(widget, point):
    """A mouse move delivered to the widget itself (QTest.mouseMove goes through the cursor and
    the window system, and misses when other windows are around)."""
    event = QtGui.QMouseEvent(
        QtCore.QEvent.Type.MouseMove, QtCore.QPointF(point),
        QtCore.QPointF(widget.mapToGlobal(point)), QtCore.Qt.MouseButton.NoButton,
        QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier,
    )  # fmt: skip
    widget.mouseMoveEvent(event)


def picture(widget):
    """The widget drawn: a QImage that is not one flat colour (something was drawn)."""
    widget.resize(640, 420)
    image = widget.grab().toImage()
    colours = {
        image.pixel(x, y) for x in range(0, image.width(), 7) for y in range(0, image.height(), 7)
    }
    return image, len(colours)


@pytest.fixture
def plot(qtbot):
    widget = TracePlot()
    qtbot.addWidget(widget)
    widget.show()
    return widget


@pytest.fixture
def smith(qtbot):
    widget = SmithChart()
    qtbot.addWidget(widget)
    widget.show()
    return widget


def test_a_tick_label_has_a_prefix_only_with_a_unit():
    assert tick_label(2e9, "Hz") == "2 GHz"
    assert tick_label(1234.5678, "") == "1234.57"


def test_ranges_and_scales_with_nothing_or_with_curves(plot):
    assert plot.ranges() is None and plot.y_axes() == []
    plot.set_curves([("a", [1, 2, 3], [5, math.nan, 9])], limits=[("lim", [1, 3], [2, 12])])
    assert plot.ranges() == (1, 3, 2, 12)  # the limit counts, the NaN does not
    plot.set_curves([("a", [], [])])
    assert plot.ranges() is None


def test_curves_of_different_kinds_get_their_own_scales(plot):
    plot.set_curves(
        [("s11", FREQ, [-10, -20, -15, -5]), ("phase", FREQ, [0, 90, 180, 270])],
        ylabel="dB", curve_axes=["db", "deg"], axis_labels={"deg": "Phase"},
        limits=[("limit", FREQ, [-12] * 4)], limit_axes=["db"],
    )  # fmt: skip
    axes = plot.y_axes()
    assert [a[0] for a in axes] == ["db", "deg"] and axes[0][2] == [0] and axes[1][2] == [1]
    assert axes[0][3:] == (-20, -5)  # the limit line (-12) is inside the range
    assert axes[1][1] == "Phase" and axes[0][1] == "db"  # no title given: the key is used
    plot.set_curves([("a", FREQ, [1, 2, 3, 4])], ylabel="V")
    assert plot.y_axes()[0][1] == "V"  # one scale: the label of the plot


def test_a_log_axis_is_refused_for_x_values_that_are_not_positive(plot):
    plot.set_curves([("a", [0, 1, 2], [1, 2, 3])], log_x=True)
    assert plot.log_x is False
    plot.set_curves([("a", FREQ, [1, 2, 3, 4])], log_x=True)
    assert plot.log_x is True


def test_the_readout_takes_the_nearest_point_of_every_curve(plot):
    plot.set_curves([("a", FREQ, [1, 2, 3, 4]), ("empty", [], [])], x_unit="Hz")
    lines = plot.readout(9e7)
    assert lines == ["a: 3  @ 100 MHz"]


@pytest.mark.parametrize("variant", ["empty", "text", "one", "two", "log"])
def test_every_state_of_the_plot_draws(plot, variant):
    if variant == "text":
        plot.empty_text = "No data yet"
    elif variant == "one":
        plot.set_curves([("a", [0, 1, 2, 3], [1, 4, 2, 8])], xlabel="t", ylabel="V")
    elif variant == "two":
        plot.set_curves(
            [("s11", FREQ, [-10, -20, -15, -5]), ("phase", FREQ, [0, 90, 180, 270])],
            xlabel="f", curve_axes=["db", "deg"], axis_labels={"db": "dB", "deg": "deg"},
            limits=[("limit", FREQ, [-12] * 4)], limit_axes=["db"], x_unit="Hz",
        )  # fmt: skip
    elif variant == "log":
        plot.set_curves([("a", FREQ, [1, 2, 3, 4])], log_x=True, x_unit="Hz", xlabel="f")
    image, colours = picture(plot)
    assert image.width() > 0 and colours >= (1 if variant == "empty" else 3)


def test_the_readout_follows_the_mouse_and_goes_when_it_leaves(plot):
    plot.set_curves([("a", FREQ, [1, 2, 3, 4])], x_unit="Hz", xlabel="f", ylabel="V")
    picture(plot)  # draws once: the plot area is known
    centre = plot._plot.center().toPoint()
    move(plot, centre)
    assert plot._hover is not None
    image, _ = picture(plot)  # drawn with the read-out box
    move(plot, QtCore.QPoint(1, 1))  # outside the plot area
    assert plot._hover is None
    plot._hover = 1e8
    plot.leaveEvent(None)
    assert plot._hover is None and image.width() > 0


def test_the_mouse_over_an_empty_plot_reads_nothing(plot):
    picture(plot)
    move(plot, QtCore.QPoint(100, 100))
    assert plot._hover is None and plot._x_at(100) is None


# ----- the Smith chart -------------------------------------------------------------------------
def test_the_smith_chart_finds_the_nearest_point_and_reads_its_impedance(smith):
    assert smith.nearest(0, 0) is None and smith.readout(0, 0) is None
    smith.set_curves([("dut", [0.0, 0.5, 1.0], [0.0, 0.0, 0.0])], z0=50.0)
    label, gamma = smith.nearest(0.45, 0.02)
    assert label == "dut" and gamma == 0.5 + 0j
    text = smith.readout(0.45, 0.02)
    assert "dut" in text and "150" in text and "VSWR 3" in text  # Gamma 0.5 on 50 ohm = 150 ohm
    assert "open" in smith.readout(0.99, 0.0)  # Gamma = 1


def test_the_smith_chart_draws_with_and_without_the_mouse(smith):
    image, colours = picture(smith)  # nothing to draw but the grid
    assert colours >= 3
    smith.set_curves([("a", [0.1, 0.3, 0.6], [0.2, -0.3, 0.1]), ("b", [0.0], [0.0])])
    picture(smith)
    centre = smith._center.toPoint()
    move(smith, centre + QtCore.QPoint(20, 10))
    assert smith._hover is not None
    picture(smith)
    move(smith, QtCore.QPoint(1, 1))  # far outside the unit circle
    assert smith._hover is None
    smith._hover = (0.1, 0.1)
    smith.leaveEvent(None)
    assert smith._hover is None
