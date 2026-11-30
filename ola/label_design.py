# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The design of the labels, one per kind of object (no Qt).

The user has **one label size** (a roll or a sheet of one format): ``LabelSetup`` (width, height,
single label or flag, margin, QR, border). Each kind of object (cable, attenuator, amplifier,
adapter and the devices under test: antenna, filter, converter, generic) has a ``KindDesign``, in
one of two ways:

* **automatic**: a list of lines (``{id}``, ``{name}``, ``Rev {version}``...) that the program
  stacks, QR code on the left, shrinking the text to fit (``ola.labels``);
* **manual**: a list of ``Element`` with a **position and a size in mm**: texts (the text with its
  places, ``x``, ``y`` of the top left corner, ``w`` the width it may take, ``size`` the height of
  the letters, bold, alignment) and the QR code (``x``, ``y``, ``size`` of the square that holds
  it, quiet zone included). ``auto_elements`` turns the automatic layout into elements, as a
  starting point to move around.

``default_design(kind)`` is the ready-made design of each kind. ``build_kind_drawing`` lays out the
label of a card with the design of its kind; a text that does not fit its width is shrunk down to
``MIN_FONT_MM`` and then cut with an ellipsis, and what is cut, outside the label or too small is
listed in ``drawing.warnings``. A **flag** is always automatic (two panels round a fold).

Elements are also **boxes** (a frame round texts or round the whole label) and **lines** (a rule,
or a dashed fold mark), besides the texts and the QR code.

The layout ``cable_flag`` is a label made to go on a **cable** from its size and the diameter of the
cable (``cable_flag_geometry``): the strip goes once round the cable (``pi x diameter`` plus an
overlap to stick to itself, blank) and the rest is the flag: two faces, the same design on both,
either side of a dashed **fold line**, a second dashed line marking where the wrap ends and the
flag begins. Fold the flag in two with the adhesive sides together. The design (automatic or
manual) is drawn as a label of the size of one face, so manual positions are relative to the face.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .assets import Asset, qr_text
from .labels import (
    MIN_FONT_MM,
    MIN_MODULE_MM,
    QUIET_MODULES,
    QR,
    Box,
    Drawing,
    LabelSpec,
    Line,
    MIN_TEXT_HEIGHT_MM,
    MIN_TEXT_MM,
    Measure,
    Text,
    build_drawing,
    fill_line,
    fit_text,
    add_layout_warnings,
    qr_matrix,
    qr_min_side,
    qr_plan,
    rotate_drawing,
    unknown_placeholders,
)

KINDS = ("cable", "attenuator", "amplifier", "adapter", "antenna", "filter", "converter", "generic")
ALIGNS = ("left", "middle", "end")
ROTATIONS = (0, 90, 180, 270)
LAYOUTS = ("single", "flag", "cable_flag")
WRAP_SIDES = ("left", "right")
FLAG_GAP_MM = 1.0  # the width of the fold between the two faces
MIN_FACE_MM = 5.0  # a face narrower than this cannot hold a label
CABLE_RANGE = (0.5, 80.0)
OVERLAP_RANGE = (0.0, 30.0)
ELEMENT_TYPES = ("text", "qr", "box", "line")
MAX_ELEMENTS = 30
WIDTH_RANGE = (10.0, 300.0)
HEIGHT_RANGE = (8.0, 200.0)
MARGIN_RANGE = (0.0, 10.0)

_DEVICE_LINES = ("{id}", "{name}", "{version}", "{specs}", "{last_measurement}")
DEFAULT_LINES: Dict[str, Tuple[str, ...]] = {
    "cable": ("{id}", "{name}", "{connectors}  {length}", "{last_measurement}"),
    "attenuator": ("{id}", "{name}", "{specs}", "{connectors}", "{last_measurement}"),
    "amplifier": ("{id}", "{name}", "{specs}", "{connectors}", "{last_measurement}"),
    "adapter": ("{id}", "{name}", "{connectors}", "{last_measurement}"),
    "antenna": _DEVICE_LINES,
    "filter": _DEVICE_LINES,
    "converter": _DEVICE_LINES,
    "generic": _DEVICE_LINES,
}


