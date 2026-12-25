# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The connection diagram of a measurement: which instrument goes where.

``WiringDialog`` shows the picture of the set-up (the one of the module for these parameters, with
the names of the instruments of the project under it, else the diagram drawn by
``ola.wiring.layout``), the numbered list of what to connect, and the notes ("calibrate first",
"keep the antenna away from metal"). Before a measurement starts it is a question (*Start* /
*Cancel*, and a tick to stop showing it); from the project window it is simply shown. *Save SVG*
writes the picture or the diagram as a file. ``WiringTab`` shows the same in a tab of the editors.
Strings: ``frontend/lang/modules/wiring``. To look at one without a project:
``python -m frontend.ui.WiringDialog <module id> [measurement file] [language]``.
"""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Callable, Optional

from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from frontend.ui.label_paint import paint_drawing
from frontend.ui.module_translator import CatalogTranslator
from ola.labels import Drawing, render_svg
from ola.wiring import Diagram, connection_lines, layout

PIXELS_PER_MM = 5.0  # the size the diagram asks for; it shrinks to fit a narrower window


class WiringView(QWidget):
    """Paints a diagram, as large as fits the width."""

    def __init__(self, drawing: Drawing, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.drawing = drawing
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumSize(320, int(320 * drawing.height / drawing.width))

    def scale(self) -> float:
        """Pixels per millimetre for the present size of the widget."""
        return min(
            PIXELS_PER_MM, self.width() / self.drawing.width, self.height() / self.drawing.height
        )

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """The size the diagram would like."""
        return QSize(
            int(self.drawing.width * PIXELS_PER_MM), int(self.drawing.height * PIXELS_PER_MM)
        )

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        """Paint the diagram, centred."""
        s = self.scale()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        dx = (self.width() - self.drawing.width * s) / 2
        dy = (self.height() - self.drawing.height * s) / 2
        painter.setClipRect(QRectF(0, 0, self.width(), self.height()))
        paint_drawing(painter, self.drawing, s, dx, dy)
        painter.end()


class ImageView(QWidget):
    """A picture (SVG or a raster image) shown as large as fits, keeping its proportions."""

    def __init__(self, path: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.path = str(path)
        self.svg: Optional[QSvgRenderer] = None
        self.image = QImage()
        if self.path.lower().endswith(".svg"):
            renderer = QSvgRenderer(self.path)
            self.svg = renderer if renderer.isValid() else None
        else:
            self.image = QImage(self.path)
        self.ok = self.svg is not None or not self.image.isNull()
        size = self.natural_size()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
        self.setMinimumSize(320, max(120, int(320 * size.height() / max(1, size.width()))))

    def natural_size(self) -> QSize:
        """The size of the picture itself."""
        if self.svg is not None:
            return self.svg.defaultSize()
        return self.image.size() if not self.image.isNull() else QSize(4, 3)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """The size of the picture, at most 900 pixels wide."""
        size = self.natural_size()
        factor = min(1.0, 900 / max(1, size.width()))
        return QSize(int(size.width() * factor), int(size.height() * factor))

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        """Paint the picture on a white background, centred."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor("white"))
        size = self.natural_size()
        scale = min(self.width() / max(1, size.width()), self.height() / max(1, size.height()))
        w, h = size.width() * scale, size.height() * scale
        target = QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)
        if self.svg is not None:
            self.svg.render(painter, target)
        elif not self.image.isNull():
            painter.drawImage(target, self.image)
        painter.end()


