# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Sphinx extension of the documentation site: links and docstrings of this repository.

The guides in ``docs/`` are written for whoever reads them on GitHub: a link to a file of the
repository is a relative path (``../ola/limits.py``), a link of a wiki page is the name of the page
(``Power-Measurements#time-log-tlg``). The site takes the same files as they are, and this
extension points those links to the right place when a page is read:

* a guide, or a file that a page of the site includes (``ERROR_CODES.md``): that page;
* a module of ``ola/``: its page of the API reference;
* any other file of the repository: the file on GitHub;
* a page of the wiki: the page itself when only the wiki has it, otherwise the guide it copies.

The docstrings of ``ola/`` are plain text, with the examples indented: ``literal_blocks`` makes
them code blocks for reStructuredText.

Nothing here imports Sphinx, so the tests of the functions run without it
(``tests/test_docs_site.py``).
"""

from __future__ import annotations

import posixpath
import re
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
WIKI = DOCS / "wiki"

GITHUB = "https://github.com/mede-erik/Open-Lab-Automation"
LIBRARY_GITHUB = "https://github.com/mede-erik/Instruments_LIB"

# File of the repository -> page of the site that includes it (paths from docs/)
INCLUDED = {"ERROR_CODES.md": "error-codes.md", "PLAN.md": "plan.md"}
# Section of a file -> page of the site that includes only that section
INCLUDED_SECTIONS = {("README.md", "software-test-status"): "test-status.md"}
# Wiki pages that are neither a copy of a guide nor a page of the site
WIKI_REPLACED = {"Home": "index.md", "Software-Test-Status": "test-status.md"}
# A link to the whole of these wiki pages goes to the overview, not to the first guide they join
WIKI_OVERVIEW = {
    "Power-Measurements": "wiki/Measurements.md#power",
    "RF-Measurements": "wiki/Measurements.md#rf-with-a-vector-network-analyzer",
}

_FENCE = re.compile(r"^\s*(```+|~~~+)")
_CODE_SPAN = re.compile(r"(`+[^`]*`+)")
_TARGET = re.compile(r"\]\(([^)\s]+)\)")
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
_WIKI_SOURCE = re.compile(r"^\*Source in the repository: \[`([^`]+)`\]")


# ----- Markdown ----------------------------------------------------------------------------------
def slug(heading: str) -> str:
    """The anchor GitHub (and MyST) gives to a heading."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def _outside_fences(text: str, change: Callable[[str], str]) -> str:
    """Apply ``change`` to every line of ``text`` that is not in a fenced code block."""
    out, fence = [], None
    for line in text.split("\n"):
        mark = _FENCE.match(line)
        if fence is None and mark:
            fence = mark.group(1)
        elif fence is not None:
            if mark and mark.group(1).startswith(fence):
                fence = None
        else:
            line = change(line)
        out.append(line)
    return "\n".join(out)


# ----- the wiki ----------------------------------------------------------------------------------
@lru_cache(maxsize=None)
def wiki_sections(page: str) -> Dict[str, Tuple[str, str]]:
    """Anchor of a wiki page that copies guides -> (file of the repository, anchor in the file).

    The key ``""`` is the page itself: the first guide it copies. A page that exists only in the
    wiki has no line *Source in the repository*, and gives an empty dictionary.
    """
    sections: Dict[str, Tuple[str, str]] = {}
    source, title = None, None

    def visit(line: str) -> str:
        nonlocal source, title
        heading, copied = _HEADING.match(line), _WIKI_SOURCE.match(line)
        if heading and len(heading.group(1)) == 2:
            source, title = None, slug(heading.group(2))
        elif heading and source:
            anchor = slug(heading.group(2))
            sections.setdefault(anchor, (source, anchor))
        elif copied and title is not None:
            source = copied.group(1)
            sections[title] = (source, "")
            sections.setdefault("", (source, ""))
        return line

    path = WIKI / f"{page}.md"
    if path.is_file():
        _outside_fences(path.read_text(encoding="utf-8"), visit)
    return sections


def wiki_pages() -> List[str]:
    """Names of the pages of the wiki."""
    return sorted(p.stem for p in WIKI.glob("*.md") if not p.name.startswith("_"))


def wiki_pages_on_site() -> Set[str]:
    """The pages that only the wiki has: the site shows them, and leaves the copies out."""
    return {p for p in wiki_pages() if p not in WIKI_REPLACED and not wiki_sections(p)}


# ----- links -------------------------------------------------------------------------------------
def _with_anchor(path: str, anchor: str) -> str:
    return f"{path}#{anchor}" if anchor else path


def site_page(repo_path: str, anchor: str = "") -> Optional[str]:
    """The page of the site (from ``docs/``) that shows a file of the repository, or ``None``."""
    if (repo_path, anchor) in INCLUDED_SECTIONS:
        return INCLUDED_SECTIONS[repo_path, anchor]
    if repo_path in INCLUDED:
        return _with_anchor(INCLUDED[repo_path], anchor)
    parts = repo_path.split("/")
    if parts[0] == "ola" and repo_path.endswith(".py") and parts[1] != "modules":
        if not parts[-1].startswith("_"):
            return "api/generated/" + ".".join(parts)[: -len(".py")] + ".rst"
    if parts[0] == "docs" and repo_path.endswith(".md") and (ROOT / repo_path).is_file():
        if parts[1] == "wiki":
            return _wiki_target(parts[-1][: -len(".md")], anchor)
        return _with_anchor("/".join(parts[1:]), anchor)
    return None


def _wiki_target(page: str, anchor: str) -> Optional[str]:
    """Where a link to a page of the wiki goes on the site, or ``None`` if there is no such page."""
    if page in WIKI_REPLACED:
        return WIKI_REPLACED[page]
    if not anchor and page in WIKI_OVERVIEW:
        return WIKI_OVERVIEW[page]
    sections = wiki_sections(page)
    if anchor in sections:
        return site_page(*sections[anchor])
    if sections or not (WIKI / f"{page}.md").is_file():
        return None
    return _with_anchor(f"wiki/{page}.md", anchor)


def written_in(page: str) -> Optional[str]:
    """The file of the repository a page (without extension) is written in, if it is another one.

    ``None`` for a page that is its own source.
    """
    for source, included in [*INCLUDED.items(), *INCLUDED_SECTIONS.items()]:
        if included == f"{page}.md":
            return source if isinstance(source, str) else source[0]
    if page.startswith("api/generated/"):
        module = page.rsplit("/", 1)[1].replace(".", "/")
        return f"{module}/__init__.py" if (ROOT / module).is_dir() else f"{module}.py"
    return None


def github_url(repo_path: str, anchor: str = "") -> Optional[str]:
    """The address on GitHub of a file or folder of the repository, or ``None`` if it is not there.

    ``Instruments_LIB/`` is a submodule: its files are looked for in its own repository, whether
    or not the submodule has been downloaded.
    """
    head, _, rest = repo_path.partition("/")
    if head == "Instruments_LIB":
        return _with_anchor(
            f"{LIBRARY_GITHUB}/blob/main/{rest}" if rest else LIBRARY_GITHUB, anchor
        )
    path = ROOT / repo_path
    if not path.exists():
        return None
    kind = "tree" if path.is_dir() else "blob"
    return _with_anchor(f"{GITHUB}/{kind}/main/{repo_path}", anchor)


def resolve(target: str, source: str, page: str) -> str:
    """The target of a link of the site.

    ``source`` is the file that holds the link, from the root of the repository; ``page`` is the
    page that shows it, from ``docs/`` (they differ when the page includes the file). A target
    that is not known is returned as it is: Sphinx then warns about it.
    """
    if target.startswith(f"{GITHUB}/blob/main/"):
        path, _, anchor = target[len(f"{GITHUB}/blob/main/") :].partition("#")
        found = site_page(path, anchor)
        return _relative(found, page) if found else target
    if target.startswith("#") or re.match(r"^[a-z][a-z+.-]*:", target):
        return target
    path, _, anchor = target.partition("#")
    if source.startswith("docs/wiki/") and "/" not in path and "." not in path:
        found = _wiki_target(path, anchor)
        return _relative(found, page) if found else target
    repo_path = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
    found = site_page(repo_path, anchor)
    if found:
        return _relative(found, page)
    return github_url(repo_path, anchor) or target


def _relative(found: str, page: str) -> str:
    """A page of the site (from ``docs/``) as a link relative to ``page``."""
    if re.match(r"^[a-z]+:", found):
        return found
    path, _, anchor = found.partition("#")
    if path == page and anchor:
        return f"#{anchor}"
    return _with_anchor(posixpath.relpath(path, posixpath.dirname(page) or "."), anchor)


def rewrite_links(text: str, source: str, page: str) -> str:
    """``text`` with every link outside the code pointing to its place on the site."""

    def change(line: str) -> str:
        parts = _CODE_SPAN.split(line)
        for i in range(0, len(parts), 2):  # the odd ones are code spans
            parts[i] = _TARGET.sub(lambda m: f"]({resolve(m.group(1), source, page)})", parts[i])
        return "".join(parts)

    return _outside_fences(text, change)


# ----- docstrings --------------------------------------------------------------------------------
_LIST_ITEM = re.compile(r"^\s*([*+-]|\d+[.)])\s")


def literal_blocks(lines: List[str]) -> List[str]:
    """The lines of a plain-text docstring as reStructuredText.

    An indented block after an empty line is an example or a table: it becomes a literal block
    (unless it continues an item of a list). ``|x|`` is a modulus, not a substitution.
    """
    out: List[str] = []
    previous = ""  # the last line of text that is not in a block
    block = False
    for i, line in enumerate(lines):
        indented = line[:1] in (" ", "\t")
        if not line.strip():
            out.append(line)
            continue
        if not indented:
            block = False
        elif not block and (i == 0 or not lines[i - 1].strip()):
            starts = not _LIST_ITEM.match(previous) and not previous.startswith((" ", ".. "))
            if starts:
                if not previous.endswith("::"):
                    out += ["::", ""]
                block = True
        if not block:
            previous = line
            parts = _CODE_SPAN.split(line)
            parts[::2] = [p.replace("|", "\\|") for p in parts[::2]]
            line = "".join(parts)
        out.append(line)
    return out


# ----- Sphinx ------------------------------------------------------------------------------------
def _on_source_read(app, docname, content):
    path = Path(app.env.doc2path(docname))
    if path.suffix == ".md":
        page = path.relative_to(DOCS).as_posix()
        content[0] = rewrite_links(content[0], f"docs/{page}", page)


def _on_include_read(app, relative_path, parent_docname, content):
    # The pages that include a file (INCLUDED, INCLUDED_SECTIONS) are all directly in docs/
    source = (DOCS / relative_path).resolve().relative_to(ROOT).as_posix()
    if source.endswith(".md"):
        content[0] = rewrite_links(content[0], source, f"{parent_docname}.md")


def _on_docstring(app, what, name, obj, options, lines):
    lines[:] = literal_blocks(lines)


def _on_page(app, pagename, templatename, context, doctree):
    # The buttons "view" and "edit" of the theme: the file to change, not the page that shows it
    source = written_in(pagename)
    if source:
        context["theme_source_view_link"] = f"{GITHUB}/blob/main/{source}"
        context["theme_source_edit_link"] = f"{GITHUB}/edit/main/{source}"


def setup(app):
    """Entry point of the extension."""
    app.connect("source-read", _on_source_read)
    app.connect("include-read", _on_include_read)
    app.connect("autodoc-process-docstring", _on_docstring)
    app.connect("html-page-context", _on_page)
    return {"version": "1", "parallel_read_safe": True, "parallel_write_safe": True}
