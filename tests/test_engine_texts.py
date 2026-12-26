# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The texts of the engine in the languages of the program (``frontend/core/engine_texts.py``):
every text that a window can show has its translation, and nothing else changes."""

import ast
import json
import re
from functools import lru_cache
from pathlib import Path

import pytest

from frontend.core.engine_texts import engine_text

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "frontend" / "lang" / "modules" / "engine"
LANGUAGES = ("it", "fr", "es", "de")
PLACE = re.compile(r"\{\w+\}")

# ----- the texts of ola/ that no window shows as they are ------------------------------------
FILES_NOT_SHOWN = {
    "bench.py": "the benchmark is a tool of the command line",
    "glabels.py": "the XML of a gLabels file",
    "gpib_linux.py": "the set-up script; its window has its own texts",
    "form_model.py": "an error in form.json: for who writes the module",
    "label_design.py": "the names of the fields and the advice have a key in the catalog assets",
    "registry.py": "an error in the files of a module: for who writes it",
    "spectrum.py": "an error of the caller",
    "steps.py": "an error in the files of the library: for who writes it",
    "tester.py": "the check of an instrument, a tool of the command line",
    "wiring.py": "an error in wiring.json: for who writes the module",
}
CALLS_NOT_SHOWN = (
    # translated by their key (test_question_texts)
    "ctx.ask", "self._ask_powered", "ask_setup", "ctx.progress",
    "ctx.emit_trace",  # the titles of the axes (test_run_titles)
    "log.", "logger.", "LOG.", "warnings.warn",  # the log of the program is in English
    # the names of functions and of fields, inside the message of a driver
    "self._check", "self._range", "self._get_int", "self._get_doubles", "_gwinstek_number",
    "AdapterProfile", "rf.write_touchstone", "link.command", "_bench.span",
)  # fmt: skip
TEXTS_NOT_SHOWN = (
    # the questions of the measurements: translated by their key
    r"(Connect|Disconnect|Put|Turn|Is) .*",
    r"(The|These) (load|supply|device|antenna|outputs|generator) .*",
    r"(The fixture that was|The two fixtures that were) measured .*|WARNING: this generator .*",
    r"(, the electronic load to the output|\. The supply and the load are switched on .*)",
    r"and that (no more than|the source power) .*",
    # the titles of the curves and of the axes (frontend/ui/run_titles.py)
    r".* \((dB|dB/m|dBm|deg|ns|ohm|nH|pF|as measured|stable above 1)\)",
    r"Reflection \|rho\||Step response",
    # the calibration of a VNA (the catalog calibration)
    r"(one port|two ports|transmission response|reflection response|enhanced response)\b.*:.*",
    r"(OPEN|SHORT|THRU): .*",
    r"(a|an|the) (50 ohm )?(OPEN|SHORT|LOAD|THRU|LINE|REFLECT|ATTENUATION|UNKNOWN|symmetric).*",
    r"An instrument that keeps its calibration loses it .*",
    # figures of a card and of a label, formulas, identifications, XML, commands, types
    r"(max loss|insertion loss|gain) \{[^}]*\} dB|\{0\} dB gain",
    r"[\w@.* /]+ [*/] [\w@.* /]+",
    r"Zenko,.*|WeAct Studio,.*|Keysight VISA|national instruments",
    r"<.*|(transform|stroke-dasharray)=.*|\+\+.*|OrderedDict.*|ConfiguredHandle.*",
    r"native transport disabled by .*",
)

# ----- the sentences with a word that changes: the catalog has one text for each word ----------
SPLIT = {
    "PASS (margin {0}{1})": ("PASS (margin {0})", "PASS (margin {0} at {1} Hz)"),
    "FAIL ({0} of {1} points; worst {2}{3})": (
        "FAIL ({0} of {1} points; worst {2})",
        "FAIL ({0} of {1} points; worst {2} at {3} Hz)",
    ),
    "the {0} must be between {1} and {2} mm": tuple(
        f"the {side} must be between {{0}} and {{1}} mm" for side in ("width", "height", "margin")
    ),
    "amplifier{0}: peak gain {1} dB at {2}, flatness {3} dB, stable: {4}": tuple(
        f"amplifier{{0}}: peak gain {{1}} dB at {{2}}, flatness {{3}} dB, stable: {word}"
        for word in ("yes", "no", "not measured")
    ),
    "must be a number ({0}) {1}": (
        "must be a number ({0}) 0 or more", "must be a number ({0}) above 0",
    ),
    "{0}: {1} % of the {2} is not a sine (noise or distortion): the gain and the phase are less "
    "certain": tuple(
        f"{{0}}: {{1}} % of the {side} is not a sine (noise or distortion): the gain and the "
        "phase are less certain" for side in ("input", "output")
    ),
    "cable{0} ({1}): worst loss {2}": tuple(
        f"cable{{0}} ({mode}): worst loss {{1}}" for mode in ("transmission", "reflection")
    ),
    ": it is not a {0} at the frequency of the nominal value (FAIL)": tuple(
        f": it is not a {kind} at the frequency of the nominal value (FAIL)"
        for kind in ("inductor", "capacitor", "resistor")
    ),
    "component{0}: {1}": tuple(
        f"component{{0}}: {kind}{{1}}" for kind in ("inductor", "capacitor", "resistor")
    ),
    "filter{0} ({1}): insertion loss {2} dB at {3}": tuple(
        f"filter{{0}} ({kind}): insertion loss {{1}} dB at {{2}}"
        for kind in ("lowpass", "highpass", "bandpass", "bandstop")
    ),
    "{0} regulation {1} beyond {2} %": tuple(
        f"{test} regulation {{0}} beyond {{1}} %" for test in ("line", "load")
    ),
    "could not switch the {0} off ({1}): {2}": tuple(
        f"could not switch the {what} off ({{0}}): {{1}}" for what in ("supply", "load")
    ),
    "{0} regulation{1} not computed: {2} of {3} points have no voltage (overload of the meter: is "
    "its range too low?)": tuple(
        f"{test} regulation{{0}} not computed: {{1}} of {{2}} points have no voltage (overload of "
        "the meter: is its range too low?)" for test in ("line", "load")
    ),
    "{0} test{1}: no output at {2} of {3} points (the first at {4} V, {5} A): did the converter "
    "stop, or the supply reach its current limit?": tuple(
        f"{test} test{{0}}: no output at {{1}} of {{2}} points (the first at {{3}} V, {{4}} A): "
        "did the converter stop, or the supply reach its current limit?"
        for test in ("line", "load")
    ),
    "{0} regulation{1} not computed, the output is {2} V: is the converter on and "
    "connected?": tuple(
        f"{test} regulation{{0}} not computed, the output is {{1}} V: is the converter on and "
        "connected?" for test in ("line", "load")
    ),
    "limit exceeded ({0} test): {1}": tuple(
        f"limit exceeded ({test} test): {{0}}" for test in ("line", "load")
    ),
    "call '{0}': the supply reads {1}: it can only read the quantity it does not regulate (the "
    "current in voltage mode, the voltage in current mode)": tuple(
        f"call '{{0}}': the supply reads {what}: it can only read the quantity it does not "
        "regulate (the current in voltage mode, the voltage in current mode)"
        for what in ("voltage", "current")
    ),
    "no finished {0} measurement of {1} in {2}: measure it first (with this code in its card), or "
    "name a run file or a Touchstone file in the correction": tuple(
        f"no finished {what} measurement of {{0}} in {{1}}: measure it first (with this code in "
        "its card), or name a run file or a Touchstone file in the correction"
        for what in ("cable or attenuator",)
    ),
    "in series with": ("{0} in series with {1}",),
    "in parallel with": ("{0} in parallel with {1}",),
    "{0}: {1}/year ({2}), last {3} of {4} measurements": tuple(
        f"{{0}}: {{1}}/year ({how}), last {{2}} of {{3}} measurements"
        for how in ("worse", "better", "steady")
    ),
    "with an electronic calibration unit": (
        "this model does not calibrate with an electronic calibration unit with {0} "
        "(it does: {1})",
    ),
    "this model does not calibrate {0}with {1} (it does: {2})": (
        "this model does not calibrate with {0} (it does: {1})",
    ),
}  # fmt: skip
# a word of a sentence that is in the lists above
SPLIT.update({text: () for text in ("0 or more", "not measured")})
SPLIT.update({
    f"to a constant {x} of": (f"Set '{{0}}' to a constant {x} of {{1}} {{2}}",)
    for x in ("current", "voltage", "resistance", "power")
})  # fmt: skip

# Pieces that the engine puts together at run time, and where
COMPOSED = {
    "(PASS)": "the crystal", "(FAIL)": "the crystal",
    "FAIL {0}: {1}": "a check of the golden sample",
    "(readings: {0})": "a point in error", "{0}: {1} (readings: {2})": "a point in error",
    "{0} (channel {1}) = {2}": "a point in error", "efficiency {0} >= {1}": "a point in error",
    "phase margin {0} deg below {1} deg": "the limits of a Bode diagram",
    "gain margin {0} dB below {1} dB": "the limits of a Bode diagram",
    "bandwidth {0} Hz below {1} Hz": "the limits of a Bode diagram",
    "peaking {0} dB above {1} dB": "the limits of a Bode diagram",
    "ERROR": "the level of a line of the log of a run",
    "no address resolved": "the native transport",
    "port 1: {0} ({1} dB)": "the fixtures", "port 2: {0} ({1} dB)": "the fixtures",
    "series {0}": "a matching network", "shunt (to ground) {0}": "a matching network",
}  # fmt: skip


# ----- reading the sources ---------------------------------------------------------------------
def pieces(node):
    """The text of an expression, with a NUL for each value; None if it is not a text."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "\0" for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = pieces(node.left), pieces(node.right)
        if left is None and right is None:
            return None
        return ("\0" if left is None else left) + ("\0" if right is None else right)
    return None


