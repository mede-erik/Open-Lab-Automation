#!/usr/bin/env python3
# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Keep the translations of the documentation, ``docs/locale/<language>/LC_MESSAGES/<page>.po``.

The guides are written in English. Sphinx cuts every page in messages (a paragraph, a title, the
cell of a table) and in the site of another language puts the translation of each one, or the
English text if there is none: a page can be translated a bit at a time, and a paragraph changed in
English is shown in English until it is translated again.

    python scripts/docs_translations.py                      # how much of each page is translated
    python scripts/docs_translations.py --add it efficiency  # a new page: its file, to fill in
    python scripts/docs_translations.py --update             # after a change of the English pages

``--update`` rewrites the files with the messages of today: the translations of those that have not
changed are kept, the new ones are empty, the old ones are removed (``git diff`` shows them). It
needs ``docs/requirements.txt``.
"""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
sys.path.insert(0, str(DOCS / "_ext"))

from ola_docs import LANGUAGES, has_words, read_catalog  # noqa: E402  (docs/_ext)

PICTURE = re.compile(r"!\[([^\]]*)\](\([^)]*\))")  # a paragraph that is only a picture
HEADER = 'msgid ""\nmsgstr "Content-Type: text/plain; charset=UTF-8\\n"\n'


def po_path(language: str, page: str) -> Path:
    """The file with the translation of a page (without extension)."""
    return DOCS / "locale" / language / "LC_MESSAGES" / f"{page}.po"


def english(folder: Path) -> Dict[str, List[str]]:
    """The messages to translate of every page, in their order. ``folder``: a temporary one."""
    done = subprocess.run(
        [sys.executable, "-m", "sphinx", "-q", "-b", "gettext", "-j", "auto", "-d",
         str(folder / "doctrees"), str(DOCS), str(folder / "pot")],
        cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)  # fmt: skip
    if done.returncode:
        raise SystemExit(done.stdout)
    pages = {}
    for path in sorted((folder / "pot").rglob("*.pot")):
        page = path.relative_to(folder / "pot").with_suffix("").as_posix()
        if not page.startswith("api/") and page != "sphinx":
            pages[page] = [message for message in read_catalog(path) if has_words(message)]
    return pages


def filled(messages: List[str], known: Dict[str, str]) -> Dict[str, str]:
    """The messages with the translations that there are. A picture is a message (``![text](file)``)
    and its text is another one: the first is made from the second."""
    out = {}
    for message in messages:
        picture = PICTURE.fullmatch(message)
        text = known.get(picture[1], "") if picture else ""
        out[message] = f"![{text}]{picture[2]}" if text else known.get(message, "")
    return out


def write(path: Path, title: str, messages: Dict[str, str]) -> bool:
    """Write a ``.po`` file, always in the same way; True if it has changed."""
    from babel.messages.pofile import normalize

    parts = [f"# {title}\n{HEADER}"]
    for message, text in messages.items():
        parts.append(
            f"msgid {normalize(message, width=100)}\nmsgstr {normalize(text, width=100)}\n"
        )
    content = "\n".join(parts)
    if path.is_file() and path.read_text(encoding="utf-8") == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def update(pages: Dict[str, List[str]], add: Dict[str, List[str]]) -> int:
    """Bring the files up to date; ``add`` are the new pages of each language."""
    changed = 0
    for language in list(LANGUAGES)[1:]:
        folder = po_path(language, "x").parent
        there = [p.relative_to(folder).with_suffix("").as_posix() for p in folder.rglob("*.po")]
        for page in sorted({*there, *add.get(language, [])}):
            path = po_path(language, page)
            if page not in pages:
                print(f"{path.relative_to(ROOT)}: there is no such page any more, remove it")
                continue
            title = f"{LANGUAGES[language]}: docs/{page}.md"
            changed += write(path, title, filled(pages[page], read_catalog(path)))
    return changed


def status(pages: Dict[str, List[str]]) -> None:
    """Print how much of each page is translated."""
    languages = list(LANGUAGES)[1:]
    print(f"{'page':34}" + "".join(f"{language:>6}" for language in languages))
    for page, messages in pages.items():
        cells = []
        for language in languages:
            known = read_catalog(po_path(language, page))
            done = sum(bool(known.get(message)) for message in messages)
            cells.append(f"{done / max(len(messages), 1):6.0%}" if known else f"{'-':>6}")
        print(f"{page:34}" + "".join(cells))


def main(argv=None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--update", action="store_true", help="rewrite the files of the pages")
    parser.add_argument("--add", nargs="+", metavar=("LANGUAGE", "PAGE"), help="new pages")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as folder:
        pages = english(Path(folder))
    add = {args.add[0]: args.add[1:]} if args.add else {}
    if unknown := set(add) - set(list(LANGUAGES)[1:]) | {p for a in add.values() for p in a} - set(
        pages
    ):
        parser.error(f"unknown: {', '.join(sorted(unknown))}")
    if args.update or add:
        print(f"{update(pages, add)} files changed")
    status(pages)
    return 0


if __name__ == "__main__":
    sys.exit(main())
