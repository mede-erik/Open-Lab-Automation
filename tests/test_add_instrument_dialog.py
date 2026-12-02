# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The generic dialog that adds an instrument to the library: the checks before saving, the series
list that follows the type, the entry it builds and the write to a copy of the library file (a
series that exists gets the model; a new series is created; always under ``instrument_library``)."""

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
    module = importlib.import_module("frontend.ui.AddInstrumentDialog")
    seen = []
    monkeypatch.setattr(
        module, "show_problem",
        lambda parent, title, text, code=None, exception=None, level="warning": seen.append(code),
    )
    return seen


@pytest.fixture
def library_copy(monkeypatch, tmp_path):
    module = importlib.sys.modules["frontend.core.LoadInstruments"]
    copy = tmp_path / "instruments_lib.json"
    shutil.copy(LIBRARY_PATH, copy)
    monkeypatch.setattr(module, "get_library_path", lambda: str(copy))
    return copy


@pytest.fixture
def dialog(qtbot, boxes, library_copy):
    from frontend.core.LoadInstruments import LoadInstruments
    from frontend.core.Translator import Translator
    from frontend.ui.AddInstrumentDialog import AddInstrumentDialog

    li = LoadInstruments()
    assert li.load_instruments(LIBRARY_PATH)
    dlg = AddInstrumentDialog(li, Translator())
    qtbot.addWidget(dlg)
    return dlg


def fill(dlg, name="Acme Supply 300", maker="Acme", model_id="PSU_Acme_300"):
    dlg.model_name_edit.setText(name)
    dlg.manufacturer_edit.setText(maker)
    dlg.model_id_edit.setText(model_id)


def choose_type(dlg, key):
    dlg.type_combo.setCurrentIndex(dlg.instrument_types.index(key))


def series_of(path, key):
    return json.loads(path.read_text(encoding="utf-8"))["instrument_library"][key]


def test_the_series_list_follows_the_instrument_type(dialog):
    choose_type(dialog, "power_supply")
    supplies = [dialog.series_combo.itemText(i) for i in range(dialog.series_combo.count())]
    choose_type(dialog, "oscilloscope")
    scopes = [dialog.series_combo.itemText(i) for i in range(dialog.series_combo.count())]
    assert supplies and scopes and supplies != scopes
    dialog.update_series_combo("not a type")  # an unknown text leaves the list as it is
    assert [dialog.series_combo.itemText(i) for i in range(dialog.series_combo.count())] == scopes


@pytest.mark.parametrize("missing", ["name", "maker", "id"])
def test_each_missing_field_is_refused_with_a_code(dialog, boxes, library_copy, missing):
    fill(dialog)
    {"name": dialog.model_name_edit, "maker": dialog.manufacturer_edit,
     "id": dialog.model_id_edit}[missing].setText("  ")  # fmt: skip
    before = library_copy.read_text(encoding="utf-8")
    dialog.accept()
    assert boxes == ["VALID-004"] and library_copy.read_text(encoding="utf-8") == before
    assert dialog.result() != QtWidgets.QDialog.DialogCode.Accepted


def test_the_data_of_the_form_are_collected(dialog):
    choose_type(dialog, "power_supply")
    fill(dialog)
    dialog.channels_spin.setValue(2)
    dialog.doc_path_edit.setText("docs/a.pdf")
    dialog.notes_edit.setPlainText("a note")
    data = dialog.get_instrument_data()
    assert data["type"] == "power_supply" and data["model_id"] == "PSU_Acme_300"
    assert data["num_channels"] == 2 and data["notes"] == "a note"
    assert data["documentation_path"] == "docs/a.pdf"


def test_the_entry_has_one_block_per_channel_and_defaults(dialog):
    choose_type(dialog, "power_supply")
    fill(dialog, name="Acme Supply 300")
    dialog.channels_spin.setValue(3)
    entry = dialog.create_instrument_entry(dialog.get_instrument_data())
    assert entry["id"] == "PSU_Acme_300" and entry["model"] == "300"  # the last word of the name
    assert [c["channel_id"] for c in entry["capabilities"]["channels"]] == ["CH1", "CH2", "CH3"]
    assert entry["capabilities"]["number_of_channels"] == 3
    assert entry["documentation_path"] == "docs/Acme/manual.pdf"  # none given: a default
    assert "notes" not in entry
    one_word = dialog.create_instrument_entry({**dialog.get_instrument_data(),
                                               "model_name": "Single", "notes": "n"})  # fmt: skip
    assert one_word["model"] == "Single" and one_word["notes"] == "n"


def test_a_model_is_added_to_the_series_of_the_library_copy(dialog, library_copy):
    choose_type(dialog, "power_supply")
    fill(dialog)
    name = dialog.series_combo.currentText()
    before = sum(len(s["models"]) for s in series_of(library_copy, "power_supplies_series"))
    dialog.accept()
    assert dialog.result() == QtWidgets.QDialog.DialogCode.Accepted
    after = series_of(library_copy, "power_supplies_series")
    series = next(s for s in after if s.get("series_name") == name)
    assert series["models"][-1]["id"] == "PSU_Acme_300"
    assert sum(len(s["models"]) for s in after) == before + 1


def test_a_new_series_is_created_for_a_name_the_library_does_not_have(dialog, library_copy):
    choose_type(dialog, "power_supply")
    fill(dialog)
    dialog.series_combo.setEditText("Fresh")
    dialog.accept()
    series = next(
        s for s in series_of(library_copy, "power_supplies_series")
        if s["series_id"] == "Acme_Fresh_Series"
    )  # fmt: skip
    assert series["series_name"] == "Acme Fresh Series" and len(series["models"]) == 1
    assert series["common_scpi_commands"]["self_test"]["query"]["syntax"] == "*TST?"
    document = json.loads(library_copy.read_text(encoding="utf-8"))
    assert set(document) == {"schema_version", "instrument_library"}  # nothing next to the root


def test_a_type_with_no_series_in_the_file_gets_its_list(dialog, library_copy):
    document = json.loads(library_copy.read_text(encoding="utf-8"))
    del document["instrument_library"]["power_supplies_series"]
    library_copy.write_text(json.dumps(document), encoding="utf-8")
    choose_type(dialog, "power_supply")
    fill(dialog)
    dialog.series_combo.setEditText("First")
    dialog.accept()
    assert len(series_of(library_copy, "power_supplies_series")) == 1


def test_an_unreadable_library_is_reported_and_the_dialog_stays_open(dialog, boxes, library_copy):
    fill(dialog)
    library_copy.write_text("not json", encoding="utf-8")
    dialog.accept()
    assert boxes == ["LIB-008"]
    assert dialog.result() != QtWidgets.QDialog.DialogCode.Accepted
