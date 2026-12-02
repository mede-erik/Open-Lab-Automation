# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Labels as gLabels documents: the structure, the objects, the DTD of gLabels when it is installed
and, when the program itself is installed, a real print of the file."""

import os
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

from ola.assets import Asset
from ola.glabels import GlabelsError, part_name, render_glabels, render_glabels_templates
from ola.label_design import STOCKS
from ola.labels import PRESETS, QR, Box, Drawing, Line, Text, build_drawing, rotate_drawing

NS = "{http://glabels.org/xmlns/3.0/}"
DTD = "/usr/share/libglabels-3.0/dtd/glabels-3.0.dtd"
CARD = Asset("CBL-0042", "cable", "SMA 1m", "RG316 lead", {"connector_a": "SMA"}, serial="A1")


def objects(xml):
    root = ET.fromstring(xml)
    return root, list(root.find(NS + "Objects"))


def tag(element):
    return element.tag.replace(NS, "")


def mm(value):
    assert value.endswith("mm")
    return float(value[:-2])


def test_a_label_is_a_document_with_its_own_template():
    root, items = objects(render_glabels(build_drawing(PRESETS["50x25"], CARD)))
    assert tag(root) == "Glabels-document"
    template = root.find(NS + "Template")
    assert template.get("part") == part_name(50, 25) == "OLA-50x25"
    frame = template.find(NS + "Label-rectangle")
    assert (mm(frame.get("width")), mm(frame.get("height"))) == (50, 25)
    layout = frame.find(NS + "Layout")
    assert (layout.get("nx"), layout.get("ny")) == ("1", "1")
    kinds = {tag(i) for i in items}
    assert kinds == {"Object-text", "Object-box"}  # the QR code is made of boxes
    assert root.find(NS + "Objects").get("rotate") == "False"


def test_every_object_has_its_affine_matrix_or_gLabels_hides_it():
    drawing = Drawing(40, 20, [
        Text(2, 5, 3, "A"), Box(1, 1, 10, 5), Line(0, 10, 30, 10),
        QR(2, 10, 0.5, [[True, False], [False, True]]),
    ])  # fmt: skip
    _root, items = objects(render_glabels(drawing))
    assert len(items) == 5  # text, box, line and the two modules of the code
    for item in items:
        assert [item.get(f"a{n}") for n in range(6)] == ["1", "0", "0", "1", "0", "0"]


def test_a_text_keeps_its_size_weight_and_special_characters():
    drawing = Drawing(40, 20, [Text(2, 8, 4, "R&D <10> µF", bold=True), Text(1, 1, 3, "  ")])
    _root, items = objects(render_glabels(drawing))
    assert len(items) == 1  # an empty text is left out
    span = items[0].find(NS + "Span")
    assert span.text == "R&D <10> µF"
    assert span.get("font_weight") == "Bold"
    assert float(span.get("font_size")) == pytest.approx(4 * 72 / 25.4, abs=0.01)
    assert items[0].get("justify") == "Left" and items[0].get("valign") == "Top"


def test_the_anchor_sets_the_alignment_and_the_box_round_the_anchor():
    def box(anchor):
        drawing = Drawing(80, 20, [Text(40, 10, 4, "HELLO", anchor=anchor)])
        _r, items = objects(render_glabels(drawing))
        t = items[0]
        return t.get("justify"), mm(t.get("x")), mm(t.get("w"))

    start, middle, end = box("start"), box("middle"), box("end")
    assert (start[0], middle[0], end[0]) == ("Left", "Center", "Right")
    assert start[1] < 40 and end[1] + end[2] > 40 and end[1] < middle[1] < start[1] + start[2]
    assert middle[1] + middle[2] / 2 == pytest.approx(40, abs=0.01)  # centred on the anchor


@pytest.mark.parametrize("degrees", [90, 180, 270])
def test_a_turned_text_is_turned_by_the_matrix(degrees):
    _r, items = objects(render_glabels(Drawing(40, 40, [Text(20, 20, 4, "HI", rotation=degrees)])))
    a = [float(items[0].get(f"a{n}")) for n in range(4)]
    cos, sin = {90: (0, 1), 180: (-1, 0), 270: (0, -1)}[degrees]
    assert a == [cos, sin, -sin, cos]


def test_a_turned_drawing_has_the_size_of_the_template_swapped():
    drawing = rotate_drawing(build_drawing(PRESETS["50x25"], CARD), 90)
    root, _ = objects(render_glabels(drawing))
    frame = root.find(NS + "Template").find(NS + "Label-rectangle")
    assert (mm(frame.get("width")), mm(frame.get("height"))) == (25, 50)


def test_the_qr_code_is_one_box_per_run_of_dark_modules():
    matrix = [[True, True, False, True], [False, False, False, False], [True, False, True, True]]
    _r, items = objects(render_glabels(Drawing(10, 10, [QR(1, 2, 0.5, matrix)])))
    boxes = [(mm(i.get("x")), mm(i.get("y")), mm(i.get("w"))) for i in items]
    assert boxes == [(1, 2, 1), (2.5, 2, 0.5), (1, 3, 0.5), (2, 3, 1)]
    for item in items:
        assert item.get("fill_color") == "0x000000ff" and mm(item.get("line_width")) == 0


def test_lines_and_frames_carry_their_width():
    drawing = Drawing(
        30, 20, [Box(1, 1, 5, 5, stroke=0.5), Line(0, 10, 20, 12, stroke=0.3), Line(0, 0, 1, 1)]
    )
    _r, items = objects(render_glabels(drawing))
    assert mm(items[0].get("line_width")) == 0.5
    line = items[1]
    assert (mm(line.get("dx")), mm(line.get("dy")), mm(line.get("line_width"))) == (20, 2, 0.3)
    assert mm(items[2].get("line_width")) == 0.15  # the default of the SVG


def test_a_drawing_without_a_size_is_refused():
    with pytest.raises(GlabelsError):
        render_glabels(Drawing(0, 10))


def test_the_templates_file_has_one_label_per_size():
    xml = render_glabels_templates(STOCKS, [("this", 50.0, 25.0), ("odd", 33.0, 11.0)])
    root = ET.fromstring(xml)
    assert tag(root) == "Glabels-templates"
    parts = [t.get("part") for t in root.findall(NS + "Template")]
    assert parts == sorted(set(parts))  # no size twice (50 x 25 is a stock and the current one)
    assert {"OLA-50x80", "OLA-40x30", "OLA-62x29", "OLA-33x11"} <= set(parts)
    assert all(t.get("brand") == "Open Lab Automation" for t in root.findall(NS + "Template"))


@pytest.mark.skipif(
    not os.path.exists(DTD) or shutil.which("xmllint") is None, reason="gLabels DTD not installed"
)
@pytest.mark.parametrize("name", ["50x25", "40x20", "flag 60x15"])
def test_the_documents_are_valid_for_the_dtd_of_glabels(tmp_path, name):
    files = {
        "label.glabels": render_glabels(build_drawing(PRESETS[name], CARD)),
        "turned.glabels": render_glabels(
            rotate_drawing(build_drawing(PRESETS[name], CARD), 270)
        ),
        "ola.template": render_glabels_templates(STOCKS),
    }
    for file_name, text in files.items():
        path = tmp_path / file_name
        path.write_text(text, encoding="utf-8")
        result = subprocess.run(
            ["xmllint", "--noout", "--dtdvalid", DTD, str(path)], capture_output=True, text=True
        )
        assert result.returncode == 0, result.stderr


@pytest.mark.skipif(
    shutil.which("glabels-3-batch") is None or shutil.which("pdftoppm") is None,
    reason="gLabels is not installed",
)
def test_glabels_prints_the_label(tmp_path):
    """The real program reads the file and draws every object (a missing matrix hid them all)."""
    from PIL import Image

    path = tmp_path / "label.glabels"
    path.write_text(render_glabels(build_drawing(PRESETS["50x25"], CARD)), encoding="utf-8")
    subprocess.run(["glabels-3-batch", "-o", str(tmp_path / "out.pdf"), str(path)], check=True,
                   capture_output=True)  # fmt: skip
    pdf, prefix = str(tmp_path / "out.pdf"), str(tmp_path / "p")
    subprocess.run(["pdftoppm", "-r", "100", "-png", pdf, prefix], check=True)
    image = Image.open(next(tmp_path.glob("p*.png"))).convert("L")
    dark = sum(1 for v in image.tobytes() if v < 128)
    assert dark > 500  # the QR code and the texts are there
