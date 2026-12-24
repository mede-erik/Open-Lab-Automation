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
WIKI = {f"wiki/{p}" for p in ola_docs.wiki_pages_on_site()}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def menu_entries():
    """The pages named in the menus of docs/index.md, in order."""
    entries = []
    for block in re.findall(r"```\{toctree\}\n(.*?)```", read(DOCS / "index.md"), re.S):
        for line in block.splitlines():
            if line.strip() and not line.startswith(":"):
                titled = re.search(r"<([^>]+)>$", line)
                entries.append(titled.group(1) if titled else line.strip())
    return entries


def test_every_page_is_in_one_menu():
    entries = menu_entries()
    assert len(entries) == len(set(entries)), "a page is in two menus of docs/index.md"
    assert set(entries) == (GUIDES - {"index"}) | WIKI | {"api/index"}


def test_every_module_is_in_the_api_reference():
    listed = re.findall(r"^   (ola\.[\w.]+)$", read(DOCS / "api" / "index.rst"), re.M)
    modules = {f"ola.{p.stem}" for p in (ROOT / "ola").glob("[!_]*.py")}
    modules |= {"ola.drivers"} | {
        f"ola.drivers.{p.stem}" for p in (ROOT / "ola" / "drivers").glob("[!_]*.py")
    }
    assert len(listed) == len(set(listed)), "a module is listed twice in docs/api/index.rst"
    assert set(listed) == modules


def test_the_wiki_pages_are_copies_or_pages_of_the_site():
    assert {"Installation", "Quick-Start", "Glossary"} <= ola_docs.wiki_pages_on_site()
    assert "Power-Measurements" not in ola_docs.wiki_pages_on_site()
    for page in ola_docs.wiki_pages():
        for source, _ in ola_docs.wiki_sections(page).values():
            assert (ROOT / source).is_file(), f"{page}.md copies {source}, which does not exist"


@pytest.mark.parametrize(
    "source, page",
    [(f"docs/{p}.md", f"{p}.md") for p in sorted(GUIDES | WIKI)]
    + [(source, page) for source, page in ola_docs.INCLUDED.items()],
    ids=lambda value: value,
)
def test_every_link_goes_to_a_page_or_to_a_file(source, page):
    """After the rewriting no link is left that only works on GitHub or in the wiki."""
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
            else:
                name = posixpath.splitext(path)[0]
                found = name in GUIDES | WIKI | {"api/index"}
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
    assert link("../ERROR_CODES.md") == "error-codes.md"
    assert link("../ola/limits.py") == "api/generated/ola.limits.rst"
    assert link("../ola/drivers/litevna.py") == "api/generated/ola.drivers.litevna.rst"
    assert link("../scripts/golden_check.py") == f"{github}/scripts/golden_check.py"
    assert link("../README.md#software-test-status") == "test-status.md"
    assert link("../README.md#contributing") == f"{github}/README.md#contributing"
    assert (
        link("../Instruments_LIB/TESTING.md") == f"{ola_docs.LIBRARY_GITHUB}/blob/main/TESTING.md"
    )
    assert link(f"{github}/docs/bode.md") == "bode.md"
    assert link("https://example.com/x.md") == "https://example.com/x.md"
    assert link("no-such-file.md") == "no-such-file.md"  # left to Sphinx, which warns
    # an included file: the link starts from the folder of the file, not of the page
    assert link("docs/project-status.md", "PLAN.md", "plan.md") == "project-status.md"
    # the wiki: a copy goes to the guide it copies, a page of its own to itself
    wiki = {"source": "docs/wiki/Tools.md", "page": "wiki/Tools.md"}
    assert link("Power-Measurements#time-log-tlg", **wiki) == "../time-log.md"
    assert link("Engine#connecting-the-instruments", **wiki) == (
        "../engine.md#connecting-the-instruments"
    )
    assert link("Quick-Start", **wiki) == "Quick-Start.md"
    assert link("Error-Codes", **wiki) == "../error-codes.md"
    assert link("Home", **wiki) == "../index.md"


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
