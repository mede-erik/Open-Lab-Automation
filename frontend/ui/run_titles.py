# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The names of a run in words: columns, tables, curves and axes, in the language of the program.

A run keeps the short names of the engine (``phase_margin_deg``), the same in every language: the
files, the CSV and the tolerances of a golden sample use them. The windows show a title, "Phase
margin (°)", and the short name in the tip."""

import re
from typing import Any, Callable, List, Tuple

from ola.run_view import format_si, is_number

UNITS = {
    "hz": "Hz", "db": "dB", "dbm": "dBm", "dbv": "dBV", "ns": "ns", "m": "m", "v": "V", "a": "A",
    "w": "W", "ohm": "\u03a9", "pct": "%", "deg": "\u00b0", "mv": "mV", "ms": "ms", "s": "s",
    "rad": "rad", "mohm": "m\u03a9", "khz": "kHz", "mhz": "MHz", "ghz": "GHz", "h": "H", "f": "F",
    "nh": "nH", "pf": "pF", "ppm": "ppm",
}  # fmt: skip
ACRONYMS = {"vswr": "VSWR", "vout": "Vout", "pout": "Pout"}  # same in every language
# Columns whose text is made by the program with these words in it (``868 MHz (series)``)
WORDS_IN = {
    "usable_bands": ("to",),
    "unstable_bands": ("to",),
    "resonances": ("series", "parallel"),
    "point_error": ("efficiency",),
}
SENTENCES = ("detail",)  # columns with a sentence of the engine: translated as its log is
FREQUENCY = re.compile(r"(\d+(?:\.\d+)?)([kmg]?hz)", re.IGNORECASE)

Translate = Callable[[str], str]  # gives the key back when it has no text (the catalog ``run``)


def _split(name: str) -> Tuple[List[str], str]:
    """``("gain", "flatness"), "dB"`` for ``gain_flatness_db``: the words and the unit."""
    words = name.split("_")
    if len(words) >= 3 and words[-2] == "per" and words[-1] in UNITS and words[-3] in UNITS:
        return words[:-3], f"{UNITS[words[-3]]}/{UNITS[words[-1]]}"
    if len(words) > 1 and words[-1] in UNITS:
        return words[:-1], UNITS[words[-1]]
    return words, ""


def _words(words: List[str], t: Translate) -> str:
    """The name made of ``words``: its own text (``run_name_<words>``), else word by word."""
    key = "run_name_" + "_".join(words)
    text = t(key)
    if text != key:
        return text
    parts = []
    for word in words:
        key = f"run_word_{word}"
        text = t(key)
        if text == key:  # no translation: as it is
            text = ACRONYMS.get(word) or (word.upper() if any(c.isdigit() for c in word) else word)
        parts.append(text)
    title = " ".join(parts)
    return title[:1].upper() + title[1:]


def column_title(name: str, t: Translate) -> str:
    """The title of a column of the results. ``t`` is the translation function of the catalog
    ``run``.

    A column with its own text (``run_col_<name>``) uses it; any other has a name without the unit
    (``run_name_<name>``: ``phase_margin`` for ``phase_margin_deg``) and its unit. A name with no
    text is built from its words (``run_word_<word>``); a word without a translation is shown as it
    is. A frequency in the name (``loss_433MHz_db``) goes after it: "Loss 433 MHz (dB)"."""
    key = f"run_col_{name}"
    text = t(key)
    if text != key:
        return text
    words, unit = _split(name)
    places = [m for m in map(FREQUENCY.fullmatch, words) if m] if len(words) > 1 else []
    title = _words([w for w in words if not (places and FREQUENCY.fullmatch(w))], t)
    for place in places:
        title += f" {place.group(1)} {UNITS[place.group(2).lower()]}"
    return f"{title} ({unit})" if unit else title


def value_text(name: str, value: Any, t: Translate) -> str:
    """A value of the column ``name``: a number with 6 significant digits (a frequency, in a
    column whose name ends in ``_hz``, with its unit: ``868 MHz``). A word that a measurement
    chooses from a list has its own text (``run_value_<name>_<word>``); any other is as it is."""
    if is_number(value):
        return format_si(float(value), "Hz") if name.endswith("_hz") else f"{value:.6g}"
    if value is None:
        return ""

    def word(found: str) -> str:
        key = f"run_value_{name}_" + found.lower().replace(" ", "_")
        text = t(key)
        return found if text == key else text

    if name in WORDS_IN:
        words = "|".join(WORDS_IN[name])
        return re.sub(rf"\b({words})\b", lambda found: word(found.group()), str(value))
    return word(str(value))


def table_title(name: str, t: Translate) -> str:
    """The name of a table for the user: its own text (``run_table_<name>``) or, for the source of
    a time log, the name that the user gave it."""
    key = f"run_table_{name}"
    text = t(key)
    return name if text == key else text


def trace_title(name: str, t: Translate) -> str:
    """The name of a curve: the title of a column (``loss_db``), with what the measurement adds
    to tell one curve from the others (``waveform @ 1 A``)."""
    stem, at, rest = name.partition(" @ ")
    return column_title(stem, t) + at + rest


def axis_title(label: str, t: Translate) -> str:
    """The label of an axis: the measurements write it in English (``Input power (dBm)``). One
    that is not in the catalog stays as it is."""
    found = re.fullmatch(r"(.*?)\s*\(([^()]*)\)", label)
    base, unit = found.groups() if found else (label, "")

    def lookup(text: str, by_word: bool = True) -> str:
        words = re.findall(r"[a-z0-9]+", text.lower())
        slug = "_".join(words).replace("as_measured", "raw")
        title = t(f"run_name_{slug}")
        if title != f"run_name_{slug}":
            return title
        known = [t(f"run_word_{w}") for w in words] if by_word else []
        if not known or any(k.startswith("run_word_") for k in known):
            return ""
        title = " ".join(known)
        return title[:1].upper() + title[1:]

    whole = lookup(label, by_word=False) if unit else ""  # K (stable above 1)
    if whole:
        return whole
    title = lookup(base) or base
    return f"{title} ({UNITS.get(unit, unit)})" if unit else title
