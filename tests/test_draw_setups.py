# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The pictures of the set-ups (scripts/draw_setups.py): one for every case of every measurement, up
to date, with no words and with nothing out of the page."""

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from ola import wiring
from ola.registry import default_registry

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import draw_setups  # noqa: E402

SVG = "{http://www.w3.org/2000/svg}"
# The labels, the same in every language: a new one must be too
LABELS = set(
    "VNA P1 P2 CAL OPEN SHORT DUT IN OUT A B d Z S11 S21 S12 S22 dB 1 2 ? ! V I VIN VOUT IIN GND"
    " AUX SHUNT R R1 R2 R3 CH1 CH2 CH3 CH4 FB + \u2212".split()
) | {"P2 MAX", "20 MHz"}


@pytest.fixture(scope="module")
def registry():
    return default_registry(user_dir="/nonexistent")


def listed(registry):
    """``{name of a picture: module}`` of the ``wiring.json`` files."""
    return {
        entry["file"]: info.id
        for info in registry.list()
        for entry in (wiring.load_wiring(info.path) or {}).get("images", [])
    }


def test_every_picture_that_a_module_asks_for_is_drawn(registry):
    drawn = {name: module for name, (module, *_rest) in draw_setups.SETUPS.items()}
    assert drawn == listed(registry)


def test_every_measurement_has_a_picture(registry):
    """Except the time log: what it connects depends on the file."""
    assert {info.id for info in registry.list()} - set(listed(registry).values()) == {"time_log"}


@pytest.mark.parametrize("name", draw_setups.SETUPS)
def test_the_picture_is_up_to_date(name):
    """python scripts/draw_setups.py writes it again; a drawing of the user is left alone."""
    path = draw_setups.path_of(name)
    assert path.is_file() and not wiring.is_placeholder(path)
    if draw_setups.is_ours(path):
        assert path.read_text(encoding="utf-8") == draw_setups.draw(name)


@pytest.mark.parametrize("name", draw_setups.SETUPS)
def test_the_picture_is_made_of_what_qt_draws_and_stays_in_the_page(name):
    root = ET.fromstring(draw_setups.draw(name))
    width, height = float(root.get("width")), float(root.get("height"))
    assert 1.5 < width / height < 3.0
    for mark in root:
        assert mark.tag in {SVG + tag for tag in ("rect", "circle", "path", "text")}
        if mark.tag == SVG + "path":
            points = [
                tuple(map(float, point.split(","))) for point in re.findall(r"[-\d.]+,[-\d.]+",
                                                                            mark.get("d"))
            ]  # fmt: skip
        elif mark.tag == SVG + "circle":
            x, y, r = (float(mark.get(key)) for key in ("cx", "cy", "r"))
            points = [(x - r, y - r), (x + r, y + r)]
        else:
            x, y = float(mark.get("x", 0)), float(mark.get("y", 0))
            points = [(x, y), (x + float(mark.get("width", 0)), y + float(mark.get("height", 0)))]
        for x, y in points:
            assert 0 <= x <= width and 0 <= y <= height, (mark.tag, x, y)


@pytest.mark.parametrize("name", draw_setups.SETUPS)
def test_the_picture_has_no_words(name):
    texts = {mark.text for mark in ET.fromstring(draw_setups.draw(name)).iter(SVG + "text")}
    assert texts and texts <= LABELS


def test_the_picture_follows_the_parameters(registry):
    """The condition of each picture: the parameters of the file choose it."""
    both = {"port1": {"asset_id": "C1"}, "port2": {"asset_id": "C2"}}
    first, second = {"port1": both["port1"]}, {"port2": both["port2"]}
    cases = [
        ("cable", {}, "cable_transmission"),
        ("cable", {"mode": "reflection"}, "cable_reflection_open"),
        ("cable", {"mode": "reflection", "termination": "short"}, "cable_reflection_short"),
        ("amplifier", {}, "amplifier"),
        ("amplifier", {"input_attenuation_db": 10}, "amplifier_with_attenuator"),
        *(
            (module, {"correction": correction}, name + ending)
            for module, name in (
                ("filter", "filter"),
                ("attenuator", "attenuator"),
                ("amplifier", "amplifier"),
                ("cable", "cable_transmission"),
            )
            for correction, ending in (
                (both, "_with_fixtures"),
                (first, "_with_fixture_port1"),
                (second, "_with_fixture_port2"),
            )
        ),
        (
            "cable",
            {"mode": "reflection", "correction": first},
            "cable_reflection_open_with_fixture",
        ),
        (
            "cable",
            {
                "mode": "reflection",
                "correction": {"cable": {"asset_id": "C1"}},
                "termination": "short",
            },
            "cable_reflection_short_with_fixture",
        ),
        *(
            (module, {"correction": {key: {"asset_id": "C1"}}}, f"{module}_with_cable")
            for module in ("antenna", "return_loss")
            for key in ("cable", "port1")
        ),
        ("bode", {}, "bode"),
        ("bode", {"loop": True}, "bode_loop"),
        ("ripple", {"conditions": {"currents_a": [1]}}, "ripple_with_load"),
        ("component", {}, "component_series"),
        ("component", {"method": "series"}, "component_series"),
        ("component", {"method": "shunt"}, "component_shunt"),
        ("component", {"method": "reflection"}, "component_reflection"),
        ("crystal", {}, "crystal"),
        ("sparameters", {}, "sparameters"),
        ("pulse_load", {}, "pulse_load"),
        ("resistive_efficiency", {}, "resistive_efficiency"),
    ]
    for module, params, name in cases:
        folder = registry.get(module).path
        diagram = wiring.diagram_for(wiring.load_wiring(folder), params, {}, "en", folder)
        assert diagram.image == draw_setups.path_of(name) and diagram.warnings == []
        assert diagram.steps, name
        for code in ("C1", "C2"):  # the steps and the diagram name what is in between
            asked = code in str(params)
            assert (code in " ".join(diagram.steps)) is asked, (name, code)
            assert (code in {node.title for node in diagram.nodes}) is asked, (name, code)
    assert {name for _module, _params, name in cases} >= {
        name for name in draw_setups.SETUPS if "with" in name or name.startswith("bode")
    }


def test_an_amplifier_with_an_attenuator_and_fixtures_shows_the_diagram(registry):
    """No picture has them all: better the diagram of the program than a wrong one."""
    folder = registry.get("amplifier").path
    params = {"input_attenuation_db": 10, "correction": {"port1": {"asset_id": "C1"}}}
    diagram = wiring.diagram_for(wiring.load_wiring(folder), params, {}, "en", folder)
    assert diagram.image is None and diagram.warnings == []
    assert [(link.source, link.target) for link in diagram.links] == [
        ("vna.p1", "att.in"),
        ("att.out", "fix1.a"),
        ("fix1.b", "dut.in"),
        ("vna.p2", "dut.out"),
    ]
    assert any("with the attenuator" in note for note in diagram.notes)


def test_a_loop_gain_is_not_connected_as_an_ordinary_circuit(registry):
    """The generator goes in series with the loop through a transformer, never on a node of it."""
    raw = wiring.load_wiring(registry.get("bode").path)
    plain, loop = (wiring.diagram_for(raw, params, {}) for params in ({}, {"loop": True}))
    assert ("gen.out", "dut.in") in {(link.source, link.target) for link in plain.links}
    assert [link.target for link in loop.links if link.source == "gen.out"] == ["inj.p"]
    assert "transformer" in " ".join(loop.steps) and "transformer" not in " ".join(plain.steps)
    assert not set(loop.steps) & set(plain.steps[:3])


def test_the_component_is_measured_from_its_pads():
    """The calibration planes are at the component, not at the connectors of the board."""
    for name in ("component_series", "component_shunt", "component_reflection", "crystal"):
        root = ET.fromstring(draw_setups.draw(name))
        planes = [
            float(re.search(r"M([\d.]+),", mark.get("d"))[1])
            for mark in root.iter(SVG + "path")
            if mark.get("stroke") == draw_setups.ORANGE and mark.get("stroke-dasharray")
        ]
        assert planes and all(700 < x < 900 for x in planes), (name, planes)


def test_a_component_is_connected_as_its_method_says(registry):
    raw = wiring.load_wiring(registry.get("component").path)
    links = {
        method: {(link.source, link.target) for link in wiring.diagram_for(raw, params, {}).links}
        for method, params in (("series", {}), ("shunt", {"method": "shunt"}),
                               ("reflection", {"method": "reflection"}))
    }  # fmt: skip
    assert links == {
        "series": {("vna.p1", "dut.a"), ("vna.p2", "dut.b")},
        "shunt": {("vna.p1", "dut.a"), ("vna.p2", "dut.a"), ("dut.s", "gnds.g")},
        "reflection": {("vna.p1", "dut.a"), ("dut.g", "gnd.g")},
    }


def test_the_script_never_overwrites_a_drawing_of_the_user(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(draw_setups, "MODULES", tmp_path)
    for module, *_rest in draw_setups.SETUPS.values():
        (tmp_path / module).mkdir(exist_ok=True)
    mine = tmp_path / "filter" / "filter.svg"
    mine.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    (tmp_path / "bode" / "bode.svg").write_text("<!-- OLA-PLACEHOLDER -->", encoding="utf-8")
    assert draw_setups.main(["--check"]) == 1 and "bode" in capsys.readouterr().out
    assert not (tmp_path / "tdr" / "tdr.svg").exists()  # --check writes nothing
    assert draw_setups.main(["--only", "bode"]) == 0
    assert (tmp_path / "bode" / "bode.svg").read_text("utf-8") == draw_setups.draw("bode")
    assert draw_setups.main([]) == 0 and draw_setups.main(["--check"]) == 0
    assert mine.read_text("utf-8") == "<svg xmlns='http://www.w3.org/2000/svg'/>"


def test_a_drawing_made_by_changing_one_of_these_is_the_users(tmp_path, monkeypatch):
    monkeypatch.setattr(draw_setups, "MODULES", tmp_path)
    for module, *_rest in draw_setups.SETUPS.values():
        (tmp_path / module).mkdir(exist_ok=True)
    draw_setups.main([])
    path = tmp_path / "filter" / "filter.svg"
    text = path.read_text("utf-8")
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    assert draw_setups.is_ours(path)  # the ends of the lines, as Git writes them on Windows
    changed = text.replace(">IN<", ">INPUT<")
    path.write_text(changed, encoding="utf-8")
    assert changed != text and not draw_setups.is_ours(path)
    draw_setups.main([])
    assert path.read_text("utf-8") == changed


def test_a_drawing_in_another_format_is_not_hidden_by_a_new_svg(tmp_path, monkeypatch):
    monkeypatch.setattr(draw_setups, "MODULES", tmp_path)
    for module, *_rest in draw_setups.SETUPS.values():
        (tmp_path / module).mkdir(exist_ok=True)
    (tmp_path / "filter" / "filter.png").write_bytes(b"png")
    assert draw_setups.main([]) == 0
    assert not (tmp_path / "filter" / "filter.svg").exists()
    assert (tmp_path / "filter" / "filter_with_fixtures.svg").exists()