# Rolls and sheets of labels people buy, to start from: (width, height, the dpi of the printers that
# use them). The width is the side across the tape (X), the height the side along it (Y). The
# labels of a printer can be bigger or smaller than these: any size can be typed.
STOCKS: Dict[str, Tuple[float, float, int]] = {
    "50 x 80 mm (CLabel, 203 dpi)": (50.0, 80.0, 203),
    "40 x 30 mm (CLabel, 203 dpi)": (40.0, 30.0, 203),
    "50 x 25 mm": (50.0, 25.0, 300),
    "62 x 29 mm (Brother QL)": (62.0, 29.0, 300),
    "62 x 100 mm (Brother QL)": (62.0, 100.0, 300),
    "29 x 90 mm (Brother QL)": (29.0, 90.0, 300),
}
DPI_RANGE = (72, 1200)


class DesignError(ValueError):
    """A design or a setup is not valid; the message says what."""


@dataclass
class LabelSetup:
    """The label the user prints on: one size for every kind."""

    width_mm: float = 50.0
    height_mm: float = 25.0
    layout: str = "single"
    margin_mm: float = 1.5
    qr: bool = True
    border: bool = False
    cable_diameter_mm: float = 4.0  # ``cable_flag``: the diameter of the cable
    overlap_mm: float = 3.0  # ``cable_flag``: how much the strip overlaps itself round the cable
    wrap_side: str = "left"  # ``cable_flag``: which end of the strip goes round the cable
    qr_auto: bool = (
        True  # leave the QR code out when it would not fit, instead of printing it small
    )
    dpi: int = 300  # the resolution of the printer: the images are written at it
    printer_turn: int = 0  # 0/90/180/270: how the printer takes the label (the output is turned)

    def to_dict(self) -> Dict[str, Any]:
        """As written in the file."""
        return {
            "width_mm": self.width_mm, "height_mm": self.height_mm, "layout": self.layout,
            "margin_mm": self.margin_mm, "qr": self.qr, "border": self.border,
            "cable_diameter_mm": self.cable_diameter_mm, "overlap_mm": self.overlap_mm,
            "wrap_side": self.wrap_side, "qr_auto": self.qr_auto, "dpi": self.dpi,
            "printer_turn": self.printer_turn,
        }  # fmt: skip

    @staticmethod
    def from_dict(raw: Mapping[str, Any]) -> "LabelSetup":
        """Read it from the file; ``DesignError`` if a value is not usable."""
        try:
            return LabelSetup(
                float(raw.get("width_mm", 50)), float(raw.get("height_mm", 25)),
                str(raw.get("layout", "single")), float(raw.get("margin_mm", 1.5)),
                bool(raw.get("qr", True)), bool(raw.get("border", False)),
                float(raw.get("cable_diameter_mm", 4.0)), float(raw.get("overlap_mm", 3.0)),
                str(raw.get("wrap_side", "left")), bool(raw.get("qr_auto", True)),
                int(raw.get("dpi", 300)), int(raw.get("printer_turn", 0)),
            )  # fmt: skip
        except (AttributeError, TypeError, ValueError) as exc:
            raise DesignError(f"the label size is not valid: {exc}") from exc


