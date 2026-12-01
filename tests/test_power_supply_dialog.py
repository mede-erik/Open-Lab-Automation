# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The dialog that adds a power supply to the instrument library: the series choice, the channels,
the checks before saving and the entry written to the library (a copy of it, never the real one)."""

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
    """The boxes of the dialog, recorded: ``(kind, code or text)``."""
    from frontend.ui import PowerSupplyInstrumentDialog as module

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
    import importlib

    # (the package also exports the class of the same name, so import the module by its path)
    li_module = importlib.import_module("frontend.core.LoadInstruments")
    li_module = importlib.sys.modules["frontend.core.LoadInstruments"]

    copy = tmp_path / "instruments_lib.json"
    shutil.copy(LIBRARY_PATH, copy)
    monkeypatch.setattr(li_module, "get_library_path", lambda: str(copy))
    return copy


@pytest.fixture
def dialog(qtbot, boxes, library_copy):
    from frontend.core.LoadInstruments import LoadInstruments
    from frontend.core.Translator import Translator
    from frontend.ui.PowerSupplyInstrumentDialog import PowerSupplyInstrumentDialog

    li = LoadInstruments()
    assert li.load_instruments(LIBRARY_PATH)
    dlg = PowerSupplyInstrumentDialog(li, Translator())
    qtbot.addWidget(dlg)
    return dlg


def fill(dlg, name="Test PSU 3000", maker="Acme Lab", model="T3000"):
    dlg.model_name.setText(name)
    dlg.manufacturer.setText(maker)
    dlg.model_id.setText(model)


def test_the_existing_series_are_listed_and_the_radio_switches_the_controls(dialog):
    assert dialog.existing_series_combo.count() > 0
    assert dialog.existing_series_combo.isEnabled() and not dialog.new_series_widget.isEnabled()
    dialog.new_series_radio.setChecked(True)
    assert not dialog.existing_series_combo.isEnabled() and dialog.new_series_widget.isEnabled()
    dialog.existing_series_radio.setChecked(True)
    assert dialog.existing_series_combo.isEnabled()


def test_the_channel_boxes_follow_the_number_of_channels(dialog):
    dialog.num_channels.setValue(3)
    assert len(dialog.channel_configs) == 3
    assert [c["id"].text() for c in dialog.channel_configs] == ["CH1", "CH2", "CH3"]
    assert dialog.channel_configs[0]["voltage_max"].value() == 30.0
    dialog.num_channels.setValue(1)
    assert len(dialog.channel_configs) == 1


def test_a_missing_name_or_maker_is_refused_with_a_code(dialog, boxes):
    dialog.save_instrument()
    assert boxes == [("problem", "VALID-004")]
    dialog.model_name.setText("X")
    dialog.save_instrument()
    assert boxes[-1] == ("problem", "VALID-004") and len(boxes) == 2


def test_a_new_series_needs_its_id_and_its_name(dialog, boxes):
    fill(dialog)
    dialog.new_series_radio.setChecked(True)
    dialog.save_instrument()
    dialog.new_series_id.setText("ACME_3000")
    dialog.save_instrument()  # the name is still missing
    assert boxes == [("problem", "VALID-004"), ("problem", "VALID-004")]


def test_the_entry_has_the_channels_the_interfaces_and_the_notes(dialog):
    fill(dialog)
    dialog.num_channels.setValue(2)
    dialog.channel_configs[1]["voltage_max"].setValue(60.0)
    dialog.channel_configs[1]["current_max"].setValue(2.5)
    dialog.usb_checkbox.setChecked(True)
    dialog.ethernet_checkbox.setChecked(True)
    dialog.gpib_checkbox.setChecked(True)
    dialog.documentation_path.setText("docs/t3000.pdf")
    dialog.notes.setPlainText("bench unit")
    entry = dialog.create_instrument_entry()
    assert entry["id"] == "PSU_AcmeLab_T3000" and entry["model"] == "T3000"
    kinds = [i["type"] for i in entry["interface"]["supported_connection_types"]]
    assert kinds == ["USB-TMC", "LXI", "GPIB"]
    channels = entry["capabilities"]["channels"]
    assert entry["capabilities"]["number_of_channels"] == 2
    assert channels[1]["voltage_output"]["max"] == 60.0
    assert channels[1]["current_output"]["max"] == 2.5
    assert entry["documentation_path"] == "docs/t3000.pdf" and entry["notes"] == "bench unit"


def test_a_new_series_is_not_written_outside_the_library_root(dialog, library_copy):
    fill(dialog)
    dialog.new_series_radio.setChecked(True)
    dialog.new_series_id.setText("ACME_3000")
    dialog.new_series_name.setText("Acme 3000")
    dialog.save_instrument()
    after = json.loads(library_copy.read_text(encoding="utf-8"))
    assert "power_supplies_series" not in after  # it is in instrument_library, where the app reads
    assert set(after) == {"schema_version", "instrument_library"}


def test_the_entry_without_interfaces_or_notes_has_none_of_them(dialog):
    fill(dialog, model="")
    entry = dialog.create_instrument_entry()
    assert entry["interface"]["supported_connection_types"] == []
    assert "notes" not in entry and "documentation_path" not in entry
    assert entry["model"] == "Test PSU 3000"  # no model id: the name stands for it


def test_a_model_is_added_to_an_existing_series_of_the_library_copy(
    dialog, boxes, library_copy, qtbot
):
    fill(dialog)
    series = dialog.existing_series_combo.currentData()
    before = json.loads(library_copy.read_text(encoding="utf-8"))
    count = next(
        len(s["models"]) for s in before["instrument_library"]["power_supplies_series"]
        if s["series_id"] == series["series_id"]
    )  # fmt: skip
    dialog.save_instrument()
    assert boxes == [("information", dialog.translator.t("power_supply_added"))]
    after = json.loads(library_copy.read_text(encoding="utf-8"))
    listed = after["instrument_library"]["power_supplies_series"]
    models = next(s["models"] for s in listed if s["series_id"] == series["series_id"])
    assert len(models) == count + 1 and models[-1]["id"] == "PSU_AcmeLab_T3000"
    assert dialog.result() == QtWidgets.QDialog.DialogCode.Accepted


def test_a_new_series_is_created_with_the_common_commands(dialog, boxes, library_copy):
    fill(dialog)
    dialog.new_series_radio.setChecked(True)
    dialog.new_series_id.setText("ACME_3000")
    dialog.new_series_name.setText("Acme 3000")
    dialog.save_instrument()
    assert boxes[-1][0] == "information"
    after = json.loads(library_copy.read_text(encoding="utf-8"))
    listed = after["instrument_library"]["power_supplies_series"]
    series = next(s for s in listed if s["series_id"] == "ACME_3000")
    assert series["series_name"] == "Acme 3000" and len(series["models"]) == 1
    assert series["common_scpi_commands"]["reset"]["set"]["syntax"] == "*RST"


def test_a_series_that_is_not_in_the_library_is_an_error_and_nothing_is_written(
    dialog, boxes, library_copy
):
    fill(dialog)
    before = library_copy.read_text(encoding="utf-8")
    assert dialog.save_to_library(dialog.create_instrument_entry(), "NO_SUCH_SERIES") is False
    assert library_copy.read_text(encoding="utf-8") == before


def test_an_unreadable_library_is_reported_by_the_dialog(dialog, boxes, library_copy):
    fill(dialog)
    library_copy.write_text("not json", encoding="utf-8")
    dialog.save_instrument()
    assert boxes == [("problem", "LIB-008")]  # nothing written: the dialog says so, stays open
    assert dialog.result() != QtWidgets.QDialog.DialogCode.Accepted
