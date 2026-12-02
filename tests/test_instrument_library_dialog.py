# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The instrument library window: the tree of types, series and models, the filter for the
experimental models, the details of what is selected, how a command is written, and adding an
instrument (the dialogs are replaced: they are tested on their own)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
QtCore = pytest.importorskip("PyQt6.QtCore")
pytest.importorskip("pytestqt")

from tests.conftest import LIBRARY_PATH  # noqa: E402

pytestmark = [
    pytest.mark.gui,
    pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available"),
]
ROLE = 256


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    for var in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(var, str(home))
    for fmt in (QtCore.QSettings.Format.NativeFormat, QtCore.QSettings.Format.IniFormat):
        QtCore.QSettings.setPath(fmt, QtCore.QSettings.Scope.UserScope, str(home / "settings"))
    QtCore.QSettings("LabAutomation", "App").clear()


@pytest.fixture
def dialog(qtbot):
    from frontend.core.LoadInstruments import LoadInstruments
    from frontend.core.Translator import Translator
    from frontend.ui.InstrumentLibraryDialog import InstrumentLibraryDialog

    li = LoadInstruments()
    assert li.load_instruments(LIBRARY_PATH)
    dlg = InstrumentLibraryDialog(li, translator=Translator())
    qtbot.addWidget(dlg)
    return dlg


def items(dialog, kind):
    found = []
    iterator = QtWidgets.QTreeWidgetItemIterator(dialog.tree_widget)
    while iterator.value():
        data = iterator.value().data(0, ROLE)
        if data and data["type"] == kind:
            found.append(iterator.value())
        iterator += 1
    return found


def count_models(dialog):
    return len(items(dialog, "model"))


def test_the_tree_has_types_series_and_models_with_their_channels(dialog):
    types, series, models = (items(dialog, k) for k in ("instrument_type", "series", "model"))
    assert len(types) >= 5 and series and len(models) >= len(series)
    assert all(m.toolTip(0) == m.text(0) for m in types + series + models)  # the full name
    assert all(m.text(2) for m in models)  # a channel count or N/A for every model


def test_the_experimental_models_follow_the_checkbox_and_it_is_remembered(dialog, qtbot):
    shown = count_models(dialog)
    dialog.experimental_checkbox.setChecked(True)
    assert count_models(dialog) > shown
    assert dialog.settings.value("show_experimental_instruments", False, type=bool) is True
    marked = [m for m in items(dialog, "model") if "[" in m.text(0)]
    assert marked  # the experimental ones carry the label
    dialog.experimental_checkbox.setChecked(False)
    assert count_models(dialog) == shown


def test_selecting_a_type_a_series_and_a_model_shows_their_details(dialog):
    dialog.experimental_checkbox.setChecked(True)
    kind = items(dialog, "instrument_type")[0]
    dialog.on_item_selected(kind, 0)
    text = dialog.details_text.toPlainText()
    assert dialog.get_display_name_for_type(kind.data(0, ROLE)["key"]).upper()[:3] in text.upper()
    series = items(dialog, "series")[0]
    dialog.on_item_selected(series, 0)
    assert series.data(0, ROLE)["data"]["series_id"] in dialog.details_text.toPlainText()
    model = next(m for m in items(dialog, "model") if m.data(0, ROLE)["data"].get("capabilities"))
    dialog.on_item_selected(model, 0)
    details = dialog.details_text.toPlainText()
    assert model.data(0, ROLE)["data"]["id"] in details
    dialog.on_item_selected(None, 0)  # nothing selected: the text stays
    dialog.on_item_selected(QtWidgets.QTreeWidgetItem(["x"]), 0)  # an item without data
    assert dialog.details_text.toPlainText() == details