@dataclass
class Element:
    """One thing on a manual label, positioned in mm from the top left corner: a ``text``, the
    ``qr`` code, a ``box`` (a frame round texts or round everything) or a ``line`` (a rule; with
    ``dashed`` a fold mark). A box has the corner ``x``, ``y`` and ``w`` x ``h``; a line goes from
    ``x``, ``y`` to ``x + w``, ``y + h`` (``h`` 0: horizontal, ``w`` 0: vertical)."""

    type: str = "text"  # "text" or "qr"
    text: str = ""  # a text: the line with its places ("Rev {version}")
    x: float = 0.0
    y: float = 0.0
    w: float = 20.0  # a text: the width it may take (it shrinks to fit)
    size: float = 3.0  # a text: height of the letters; a QR code: side of its square
    bold: bool = False
    align: str = "left"  # "left", "middle" or "end"
    h: float = 0.0  # a box: its height; a line: how far it goes down (0 = horizontal)
    stroke: float = 0.3  # a box or a line: the width of the line in mm
    dashed: bool = False  # a box or a line
    rotation: int = 0  # a text: 0, 90 (reads top to bottom), 180 or 270 (bottom to top) degrees

    def to_dict(self) -> Dict[str, Any]:
        """As written in the file (a QR code has no text, width or alignment)."""
        if self.type == "qr":
            return {"type": "qr", "x": self.x, "y": self.y, "size": self.size}
        if self.type in ("box", "line"):
            return {
                "type": self.type, "x": self.x, "y": self.y, "w": self.w, "h": self.h,
                "stroke": self.stroke, "dashed": self.dashed,
            }  # fmt: skip
        return {
            "type": "text", "text": self.text, "x": self.x, "y": self.y, "w": self.w,
            "size": self.size, "bold": self.bold, "align": self.align, "rotation": self.rotation,
        }  # fmt: skip

    @staticmethod
    def from_dict(raw: Mapping[str, Any]) -> "Element":
        """Read one element; ``DesignError`` if it is not usable."""
        try:
            return Element(
                str(raw.get("type", "text")), str(raw.get("text", "")),
                float(raw.get("x", 0)), float(raw.get("y", 0)), float(raw.get("w", 20)),
                float(raw.get("size", 3)), bool(raw.get("bold", False)),
                str(raw.get("align", "left")), float(raw.get("h", 0)),
                float(raw.get("stroke", 0.3)), bool(raw.get("dashed", False)),
                int(raw.get("rotation", 0)),
            )  # fmt: skip
        except (AttributeError, TypeError, ValueError) as exc:
            raise DesignError(f"an element is not valid: {exc}") from exc

    def box(self) -> Tuple[float, float, float, float]:
        """``(x, y, w, h)`` of the element on the label, in mm (to draw a frame, to pick it)."""
        if self.type == "qr":
            return self.x, self.y, self.size, self.size
        if self.type in ("box", "line"):
            return self.x, self.y, self.w, self.h
        if self.rotation in (90, 270):  # a text turned on its side: its box turns with it
            return self.x, self.y, self.size * 1.2, self.w
        return self.x, self.y, self.w, self.size * 1.2


@dataclass
class KindDesign:
    """The label of one kind: lines (automatic) or elements (manual, if ``elements`` is a list)."""

    lines: Tuple[str, ...] = ("{id}", "{name}")
    elements: Optional[List[Element]] = None
    rotate: int = 0  # an automatic design written turned by 0, 90, 180 or 270 degrees (clockwise)

    @property
    def manual(self) -> bool:
        """True if the positions are the user's."""
        return self.elements is not None

    def to_dict(self) -> Dict[str, Any]:
        """As written in the file."""
        return {
            "lines": list(self.lines),
            "elements": None if self.elements is None else [e.to_dict() for e in self.elements],
            "rotate": self.rotate,
        }

    @staticmethod
    def from_dict(raw: Mapping[str, Any]) -> "KindDesign":
        """Read it from the file; ``DesignError`` if it is not usable."""
        if not isinstance(raw, Mapping):
            raise DesignError("a design is an object")
        listed = raw.get("elements")
        return KindDesign(
            tuple(str(x) for x in raw.get("lines", ("{id}",))),
            None if listed is None else [Element.from_dict(e) for e in listed],
            int(raw.get("rotate", 0)),
        )


def default_design(kind: str) -> KindDesign:
    """The ready-made design of a kind (automatic); an unknown kind gets the generic one."""
    return KindDesign(DEFAULT_LINES.get(kind, DEFAULT_LINES["generic"]))


# ----- the label for a cable -----------------------------------------------------------------
@dataclass(frozen=True)
class CableFlag:
    """Where the parts of a cable flag label are along the strip, in mm from its left end."""

    wrap_mm: float  # the part that goes round the cable: pi x diameter + overlap
    face_mm: float  # the width of each of the two faces of the flag
    wrap: Tuple[float, float]  # the wrap part, from and to
    faces: Tuple[Tuple[float, float], Tuple[float, float]]  # the two faces, from and to
    base_x: float  # where the wrap ends and the flag begins (dashed)
    fold_x: float  # the fold of the flag (dashed)


