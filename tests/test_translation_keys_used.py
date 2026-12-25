# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Every text the GUI asks the translator for must exist in a catalog, and the strings of the
Italian catalogs must not be left in English by mistake, nor a text of one language in the catalog
of another."""

import ast
import glob
import itertools
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANG = os.path.join(ROOT, "frontend", "lang")


def _catalogs():
    """``{name: {lang: {key: text}}}`` for the application catalog and each module catalog."""
    out = {}
    for folder in [LANG] + sorted(glob.glob(os.path.join(LANG, "modules", "*"))):
        name = "app" if folder == LANG else os.path.basename(folder)
        out[name] = {}
        for path in glob.glob(os.path.join(folder, "*.json")):
            with open(path, encoding="utf-8") as f:
                out[name][os.path.basename(path)[:-5]] = json.load(f)
    return out


def test_module_catalogs_have_the_same_keys_in_every_language():
    for name, langs in _catalogs().items():
        reference = set(langs["en"])
        for lang, data in langs.items():
            assert set(data) == reference, f"{name}/{lang}"


def test_every_literal_key_given_to_t_exists_in_a_catalog():
    known = set()
    for langs in _catalogs().values():
        known |= set(langs["en"])
    missing = []
    for path in glob.glob(os.path.join(ROOT, "frontend", "**", "*.py"), recursive=True):
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "t"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and node.args[0].value not in known
            ):
                where = f"{os.path.relpath(path, ROOT)}:{node.lineno}"
                missing.append(f"{where} {node.args[0].value}")
    assert not missing, missing


# Words that are the same in Italian (technical terms, units, abbreviations).
SAME_IN_ITALIAN = {
    "Datalogger", "Ethernet/LXI", "GPIB", "Timer", "Slot", "Stop", "Timeout (ms)", "Offset (V)",
    "Offset", "Sweep", "Auto", "Auto (>10 GΩ)", "Antenna", "Formula", "Console", "File",
    "Benchmark", "Host", "pyvisa-py (Linux, linux-gpib)", "IVI (Keysight / NI)",
    "Interface Clear (IFC)", "(offset {0})",
}


def test_italian_catalogs_do_not_keep_english_texts():
    stale = []
    for name, langs in _catalogs().items():
        for key, text in langs["en"].items():
            letters = re.sub(r"\{\w*\}", "", text)
            if (
                langs["it"][key] == text
                and re.search(r"[A-Za-z]{4,}", letters)
                and text not in SAME_IN_ITALIAN
            ):
                stale.append(f"{name}:{key}={text!r}")
    assert not stale, stale


LANGUAGES = ("en", "it", "fr", "es", "de")
# Texts that are the same in two languages: names, terms, and the words Italian and Spanish share.
SAME_IN_TWO_LANGUAGES = {
    "pyvisa-py (Linux, linux-gpib)", "Interface Clear (IFC)", "VISA disponible",
    "Arguments (JSON)", "fxload presente ({path})", "Zero padding", "Completa (con fase)",
}  # fmt: skip
SAME_WORD_IT_ES = set(
    "arbitraria banda bus campo centro componente continua cortocircuito curva dispositivo fase"
    " filtro formato info media modo nota parametro pausa problema punto rampa registro relativa"
    " residuo serie sinusoide software sonda tema temperatura tipo variante alto family"
    " conforme primario".split()
)


def _module_texts(value, where):
    """``(where, {lang: text})`` for every text of a ``form.json`` or ``wiring.json``."""
    if isinstance(value, dict) and "en" in value:
        if all(isinstance(text, str) for text in value.values()):
            yield where, value
        return
    items = value.items() if isinstance(value, dict) else enumerate(value)
    for key, item in items:
        if isinstance(item, (dict, list)):
            yield from _module_texts(item, f"{where}.{key}")


def _all_texts():
    for name, langs in _catalogs().items():
        for key in langs["en"]:
            yield f"{name}:{key}", {lang: langs[lang][key] for lang in LANGUAGES}
    for path in sorted(glob.glob(os.path.join(ROOT, "ola", "modules", "*", "*.json"))):
        if os.path.basename(path) in ("form.json", "wiring.json"):
            with open(path, encoding="utf-8") as f:
                yield from _module_texts(json.load(f), os.path.relpath(path, ROOT))


def test_no_text_is_in_the_catalog_of_another_language():
    """The Spanish catalog had 112 Italian texts, which no test saw."""
    wrong = []
    for where, texts in _all_texts():
        for one, other in itertools.combinations(LANGUAGES, 2):
            text = texts.get(one)
            if not text or texts.get(other) != text or text in SAME_IN_TWO_LANGUAGES:
                continue
            words = re.findall(r"[^\W\d]{4,}", re.sub(r"\{.*?\}", "", text))
            if len(words) > 1 or (one, other) == ("it", "es") and texts["en"] != text and not (
                {w.lower() for w in words} <= SAME_WORD_IT_ES
            ):
                wrong.append(f"{where} {one}={other}: {text!r}")
    assert not wrong, wrong
