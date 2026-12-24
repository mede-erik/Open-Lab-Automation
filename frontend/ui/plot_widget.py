# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""A small line plot drawn with QPainter (no extra library), readable in light and dark themes.

``LinePlot.set_series([(label, xs, ys), ...], xlabel, ylabel)`` draws one line per series with
round axis ticks (``ola.run_view.nice_ticks``), a light grid and a legend. Colours come from the
application palette, so the plot follows the theme.

``crosses`` are points that were measured but are not a result (an efficiency of 100 % or more): a
red X apart from the lines (``CrossLayer``, also used by ``TracePlot``). The mouse on one shows its
text; a click keeps the text on show.

A line with very many points (a long time log) is drawn without its markers and with the lowest and
the highest value of each column of pixels: the picture is the same, and the window stays quick.
"""

from typing import List, Optional, Sequence, Tuple

import numpy as np
from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from ola.run_view import nice_ticks
from ola.wave_view import decimate

Series = Tuple[str, Sequence[float], Sequence[float]]
Cross = Tuple[float, float, Sequence[str]]  # x, y, the lines of its text
CROSS_COLOR = "#e53935"
MARKED_POINTS = 1000  # a line with more points than these has no markers
# Distinct colours that work on a light and on a dark background.
LINE_COLORS = [
    "#1f77b4",
    "#ff7f0e",
    "#2ca02c",
    "#d62728",
    "#9467bd",
    "#8c564b",
    "#e377c2",
    "#17becf",
]


def format_tick(value: float) -> str:
    """A short label for an axis value (``0.5``, ``12``, ``1.5e-06``)."""
    return f"{value:.6g}"


def drawn_points(
    xs: Sequence[float], ys: Sequence[float], width: float
) -> Tuple[Sequence[float], Sequence[float]]:
    """What to draw of a line, sorted by x, in a plot ``width`` pixels wide: all of it, or the
    lowest and the highest value of each column of pixels when it has many more points."""
    if len(xs) <= max(MARKED_POINTS, 4 * width) or xs[-1] <= xs[0]:
        return xs, ys
    return decimate(np.asarray(xs, float), np.asarray(ys, float), xs[0], xs[-1], int(width))


def draw_line(painter: QPainter, points: Sequence[QPointF]) -> None:
    """A line through ``points`` with the pen of ``painter``, one segment at a time: Qt takes
    seconds for a noisy line drawn as one antialiased polyline (it looks for where it crosses
    itself), and the window does not answer meanwhile."""
    painter.drawLines([QLineF(a, b) for a, b in zip(points, points[1:])])


def draw_empty_chart(painter: QPainter, area, text: QColor, grid: QColor, message: str) -> None:
    """The chart of a plot that has no data yet: an empty frame, and ``message`` in it, in a muted
    colour (it used to be a lone ``-`` in the middle of a blank area). ``area`` is the widget rect."""
    frame = area.adjusted(40, 10, -10, -30)
    painter.setPen(grid)
    painter.drawRect(frame)
    muted = QColor(text)
    muted.setAlpha(150)
    painter.setPen(muted)
    painter.drawText(
        frame.adjusted(12, 12, -12, -12),
        Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
        message,
    )


class CrossLayer:
    """The red crosses of a plot: where they are, which one is under the mouse, how to draw them.

    The scale of the plot makes room for a cross that is near the lines; one that is far away (an
    efficiency of 5000 %) would flatten them, so it is drawn at the edge, with a small arrow: its
    text has the true value."""

    SIZE = 6  # half the width of a cross, in pixels
    REACH = 12  # how near the mouse must be
    EDGE = 0.05  # the room between the outermost cross and the frame, as a part of the scale

    def __init__(self):
        self.items: List[Cross] = []
        self.places: List[QPointF] = []  # where each one was drawn
        self.box: Optional[QRectF] = None  # where the text was drawn, if there is one
        self.hover: Optional[int] = None
        self.selected: Optional[int] = None

    def set(self, items: Sequence[Cross]) -> None:
        """Replace the crosses (the one selected stays selected while they are the same)."""
        items = [(x, y, list(text)) for x, y, text in items]
        if items[: len(self.items)] != self.items:
            self.selected = None
        self.items, self.places, self.hover = items, [], None

    def y_range(self, ys: Sequence[float]) -> Tuple[float, float]:
        """The scale for lines with the values ``ys`` and for the crosses that are near them."""
        crosses = [y for _x, y, _text in self.items]
        if not crosses:
            return min(ys), max(ys)
        low, high = min(ys or crosses), max(ys or crosses)
        room = max(high - low, 0.5 * max(abs(low), abs(high)))
        near = [min(max(y, low - room), high + room) for y in crosses]
        bottom, top = min([low, *near]), max([high, *near])
        edge = self.EDGE * (top - bottom)  # so that a cross is not on the frame
        return bottom - edge * (bottom in near), top + edge * (top in near)

    def find(self, pos: QPointF) -> Optional[int]:
        """The cross at ``pos`` (the nearest one within ``REACH``), or None."""
        best = None
        for n, place in enumerate(self.places):
            far = max(abs(place.x() - pos.x()), abs(place.y() - pos.y()))
            if far <= self.REACH and (best is None or far < best[0]):
                best = (far, n)
        return best[1] if best else None

    def click(self, pos: QPointF) -> None:
        """Select the cross at ``pos``; a click on the same one, or elsewhere, selects none."""
        found = self.find(pos)
        self.selected = None if found == self.selected else found

    def draw(self, painter: QPainter, plot: QRectF, px, py) -> None:
        """The crosses, on the lines (``px`` and ``py`` turn a value into a pixel)."""
        self.places = []
        s = self.SIZE
        for n, (x, y, _text) in enumerate(self.items):
            true = py(y)
            place = QPointF(px(x), min(max(true, plot.top() + s), plot.bottom() - s))
            self.places.append(place)
            painter.setPen(QPen(QColor(CROSS_COLOR), 4 if n in (self.hover, self.selected) else 2.5))
            painter.drawLine(place + QPointF(-s, -s), place + QPointF(s, s))
            painter.drawLine(place + QPointF(-s, s), place + QPointF(s, -s))
            if abs(true - place.y()) > s + 1:  # beyond the scale: an arrow says on which side
                way = -1 if true < place.y() else 1
                tip = place + QPointF(s + 7, way * s)
                painter.setPen(QPen(QColor(CROSS_COLOR), 1.5))
                painter.drawLine(place + QPointF(s + 7, -way * s), tip)
                painter.drawLine(tip, tip + QPointF(-3, -way * 4))
                painter.drawLine(tip, tip + QPointF(3, -way * 4))

    def draw_text(self, painter: QPainter, plot: QRectF, metrics: QFontMetrics, palette) -> None:
        """The box with the text of the cross under the mouse, else of the one selected."""
        self.box = None
        n = self.hover if self.hover is not None else self.selected
        if n is None or n >= len(self.places):
            return
        lines, place = self.items[n][2], self.places[n]
        width = max(metrics.horizontalAdvance(line) for line in lines) + 14
        height = len(lines) * metrics.height() + 10
        left = place.x() + 14
        if left + width > plot.right():
            left = max(place.x() - 14 - width, plot.left() + 2)
        top = min(max(place.y() - height / 2, plot.top() + 2), plot.bottom() - height - 2)
        self.box = box = QRectF(left, top, width, height)
        painter.setPen(QPen(QColor(CROSS_COLOR), 1.5))
        painter.setBrush(palette.base())  # (not the colour of the markers)
        painter.drawRect(box)
        painter.setPen(palette.windowText().color())
        for i, line in enumerate(lines, 1):
            y = box.top() + 5 + i * metrics.height() - metrics.descent()
            painter.drawText(QPointF(box.left() + 7, y), line)


class LinePlot(QWidget):
    """Lines with markers on a plain grid; ``set_series`` redraws."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.crosses = CrossLayer()
        self.setMouseTracking(True)
        self.series: List[Series] = []
        self.xlabel = self.ylabel = ""
        self.empty_text = ""  # shown while there is no data (the window gives it, translated)
        self.setMinimumSize(320, 220)

    def set_series(
        self,
        series: Sequence[Series],
        xlabel: str = "",
        ylabel: str = "",
        crosses: Sequence[Cross] = (),
    ) -> None:
        """Replace what is drawn: the lines, the titles of the axes, the points in error."""
        self.series, self.xlabel, self.ylabel = list(series), xlabel, ylabel
        self.crosses.set(crosses)
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 (Qt name)
        under = self.crosses.find(event.position())
        if under != self.crosses.hover:
            self.crosses.hover = under
            self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self.crosses.click(event.position())
        self.update()

    def leaveEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        self.crosses.hover = None
        self.update()

    def ranges(self):
        """``(xmin, xmax, ymin, ymax)`` of all the data, or None if there is none."""
        xs = [x for _, sx, _ in self.series for x in sx] + [c[0] for c in self.crosses.items]
        ys = [y for _, _, sy in self.series for y in sy]
        if not xs:
            return None
        return min(xs), max(xs), *self.crosses.y_range(ys)

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        text = palette.windowText().color()
        grid = QColor(text)
        grid.setAlpha(40)
        painter.fillRect(self.rect(), palette.base())
        painter.setPen(text)
        metrics = QFontMetrics(self.font())
        bounds = self.ranges()
        if bounds is None:
            draw_empty_chart(painter, self.rect(), text, grid, self.empty_text)
            return
        xmin, xmax, ymin, ymax = bounds
        xticks, yticks = nice_ticks(xmin, xmax, 7), nice_ticks(ymin, ymax, 6)
        x0, x1 = min(xticks + [xmin]), max(xticks + [xmax])
        y0, y1 = min(yticks + [ymin]), max(yticks + [ymax])
        left = max(metrics.horizontalAdvance(format_tick(t)) for t in yticks) + 46
        right, top, bottom = 16, 14, 46 + (metrics.height() if self.xlabel else 0)
        plot = QRectF(
            left, top, max(self.width() - left - right, 10), max(self.height() - top - bottom, 10)
        )

        def px(x: float) -> float:
            return plot.left() + (x - x0) / ((x1 - x0) or 1) * plot.width()

        def py(y: float) -> float:
            return plot.bottom() - (y - y0) / ((y1 - y0) or 1) * plot.height()

        for t in xticks:
            painter.setPen(QPen(grid))
            painter.drawLine(QPointF(px(t), plot.top()), QPointF(px(t), plot.bottom()))
            painter.setPen(text)
            label = format_tick(t)
            painter.drawText(
                QPointF(
                    px(t) - metrics.horizontalAdvance(label) / 2,
                    plot.bottom() + metrics.height() + 2,
                ),
                label,
            )
        for t in yticks:
            painter.setPen(QPen(grid))
            painter.drawLine(QPointF(plot.left(), py(t)), QPointF(plot.right(), py(t)))
            painter.setPen(text)
            label = format_tick(t)
            painter.drawText(
                QPointF(
                    plot.left() - metrics.horizontalAdvance(label) - 6,
                    py(t) + metrics.ascent() / 2 - 1,
                ),
                label,
            )
        painter.setPen(QPen(text, 1))
        painter.drawRect(plot)
        if self.xlabel:
            painter.drawText(
                QRectF(
                    plot.left(),
                    self.height() - metrics.height() - 4,
                    plot.width(),
                    metrics.height(),
                ),
                Qt.AlignmentFlag.AlignCenter,
                self.xlabel,
            )
        if self.ylabel:
            painter.save()
            painter.translate(12, plot.center().y())
            painter.rotate(-90)
            painter.drawText(
                QRectF(-plot.height() / 2, -metrics.height(), plot.height(), metrics.height() + 2),
                Qt.AlignmentFlag.AlignCenter,
                self.ylabel,
            )
            painter.restore()

        painter.setClipRect(plot.adjusted(-4, -4, 4, 4))
        for n, (_label, sx, sy) in enumerate(self.series):
            color = QColor(LINE_COLORS[n % len(LINE_COLORS)])
            shown = zip(*drawn_points(sx, sy, plot.width()))
            points = [QPointF(px(x), py(y)) for x, y in shown]
            painter.setPen(QPen(color, 2))
            draw_line(painter, points)
            painter.setBrush(color)
            for p in points if len(sx) <= MARKED_POINTS else ():
                painter.drawEllipse(p, 3.5, 3.5)
        painter.setClipping(False)
        if len(self.series) > 1:  # legend, inside the plot, top right
            y = plot.top() + 6
            width = max(metrics.horizontalAdvance(s[0]) for s in self.series) + 30
            box = QRectF(
                plot.right() - width - 6,
                plot.top() + 4,
                width,
                len(self.series) * (metrics.height() + 3) + 6,
            )
            background = QColor(palette.base().color())
            background.setAlpha(210)
            painter.fillRect(box, background)
            for n, (label, _, _) in enumerate(self.series):
                color = QColor(LINE_COLORS[n % len(LINE_COLORS)])
                painter.setPen(QPen(color, 3))
                yy = y + n * (metrics.height() + 3) + metrics.height() / 2
                painter.drawLine(QPointF(box.left() + 5, yy), QPointF(box.left() + 18, yy))
                painter.setPen(text)
                painter.drawText(QPointF(box.left() + 23, yy + metrics.ascent() / 2 - 1), label)
        self.crosses.draw(painter, plot, px, py)
        self.crosses.draw_text(painter, plot, metrics, palette)