def cable_flag_geometry(setup: LabelSetup) -> CableFlag:
    """Split a strip of ``setup.width_mm`` for a cable of ``setup.cable_diameter_mm``: the wrap
    part (the circumference of the cable plus the overlap) at one end and the rest as the flag,
    two equal faces with a narrow fold between them. ``face_mm`` is 0 or less if the strip is too
    short for the cable."""
    wrap = math.pi * setup.cable_diameter_mm + setup.overlap_mm
    rest = setup.width_mm - wrap
    face = (rest - FLAG_GAP_MM) / 2
    if setup.wrap_side == "right":
        end = setup.width_mm - wrap
        a0, a1 = 0.0, face
        b0, b1 = face + FLAG_GAP_MM, rest
        return CableFlag(wrap, face, (end, setup.width_mm), ((a0, a1), (b0, b1)), end, a1 + 0.5)
    a0, a1 = wrap, wrap + face
    b0, b1 = a1 + FLAG_GAP_MM, setup.width_mm
    return CableFlag(wrap, face, (0.0, wrap), ((a0, a1), (b0, b1)), wrap, a1 + FLAG_GAP_MM / 2)


def cable_flag_min_width(setup: LabelSetup, face_mm: float = 12.0) -> float:
    """The shortest strip that gives each face of the flag ``face_mm`` mm for this cable."""
    return math.pi * setup.cable_diameter_mm + setup.overlap_mm + 2 * face_mm + FLAG_GAP_MM


def design_setup(setup: LabelSetup) -> LabelSetup:
    """The label a design is drawn on: the label itself, or one face of a cable flag (the manual
    positions of a cable flag are relative to a face)."""
    if setup.layout != "cable_flag":
        return setup
    face = max(cable_flag_geometry(setup).face_mm, 1.0)
    return LabelSetup(
        face, setup.height_mm, "single", setup.margin_mm, setup.qr, setup.border,
        qr_auto=setup.qr_auto,
    )  # fmt: skip


# ----- the checks ----------------------------------------------------------------------------
def setup_problems(setup: LabelSetup) -> List[str]:
    """What is wrong with the label size, one sentence each (empty if it is fine)."""
    found = []
    for label, value, (low, high) in (
        ("width", setup.width_mm, WIDTH_RANGE),
        ("height", setup.height_mm, HEIGHT_RANGE),
        ("margin", setup.margin_mm, MARGIN_RANGE),
    ):
        if not low <= value <= high:
            found.append(f"the {label} must be between {low:g} and {high:g} mm")
    if setup.layout not in LAYOUTS:
        found.append(f"the layout must be one of: {', '.join(LAYOUTS)}")
    if not DPI_RANGE[0] <= setup.dpi <= DPI_RANGE[1]:
        found.append(
            f"the printer resolution must be between {DPI_RANGE[0]} and {DPI_RANGE[1]} dpi"
        )
    if setup.printer_turn not in (0, 90, 180, 270):
        found.append("the turn for the printer must be 0, 90, 180 or 270 degrees")
    if setup.layout == "cable_flag":
        for label, value, (low, high) in (
            ("cable diameter", setup.cable_diameter_mm, CABLE_RANGE),
            ("overlap", setup.overlap_mm, OVERLAP_RANGE),
        ):
            if not low <= value <= high:
                found.append(f"the {label} must be between {low:g} and {high:g} mm")
        if setup.wrap_side not in WRAP_SIDES:
            found.append(f"the wrap side must be one of: {', '.join(WRAP_SIDES)}")
        if not found:
            geometry = cable_flag_geometry(setup)
            if geometry.face_mm < MIN_FACE_MM:
                found.append(
                    f"the label is too short for a {setup.cable_diameter_mm:g} mm cable: "
                    f"it must be at least {cable_flag_min_width(setup):.0f} mm wide"
                )
    return found


