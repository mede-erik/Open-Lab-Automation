# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The documentation site (docs/conf.py), checked without Sphinx: menus, links and docstrings.

The site itself is built by the job *Documentation* of the CI, where every warning is an error.
"""

import importlib.util
import posixpath
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

_spec = importlib.util.spec_from_file_location("ola_docs", DOCS / "_ext" / "ola_docs.py")
ola_docs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ola_docs)

GUIDES = {p.relative_to(DOCS).with_suffix("").as_posix() for p in DOCS.glob("*.md")} | {
    p.relative_to(DOCS).with_suffix("").as_posix() for p in (DOCS / "proposals").glob("*.md")
}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def menu_entries(page="index"):
    """The pages named in the menus of a page, and in those of the pages it names, in order."""
    entries = []
    for block in re.findall(r"```\{toctree\}\n(.*?)```", read(DOCS / f"{page}.md"), re.S):
        for line in block.splitlines():
            if line.strip() and not line.startswith(":"):
                titled = re.search(r"<([^>]+)>$", line)
                name = titled.group(1) if titled else line.strip()
                entries.append(name)
                if (DOCS / f"{name}.md").is_file():
                    entries += menu_entries(name)
    return entries


def test_every_page_is_in_one_menu():
    entries = menu_entries()
    assert len(entries) == len(set(entries)), "a page is in two menus"
    assert set(entries) == (GUIDES - {"index"}) | {"api/index"}


def test_every_module_is_in_the_api_reference():
    listed = re.findall(r"^   (ola\.[\w.]+)$", read(DOCS / "api" / "index.rst"), re.M)
    modules = {f"ola.{p.stem}" for p in (ROOT / "ola").glob("[!_]*.py")}
    modules |= {"ola.drivers"} | {
        f"ola.drivers.{p.stem}" for p in (ROOT / "ola" / "drivers").glob("[!_]*.py")
    }
    assert len(listed) == len(set(listed)), "a module is listed twice in docs/api/index.rst"
    assert set(listed) == modules


@pytest.mark.parametrize(
    "source, page",
    [(f"docs/{p}.md", f"{p}.md") for p in sorted(GUIDES)]
    + [(source, page) for source, page in ola_docs.INCLUDED.items()],
    ids=lambda value: value,
)
def test_every_link_goes_to_a_page_or_to_a_file(source, page):
    """After the rewriting no link is left that only works on GitHub."""
    text = ola_docs.rewrite_links(read(ROOT / source), source, page)
    wrong = []

    def check(line):
        for target in re.findall(r"\]\(([^)\s]+)\)", re.sub(r"`+[^`]*`+", "", line)):
            if target.startswith("#") or re.match(r"^[a-z]+:", target):
                continue
            path = posixpath.normpath(posixpath.join(posixpath.dirname(page), target.split("#")[0]))
            generated = re.fullmatch(r"api/generated/(ola\.[\w.]+)\.rst", path)
            if generated:
                found = (ROOT / (generated.group(1).replace(".", "/") + ".py")).is_file()
            elif path.startswith(("images/", "../ola/modules/")):  # the pictures
                found = (DOCS / path).is_file()
            else:
                name = posixpath.splitext(path)[0]
                found = name in GUIDES | {"api/index"}
            if not found:
                wrong.append(target)
        return line

    ola_docs._outside_fences(text, check)
    assert wrong == []


def test_links_are_rewritten_for_the_site():
    def link(target, source="docs/filter.md", page="filter.md"):
        return ola_docs.resolve(target, source, page)

    github = ola_docs.GITHUB + "/blob/main"
    assert link("cable.md#the-file") == "cable.md#the-file"
    assert link("api/index.rst", "docs/index.md", "index.md") == "api/index.rst"
    assert link("../ERROR_CODES.md") == "error-codes.md"
    assert link("../ola/limits.py") == "api/generated/ola.limits.rst"
    assert link("../ola/drivers/litevna.py") == "api/generated/ola.drivers.litevna.rst"
    assert link("../scripts/golden_check.py") == f"{github}/scripts/golden_check.py"
    assert link("../README.md#software-test-status") == "test-status.md"
    assert link("../README.md#contributing") == f"{github}/README.md#contributing"
    assert (
        link("../Instruments_LIB/TESTING.md") == f"{ola_docs.LIBRARY_GITHUB}/blob/main/TESTING.md"
    )
    assert link("https://example.com/x.md") == "https://example.com/x.md"
    assert link("no-such-file.md") == "no-such-file.md"  # left to Sphinx, which warns
    # an included file: the link starts from the folder of the file, not of the page
    assert link("docs/project-status.md", "PLAN.md", "plan.md") == "project-status.md"


def test_the_edit_button_opens_the_file_the_page_is_written_in():
    assert ola_docs.written_in("api/generated/ola.runner") == "ola/runner.py"
    assert ola_docs.written_in("api/generated/ola.drivers") == "ola/drivers/__init__.py"
    assert ola_docs.written_in("error-codes") == "ERROR_CODES.md"
    assert ola_docs.written_in("test-status") == "README.md"
    assert ola_docs.written_in("filter") is None


def test_code_is_left_alone():
    text = "`[a](cable.md)` [`b`](../PLAN.md)\n```\n[c](../PLAN.md)\n```\n[d](../PLAN.md)"
    assert ola_docs.rewrite_links(text, "docs/filter.md", "filter.md") == (
        "`[a](cable.md)` [`b`](plan.md)\n```\n[c](../PLAN.md)\n```\n[d](plan.md)"
    )


def test_examples_in_docstrings_are_code_blocks():
    lines = ["The loss |S21|, see ``a|b``:", "", "    x = 1  # a | b", "", "    y = 2", "", "End."]
    assert ola_docs.literal_blocks(lines) == [
        "The loss \\|S21\\|, see ``a|b``:",
        "",
        "::",
        "",
        "    x = 1  # a | b",
        "",
        "    y = 2",
        "",
        "End.",
    ]
    bullets = ["* one", "", "  more of one", "* two"]
    assert ola_docs.literal_blocks(bullets) == bullets
    marked = ["Example::", "", "    x = 1"]
    assert ola_docs.literal_blocks(marked) == marked


def test_the_links_to_the_other_languages():
    links = {
        link["code"]: link for link in ola_docs.language_links("proposals/shared-archive", "it")
    }
    assert list(links) == list(ola_docs.LANGUAGES)
    assert links["en"]["url"] == "../../proposals/shared-archive.html"
    assert links["de"]["url"] == "../../de/proposals/shared-archive.html"
    assert [code for code, link in links.items() if link["current"]] == ["it"]
    english = {link["code"]: link["url"] for link in ola_docs.language_links("filter", "en")}
    assert english["en"] == "filter.html" and english["it"] == "it/filter.html"


def test_a_page_only_in_english_leads_to_the_list_of_the_modules_in_the_other_languages():
    """Sphinx makes the index of the modules and the source code only for the English site."""
    index = {link["code"]: link["url"] for link in ola_docs.language_links("py-modindex", "en")}
    assert index["en"] == "py-modindex.html" and index["it"] == "it/api/index.html"
    source = {link["code"]: link["url"] for link in ola_docs.language_links("_modules/ola/a", "en")}
    assert source["en"] == "../../_modules/ola/a.html"
    assert source["de"] == "../../de/api/index.html"
    assert (ROOT / "docs" / "api" / "index.rst").is_file()


@pytest.mark.parametrize(
    "message, there_is",
    [
        ("The file", True),
        ("`set_voltage(5)`", False),
        ("| 1.5 % |", False),
        ("[`a`](file.md)", False),
    ],
)
def test_what_there_is_to_translate(message, there_is):
    assert ola_docs.has_words(message) is there_is


def test_the_note_of_a_page_that_is_not_translated():
    known = {"One": "Uno", "Two": ""}
    note = ola_docs.translation_note
    assert note([("One", False), ("`code`", False)], known) == -1
    assert note([("Uno", False), ("Three", True)], known) == -1, "a picture is there translated"
    assert note([("One", False), ("Two", False)], known) == 1
    assert note([("Two", False)], known) == 0