class WiringPanel(QWidget):
    """What the diagram says: the picture (or the drawing of the program), the instruments, the
    numbered steps and the notes, one under the other. ``beside=True``: the texts are on the right
    of the picture and scroll alone, so the picture is whole where there is little height."""

    def __init__(
        self,
        diagram: Diagram,
        translator=None,
        beside: bool = False,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.tr_ = CatalogTranslator("wiring", translator)
        t = self.tr_.t
        self.diagram = diagram
        self.drawing = layout(diagram)
        self.picture: Optional[ImageView] = None
        self.view: Optional[WiringView] = None
        problems = [self.tr_.engine(text) for text in diagram.warnings]
        if diagram.image is not None:
            picture = ImageView(str(diagram.image), self)
            if picture.ok:
                self.picture = picture
            else:
                picture.hide()
                problems.append(t("wir_image_failed", path=diagram.image))
        if self.picture is None and diagram.nodes:
            self.view = WiringView(self.drawing, self)
        self.instruments = self._label(self._instruments_html())
        self.instruments.setVisible(self.picture is not None and bool(self.instruments.text()))
        self.connections = self._label(self._connections_html())
        self.connections.setVisible(bool(diagram.steps or diagram.links))
        self.notes = self._label(self._notes_html())
        self.notes.setVisible(bool(diagram.notes))
        self.status = QLabel(" ".join(problems))
        self.status.setWordWrap(True)
        self.status.setVisible(bool(problems))
        shown = self.picture or self.view
        root = QHBoxLayout(self) if beside else QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        texts = root
        if shown is not None:
            # a picture takes the room there is; the drawing is as tall as it needs
            root.addWidget(shown, 3 if beside else int(shown is self.picture))
        if beside:
            if shown is not None:
                shown.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            page = QWidget()
            texts = QVBoxLayout(page)
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setWidget(page)
            root.addWidget(area, 2)
        for label in (self.instruments, self.connections, self.notes, self.status):
            texts.addWidget(label)
        if beside or self.picture is None:
            texts.addStretch(1)

    @staticmethod
    def _label(html: str) -> QLabel:
        label = QLabel(html)
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setWordWrap(True)
        return label

    def _instruments_html(self) -> str:
        """The instruments of the project, by role: a picture does not name them."""
        named = [node for node in self.diagram.nodes if node.subtitle]
        return " &nbsp; ".join(f"<b>{escape(n.title)}</b>: {escape(n.subtitle)}" for n in named)

    def _connections_html(self) -> str:
        """The numbered steps; without steps, the links of the diagram as sentences."""
        if self.diagram.steps:
            items = "".join(f"<li>{escape(step)}</li>" for step in self.diagram.steps)
            return f"<b>{escape(self.tr_.t('wir_steps'))}</b><ol>{items}</ol>"
        items = "".join(f"<li>{escape(line)}</li>" for line in connection_lines(self.diagram))
        return f"<b>{escape(self.tr_.t('wir_connections'))}</b><ul>{items}</ul>"

    def _notes_html(self) -> str:
        items = "".join(f"<li>{escape(note)}</li>" for note in self.diagram.notes)
        return f"<b>{escape(self.tr_.t('wir_notes'))}</b><ul>{items}</ul>"

    def svg(self) -> Optional[bytes]:
        """What is shown, the picture or the drawing, as an SVG file; None if it is not one (a
        photo, or only a list). A picture is given as it is, whatever its encoding. ``OSError`` if
        its file cannot be read."""
        if self.picture is not None:
            if self.picture.svg is None:
                return None
            return Path(self.picture.path).read_bytes()
        return render_svg(self.drawing).encode("utf-8") if self.view is not None else None


class WiringTab(QWidget):
    """The connections in a tab of an editor, for the parameters as they are now in it.

    ``source()`` gives the ``Diagram`` (or None); it is asked every time the tab is shown."""

    def __init__(
        self,
        source: Callable[[], Optional[Diagram]],
        translator=None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.source, self.translator = source, translator
        self.tr_ = CatalogTranslator("wiring", translator)
        self.title = self.tr_.t("wir_connections")
        self.panel: Optional[WiringPanel] = None
        self.message = QLabel(self)  # why there is nothing to show
        self.message.setWordWrap(True)
        QVBoxLayout(self).addWidget(self.message)

    def refresh(self) -> None:
        """Show the connections of the present parameters."""
        if self.panel is not None:
            self.layout().removeWidget(self.panel)
            self.panel.hide()
            self.panel.deleteLater()
            self.panel = None
        text = ""
        try:
            diagram = self.source()
        except Exception as exc:  # parameters half written: the editor says what is wrong
            text = self.tr_.t("wir_error", error=self.tr_.engine(exc))
        else:
            if diagram is None:
                text = self.tr_.t("wir_none")
            else:
                self.panel = WiringPanel(diagram, self.translator, beside=True)
                self.layout().addWidget(self.panel, 1)
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def showEvent(self, event) -> None:  # noqa: N802 (Qt name)
        """The tab was opened: the parameters may have changed since the last time."""
        self.refresh()
        super().showEvent(event)


class WiringDialog(QDialog):
    """The diagram window. ``confirm=True``: *Start* accepts, *Cancel* rejects (``show_before``
    tells whether the tick to keep showing it is still on)."""

    def __init__(
        self,
        diagram: Diagram,
        translator=None,
        name: str = "",
        confirm: bool = False,
        show_before: bool = True,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.tr_ = CatalogTranslator("wiring", translator)
        t = self.tr_.t
        self.diagram = diagram
        self.setWindowTitle(t("wir_title", name=name))
        root = QVBoxLayout(self)
        intro = QLabel(t("wir_intro_run" if confirm else "wir_intro_view"))
        intro.setWordWrap(True)
        root.addWidget(intro)
        self.panel = panel = WiringPanel(diagram, translator)
        root.addWidget(panel, 1)
        self.drawing, self.picture, self.view = panel.drawing, panel.picture, panel.view
        self.instruments, self.connections = panel.instruments, panel.connections
        self.notes, self.status = panel.notes, panel.status
        self.show_before = QCheckBox(t("wir_show_before"))
        self.show_before.setChecked(show_before)
        self.show_before.setVisible(confirm)
        root.addWidget(self.show_before)
        row = QHBoxLayout()
        self.save_btn = QPushButton(t("wir_save_svg"))
        self.save_btn.clicked.connect(lambda _checked: self.save_svg())
        svg = self.picture is not None and self.picture.svg is not None
        self.save_btn.setVisible(self.view is not None or svg)
        row.addWidget(self.save_btn)
        row.addStretch(1)
        self.start_btn = QPushButton(t("wir_start"))
        self.start_btn.setDefault(True)
        self.start_btn.setVisible(confirm)
        self.start_btn.clicked.connect(self.accept)
        self.cancel_btn = QPushButton(t("wir_cancel" if confirm else "wir_close"))
        self.cancel_btn.clicked.connect(self.reject)
        row.addWidget(self.start_btn)
        row.addWidget(self.cancel_btn)
        root.addLayout(row)
        size = QSize(900, 780) if self.picture is not None else QSize(760, 520)
        self.resize(size.boundedTo(self.screen().availableSize() * 0.92))

    def save_svg(self, path: Optional[str] = None) -> bool:
        """Write what is shown, the picture or the diagram, as an SVG file (asks for the file if
        ``path`` is not given)."""
        t = self.tr_.t
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, t("wir_save_svg"), "", "SVG (*.svg)")
        if not path:
            return False
        try:
            Path(path).write_bytes(self.panel.svg() or b"")
        except OSError as exc:
            self._say(t("wir_failed", error=exc))
            return False
        self._say(t("wir_saved", path=path))
        return True

    def _say(self, text: str) -> None:
        self.status.setText(text)
        self.status.setVisible(True)


def main(argv=None) -> int:
    """Show the diagram of a module, to try a ``wiring.json`` or a picture:
    ``python -m frontend.ui.WiringDialog <module id> [measurement file] [language]``."""
    import json
    import sys

    from PyQt6.QtWidgets import QApplication

    from ola.registry import default_registry
    from ola.wiring import diagram_of_module

    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(main.__doc__)
        return 2
    from ola.measurement import MeasurementError

    try:
        info = default_registry().get(args[0])
    except MeasurementError as exc:
        print(exc)
        return 1
    params, bindings = {}, {}
    if len(args) > 1 and args[1] not in ("en", "it", "fr", "es", "de"):
        with open(args[1], encoding="utf-8") as handle:
            data = json.load(handle)
        params = data.get("params", data)
        bindings = data.get("role_bindings") or {}
    lang = args[-1] if args[-1] in ("en", "it", "fr", "es", "de") else "en"
    diagram = diagram_of_module(info.path, params, bindings, lang)
    if diagram is None:
        print(f"the module {args[0]} has no connections to show")
        return 1
    app = QApplication.instance() or QApplication(sys.argv)
    dialog = WiringDialog(diagram, None, info.name_in(lang))
    dialog.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