def design_problems(design: KindDesign, setup: Optional[LabelSetup] = None) -> List[str]:
    """What is wrong with a design, one sentence each (empty if it is fine). With the setup, an
    element outside the label is listed too."""
    found: List[str] = []
    if design.rotate % 360 not in ROTATIONS:
        found.append("the rotation of the design must be one of: 0, 90, 180, 270")
    for n, line in enumerate(design.lines, 1):
        if len(line) > 80:
            found.append(f"line {n} is longer than 80 characters")
        bad = unknown_placeholders(line)
        if bad:
            found.append(f"line {n}: unknown {', '.join('{' + b + '}' for b in bad)}")
    if not design.manual:
        if not design.lines:
            found.append("the design needs at least one line")
        elif not any("{id}" in line for line in design.lines):
            found.append("a line must show the code: {id}")
        if len(design.lines) > 12:
            found.append("at most 12 lines")
        return found
    elements = design.elements or []
    if len(elements) > MAX_ELEMENTS:
        found.append(f"at most {MAX_ELEMENTS} elements")
    if sum(1 for e in elements if e.type == "qr") > 1:
        found.append("only one QR code")
    if not any(e.type == "text" and "{id}" in e.text for e in elements):
        found.append("a text must show the code: {id}")
    for n, e in enumerate(elements, 1):
        if e.type not in ELEMENT_TYPES:
            found.append(f"element {n}: the type must be one of: {', '.join(ELEMENT_TYPES)}")
            continue
        if e.type in ("box", "line"):
            if not 0 < e.stroke <= 5:
                found.append(f"element {n}: the line width must be above 0 and at most 5 mm")
            if e.w < 0 or e.h < 0:
                found.append(f"element {n}: the width and the height cannot be negative")
            elif e.type == "box" and (e.w <= 0 or e.h <= 0):
                found.append(f"element {n}: a box needs a width and a height")
            elif e.type == "line" and e.w == 0 and e.h == 0:
                found.append(f"element {n}: a line needs a width or a height")
            continue
        if e.size <= 0:
            found.append(f"element {n}: the size must be above 0")
        if e.type == "text":
            if e.w <= 0:
                found.append(f"element {n}: the width must be above 0")
            if e.rotation % 360 not in ROTATIONS:
                found.append(f"element {n}: the rotation must be one of: 0, 90, 180, 270")
            if e.align not in ALIGNS:
                found.append(f"element {n}: the alignment must be one of: {', '.join(ALIGNS)}")
            if len(e.text) > 80:
                found.append(f"element {n}: the text is longer than 80 characters")
            bad = unknown_placeholders(e.text)
            if bad:
                found.append(f"element {n}: unknown {', '.join('{' + b + '}' for b in bad)}")
    return found


