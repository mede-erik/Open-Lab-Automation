# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""What the engine says is in the language of the program in every window (no screen needed), and in
English in the files of a run and in the log of the program."""

import ast
import json
import logging
from pathlib import Path

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtCore import QSettings  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from frontend.core import errorhandler  # noqa: E402
from frontend.core.engine_texts import engine_text  # noqa: E402
from frontend.core.Translator import Translator  # noqa: E402
from frontend.ui.module_translator import CatalogTranslator, ChainedTranslator  # noqa: E402
from ola.errors import TransportTimeout  # noqa: E402
from ola.registry import default_registry  # noqa: E402

pytestmark = pytest.mark.gui
UI = Path(__file__).resolve().parent.parent / "frontend" / "ui"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def registry():
    return default_registry(user_dir="/nonexistent")


@pytest.fixture
def italian(tmp_path):
    """The program set to Italian, with settings of its own."""
    for fmt in (QSettings.Format.NativeFormat, QSettings.Format.IniFormat):
        QSettings.setPath(fmt, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    QSettings("LabAutomation", "App").setValue("language", "it")
    yield Translator(default_lang="it")
    QSettings("LabAutomation", "App").clear()


# ---- the common points --------------------------------------------------------------------------
def test_a_message_box_is_translated_and_the_log_is_not(italian, monkeypatch, caplog):
    shown = []
    monkeypatch.setattr(
        QMessageBox, "warning", staticmethod(lambda _parent, _title, text: shown.append(text))
    )
    caplog.set_level(logging.WARNING, logger="frontend.errors")
    exc = TransportTimeout("[TRN-003] timeout waiting for the instrument")
    errorhandler.show_problem(None, "T", str(exc), exception=exc)
    assert shown == ["[TRN-003] lo strumento non ha risposto in tempo"]
    assert "[TRN-003] timeout waiting for the instrument" in caplog.text
    assert "strumento" not in caplog.text


def test_a_translator_translates_an_exception(italian):
    exc = ValueError("must be a number")
    catalog = CatalogTranslator("project", italian)
    for translator in (italian, catalog, ChainedTranslator(catalog)):
        assert translator.t(exc) == "deve essere un numero"
    assert "deve essere un numero" in catalog.t("prj_open_failed", error=exc)
    assert "must be a number" in catalog.t("prj_open_failed", error=str(exc))  # a text is a text
    assert Translator(default_lang="en").t(exc) == "must be a number"


SHOWN_BY = {
    "setText", "setPlainText", "setHtml", "appendPlainText", "appendHtml", "setToolTip",
    "showMessage", "warning", "critical", "information", "format",
}  # fmt: skip
TRANSLATED_BY = {"t", "_t", "engine", "shown_text", "type"}


def _raw(node, name):
    """True if the exception ``name`` is in ``node`` outside a call that translates it."""
    if isinstance(node, ast.Call):
        function = node.func
        called = function.attr if isinstance(function, ast.Attribute) else ast.unparse(function)
        if called in TRANSLATED_BY:
            return False
    if isinstance(node, ast.Name):
        return node.id == name
    return any(_raw(child, name) for child in ast.iter_child_nodes(node))


def test_no_window_shows_an_exception_without_its_translation():
    """``label.setText(str(exc))`` shows English in any language: it is ``self._t(exc)``."""
    found = []
    for path in sorted(UI.glob("*.py")):
        for handler in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(handler, ast.ExceptHandler) or not handler.name:
                continue
            for call in ast.walk(handler):
                if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                    continue
                target = ast.unparse(call.func.value)
                if call.func.attr not in SHOWN_BY or "log" in target.lower().split("_view")[0]:
                    continue  # (the log of the program is in English)
                values = [*call.args, *(k.value for k in call.keywords)]
                if any(_raw(value, handler.name) for value in values):
                    found.append(f"{path.name}:{call.lineno}: {ast.unparse(call)}")
    assert not found


# ---- a run --------------------------------------------------------------------------------------
@pytest.fixture
def failed_run(registry, tmp_path):
    """The file of a run with a line in the log, a failed check and an error."""
    from tests.test_trend import cable_run

    cable_run(registry, tmp_path, "20260101_100000", 0.6)
    path = next(tmp_path.rglob("*.jsonl"))
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    log = {"kind": "log", "t": 1.0, "level": "warning",
           "message": "limit check: FAIL (3 of 201 points; worst -1.2 at 2.4e+09 Hz)"}  # fmt: skip
    error = {"type": "TransportTimeout", "message": "[TRN-003] timeout waiting for the instrument"}
    events[-1:] = [log, {**events[-1], "state": "failed", "error": error}]
    path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    return path


def test_the_log_and_the_error_of_a_run_are_translated(app, italian, failed_run, caplog):
    from frontend.ui.RunWindow import RunWindow
    from ola.run_replay import ReplayRunner

    before = failed_run.read_bytes()
    window = RunWindow(ReplayRunner(failed_run), run_file=str(failed_run), translator=italian)
    try:
        window._tick()
        log = window.log_view.toPlainText()
        assert "controllo dei limiti: NON CONFORME (3 punti su 201; il peggiore -1.2" in log
        assert "ATTENZIONE" in log and "ERRORE" in log and "WARNING" not in log
        labels = " ".join(label.text() for label in window.findChildren(type(window.state_label)))
        assert "lo strumento non ha risposto in tempo" in labels
        assert "timeout waiting" not in labels + log
        assert window._shown("verdict", "FAIL") == "NON CONFORME"
        reason = "the run has no such figure"
        assert window._shown("detail", reason) == "la misura non ha questo valore"
        assert window._shown("cable", reason) == reason  # a name that the user gave
    finally:
        window.close()
    assert failed_run.read_bytes() == before


def test_the_golden_sample_and_the_trend_are_translated(app, italian, registry, tmp_path):
    from frontend.ui.CompareDialog import CompareDialog
    from frontend.ui.TrendDialog import TrendDialog
    from tests.test_trend import CODE, cable_run

    for stamp, loss in (("20260101_100000", 0.6), ("20260401_100000", 0.7),
                        ("20260701_100000", 0.8)):  # fmt: skip
        cable_run(registry, tmp_path / "runs", stamp, loss)
    trend = TrendDialog(CODE, [tmp_path / "runs"], translator=italian)
    trend.rate_on.setChecked(True)
    trend.rate.setValue(0.01)
    text = trend.text.toPlainText()
    assert "max_loss_db: NON CONFORME" in text and "all'anno" in text and "FAIL" not in text
    assert "per year" not in text and "measurements" not in text
    trend.close()
    runs = sorted(str(p) for p in (tmp_path / "runs").glob("*.jsonl"))[:2]
    compare = CompareDialog(runs, translator=italian)
    for row in range(compare.g_figures.rowCount()):
        compare.g_figures.item(row, 1).setText("0.01")
    assert [r.verdict for r in compare.check_golden()] == ["FAIL"]  # the engine does not change
    text = compare.g_result.toPlainText()
    assert "NON CONFORME" in text and "rispetto a" in text and "FAIL" not in text
    compare.close()


# ---- the problems of an editor ------------------------------------------------------------------
def test_the_problems_of_an_editor_are_translated(app, italian, registry, tmp_path):
    from frontend.ui.FormEditorDialog import FormEditorDialog
    from ola.project import MeasurementFile
    from tests.test_cable import PARAMS

    path = tmp_path / "x.cbl"
    params = {**PARAMS, "sweep": {**PARAMS["sweep"], "points": 1}}
    MeasurementFile(type="cable", role_bindings={"vna": ["vna1"]}, params=params).save(path)
    dialog = FormEditorDialog(
        str(path), registry, "cable", translator=italian, instruments=["vna1"]
    )
    english = [problem.message for problem in dialog.model.problems()]
    tree = dialog.problem_tree
    said = [tree.topLevelItem(i).text(2) for i in range(tree.topLevelItemCount())]
    assert english and len(said) == len(english)
    assert sorted(said) == sorted(engine_text(text, "it") for text in english)
    assert not set(said) & set(english)
    dialog.dirty = False
    dialog.close()
