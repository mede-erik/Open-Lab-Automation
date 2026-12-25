# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The question 'is the VNA calibrated, and how is the device connected' before a VNA measurement:
the engine gives a translation key with its arguments; the window shows it in the language of the
application (it used to show the English sentence of the engine with the Italian details)."""

import os

import pytest

from ola import vna_common


class RecordingContext:
    """Just what ``ask_setup`` uses: it records the question and answers 'continue'."""

    def __init__(self):
        self.questions = []

    def ask(self, text, choices, default=None, data=None):
        self.questions.append({"text": text, "data": data or {}})
        return "continue"


SWEEP = {"start_hz": 50e3, "stop_hz": 6.3e9, "points": 6000}


def test_the_question_carries_the_key_and_its_arguments():
    ctx = RecordingContext()
    vna_common.ask_setup(
        ctx, "English sentence.", SWEEP,
        connect_key="run_connect_cable_reflection",
        connect_args={"far": "short"},
        mode="reflection",
    )
    data = ctx.questions[0]["data"]
    assert data["connect_key"] == "run_connect_cable_reflection"
    assert data["connect_args"] == {"far": "short"}
    assert data["mode"] == "reflection" and data["kind"] == "calibration"
    assert "English sentence." in ctx.questions[0]["text"]  # the log keeps the English text


C1, C2 = {"asset_id": "C1"}, {"asset_id": "C2"}


@pytest.mark.parametrize("correction, key, words", [
    (None, "", ""),
    ({}, "", ""),
    ({"port1": C1}, "run_fixture_port1", "test lead of port 1"),
    ({"port2": C2}, "run_fixture_port2", "test lead of port 2"),
    ({"port1": C1, "port2": C2}, "run_fixture_both", "two fixtures"),
])  # fmt: skip
def test_the_question_says_which_fixtures_stay_in_between(correction, key, words):
    ctx = RecordingContext()
    vna_common.ask_setup(ctx, "Connect it.", SWEEP, connect_key="k", correction=correction)
    question = ctx.questions[0]
    assert question["data"]["fixture_key"] == key
    assert words in question["text"] and ("fixture" in question["text"]) is bool(key)
    assert "Connect it." in question["text"] and "  " not in question["text"]


@pytest.mark.parametrize("module, params, connect, fixture", [
    ("filter", {"correction": {"port1": C1}}, "run_connect_filter", "run_fixture_port1"),
    ("attenuator", {"correction": {"port2": C2}}, "run_connect_attenuator", "run_fixture_port2"),
    ("amplifier", {"correction": {"port1": C1, "port2": C2}}, "run_connect_amplifier",
     "run_fixture_both"),
    ("cable", {"correction": {"port1": C1}}, "run_connect_cable", "run_fixture_port1"),
    ("cable", {"mode": "reflection", "correction": {"cable": C1}},
     "run_connect_cable_reflection", "run_fixture_port1"),
    # one port: both names of the correction say that the device is behind a cable
    ("return_loss", {"correction": {"port1": C1}}, "run_connect_behind_cable_device", ""),
    ("return_loss", {"correction": {"cable": C1}}, "run_connect_behind_cable_device", ""),
    ("antenna", {"correction": {"port1": C1}}, "run_connect_behind_cable_antenna", ""),
    ("antenna", {}, "run_connect_antenna", ""),
])  # fmt: skip
def test_every_vna_measurement_asks_with_its_correction(module, params, connect, fixture):
    from ola.registry import default_registry

    class Asked(Exception):
        pass

    class Context(RecordingContext):
        def instrument(self, role):
            return None

        def ask(self, text, choices, default=None, data=None):
            raise Asked(data)

    measurement = default_registry(user_dir="/nonexistent").create(
        module, {"sweep": dict(SWEEP), **params}
    )
    with pytest.raises(Asked) as asked:
        if hasattr(measurement, "_confirm_setup"):
            measurement._confirm_setup(Context(), params.get("mode", "transmission"))
        else:
            measurement.run(Context())
    data = asked.value.args[0]
    assert (data["connect_key"], data["fixture_key"]) == (connect, fixture)


def test_without_a_key_the_question_has_no_key():
    ctx = RecordingContext()
    vna_common.ask_setup(ctx, "English sentence.", SWEEP)
    assert ctx.questions[0]["data"]["connect_key"] == ""


@pytest.mark.gui
@pytest.mark.parametrize("lang", ["it", "de"])
def test_the_question_is_shown_in_the_language_of_the_application(lang, qtbot):
    QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from frontend.ui.module_translator import CatalogTranslator
    from frontend.ui.RunWindow import QuestionDialog

    question = {
        "id": "q1",
        "text": (
            "Is the VNA calibrated for this device and this frequency range (50 kHz to 6.3 GHz)? "
            "Connect the cable under test between port 1 and port 2 of the VNA. Then continue."
        ),
        "choices": ["continue", "abort"], "default": "abort",
        "data": {"kind": "calibration", "start_hz": 50e3, "stop_hz": 6.3e9, "points": 6000,
                 "connect_key": "run_connect_cable", "connect_args": {},
                 "mode": "transmission"},
    }
    dialog = QuestionDialog(question, CatalogTranslator("run", lang=lang))
    qtbot.addWidget(dialog)
    shown = " ".join(label.text() for label in dialog.findChildren(QtWidgets.QLabel))
    assert "Is the VNA calibrated" not in shown  # the English sentence of the engine is not shown
    assert "Connect the cable under test" not in shown
    assert dialog.windowTitle()  # the title is translated too
    expected = CatalogTranslator("run", lang=lang).t("run_connect_cable")
    assert expected != "run_connect_cable"
    assert expected in shown


@pytest.mark.gui
def test_the_fixtures_are_named_in_the_language_of_the_application():
    pytest.importorskip("PyQt6.QtWidgets")
    from frontend.ui.module_translator import CatalogTranslator
    from frontend.ui.RunWindow import QuestionDialog

    t = CatalogTranslator("run", lang="it").t
    data = {"connect_key": "run_connect_filter", "fixture_key": "run_fixture_both"}
    text = QuestionDialog._connect_sentence(data, t)
    assert text == f"{t('run_connect_filter')} {t('run_fixture_both')}"
    assert "I due accessori" in text


@pytest.mark.gui
def test_the_reflection_sentence_takes_the_translated_end(qtbot):
    QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from frontend.ui.module_translator import CatalogTranslator
    from frontend.ui.RunWindow import QuestionDialog

    question = {
        "id": "q2",
        "text": "English",
        "choices": ["continue", "abort"], "default": "abort",
        "data": {"kind": "calibration", "start_hz": 1e6, "stop_hz": 1e9, "points": 201,
                 "connect_key": "run_connect_cable_reflection",
                 "connect_args": {"far": "short"}},
    }
    dialog = QuestionDialog(question, CatalogTranslator("run", lang="it"))
    qtbot.addWidget(dialog)
    shown = " ".join(label.text() for label in dialog.findChildren(QtWidgets.QLabel))
    assert "in corto" in shown  # the short, in Italian
    assert "{far}" not in shown