# ----- from automatic to manual --------------------------------------------------------------
def auto_elements(
    setup: LabelSetup,
    lines: Sequence[str],
    asset: Optional[Asset] = None,
    measure: Optional[Measure] = None,
) -> List[Element]:
    """The automatic layout of ``lines`` on a label of this size as elements: the QR code on the
    left (if it fits), the lines stacked at the right. With ``asset`` (a sample card) the elements
    are what the automatic layout really drew for it, sizes after shrinking included, so the manual
    label starts out the same; a line the card has nothing for, or that did not fit, is left out,
    as the automatic label left it out. Without a card the nominal sizes are used and only the
    lines that fit the height are kept. A starting point to move around."""
    m, h, w = setup.margin_mm, setup.height_mm, setup.width_mm
    elements: List[Element] = []
    id_size = min(h * 0.3, 7.0)
    other = max(MIN_FONT_MM, min(h * 0.17, 3.2))
    picture = None
    if asset is not None:
        spec = LabelSpec(
            "design", w, h, "single", qr=setup.qr, margin_mm=m, lines=tuple(lines),
            qr_auto=setup.qr_auto,
        )  # fmt: skip
        try:
            picture = build_drawing(spec, asset, "", measure)
        except RuntimeError:  # no ``segno`` to draw the QR code: use the nominal sizes
            picture = None
    if picture is None:
        text_left, text_width, y = m, w - 2 * m, m
        # the QR code follows the same rule as the automatic label, with the code of a typical card
        plan = (
            qr_plan(Asset("CBL-0001", "cable", "-"), w, h, m, setup.qr_auto) if setup.qr else None
        )
        if plan is not None and plan[0] == "above":
            side = plan[1]
            elements.append(Element("qr", x=round((w - side) / 2, 2), y=m, size=round(side, 2)))
            y = m + side + m
        elif plan is not None:
            side = plan[1]
            elements.append(Element("qr", x=m, y=(h - side) / 2, size=round(side, 2)))
            text_left, text_width = m + side + m, w - m - (m + side + m)
        for line in lines:
            is_id = line.strip() == "{id}"
            size = id_size if is_id else other
            if y + size > h - m + 1e-9 and elements:
                continue  # no room: the automatic layout would not print it either
            elements.append(
                Element("text", line, round(text_left, 2), round(y, 2),
                        round(max(text_width, 1), 2), round(size, 2), is_id)
            )  # fmt: skip
            y += size * 1.2
        return elements
    for item in picture.items:
        if isinstance(item, QR):
            quiet = item.module * QUIET_MODULES
            elements.append(
                Element("qr", x=round(item.x - quiet, 2), y=round(item.y - quiet, 2),
                        size=round(item.size + 2 * quiet, 2))
            )  # fmt: skip
    queue = [i for i in picture.items if isinstance(i, Text)]
    text_left = queue[0].x if queue else m  # all the lines start at the same place
    text_width = max(w - m - text_left, 1.0)
    for line in lines:
        is_id = line.strip() == "{id}"
        key = "id" if is_id else line
        if not fill_line(line, asset, "") or key in picture.dropped or not queue:
            continue
        item = queue.pop(0)
        elements.append(
            Element("text", line, round(text_left, 2), round(item.y - item.size, 2),
                    round(text_width, 2), round(item.size, 2), is_id)
        )  # fmt: skip
    return elements


# ----- laying out a label --------------------------------------------------------------------
def build_kind_drawing(
    setup: LabelSetup,
    design: KindDesign,
    asset: Asset,
    last_measurement: str = "",
    measure: Optional[Measure] = None,
) -> Drawing:
    """The label of ``asset`` with ``design`` on a label of ``setup``'s size."""
    if setup.layout == "cable_flag":
        return _cable_flag(setup, design, asset, last_measurement, measure)
    if design.manual and setup.layout != "flag":
        return _manual(setup, design, asset, last_measurement, measure)
    if design.rotate % 360 and setup.layout != "flag":
        # an automatic design turned: lay it out on a label turned the other way, then turn it
        sideways = design.rotate % 360 in (90, 270)
        width, height = (
            (setup.height_mm, setup.width_mm) if sideways else (setup.width_mm, setup.height_mm)
        )
        inner = build_kind_drawing(
            replace(setup, width_mm=width, height_mm=height),
            replace(design, rotate=0), asset, last_measurement, measure,
        )  # fmt: skip
        return rotate_drawing(inner, design.rotate)
    spec = LabelSpec(
        "design", setup.width_mm, setup.height_mm, setup.layout, qr=setup.qr,
        border=setup.border, margin_mm=setup.margin_mm, lines=tuple(design.lines),
        qr_auto=setup.qr_auto,
    )  # fmt: skip
    return build_drawing(spec, asset, last_measurement, measure)


def _cable_flag(
    setup: LabelSetup,
    design: KindDesign,
    asset: Asset,
    last: str,
    measure: Optional[Measure],
) -> Drawing:
    """The strip for a cable: blank wrap part, then two faces with the design either side of a
    dashed fold, and a dashed line where the wrap ends."""
    geometry = cable_flag_geometry(setup)
    d = Drawing(setup.width_mm, setup.height_mm)
    if geometry.face_mm < MIN_FACE_MM:
        d.warnings.append(
            f"the label is too short for a {setup.cable_diameter_mm:g} mm cable: it must be at "
            f"least {cable_flag_min_width(setup):.0f} mm wide"
        )
        return d
    face = build_kind_drawing(design_setup(setup), design, asset, last, measure)
    for x0, _x1 in geometry.faces:
        d.items.extend(face.translated(x0, 0.0))
    d.items.append(Line(geometry.fold_x, 0, geometry.fold_x, setup.height_mm, dashed=True))
    d.items.append(Line(geometry.base_x, 0, geometry.base_x, setup.height_mm, dashed=True))
    d.warnings += face.warnings
    d.dropped += face.dropped
    d.notes += face.notes
    return add_layout_warnings(d, measure)


