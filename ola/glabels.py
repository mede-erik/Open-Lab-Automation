# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Labels as gLabels documents (no Qt).

gLabels (https://github.com/jimevins/glabels, the 3.x series) is an open-source program that
designs and prints labels. Its files are XML (``Glabels-document``, DTD ``glabels-3.0.dtd``):

* ``render_glabels(drawing)`` writes **one label** as a ``.glabels`` document that gLabels opens,
  edits and prints. The label has its own template (a roll label of the size of the drawing), so no
  catalogue entry is needed. Texts, frames, lines and the QR code are objects the user can still
  move and edit; a QR code is drawn as filled squares (one per run of dark modules), so it is the
  same code the program shows and does not depend on the barcode back end of the gLabels build.
* ``render_glabels_templates(stocks)`` writes a ``.template`` file with label sizes (the label
  stocks of the label tool), to put in ``~/.config/libglabels-3.0/templates/``: gLabels then offers
  them in its *New label* dialog.

Lengths are written in millimetres; font sizes in points (gLabels' own unit).
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape, quoteattr

from .labels import QR, Box, Drawing, Line, Text, text_width

BRAND = "Open Lab Automation"
FONT_FAMILY = "Sans"
PT_PER_MM = 72.0 / 25.4
DEFAULT_LINE_MM = 0.15  # the width of a line without one (as in the SVG)
DEFAULT_BOX_MM = 0.2
TEXT_ASCENT = 0.97  # from the top of a text object to its baseline, in fractions of the size
TEXT_HEIGHT = 1.3  # the height of a text object, in fractions of the size
TEXT_PAD = 0.12  # extra width of a text object, in fractions of the size, so gLabels never wraps
TEXT_MARGIN_MM = 1.016  # gLabels keeps this much between the edge of a text object and its text
BLACK = "0x000000ff"


class GlabelsError(ValueError):
    """The drawing cannot be written (an empty or negative size)."""


def _mm(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".") + "mm" if value else "0mm"


def _attrs(**values: object) -> str:
    return " ".join(f"{k}={quoteattr(str(v))}" for k, v in values.items())


def part_name(width: float, height: float) -> str:
    """The part number of the template made for a drawing: ``OLA-50x80``."""
    return f"OLA-{width:g}x{height:g}"


def _template(width: float, height: float, description: str = "") -> List[str]:
    if width <= 0 or height <= 0:
        raise GlabelsError("the label needs a size above zero")
    part = part_name(width, height)
    description = description or f"Label {width:g} x {height:g} mm"
    return [
        "  <Template "
        + _attrs(brand=BRAND, part=part, size="Other", width=_mm(width), height=_mm(height),
                 description=description) + ">",
        '    <Meta category="label"/>',
        "    <Label-rectangle "
        + _attrs(id="0", width=_mm(width), height=_mm(height), round="0mm", waste="0mm") + ">",
        '      <Markup-margin size="0.5mm"/>',
        "      <Layout "
        + _attrs(nx=1, ny=1, x0="0mm", y0="0mm", dx=_mm(width), dy=_mm(height)) + "/>",
        "    </Label-rectangle>",
        "  </Template>",
    ]  # fmt: skip


def _affine(rotation: int = 0) -> str:
    """The affine attributes: always written, because gLabels reads a missing one as 0 (a matrix
    that scales everything to nothing and hides the object). ``rotation`` turns the object
    clockwise round its top left corner."""
    cos, sin = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[rotation % 360]
    return _attrs(a0=cos, a1=sin, a2=-sin, a3=cos, a4=0, a5=0)


def _text(item: Text) -> str:
    """A text as an object: the box is left of, around or right of the anchor (by ``anchor``) and
    turned with the text round the point where its top left corner goes."""
    size_pt = item.size * PT_PER_MM
    width = text_width(item.text, item.size, item.bold) + item.size * TEXT_PAD * 2
    if item.anchor == "middle":
        ox, justify = -width / 2, "Center"
    elif item.anchor == "end":
        ox, justify = -width + TEXT_MARGIN_MM, "Right"
    else:
        ox, justify = -TEXT_MARGIN_MM, "Left"
    oy = -TEXT_ASCENT * item.size
    cos, sin = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[item.rotation % 360]
    x = item.x + ox * cos - oy * sin  # where the corner of the box goes after the turn
    y = item.y + ox * sin + oy * cos
    weight = "Bold" if item.bold else "Regular"
    span = _attrs(font_family=FONT_FAMILY, font_size=f"{size_pt:.2f}", font_weight=weight,
                  font_italic="False", color=BLACK, line_spacing=1)  # fmt: skip
    body = (
        _attrs(x=_mm(x), y=_mm(y), w=_mm(width), h=_mm(item.size * TEXT_HEIGHT),
               justify=justify, valign="Top", auto_shrink="False")
        + " " + _affine(item.rotation)
    )  # fmt: skip
    text = escape(item.text)
    return f"    <Object-text {body}>\n      <Span {span}>{text}</Span>\n    </Object-text>"


def _box(item: Box) -> str:
    stroke = item.stroke or DEFAULT_BOX_MM
    return "    <Object-box " + _attrs(
        x=_mm(item.x), y=_mm(item.y), w=_mm(item.w), h=_mm(item.h), line_width=_mm(stroke),
        line_color=BLACK, fill_color="0x00000000",
    ) + " " + _affine() + "/>"  # fmt: skip


def _line(item: Line) -> str:
    stroke = item.stroke or DEFAULT_LINE_MM
    return "    <Object-line " + _attrs(
        x=_mm(item.x1), y=_mm(item.y1), dx=_mm(item.x2 - item.x1), dy=_mm(item.y2 - item.y1),
        line_width=_mm(stroke), line_color=BLACK,
    ) + " " + _affine() + "/>"  # fmt: skip


def _qr(item: QR) -> List[str]:
    """The dark modules as boxes without a line: a horizontal run per row."""
    out: List[str] = []
    m = item.module
    for r, row in enumerate(item.matrix):
        c = 0
        while c < len(row):
            if not row[c]:
                c += 1
                continue
            start = c
            while c < len(row) and row[c]:
                c += 1
            out.append(
                "    <Object-box " + _attrs(
                    x=_mm(item.x + start * m), y=_mm(item.y + r * m), w=_mm((c - start) * m),
                    h=_mm(m), line_width="0mm", line_color="0x00000000", fill_color=BLACK,
                ) + " " + _affine() + "/>"
            )  # fmt: skip
    return out


def render_glabels(drawing: Drawing, description: str = "") -> str:
    """The drawing as a gLabels 3 document (``.glabels``): a template of the size of the drawing
    with one label, and the items as objects. Dashed lines and boxes are written solid (gLabels
    3 has no dash style): the fold marks of a flag label keep their place."""
    out = [
        '<?xml version="1.0"?>',
        '<Glabels-document xmlns="http://glabels.org/xmlns/3.0/">',
        *_template(drawing.width, drawing.height, description),
        '  <Objects id="0" rotate="False">',
    ]
    for it in drawing.items:
        if isinstance(it, Text):
            if it.text.strip():
                out.append(_text(it))
        elif isinstance(it, Box):
            out.append(_box(it))
        elif isinstance(it, Line):
            out.append(_line(it))
        elif isinstance(it, QR):
            out.extend(_qr(it))
    out += ["  </Objects>", "</Glabels-document>"]
    return "\n".join(out) + "\n"


def render_glabels_templates(
    stocks: Dict[str, Tuple[float, float, int]],
    extra: Optional[Sequence[Tuple[str, float, float]]] = None,
) -> str:
    """A ``.template`` file with the label sizes of ``stocks`` (``name -> (width, height, dpi)``),
    and of ``extra`` (``(name, width, height)``): each is a roll label with a part number
    ``OLA-<w>x<h>`` that gLabels lists under the brand *Open Lab Automation*."""
    sizes: Dict[str, Tuple[float, float]] = {}
    for name, (w, h, _dpi) in stocks.items():
        sizes.setdefault(part_name(w, h), (w, h))
    for _name, w, h in extra or ():
        sizes.setdefault(part_name(w, h), (w, h))
    out = ['<?xml version="1.0"?>', '<Glabels-templates xmlns="http://glabels.org/xmlns/3.0/">']
    for part, (w, h) in sorted(sizes.items()):
        lines = _template(w, h)
        out.extend(line[2:] for line in lines)
    out.append("</Glabels-templates>")
    return "\n".join(out) + "\n"


__all__ = ["GlabelsError", "render_glabels", "render_glabels_templates", "part_name"]