def numbered(text):
    """``cannot read {0}: {1}``: the key of a text in the catalog."""
    parts = text.strip().split("\0")
    return parts[0] + "".join(f"{{{n}}}{part}" for n, part in enumerate(parts[1:]))


def texts_of(tree):
    """Every text of a source: ``(line, the call it is in, the key)``. Not the docstrings."""
    skip = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)
            and isinstance(n.value, ast.Constant)}  # fmt: skip
    found = []

    def walk(node, call):
        if id(node) in skip:
            return
        text = pieces(node)
        if text is not None:
            found.append((node.lineno, call, numbered(text)))
            inside = [node]
            while inside:  # the texts inside the values
                part = inside.pop()
                if isinstance(part, ast.FormattedValue):
                    walk(part.value, call)
                elif isinstance(part, ast.JoinedStr):
                    inside += part.values
                elif isinstance(part, ast.BinOp):
                    inside += [part.left, part.right]
                elif not isinstance(part, ast.Constant):
                    walk(part, call)
            return
        if isinstance(node, ast.Call):
            call = ast.unparse(node.func)
        for child in ast.iter_child_nodes(node):
            walk(child, call)

    walk(tree, "")
    return found


@lru_cache(maxsize=None)
def engine_sources():
    """``(file, line, call, text)`` of every text of the engine."""
    return [
        (path.relative_to(ROOT).as_posix(), *text)
        for path in sorted((ROOT / "ola").rglob("*.py"))
        for text in texts_of(ast.parse(path.read_text(encoding="utf-8")))
    ]