def _manual(
    setup: LabelSetup,
    design: KindDesign,
    asset: Asset,
    last: str,
    measure: Optional[Measure],
) -> Drawing:
    d = Drawing(setup.width_mm, setup.height_mm)
    if setup.border:
        d.items.append(Box(0.2, 0.2, setup.width_mm - 0.4, setup.height_mm - 0.4))
    eps = 0.05
    for element in design.elements or []:
        x, y, w, h = element.box()
        outside = x < -eps or y < -eps or x + w > setup.width_mm + eps
        outside = outside or y + h > setup.height_mm + eps
        if element.type in ("box", "line"):
            if element.type == "box":
                shape: Any = Box(
                    element.x, element.y, element.w, element.h, element.stroke, element.dashed
                )
            else:
                x2, y2 = element.x + element.w, element.y + element.h
                shape = Line(element.x, element.y, x2, y2, element.dashed, element.stroke)
            d.items.append(shape)
            if outside:
                d.warnings.append(f"a {element.type} is outside the label")
            continue
        if element.type == "qr":
            if not setup.qr:
                continue
            matrix = qr_matrix(qr_text(asset.id))
            module = element.size / (len(matrix) + 2 * QUIET_MODULES)
            if setup.qr_auto and module < MIN_MODULE_MM:
                d.notes.append("the QR code was left out: it is too small to read")
                continue
            d.items.append(
                QR(element.x + module * QUIET_MODULES, element.y + module * QUIET_MODULES,
                   module, matrix)
            )  # fmt: skip
            if module < MIN_MODULE_MM:
                d.warnings.append(
                    f"the QR code is too small ({module:.2f} mm per module, at least "
                    f"{MIN_MODULE_MM} mm): make it bigger or leave it out"
                )
            if outside:
                d.warnings.append("the QR code is outside the label")
            continue
        text = fill_line(element.text, asset, last)
        if not text:
            continue
        size, shown = fit_text(
            text, element.w, element.size, min(MIN_FONT_MM, element.size), element.bold, measure
        )
        if shown != text:
            d.dropped.append(element.text)
            d.warnings.append(f"'{element.text}' was cut to fit its width")
        if outside:
            d.warnings.append(f"'{element.text}' is outside the label")
        along = {"left": 0.0, "middle": element.w / 2}.get(element.align, element.w)
        turn = element.rotation % 360
        if turn == 90:  # reads from the top down: the baseline is a vertical line
            px, py = element.x + 0.2 * size, element.y + along
        elif turn == 180:
            px, py = element.x + element.w - along, element.y + 0.2 * size
        elif turn == 270:
            px, py = element.x + size, element.y + element.w - along
        else:
            turn, px, py = 0, element.x + along, element.y + size
        anchor = {"left": "start", "middle": "middle"}.get(element.align, "end")
        d.items.append(Text(px, py, size, shown, element.bold, anchor, turn))
    return add_layout_warnings(d, measure)


# ----- guidance ------------------------------------------------------------------------------
@dataclass(frozen=True)
class Advice:
    """One thing the program tells the user about a label: ``key`` says what (the window has a text
    for each: ``qr_fits``, ``qr_left_out``, ``lines_dropped``, ``only_code``, ``text_small``,
    ``try_rotate``) and ``params`` fill it in."""

    key: str
    params: Mapping[str, Any]


