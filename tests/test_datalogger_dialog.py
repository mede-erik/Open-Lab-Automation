# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The dialog that adds a datalogger to the instrument library: the checks before saving, the
entry it builds and the write to the library (a copy of it, never the real one). The library keeps
its series under ``instrument_library``: an entry written next to it would never be read."""

import importlib
import json
import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
pytest.importorskip("pytestqt")

from tests.conftest import LIBRARY_PATH  # noqa: E402

pytestmark = [
    pytest.mark.gui,
    pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available"),
]


@pytest.fixture
def boxes(monkeypatch):
    module = importlib.import_module("frontend.ui.DataloggerInstrumentDialog")
    seen = []
    monkeypatch.setattr(
        module, "show_problem",
        lambda parent, title, text, code=None, exception=None, level="warning": seen.append(
            ("problem", code)
        ),
    )
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "information",
        staticmethod(lambda *a, **k: seen.append(("information", a[2])) or 0),
    )
    return seen


@pytest.fixture
def library_copy(monkeypatch, tmp_path):
    li_module = importlib.sys.modules["frontend.core.LoadInstruments"]
    copy = tmp_path / "instruments_lib.json"
    shutil.copy(LIBRARY_PATH, copy)
    monkeypatch.setattr(li_module, "get_library_path", lambda: str(copy))
    return copy


@pytest.fixture
def dialog(qtbot, boxes, library_copy):
    from frontend.core.LoadInstruments import LoadInstruments
    from frontend.core.Translator import Translator
    from frontend.ui.DataloggerInstrumentDialog import DataloggerInstrumentDialog

    li = LoadInstruments()
    assert li.load_instruments(LIBRARY_PATH)
    dlg = DataloggerInstrumentDialog(li, Translator())
    qtbot.addWidget(dlg)
    return dlg


def fill(dlg):
    dlg.model_name.setText("Logger 100")
    dlg.manufacturer.setText("Acme Lab")
    dlg.model_id.setText("L100")


def listed(path):
    return json.loads(path.read_text(encoding="utf-8"))["instrument_library"]["dataloggers_series"]


def test_the_series_radio_switches_the_controls(dialog):
    assert dialog.existing_series_combo.count() > 0
    assert dialog.existing_series_combo.isEnabled() and not dialog.new_series_widget.isEnabled()
    dialog.new_series_radio.setChecked(True)
    assert dialog.new_series_widget.isEnabled() and not dialog.existing_series_combo.isEnabled()


def test_missing_data_is_refused_with_a_code(dialog, boxes):
    dialog.save_instrument()
    dialog.model_name.setText("X")
    dialog.save_instrument()
    fill(dialog)
    dialog.new_series_radio.setChecked(True)
    dialog.save_instrument()  # a new series without id and name
    assert boxes == [("problem", "VALID-004")] * 3


def test_the_entry_lists_what_was_ticked(dialog):
    fill(dialog)
    for box in dialog.findChildren(QtWidgets.QCheckBox):
        box.setChecked(False)  # some are ticked by default: start from none
    dialog.voltage_dc_checkbox.setChecked(True)
    dialog.temperature_checkbox.setChecked(True)
    dialog.frequency_checkbox.setChecked(True)
    dialog.trigger_bus_checkbox.setChecked(True)
    dialog.trigger_timer_checkbox.setChecked(True)
    dialog.usb_checkbox.setChecked(True)
    dialog.gpib_checkbox.setChecked(True)
    dialog.documentation_path.setText("manual.pdf")
    dialog.notes.setPlainText("on loan")
    entry = dialog.create_instrument_entry()
    assert entry["id"] == "DL_AcmeLab_L100"
    caps = entry["capabilities"]
    assert caps["measurement_types"] == ["VOLT:DC", "TEMP", "FREQ"]
    assert caps["trigger_source"] == ["BUS", "TIM"]
    kinds = [i["type"] for i in entry["interface"]["supported_connection_types"]]
    assert kinds == ["USB-TMC", "GPIB"]
    assert entry["documentation_path"] == "manual.pdf" and entry["notes"] == "on loan"


def test_a_model_is_added_to_an_existing_series(dialog, boxes, library_copy):
    fill(dialog)
    series_id = dialog.existing_series_combo.currentData()["series_id"]
    count = len(next(s for s in listed(library_copy) if s["series_id"] == series_id)["models"])
    dialog.save_instrument()
    assert boxes == [("information", dialog.translator.t("datalogger_added"))]
    models = next(s for s in listed(library_copy) if s["series_id"] == series_id)["models"]
    assert len(models) == count + 1 and models[-1]["id"] == "DL_AcmeLab_L100"
    assert dialog.result() == QtWidgets.QDialog.DialogCode.Accepted


def test_a_new_series_goes_where_the_library_is_read(dialog, library_copy):
    fill(dialog)
    dialog.new_series_radio.setChecked(True)
    dialog.new_series_id.setText("ACME_LOG")
    dialog.new_series_name.setText("Acme loggers")
    dialog.save_instrument()
    document = json.loads(library_copy.read_text(encoding="utf-8"))
    assert set(document) == {"schema_version", "instrument_library"}  # nothing next to the root
    series = next(s for s in listed(library_copy) if s["series_id"] == "ACME_LOG")
    assert series["common_scpi_commands"]["read_scan"]["query"]["syntax"] == "READ?"
    assert len(series["models"]) == 1


def test_a_failed_save_says_so_and_changes_nothing(dialog, boxes, library_copy):
    fill(dialog)
    before = library_copy.read_text(encoding="utf-8")
    assert dialog.save_to_library(dialog.create_instrument_entry(), "NO_SUCH_SERIES") is False
    library_copy.write_text("not json", encoding="utf-8")
    dialog.save_instrument()
    assert boxes == [("problem", "LIB-008")] and dialog.result() != 1
    assert before and library_copy.read_text(encoding="utf-8") == "not json"