def is_sentence(text):
    """At least two words: a name or a unit is not a text to translate."""
    return " " in text and len(re.findall(r"[A-Za-z]{2,}", PLACE.sub("", text))) >= 2


def shown(file, call, text):
    """False for the texts that no window shows as they are (the lists above)."""
    name = Path(file).name
    return not (
        name in FILES_NOT_SHOWN
        or name.startswith("sim")  # simulated instruments
        or "demo" in file  # the demo of the command line
        or call.startswith(CALLS_NOT_SHOWN)
        or any(re.fullmatch(pattern, text, re.DOTALL) for pattern in TEXTS_NOT_SHOWN)
    )


@lru_cache(maxsize=None)
def native_sources():
    """``(file, is it an error, text)`` of the texts of the Rust transport, with a placeholder for
    each value."""
    found = []
    text = re.compile(r'"((?:[^"\\]|\\.)*)"', re.DOTALL)
    error = re.compile(r"(Error::(Connect|Protocol|InvalidArgument)\(|\.fail\(|Err\()[^;\"]*$")
    for path in sorted((ROOT / "native" / "src").rglob("*.rs")):
        source = path.read_text(encoding="utf-8").split("#[cfg(test)]")[0]
        source = re.sub(r"(?m)^\s*//.*$", "", source)
        for match in text.finditer(source):
            words = re.sub(r"\\\n\s*", "", match.group(1))
            words = numbered(re.sub(r"\{[^{}]*\}", "\0", words))
            found.append((path.name, bool(error.search(source[: match.start()])), words))
    return found