def advise(
    setup: LabelSetup,
    design: KindDesign,
    asset: Asset,
    last_measurement: str = "",
    measure: Optional[Measure] = None,
) -> List[Advice]:
    """What the label of ``asset`` will and will not have, and what to change to get more: whether
    the QR code fits (and, if it was left out, the width and height a label needs for it), which
    lines did not fit, if only the code is left, if the text is very small, and whether turning an
    automatic design by 90 degrees would suit a tall narrow label."""
    if setup_problems(setup):
        return []
    drawing = build_kind_drawing(setup, design, asset, last_measurement, measure)
    face = design_setup(setup)
    found: List[Advice] = []
    if setup.qr:
        qr = next((i for i in drawing.items if isinstance(i, QR)), None)
        if qr is not None:
            found.append(Advice("qr_fits", {"side": round(qr.size, 1)}))
        else:
            need = qr_min_side(asset)
            m = setup.margin_mm
            # the smallest design that has it: the code beside the text, or above it
            beside = (3 * m + need + MIN_TEXT_MM, 2 * m + need)
            above = (2 * m + need, 3 * m + need + MIN_TEXT_HEIGHT_MM)
            params: Dict[str, Any] = {
                "face": round(face.width_mm, 1),
                "min_width": round(beside[0], 1),
                "min_height": round(beside[1], 1),
                "min_width_above": round(above[0], 1),
                "min_height_above": round(above[1], 1),
            }
            if setup.layout == "cable_flag":
                params["min_strip"] = round(
                    cable_flag_geometry(setup).wrap_mm + 2 * beside[0] + FLAG_GAP_MM, 1
                )
            found.append(Advice("qr_left_out", params))
    if not design.manual and drawing.dropped:
        names = ", ".join(dict.fromkeys(d.split(":")[-1] for d in drawing.dropped))
        found.append(Advice("lines_dropped", {"names": names}))
    sizes = [i.size for i in drawing.items if isinstance(i, Text)]
    shown = {i.text for i in drawing.items if isinstance(i, Text)}
    if len(shown) == 1 and len(design.lines) > 1:
        found.append(Advice("only_code", {}))
    if sizes and min(sizes) < 2.2:
        found.append(Advice("text_small", {"size": round(min(sizes), 1),
                                           "pt": round(min(sizes) / 0.3528)}))  # fmt: skip
    if (
        not design.manual
        and not design.rotate
        and setup.layout != "flag"
        and face.height_mm > 1.6 * face.width_mm
    ):
        found.append(Advice("try_rotate", {}))
    return found


# ----- sample cards for the preview ----------------------------------------------------------
def sample_asset(kind: str) -> Asset:
    """A card with plausible data of ``kind``, to show in the preview of a design."""
    samples: Dict[str, Dict[str, Any]] = {
        "cable": {"name": "RG316 SMA-SMA",
                  "attributes": {"connectors": "SMA - SMA", "length_m": 1.0}},
        "attenuator": {"name": "10 dB attenuator", "attributes": {
            "nominal_db": 10, "max_power_w": 2, "max_frequency": 6e9, "connectors": "SMA"}},
        "amplifier": {"name": "LNA 20 dB",
                      "attributes": {"nominal_gain_db": 20, "connectors": "SMA"}},
        "adapter": {"name": "SMA to N", "attributes": {"connectors": "SMA - N"}},
        "antenna": {"name": "Whip 868 MHz", "attributes": {
            "frequency_range": "863-870 MHz", "gain_dbi": 2.1}},
        "filter": {"name": "Band pass 868", "attributes": {
            "filter_type": "band pass", "frequency": 868e6}},
        "converter": {"name": "Buck 12 V to 5 V", "attributes": {
            "topology": "buck", "input_voltage": 12, "output_voltage": 5, "max_power_w": 15}},
    }  # fmt: skip
    data = samples.get(kind, {"name": "Device under test", "attributes": {}})
    return Asset(
        f"{kind[:3].upper()}-0042", kind, data["name"], "", serial="SN1234", owner="Lab",
        created="2026-11-24", attributes=dict(data["attributes"]),
    )  # fmt: skip


__all__ = [
    "ALIGNS", "Advice", "CableFlag", "DEFAULT_LINES", "STOCKS", "DesignError", "Element", "KINDS",
    "KindDesign", "LabelSetup", "ROTATIONS", "WRAP_SIDES", "advise", "auto_elements",
    "build_kind_drawing", "cable_flag_geometry", "cable_flag_min_width", "default_design",
    "design_problems", "design_setup", "sample_asset", "setup_problems",
]  # fmt: skip
