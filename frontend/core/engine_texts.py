# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The texts of the engine in the language of the program.

The engine (``ola/``) writes its errors, the log of a run and the results of its checks in English,
and the files of a run keep them so, whatever the language: they can be searched, compared and
sent to somebody else. The windows translate them when they show them, with ``engine_text``.

The catalogs are ``frontend/lang/modules/engine/<lang>.json``. The key is the English text itself,
with a number in braces for each value: ``"limit exceeded: {0}": "limite superato: {0}"``. A new
text of the engine needs its entry in every language (``tests/test_engine_texts.py`` finds the
texts without one). A key that starts with ``,``, ``:``, ``;`` or ``(`` is also recognised at the
end of another text.

The values are translated too, if they are texts of the engine (the reason inside an error); names,
numbers, addresses and what the operating system says are left as they are. The names between
quotes are never touched."""

import json
import os
import re
from functools import lru_cache
from typing import Any, Dict, List, NamedTuple, Optional, Pattern, Tuple

LANG_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lang", "modules"
)
ENGLISH = "en"
PLACEHOLDER = re.compile(r"\{(\w+)\}")
BULLET = re.compile(r"(?:[-●•] )?")
CODE = re.compile(r"(\[[A-Z]{2,5}-\d{3}\] )(.+)", re.DOTALL)
GPIB_CHECKS = "diag_"  # the texts of the check of an adapter, in the catalog of its window
HEAD = "head"  # what comes before a text recognised at the end of another one
MAX_DEPTH = 8
FEW_LETTERS = 7  # a text with no more fixed letters than these ("{0} to {1}") says little...
FEW_WORDS = 4  # ... and is recognised only around values this short (without the numbers)
WORD = re.compile(r"[A-Za-z]{2,}")
# "to" inside the name of a file is not a text ("/home/me/1 to 3.json", "'1 to 3.json'")
FILE_PATH = re.compile(r"'?[A-Za-z]:\\|\\\\|'?\.{0,2}/\w")


class Template(NamedTuple):
    """A text of the engine: how to recognise it and how to say it in another language."""

    weight: int  # how many characters are fixed: the most precise template is tried first
    piece: str  # the longest fixed part: a text without it is not looked at any further
    pattern: Pattern
    names: Tuple[str, ...]  # the placeholders, in the order of the groups of the pattern
    quoted: frozenset  # the placeholders between quotes: names, not to be translated
    short: bool  # recognised only around short values
    text: str  # in the other language


def _catalog(area: str, lang: str) -> Dict[str, str]:
    try:
        with open(os.path.join(LANG_ROOT, area, f"{lang}.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _template(english: str, text: str, ending: bool = False) -> Template:
    """``ending``: ``english`` is recognised at the end of a longer text."""
    parts = PLACEHOLDER.split(english)
    fixed, names = parts[0::2], parts[1::2]
    quoted = {n for i, n in enumerate(names) if fixed[i][-1:] == "'" == fixed[i + 1][:1]}
    letters = sum(c.isalpha() for piece in fixed for c in piece)
    pattern = "".join(
        re.escape(piece) if i % 2 == 0 else "(.*?)" for i, piece in enumerate(parts)
    )
    if ending:
        pattern, names, text = r"(.+?\s*)" + pattern, [HEAD, *names], f"{{{HEAD}}}{text}"
    return Template(
        sum(map(len, fixed)),
        max(fixed, key=len),
        re.compile(pattern, re.DOTALL),
        tuple(names),
        frozenset(quoted),
        letters <= FEW_LETTERS and ":" not in english,
        text,
    )


@lru_cache(maxsize=None)
def _templates(lang: str) -> Tuple[Template, ...]:
    """The templates of a language, the most precise first."""
    pairs = list(_catalog("engine", lang).items())
    english = _catalog("gpib", ENGLISH)
    gpib = _catalog("gpib", lang)
    pairs += [(english[k], gpib[k]) for k in english if k.startswith(GPIB_CHECKS) and k in gpib]
    found: List[Template] = []
    for key, text in pairs:
        found.append(_template(key, text))
        if key[0] in ",:;(":
            found.append(_template(key, text, ending=True))
    return tuple(sorted(found, key=lambda t: -t.weight))


def _known(text: str, lang: str, depth: int) -> Optional[str]:
    """The translation of a text that is one of the templates, None if it is not."""
    for template in _templates(lang):
        if template.piece not in text:
            continue
        match = template.pattern.fullmatch(text)
        if match is None:
            continue
        values = dict(zip(template.names, match.groups()))
        if template.short and any(
            len(WORD.findall(value)) > FEW_WORDS or FILE_PATH.match(value) or value.count("'") % 2
            for name, value in values.items()
            if name != HEAD
        ):
            continue
        for name, value in values.items():
            if name not in template.quoted:
                values[name] = _part(value, lang, depth + 1)
        return PLACEHOLDER.sub(lambda m: values[m.group(1)], template.text)
    return None


def _join(parts: List[str], mark: str, lang: str) -> str:
    return (f" {mark} " if lang == "fr" else f"{mark} ").join(parts)


def _part(text: str, lang: str, depth: int = 0) -> str:
    """``text`` (one line, or a value inside it) translated as far as it is known."""
    core = text.strip()
    if depth > MAX_DEPTH or not re.search(r"[A-Za-z]{2}", core):
        return text
    before, after = text[: len(text) - len(text.lstrip())], text[len(text.rstrip()) :]
    return before + _core(core, lang, depth) + after


def _core(text: str, lang: str, depth: int) -> str:
    listed = text.split("; ")
    if len(listed) > 1:  # a list of reasons, each one known
        done = [_known(item, lang, depth) for item in listed]
        if all(item is not None for item in done):
            return _join([str(item) for item in done], ";", lang)
    known = _known(text, lang, depth)
    if known is not None:
        return known
    coded = CODE.fullmatch(text)
    if coded:
        return coded.group(1) + _part(coded.group(2), lang, depth + 1)
    if len(listed) > 1:
        done = [_part(item, lang, depth + 1) for item in listed]
        return text if done == listed else _join([str(item) for item in done], ";", lang)
    head, colon, tail = text.partition(": ")
    if colon:  # (the field or the instrument, then what is wrong with it)
        done = [_part(head, lang, depth + 1), _part(tail, lang, depth + 1)]
        return text if done == [head, tail] else _join(done, ":", lang)
    return text


@lru_cache(maxsize=4096)
def _translated(text: str, lang: str) -> str:
    lines = []
    for line in text.split("\n"):
        start = len(line) - len(line.lstrip())
        start += len(BULLET.match(line[start:]).group(0))
        lines.append(line[:start] + _part(line[start:], lang))
    return "\n".join(lines)


def engine_text(text: Any, lang: str) -> str:
    """``text`` (a message of the engine, or an exception) in the language ``lang``: what is not a
    text of the engine is left as it is."""
    text = str(text)
    if lang == ENGLISH or not _templates(lang):
        return text
    return _translated(text, lang)