@lru_cache(maxsize=None)
def catalog(lang):
    return json.loads((FOLDER / f"{lang}.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def gpib_checks():
    """The texts of the check of a GPIB adapter are in the catalog of its window."""
    path = ROOT / "frontend" / "lang" / "modules" / "gpib" / "en.json"
    texts = json.loads(path.read_text(encoding="utf-8")).items()
    return {text for key, text in texts if key.startswith(("diag_", "hint_"))}


def pattern_of(text):
    return re.compile(".*".join(map(re.escape, PLACE.split(text))), re.DOTALL)


# ----- the catalog has every text --------------------------------------------------------------
def test_every_text_of_the_engine_is_in_the_catalog():
    known = set(catalog("en")) | gpib_checks()
    missing = [
        f"{file}:{line}: {text}"
        for file, line, call, text in engine_sources()
        if is_sentence(text) and text not in known and text not in SPLIT and shown(file, call, text)
    ]
    assert not missing, (
        "add these texts to frontend/lang/modules/engine/*.json (docs/measurement-modules.md):\n"
        + "\n".join(missing)
    )


def test_the_sentences_with_a_word_that_changes_are_in_the_catalog():
    wanted = {text for texts in SPLIT.values() for text in texts} | set(COMPOSED)
    assert not sorted(wanted - set(catalog("en")))
    written = {text for _file, _line, _call, text in engine_sources()}
    assert not [text for text in SPLIT if text not in written]


def test_the_errors_of_the_native_transport_are_in_the_catalog():
    checked_before = (  # ola/combinations.py gives its own error first
        r"(every|the|give one) (target current|output voltage).*above 0.*|ohms and watts differ .*"
    )
    errors = [
        (file, text)
        for file, is_error, text in native_sources()
        if is_error and file != "error.rs" and not re.fullmatch(checked_before, text)
    ]
    assert len(errors) > 20
    known = set(catalog("en"))
    assert {"[TRN-001] connection failed: {0}", "[TRN-005] protocol error: {0}"} <= known
    # some are in the catalog with their code: the Python transport writes them in one piece
    whole = {re.sub(r"^\[TRN-\d+\] [^:]*: ", "", text) for text in known}
    missing = [f"{file}: {text}" for file, text in errors
               if is_sentence(text) and text not in known | whole]  # fmt: skip
    assert not missing


def test_the_messages_of_the_windows_in_english_are_in_the_catalog():
    """The few errors that the interface raises itself, with a text in English."""
    paths = [ROOT / "frontend" / "core" / "tools.py", *(ROOT / "frontend" / "ui").glob("*.py")]
    found = []
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Raise) or node.exc is None:
                continue
            found += [(path.name, line, text) for line, _call, text in texts_of(node.exc)]
    not_shown = {
        "tools.py": "CSV|date|directory",  # functions that no window calls
        "manual_prompt.py": "ManualPrompter",  # an error of the caller
        "efficiency_widgets.py": "not an object",  # caught where it is raised
    }
    missing = [
        f"{file}:{line}: {text}"
        for file, line, text in found
        if is_sentence(text) and text not in catalog("en")
        and not re.search(not_shown.get(file, "$^"), text)
    ]  # fmt: skip
    assert not missing


def test_no_text_of_the_catalog_is_out_of_date():
    """A text changed in the engine leaves its old translation behind: it must go."""
    written = {text for _file, _line, _call, text in engine_sources()}
    written |= {text for _file, _error, text in native_sources()} | set(COMPOSED)
    written |= {text for texts in SPLIT.values() for text in texts}
    for path in [ROOT / "frontend" / "core" / "tools.py", *(ROOT / "frontend" / "ui").glob("*.py")]:
        source = ast.parse(path.read_text(encoding="utf-8"))
        written |= {text for _line, _call, text in texts_of(source)}
    patterns = [pattern_of(t) for t in written if len(re.findall("[a-zA-Z]", PLACE.sub("", t))) > 2]
    old = [
        text for text in catalog("en")
        if text not in written and not any(p.fullmatch(text) for p in patterns)
    ]  # fmt: skip
    assert not old


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_translation_keeps_the_values_the_codes_and_the_quotes(lang):
    english, texts = catalog("en"), catalog(lang)
    assert list(texts) == list(english), "the same texts in the same order"
    for key, text in texts.items():
        assert english[key] == key, "the English catalog repeats the key"
        assert sorted(PLACE.findall(text)) == sorted(PLACE.findall(key)), key
        assert re.findall(r"\[[A-Z]+-\d+\]", text) == re.findall(r"\[[A-Z]+-\d+\]", key), key
        for name in re.findall(r"'\{\d+\}'", key):
            assert name in text, key
        assert text == text.rstrip() and "  " not in text.strip().replace("  ({", ""), key


# ----- what the user reads ---------------------------------------------------------------------
EXAMPLES = [
    ("limit check: PASS (margin 0.4 at 3e+09 Hz)",
     "controllo dei limiti: CONFORME (margine 0.4 a 3e+09 Hz)"),
    ("limit check: FAIL (3 of 201 points; worst -1.2 at 2.4e+09 Hz)",
     "controllo dei limiti: NON CONFORME (3 punti su 201; il peggiore -1.2 a 2.4e+09 Hz)"),
    # two reasons in one line, an error inside another one, a name kept as it is
    ("start: must be a number; stop: must be a number",
     "start: deve essere un numero; stop: deve essere un numero"),
    ("StepFailedError: [CALL-004] PSU1 (PSU_TDK_GEN80_19): call 'read_voltage' failed at step 0: "
     "TransportTimeout: [TRN-003] timeout waiting for the instrument",
     "StepFailedError: [CALL-004] PSU1 (PSU_TDK_GEN80_19): chiamata 'read_voltage' non riuscita "
     "al passo 0: TransportTimeout: [TRN-003] lo strumento non ha risposto in tempo"),
    ("cannot read /home/me/1 to 3.ola: [Errno 2] No such file or directory: '1 to 3.ola'",
     "impossibile leggere /home/me/1 to 3.ola: [Errno 2] No such file or directory: "
     "'1 to 3.ola'"),
    ("ripple @ 1 A: 22.7 mV peak-to-peak, 5.8 mV rms, at 299.89 kHz",
     "ripple @ 1 A: 22.7 mV picco-picco, 5.8 mV rms, a 299.89 kHz"),
    ("[MEAS-011] point 1 (iout = 0.5, vin = 12): efficiency 118.7 % >= 100 % (readings: DAQ1, "
     "iin@daq (channel 102) = 0.1752; DAQ1, vin@daq (channel 101) = 12)",
     "[MEAS-011] punto 1 (iout = 0.5, vin = 12): efficienza 118.7 % >= 100 % (letture: DAQ1, "
     "iin@daq (canale 102) = 0.1752; DAQ1, vin@daq (canale 101) = 12)"),
    ("Set 'PSU 1' to a constant current of 2 A", "Imposta 'PSU 1' a una corrente costante di 2 A"),
]  # fmt: skip


@pytest.mark.parametrize("english, italian", EXAMPLES)
def test_an_example_in_italian(english, italian):
    assert engine_text(english, "it") == italian
    assert engine_text(english, "en") == english
    for lang in ("fr", "es", "de"):
        assert engine_text(english, lang) not in (english, italian)


def test_the_result_of_a_golden_sample_and_of_a_trend_line_by_line():
    from ola.golden import Check, GoldenResult, format_result

    result = GoldenResult("golden_A", "run 2", [
        Check("max_loss_db", True, "2.9 against 3 (difference -0.1, allowed 0.2)"),
        Check("f_low_hz", False, "the run has no such figure"),
    ])  # fmt: skip
    head, good, bad = engine_text(format_result(result), "it").splitlines()
    assert head == "NON CONFORME: 1 controlli su 2 superati  (run 2 rispetto a golden_A)"
    assert good == "  ok   max_loss_db: 2.9 rispetto a 3 (differenza -0.1, ammessa 0.2)"
    assert bad == "  NON CONFORME f_low_hz: la misura non ha questo valore"
    trend = ("max_loss_db: WARNING: 0.3/year (worse), last 3.1 of 4 measurements\n"
             "  +0.3 +/- 0.05 per year, scatter 0.02\n  2026-01-02  3.1  a.jsonl\n"
             "  - it changes for the worse by 0.3 per year (at most 0.1 is accepted)")  # fmt: skip
    lines = engine_text(trend, "de").splitlines()
    assert "WARNUNG" in lines[0] and "schlechter" in lines[0]
    assert "pro Jahr" in lines[1] and lines[2] == "  2026-01-02  3.1  a.jsonl"
    assert lines[3].startswith("  - ") and "0.3" in lines[3] and "per year" not in lines[3]


@pytest.mark.parametrize("text", [
    "", "12.5", "DAQ1", "[Errno 13] Permission denied: '/dev/ttyUSB0'",
    "VI_ERROR_TMO (-1073807339): Timeout expired before operation completed.",
    "Nessun file scelto: riprova", "C:\\runs\\a to b\\cable 1.jsonl",
    "[Errno 2] No such file or directory: '1 to 3.ola'",
    # an unknown sentence is not translated by halves
    "Bring the probe close to the coil, then move it from the left to the right and continue.",
])  # fmt: skip
def test_what_is_not_a_text_of_the_engine_stays_as_it_is(text):
    for lang in LANGUAGES:
        assert engine_text(text, lang) == text


def test_a_name_between_quotes_is_not_translated():
    """A user can call a parameter with a word of the catalog."""
    text = engine_text("unknown role 'output voltage'", "it")
    assert text == "ruolo 'output voltage' sconosciuto"


def test_an_unknown_language_gives_the_english_text():
    assert engine_text("must be a number", "xx") == "must be a number"
    assert engine_text(ValueError("must be a number"), "es") == "debe ser un número"
