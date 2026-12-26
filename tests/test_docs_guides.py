# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The guides of the measurements: all with the same sections, and the names of the settings are
those of the editor and of the file (``docs/documentation.md``)."""

import json
import re
from pathlib import Path

import pytest

from tests.test_docs_images import catalog

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
MODULES = sorted(p.parent.name for p in (ROOT / "ola" / "modules").glob("*/module.json"))
LANGUAGES = ["it", "fr", "es", "de"]
SECTIONS = [
    "What you need",
    "How to measure",
    "What you get",
    "If something is not right",
    "All the settings",
    "Special cases",
    "Technical details",
]
# an editor of its own: its texts, instead of the form of the module
TEXTS = {
    "efficiency": "efficiency",
    "resistive_efficiency": "efficiency",
    "time_log": "timelog",
}


def guide(module: str) -> str:
    """The text of the guide of a measurement."""
    return (DOCS / f"{module.replace('_', '-')}.md").read_text(encoding="utf-8")


def rows(module: str):
    """The rows of the table of the settings: the cell of the editor and that of the file."""
    table = guide(module).split("\n## All the settings\n")[1].split("\n## ")[0]
    found = re.findall(r"^\| (.+?) \| (.+?) \| .+ \|$", table, re.M)
    assert found[0] == ("In the editor", "In the file"), module
    return found[1:]


def names(cell: str):
    """The names in italics of a cell."""
    return re.findall(r"\*([^*]+)\*", cell)


def fields(module: str):
    """``{path: label}`` of the form of a module, the label in every language."""
    form = json.loads((ROOT / "ola/modules" / module / "form.json").read_text(encoding="utf-8"))
    return {f["path"]: f["label"] for section in form["sections"] for f in section["fields"]}


@pytest.mark.parametrize("module", MODULES)
def test_a_guide_has_the_sections_of_the_others(module):
    text = re.sub(r"^```.*?^```$", "", guide(module), flags=re.M | re.S)
    found = re.findall(r"^## (.+)$", text, re.M)
    extra = {"amplifier": ["Protect the amplifier and the VNA"]}.get(module, [])
    optional = [s for s in found if s not in extra]
    assert optional == [s for s in SECTIONS if s in optional], module
    assert set(SECTIONS) - set(found) <= {"Special cases"}, module


@pytest.mark.parametrize("module", MODULES)
def test_the_settings_are_those_of_the_editor(module):
    if module in TEXTS:
        path = ROOT / "frontend/lang/modules" / TEXTS[module] / "en.json"
        labels = set(json.loads(path.read_text(encoding="utf-8")).values())
        paths = None
    else:
        form = fields(module)
        labels, paths = {label["en"] for label in form.values()}, set(form)
    for editor, file in rows(module):
        assert names(editor), (module, editor)
        unknown = set(names(editor)) - labels
        assert not unknown, (module, unknown)
        if paths is None:
            continue
        for path in re.findall(r"`([^`]+)`", file):
            known = path in paths or any(p.startswith(path + ".") for p in paths)
            assert known, (module, path)


@pytest.mark.parametrize("module", sorted(set(MODULES) - set(TEXTS)))
def test_the_name_and_the_field_of_a_row_go_together(module):
    """Where a row has as many names as fields, each name is the label of its field."""
    form = fields(module)
    for editor, file in rows(module):
        labels, paths = names(editor), re.findall(r"`([^`]+)`", file)
        if len(labels) == len(paths) and all(path in form for path in paths):
            assert labels == [form[path]["en"] for path in paths], module


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("module", MODULES)
def test_the_translated_settings_are_those_of_the_editor(module, language):
    """The translated cell has the labels of the same fields in that language."""
    texts = catalog(DOCS / "locale" / language / "LC_MESSAGES" / f"{module.replace('_', '-')}.po")
    if module in TEXTS:
        folder = ROOT / "frontend/lang/modules" / TEXTS[module]
        english, translation = (
            json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
            for name in ("en", language)
        )
        pairs = [(text, translation[key]) for key, text in english.items()]
    else:
        pairs = [(label["en"], label[language]) for label in fields(module).values()]
    for editor, _file in rows(module):
        assert texts.get(editor), (module, editor)
        translated = names(texts[editor])
        assert len(translated) == len(names(editor)), (module, editor)
        for name, text in zip(names(editor), translated):
            assert (name, text) in pairs, (module, name, text)
