# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The names of a run in words, in the five languages (``frontend/ui/run_titles.py``)."""

import json
import os

import pytest

from frontend.ui.run_titles import (
    axis_title,
    column_title,
    table_title,
    trace_title,
    value_text,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def catalog(lang):
    """The translation function of the catalog ``run``: it gives the key back for no text."""
    path = os.path.join(ROOT, "frontend", "lang", "modules", "run", f"{lang}.json")
    with open(path, encoding="utf-8") as f:
        texts = json.load(f)
    return lambda key: texts.get(key, key)


@pytest.mark.parametrize("name, titles", [
    ("phase_margin_deg", {"en": "Phase margin (°)", "it": "Margine di fase (°)",
                          "fr": "Marge de phase (°)", "es": "Margen de fase (°)",
                          "de": "Phasenreserve (°)"}),
    ("load_regulation_pct", {"it": "Regolazione di carico (%)", "de": "Lastausregelung (%)"}),
    ("min_input_return_loss_db", {"it": "Perdita di ritorno minima in ingresso (dB)"}),
    ("vin_min_v", {"it": "Vin minima (V)", "es": "Vin mín. (V)"}),
    ("lm_h", {"en": "Lm (H)", "it": "Lm (H)"}),
    ("c0_f", {"en": "C0 (F)"}),
    ("offset_ppm", {"it": "Scostamento (ppm)"}),
    ("S11", {"it": "S11"}),
])  # fmt: skip
def test_a_column_has_the_title_of_its_language(name, titles):
    for lang, title in titles.items():
        assert column_title(name, catalog(lang)) == title


def test_a_frequency_in_the_name_goes_after_the_words():
    assert column_title("return_loss_868MHz_db", catalog("it")) == "Perdita di ritorno 868 MHz (dB)"
    assert column_title("vswr_2.4GHz", catalog("en")) == "VSWR 2.4 GHz"


def test_a_name_that_the_user_gave_stays():
    t = catalog("it")
    assert column_title("iin@daq", t) == "Iin@daq" and column_title("my_probe", t) == "My probe"
    assert table_title("daq", t) == "daq" and table_title("sweep", catalog("fr")) == "Balayage"


def test_a_curve_keeps_what_tells_it_from_the_others():
    assert trace_title("waveform @ 1 A", catalog("it")) == "Forma d'onda @ 1 A"
    assert trace_title("spectrum_dbv", catalog("de")) == "Spektrum (dBV)"


@pytest.mark.parametrize("label, title", [
    ("Frequency", "Frequenza"),
    ("Input power (dBm)", "Potenza d'ingresso (dBm)"),
    ("Phase (deg)", "Fase (°)"),
    ("R (ohm)", "R (Ω)"),
    ("Loss (dB/m)", "Perdita (dB/m)"),
    ("VSWR (as measured)", "VSWR, come misurato"),
    ("Attenuation, as measured (dB)", "Attenuazione, come misurata (dB)"),
    ("mu (stable above 1)", "μ (stabile sopra 1)"),
    ("dBV (rms)", "dBV (rms)"),
    ("A label of an old run (x)", "A label of an old run (x)"),
    ("", ""),
])  # fmt: skip
def test_the_label_of_an_axis_is_translated(label, title):
    assert axis_title(label, catalog("it")) == title


@pytest.mark.parametrize("name, value, text", [
    ("peak_at_hz", 868e6, "868 MHz"),
    ("f_high_hz", 2.4e9, "2.4 GHz"),
    ("vin", 868e6, "8.68e+08"),  # only the columns that are frequencies
    ("loss_db", 0.5, "0.5"),
    ("vin", None, ""),
    ("vin", float("nan"), "nan"),
    ("test", "line", "Linea"),
    ("type", "bandpass", "Passa-banda"),
    ("last_kind", "higher impedance", "Impedenza più alta"),
    ("calibrated", True, "Sì"),
    ("verdict", "PASS", "CONFORME"),
    ("golden_verdict", "FAIL", "NON CONFORME"),
    ("passed", False, "No"),
    ("unstable_bands", "1 MHz to 3 MHz", "1 MHz a 3 MHz"),
    ("usable_bands", "844 MHz to 892 MHz; 1 GHz to 1.1 GHz", "844 MHz a 892 MHz; 1 GHz a 1.1 GHz"),
    ("resonances", "503.3 MHz (series)", "503.3 MHz (serie)"),
    ("point_error", "efficiency 125 % >= 100 %", "efficienza 125 % >= 100 %"),
    ("cable", "line", "line"),  # a name that the user gave
])  # fmt: skip
def test_the_values_of_a_table(name, value, text):
    assert value_text(name, value, catalog("it")) == text