def test_the_model_details_cover_channels_interfaces_commands_and_notes(dialog):
    dialog.show_model_details({
        "name": "Demo", "manufacturer": "Acme", "id": "DEMO_1", "notes": "bench copy",
        "capabilities": {
            "number_of_channels": 2, "read_voltage": True, "read_current": False,
            "channels": [{"channel_id": "1", "label": "Main"}, "odd"],
        },
        "interface": {"supported_connection_types": [
            {"type": "LXI", "address_format_example": "TCPIP0::{IP}::inst0::INSTR"}]},
        "scpi_commands": {"reset": {"set": {"syntax": "*RST"}}},
    })  # fmt: skip
    text = dialog.details_text.toPlainText()
    for expected in ("DEMO_1", "Acme", "1: Main", "LXI", "TCPIP0::{IP}", "set: *RST", "bench copy"):
        assert expected in text
    dialog.show_model_details({"name": "Bare", "capabilities": {"channels": 4}})
    assert "4" in dialog.details_text.toPlainText()
    dialog.show_model_details({"name": "Count", "capabilities": {"number_of_channels": 3}})
    assert "3" in dialog.details_text.toPlainText()


def test_a_command_is_written_in_every_format_of_the_library(dialog):
    fmt = dialog._format_scpi_command
    assert fmt("*RST") == "*RST"
    assert fmt(None) == dialog._t("ilb_not_supported")
    assert fmt(42) == "N/A" and fmt({}) == "N/A"
    assert fmt({"patch": {"a": 1}}) == "patch: {'a': 1}"
    assert fmt({"set": {"syntax": "VOLT {v}"}, "query": {"syntax": "VOLT?"}}) == (
        "set: VOLT {v} | query: VOLT?"
    )
    steps = {"set": {"steps": [{"text": "A"}, {"op": "delay"}]},
             "query": {"steps": [{"text": "Q"}]}}
    assert fmt(steps) == "set: A ; delay | query: Q"


def test_the_type_name_is_translated_or_made_readable(dialog):
    assert dialog.get_display_name_for_type("some_new_kind") == "Some New Kind"


def fake_type_dialog(monkeypatch, selected, accepted=True):
    from frontend.ui import InstrumentTypeSelectionDialog as module

    class Fake:
        def __init__(self, *args):
            pass

        def exec(self):
            return (
                QtWidgets.QDialog.DialogCode.Accepted
                if accepted
                else QtWidgets.QDialog.DialogCode.Rejected
            )

        def get_selected_type(self):
            return selected

    monkeypatch.setattr(module, "InstrumentTypeSelectionDialog", Fake)


@pytest.mark.parametrize(
    "kind, module_name, class_name",
    [
        ("power_supply", "PowerSupplyInstrumentDialog", "PowerSupplyInstrumentDialog"),
        ("datalogger", "DataloggerInstrumentDialog", "DataloggerInstrumentDialog"),
        ("electronic_load", "AddInstrumentDialog", "AddInstrumentDialog"),
        ("oscilloscope", "AddInstrumentDialog", "AddInstrumentDialog"),  # the generic one
    ],
)
def test_adding_an_instrument_opens_the_dialog_of_its_type_and_reloads(
    dialog, monkeypatch, kind, module_name, class_name
):
    import importlib

    module = importlib.import_module(f"frontend.ui.{module_name}")
    opened = []

    class Fake:
        def __init__(self, *args):
            opened.append(class_name)

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Accepted

    monkeypatch.setattr(module, class_name, Fake)
    fake_type_dialog(monkeypatch, kind)
    boxes = []
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "information", staticmethod(lambda *a, **k: boxes.append(a[2]))
    )
    dialog.add_new_instrument()
    assert opened == [class_name] and len(boxes) == 1  # reloaded: the success message


def test_adding_an_instrument_cancelled_or_with_a_library_that_cannot_reload(dialog, monkeypatch):
    fake_type_dialog(monkeypatch, "power_supply", accepted=False)
    dialog.add_new_instrument()  # cancelled at the type: nothing opens

    import importlib
    import sys

    module = importlib.import_module("frontend.ui.PowerSupplyInstrumentDialog")

    class Accept:
        def __init__(self, *args):
            pass

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Accepted

    monkeypatch.setattr(module, "PowerSupplyInstrumentDialog", Accept)
    fake_type_dialog(monkeypatch, "power_supply")
    problems = []
    lib_module = sys.modules["frontend.ui.InstrumentLibraryDialog"]
    monkeypatch.setattr(
        lib_module, "show_problem",
        lambda parent, title, text, code=None, **k: problems.append(code),
    )
    monkeypatch.setattr(dialog.load_instruments, "load_instruments", lambda path: False)
    dialog.add_new_instrument()
    assert problems == ["LIB-008"]
