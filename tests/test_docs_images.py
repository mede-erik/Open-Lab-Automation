# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The pictures and the translations of the documentation, checked without Sphinx and without Qt.

The diagrams are drawn by ``scripts/docs_diagrams.py`` and must be up to date with it; the pictures
of the program are taken by ``scripts/docs_windows.py`` and a machine cannot say if they are old.
"""

import ast
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
IMAGES = DOCS / "images"
sys.path[:0] = [str(ROOT / "scripts"), str(DOCS / "_ext")]

import docs_diagrams  # noqa: E402
import docs_windows  # noqa: E402
from ola_docs import LANGUAGES, NOTES  # noqa: E402

from ola.call_planner import plan_call  # noqa: E402
from ola.library import Library  # noqa: E402

OTHERS = list(LANGUAGES)[1:]
CATALOGS = sorted((DOCS / "locale").rglob("*.po"))
IMAGE = re.compile(r"!\[([^\]]*)\]\(images/([^)]+)\)")
LINK = re.compile(r"\]\(([^)\s]+)\)")
CODE = re.compile(r"(`+)(.+?)\1")
LIST = re.compile(r"\d+\. ")


def used():
    """``{picture: guides it is in}``."""
    pages = {}
    for guide in DOCS.glob("*.md"):
        for _text, name in IMAGE.findall(guide.read_text(encoding="utf-8")):
            pages.setdefault(name, []).append(guide.name)
    return pages


def catalog(path):
    """``{message: translation}`` of a ``.po`` file, written by ``scripts/docs_translations.py``."""
    texts = {"msgid": [], "msgstr": []}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("msg"):
            key, line = line.split(" ", 1)
            texts[key].append("")
        if line.startswith('"'):
            texts[key][-1] += ast.literal_eval(line)
    assert len(texts["msgid"]) == len(texts["msgstr"])
    return dict(zip(texts["msgid"][1:], texts["msgstr"][1:]))  # the first is the header


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_diagrams_are_up_to_date(language):
    """python scripts/docs_diagrams.py writes them again."""
    for name, svg in docs_diagrams.draw(language).items():
        assert (IMAGES / name).read_text(encoding="utf-8") == svg, name


def test_the_commands_of_the_picture_are_those_of_the_library():
    library = Library.load(str(ROOT / "Instruments_LIB" / "instruments_lib.json"))
    for _title, model, commands in docs_diagrams.CALLS:
        steps = plan_call(library, model, "set_voltage", {"channel_number": 1, "value": 5}).steps
        assert " ; ".join(step["text"] for step in steps if step.get("text")) == commands, model


def test_every_picture_is_used_and_is_there():
    pages = used()
    english = {
        path.name
        for path in IMAGES.iterdir()
        if path.suffix in (".svg", ".png") and path.stem.rsplit(".", 1)[-1] not in OTHERS
    }
    assert set(pages) == english


def test_every_picture_has_a_text():
    for guide in DOCS.glob("*.md"):
        for text, name in IMAGE.findall(guide.read_text(encoding="utf-8")):
            assert len(text) > 10, f"{guide.name}: {name}"


def test_the_pictures_of_the_program_are_those_of_the_script():
    names = {path.name.split(".", 1)[0] for path in IMAGES.glob("*.png")}
    assert names == set(docs_windows.WINDOWS)


@pytest.mark.parametrize("language", list(LANGUAGES))
def test_the_script_takes_the_windows_of_the_guides_of_a_language(language):
    end = "png" if language == "en" else f"{language}.png"
    there = {name for name in docs_windows.WINDOWS if (IMAGES / f"{name}.{end}").is_file()}
    assert set(docs_windows.wanted(language)) == there


def test_a_translated_page_has_its_pictures():
    """All of them in its language; an English one would be shown in their place."""
    pages = used()
    missing = []
    for path in CATALOGS:
        language, page = path.relative_to(DOCS / "locale").parts[0], f"{path.stem}.md"
        for name, guides in pages.items():
            stem, end = name.rsplit(".", 1)
            if page in guides and not (IMAGES / f"{stem}.{language}.{end}").is_file():
                missing.append(f"{stem}.{language}.{end}")
    assert not missing


def test_the_texts_of_the_diagrams_are_in_every_language():
    texts = json.loads((IMAGES / "texts.json").read_text(encoding="utf-8"))
    for text, translations in texts.items():
        assert list(translations) == OTHERS and all(translations.values()), text


def test_the_languages_are_those_of_the_program():
    assert set(LANGUAGES) == {path.stem for path in (ROOT / "frontend" / "lang").glob("*.json")}
    assert set(NOTES) == set(OTHERS)


@pytest.mark.parametrize("path", CATALOGS, ids=lambda p: str(p.relative_to(DOCS / "locale")))
def test_a_translation_keeps_the_code_and_the_links(path):
    language, _, *page = path.relative_to(DOCS / "locale").with_suffix(".md").parts
    assert language in OTHERS and DOCS.joinpath(*page).is_file()
    for message, text in catalog(path).items():
        if not text:
            continue
        for what in (LINK, CODE):
            assert Counter(what.findall(text)) == Counter(what.findall(message)), message
        assert text.count("**") == message.count("**"), message


@pytest.mark.parametrize("language", OTHERS)
def test_a_translated_title_does_not_begin_like_a_list(language):
    """Sphinx reads ``1. Title`` as a list and shows the title in English: it wants ``1\\. Title``."""
    paths = (DOCS / "locale" / language).rglob("*.po")
    texts = {path.stem: list(catalog(path).values()) for path in paths}
    wrong = [(page, text) for page, all_ in texts.items() for text in all_ if LIST.match(text)]
    assert not wrong
