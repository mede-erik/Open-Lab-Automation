# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Sphinx extension of the documentation site: links, docstrings and languages of this repository.

The guides in ``docs/`` are written for whoever reads them on GitHub: a link to a file of the
repository is a relative path (``../ola/limits.py``). The site takes the same files as they are, and
this extension points those links to the right place when a page is read:

* a guide, or a file that a page of the site includes (``ERROR_CODES.md``): that page;
* a module of ``ola/``: its page of the API reference;
* any other file of the repository: the file on GitHub.

The docstrings of ``ola/`` are plain text, with the examples indented: ``literal_blocks`` makes
them code blocks for reStructuredText.

The site is built once for every language of ``LANGUAGES`` (``scripts/build_docs.py``): the pages
get the links to the same page in the other languages, and a note when they are not translated.

Nothing here imports Sphinx, so the tests of the functions run without it
(``tests/test_docs_site.py``).
"""

from __future__ import annotations

import posixpath
import re
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"

GITHUB = "https://github.com/mede-erik/Open-Lab-Automation"
LIBRARY_GITHUB = "https://github.com/mede-erik/Instruments_LIB"

# The languages of the site, those of the program. The first one is the language of docs/*.md and is
# at the root of the site; the others are in a folder with their code, from docs/locale/<code>/
LANGUAGES = {
    "en": "English",
    "it": "Italiano",
    "fr": "Français",
    "es": "Español",
    "de": "Deutsch",
}
# What a page says when it is not translated, or not all of it
NOTES = {
    "it": (
        "Questa pagina non è ancora tradotta: il testo è in inglese.",
        "Questa pagina non è ancora tradotta del tutto: alcune parti sono in inglese.",
    ),
    "fr": (
        "Cette page n’est pas encore traduite : le texte est en anglais.",
        "Cette page n’est pas encore entièrement traduite : certaines parties sont en anglais.",
    ),
    "es": (
        "Esta página todavía no está traducida: el texto está en inglés.",
        "Esta página todavía no está traducida del todo: algunas partes están en inglés.",
    ),
    "de": (
        "Diese Seite ist noch nicht übersetzt: Der Text ist auf Englisch.",
        "Diese Seite ist noch nicht ganz übersetzt: Einige Teile sind auf Englisch.",
    ),
}
# The API reference is written in the docstrings, in English: the other languages have the list of
# the modules, and pages that only send to the English ones
API_NOTES = {
    "it": "La descrizione di questo modulo è solo in inglese",
    "fr": "La description de ce module n’existe qu’en anglais",
    "es": "La descripción de este módulo está solo en inglés",
    "de": "Die Beschreibung dieses Moduls gibt es nur auf Englisch",
}

# File of the repository -> page of the site that includes it (paths from docs/)
INCLUDED = {"ERROR_CODES.md": "error-codes.md", "PLAN.md": "plan.md"}
# Section of a file -> page of the site that includes only that section
INCLUDED_SECTIONS = {("README.md", "software-test-status"): "test-status.md"}

_FENCE = re.compile(r"^\s*(```+|~~~+)")
_CODE_SPAN = re.compile(r"(`+[^`]*`+)")
_TARGET = re.compile(r"\]\(([^)\s]+)\)")


# ----- Markdown ----------------------------------------------------------------------------------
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


# ----- links -------------------------------------------------------------------------------------
def _with_anchor(path: str, anchor: str) -> str:
    return f"{path}#{anchor}" if anchor else path


def site_page(repo_path: str, anchor: str = "") -> Optional[str]:
    """The page (or the picture) of the site, from ``docs/``, for a file of the repository, or
    ``None``."""
    if (repo_path, anchor) in INCLUDED_SECTIONS:
        return INCLUDED_SECTIONS[repo_path, anchor]
    if repo_path in INCLUDED:
        return _with_anchor(INCLUDED[repo_path], anchor)
    parts = repo_path.split("/")
    if parts[0] == "ola" and repo_path.endswith(".py") and parts[1] != "modules":
        if not parts[-1].startswith("_"):
            return "api/generated/" + ".".join(parts)[: -len(".py")] + ".rst"
    if repo_path.startswith("docs/images/"):
        return "/".join(parts[1:])
    if repo_path.startswith("ola/modules/") and repo_path.endswith(".svg"):
        return f"../{repo_path}"  # the set-up of a measurement: the picture that the program shows
    if parts[0] == "docs" and repo_path.endswith((".md", ".rst")) and (ROOT / repo_path).is_file():
        return _with_anchor("/".join(parts[1:]), anchor)
    return None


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
    if target.startswith("#") or re.match(r"^[a-z][a-z+.-]*:", target):
        return target
    path, _, anchor = target.partition("#")
    repo_path = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
    found = site_page(repo_path, anchor)
    if found:
        return _relative(found, page)
    return github_url(repo_path, anchor) or target


def _relative(found: str, page: str) -> str:
    """A page of the site (from ``docs/``) as a link relative to ``page``."""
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


# ----- languages ---------------------------------------------------------------------------------
_LINK_TARGET = re.compile(r"\]\([^)]*\)")
_WORD = re.compile(r"[^\W\d_]{2}")


def has_words(message: str) -> bool:
    """If there is something to translate in a message: not only code, numbers and symbols."""
    text = _LINK_TARGET.sub("]", _CODE_SPAN.sub("", message))
    return bool(_WORD.search(text))


def only_in_english(page: str) -> bool:
    """If Sphinx makes a page only for the English site: the index of the Python modules and their
    source code come from the docstrings, which the other languages do not read (``api_stub``)."""
    return page == "py-modindex" or page.startswith("_modules/")


def language_links(page: str, current: str) -> List[Dict[str, object]]:
    """The same page (without extension) in every language, as links relative to it. A page that is
    only in English has the list of the modules in the others."""
    first = next(iter(LANGUAGES))
    root = "../" * (page.count("/") + (current != first))
    translated = "api/index" if only_in_english(page) else page
    return [
        {
            "code": code,
            "name": name,
            "current": code == current,
            "url": f"{root}{page if code == first else f'{code}/{translated}'}.html",
        }
        for code, name in LANGUAGES.items()
    ]


def translation_note(messages: Iterable[Tuple[str, bool]], known: Mapping[str, str]) -> int:
    """Which of the ``NOTES`` a page needs: 0 (nothing is translated), 1 (a part is), -1 (none).

    ``messages`` are the texts of the page, each with whether Sphinx found its translation;
    ``known`` is the catalog, where a text can be the same in the two languages. The text of a
    picture can be here already translated: it is translated with the paragraph it is in.
    """
    there = {text for pair in known.items() for text in pair if pair[1]}
    done = missing = 0
    for message, translated in messages:
        if translated or message in there:
            done += 1
        elif has_words(message):
            missing += 1
    return -1 if not missing else 1 if done else 0


def read_catalog(path: Path) -> Dict[str, str]:
    """The texts of a ``.po`` file with their translations (empty if there is no file)."""
    if not path.is_file():
        return {}
    from babel.messages.pofile import read_po

    with path.open("rb") as handle:
        return {m.id: m.string for m in read_po(handle) if m.id and not m.fuzzy}


def api_stub(page: str, language: str) -> str:
    """A page of the API reference (without extension) in a language that is not English."""
    module = page.rsplit("/", 1)[1]
    english = "../" * (page.count("/") + 1) + f"{page}.html"
    link = f'<a href="{english}" hreflang="en"><code>{module}</code></a>'
    return "\n".join([
        module, "=" * len(module), "",
        ".. raw:: html", "",
        f"   <p>{API_NOTES[language]}: {link}</p>",
        "",
    ])  # fmt: skip


def _note(app, pagename, doctree):
    """The note of a page that is not translated, as HTML."""
    language = app.config.language
    if language not in NOTES or doctree is None or pagename.startswith("api/generated/"):
        return ""
    catalog = read_catalog(DOCS / "locale" / language / "LC_MESSAGES" / f"{pagename}.po")
    messages = [
        (getattr(node, "rawsource", "") or node.astext(), node["translated"])
        for node in doctree.findall(lambda n: "translated" in getattr(n, "attributes", {}))
    ]
    which = translation_note(messages, catalog) if catalog else 0
    if which < 0:
        return ""
    return f'<div class="admonition not-translated"><p>{NOTES[language][which]}</p></div>\n'


# ----- Sphinx ------------------------------------------------------------------------------------
def _on_source_read(app, docname, content):
    path = Path(app.env.doc2path(docname))
    if path.suffix == ".md":
        page = path.relative_to(DOCS).as_posix()
        content[0] = rewrite_links(content[0], f"docs/{page}", page)
    elif docname.startswith("api/generated/") and app.config.language in API_NOTES:
        content[0] = api_stub(docname, app.config.language)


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
    if context.get("switcher"):  # built by scripts/build_docs.py: the other languages are there
        context["language_links"] = language_links(pagename, app.config.language)
        context["language_name"] = LANGUAGES[app.config.language]
    if "body" in context:
        context["body"] = _note(app, pagename, doctree) + context["body"]


def setup(app):
    """Entry point of the extension."""
    app.connect("source-read", _on_source_read)
    app.connect("include-read", _on_include_read)
    app.connect("autodoc-process-docstring", _on_docstring)
    app.connect("html-page-context", _on_page)
    return {"version": "1", "parallel_read_safe": True, "parallel_write_safe": True}
