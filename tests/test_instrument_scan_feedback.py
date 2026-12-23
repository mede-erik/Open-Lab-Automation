# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The window "Instruments found (VISA)" of the instrument editor never stays silent.

Pressing *Set on the selected instrument* used to do nothing, without a word, when no
instrument was selected in the list of the editor, when the file had none, or when the instrument
was a manual one; and when it worked the window stayed open and nothing showed that the address
had been set. Now the window says what the button will do (or why it cannot), and closes after
setting the address.
"""

import json
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")

from PyQt6.QtCore import QSettings  # noqa: E402
from PyQt6.QtWidgets import (  # noqa: E402
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
)

from frontend.core.LoadInstruments import LoadInstruments  # noqa: E402
from frontend.ui import InstrumentConfigDialog as module  # noqa: E402
from frontend.ui.InstrumentConfigDialog import InstrumentConfigDialog  # noqa: E402
from tests.conftest import LIBRARY_PATH  # noqa: E402

pytestmark = pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available")

FOUND = "TCPIP0::192.168.1.77::inst0::INSTR"
PSU = {
    "instrument_type": "power_supply",
    "instance_name": "PSU",
    "model_id": "PSU_Keysight_E36312A",
    "num_channels": 3,
    "visa_address": "TCPIP0::1.1.1.1::inst0::INSTR",
    "channels": [],
}
LOAD = {
    "instrument_type": "electronic_load",
    "instance_name": "LOAD",
    "is_manual": True,
    "num_channels": 1,
    "channels": [{"enabled": True, "name": "CH1", "max_current": 10.0, "max_voltage": 60.0}],
}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    """Settings in a temporary folder and no blocking message box."""
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path / "settings")
    )
    QSettings("LabAutomation", "App").clear()
    for kind in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(
            QMessageBox, kind, staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
        )


class FakeResource:
    def query(self, command):
        return "ACME,SCOPE,1,1"

    def close(self):
        pass


def fake_visa(addresses):
    class Manager:
        def __init__(self, *args):
            pass

        def list_resources(self, query="?*::INSTR"):
            return tuple(addresses)

        def open_resource(self, address):
            return FakeResource()

    return SimpleNamespace(ResourceManager=Manager)


def open_scan(monkeypatch, tmp_path, entries, row, found=(FOUND,), act=None):
    """Open the editor on a file with ``entries``, select ``row`` in its list (None: nothing),
    open the scan window and run ``act(window)`` in it. Returns (editor, file path, window)."""
    library = LoadInstruments()
    assert library.load_instruments(LIBRARY_PATH)
    if found is not None:  # None keeps the fake pyvisa the test set itself
        monkeypatch.setattr(module, "pyvisa", fake_visa(found))
    monkeypatch.setattr(module, "PYVISA_AVAILABLE", True)
    path = tmp_path / "lab.inst"
    path.write_text(json.dumps({"instruments": entries}), encoding="utf-8")
    editor = InstrumentConfigDialog(str(path), library)
    editor.list_widget.setCurrentRow(-1 if row is None else row)
    seen = {}

    def fake_exec(self):
        seen["window"] = self
        if act is not None:
            act(self)
        return self.result() or QDialog.DialogCode.Rejected

    monkeypatch.setattr(QDialog, "exec", fake_exec)
    editor.open_network_scan_dialog()
    return editor, path, seen["window"]


def parts(window):
    buttons = {b.text(): b for b in window.findChildren(QPushButton)}
    status = [w.text() for w in window.findChildren(QLabel) if w.text()]
    return buttons["Set on the selected instrument"], status, window.findChild(QTableWidget)


def saved(path):
    return json.loads(path.read_text(encoding="utf-8"))["instruments"]


def test_setting_the_address_closes_the_window_and_the_editor_shows_it(
    app, tmp_path, monkeypatch
):
    def act(window):
        button, status, table = parts(window)
        assert not button.isEnabled()  # no row selected yet
        assert "PSU" in status[-1] and "Select an instrument" in status[-1]
        table.setCurrentCell(0, 0)
        button, status, _ = parts(window)
        assert button.isEnabled() and FOUND in status[-1] and "PSU" in status[-1]
        button.click()

    editor, path, window = open_scan(monkeypatch, tmp_path, [PSU], 0, act=act)
    assert window.result() == QDialog.DialogCode.Accepted  # it closed
    assert saved(path)[0]["visa_address"] == FOUND
    assert editor.addr_label.text() == FOUND  # what the editor behind now shows


def test_a_double_click_on_the_row_sets_the_address_too(app, tmp_path, monkeypatch):
    def act(window):
        table = window.findChild(QTableWidget)
        table.setCurrentCell(0, 0)
        table.cellDoubleClicked.emit(0, 0)

    _, path, window = open_scan(monkeypatch, tmp_path, [PSU], 0, act=act)
    assert window.result() == QDialog.DialogCode.Accepted
    assert saved(path)[0]["visa_address"] == FOUND


def test_with_nothing_selected_in_the_editor_the_window_still_works(app, tmp_path, monkeypatch):
    """The target is chosen in the window itself: no need to select it in the editor first."""

    def act(window):
        button, status, table = parts(window)
        table.setCurrentCell(0, 0)  # a plain click on the row
        button, status, _ = parts(window)
        assert button.isEnabled() and FOUND in status[-1] and "PSU" in status[-1]
        button.click()

    editor, path, window = open_scan(monkeypatch, tmp_path, [PSU], None, act=act)
    assert window.result() == QDialog.DialogCode.Accepted
    assert saved(path)[0]["visa_address"] == FOUND
    assert editor.current_instrument is editor.instruments[0]  # the editor now shows it


def test_the_address_goes_to_the_instrument_chosen_in_the_window(app, tmp_path, monkeypatch):
    other = dict(PSU, instance_name="PSU2", visa_address="TCPIP0::2.2.2.2::inst0::INSTR")

    def act(window):
        combo = window.findChild(QComboBox)
        assert [combo.itemText(i) for i in range(combo.count())] == ["PSU", "PSU2"]
        combo.setCurrentIndex(1)
        window.findChild(QTableWidget).setCurrentCell(0, 0)
        parts(window)[0].click()

    _, path, _ = open_scan(monkeypatch, tmp_path, [PSU, other], 0, act=act)
    assert saved(path)[0]["visa_address"] == PSU["visa_address"]
    assert saved(path)[1]["visa_address"] == FOUND


def test_with_an_empty_file_the_window_says_there_is_no_instrument(app, tmp_path, monkeypatch):
    def act(window):
        window.findChild(QTableWidget).setCurrentCell(0, 0)
        button, status, _ = parts(window)
        assert not button.isEnabled() and "has no instrument yet" in status[-1]

    _, path, _ = open_scan(monkeypatch, tmp_path, [], None, act=act)
    assert saved(path) == []


def test_a_manual_instrument_is_not_offered_as_target(app, tmp_path, monkeypatch):
    def act(window):
        window.findChild(QTableWidget).setCurrentCell(0, 0)
        button, status, _ = parts(window)
        assert not button.isEnabled()
        assert "has no instrument yet" in status[-1]
        assert window.findChild(QComboBox).count() == 0  # a manual instrument is not offered

    _, path, _ = open_scan(monkeypatch, tmp_path, [LOAD], 0, act=act)
    assert "visa_address" not in saved(path)[0]


def test_when_nothing_is_found_the_window_says_so(app, tmp_path, monkeypatch):
    def act(window):
        button, status, table = parts(window)
        assert table.rowCount() == 0 and not button.isEnabled()
        assert "No instrument found" in status[-1]

    open_scan(monkeypatch, tmp_path, [PSU], 0, found=(), act=act)


def test_the_kind_boxes_choose_what_is_shown(app, tmp_path, monkeypatch):
    """Every kind is shown at the start; unchecking a kind hides it, checking it shows it again."""
    found = (
        FOUND,
        "USB0::0x2A8D::0x0001::SN1::INSTR",
        "ASRL3::INSTR",
        "GPIB0::7::INSTR",
    )

    def shown(window):
        table = window.findChild(QTableWidget)
        return [table.item(r, 1).text().split("::")[0] for r in range(table.rowCount())]

    def act(window):
        boxes = {c.text(): c for c in window.findChildren(QCheckBox)}
        assert set(boxes) == {"USB", "LAN", "RS232", "GPIB"}
        assert all(c.isChecked() for c in boxes.values())
        assert shown(window) == ["TCPIP0", "USB0", "ASRL3", "GPIB0"]
        boxes["USB"].setChecked(False)
        boxes["RS232"].setChecked(False)
        assert shown(window) == ["TCPIP0", "GPIB0"]
        boxes["USB"].setChecked(True)
        assert shown(window) == ["TCPIP0", "USB0", "GPIB0"]
        boxes["LAN"].setChecked(False)
        boxes["GPIB"].setChecked(False)
        assert shown(window) == ["USB0"]

    open_scan(monkeypatch, tmp_path, [PSU], 0, found=found, act=act)


def test_a_hidden_row_cannot_be_applied_and_the_button_follows(app, tmp_path, monkeypatch):
    found = (FOUND, "USB0::0x2A8D::0x0001::SN1::INSTR")

    def act(window):
        table = window.findChild(QTableWidget)
        table.selectRow(0)  # the LAN one
        assert parts(window)[0].isEnabled()
        {c.text(): c for c in window.findChildren(QCheckBox)}["LAN"].setChecked(False)
        button, status, table = parts(window)
        assert table.rowCount() == 1 and table.currentRow() in (-1, 0)
        if table.currentRow() < 0:
            assert not button.isEnabled()

    open_scan(monkeypatch, tmp_path, [PSU], 0, found=found, act=act)


def test_a_real_mouse_click_on_a_row_enables_the_button(app, tmp_path, monkeypatch):
    """What happens on a screen: a click on the 5th row of the table (nothing selected in the
    editor behind) selects the whole row and the button becomes available."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    found = tuple(f"TCPIP0::192.168.1.{n}::inst0::INSTR" for n in range(1, 8))

    def act(window):
        window.show()
        table = window.findChild(QTableWidget)
        assert not parts(window)[0].isEnabled()
        for column in (0, 1, 2):  # any cell of the row
            table.clearSelection()
            table.setCurrentCell(-1, -1)
            rect = table.visualRect(table.model().index(4, column))
            QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
            button, status, _ = parts(window)
            assert table.currentRow() == 4 and button.isEnabled(), column
            assert "192.168.1.5" in status[-1]
        parts(window)[0].click()

    _, path, window = open_scan(monkeypatch, tmp_path, [PSU], None, found=found, act=act)
    assert saved(path)[0]["visa_address"] == "TCPIP0::192.168.1.5::inst0::INSTR"


def idn_visa(answers):
    """A fake pyvisa where every address answers its own *IDN?."""

    class Resource:
        def __init__(self, address):
            self.address = address

        def query(self, command):
            return answers[self.address]

        def close(self):
            pass

    class Manager:
        def __init__(self, *args):
            pass

        def list_resources(self, query="?*::INSTR"):
            return tuple(answers)

        def open_resource(self, address):
            return Resource(address)

    return SimpleNamespace(ResourceManager=Manager)


KNOWN = "TCPIP0::192.168.1.20::inst0::INSTR"
UNKNOWN = "USB0::0x1234::0x5678::SN9::INSTR"
ANSWERS = {KNOWN: "Keysight Technologies,E36312A,MY0001,1.0", UNKNOWN: "ACME,NOTHING,1,1"}


def test_checked_instruments_found_are_added_to_an_empty_file(app, tmp_path, monkeypatch):
    """A fresh file: the model is recognised from *IDN?, the row is checked and added."""
    monkeypatch.setattr(module, "pyvisa", idn_visa(ANSWERS))

    def act(window):
        table = window.findChild(QTableWidget)
        buttons = {b.text(): b for b in window.findChildren(QPushButton)}
        add = buttons["Add the checked instruments"]
        assert not add.isEnabled()  # nothing checked yet
        rows = {table.item(r, 1).text(): r for r in range(table.rowCount())}
        assert "E36312A" in table.item(rows[KNOWN], 4).text()
        assert "not recognised" in table.item(rows[UNKNOWN], 4).text()
        unknown_box = table.item(rows[UNKNOWN], 0)
        assert not unknown_box.flags() & Qt.ItemFlag.ItemIsUserCheckable  # cannot be added
        table.item(rows[KNOWN], 0).setCheckState(Qt.CheckState.Checked)
        assert add.isEnabled()
        assert "1 instrument" in [w.text() for w in window.findChildren(QLabel) if w.text()][-1]
        add.click()

    from PyQt6.QtCore import Qt

    editor, path, window = open_scan(monkeypatch, tmp_path, [], None, found=None, act=act)
    assert window.result() == QDialog.DialogCode.Accepted
    entries = saved(path)
    assert len(entries) == 1
    assert entries[0]["model_id"] == "PSU_Keysight_E36312A"
    assert entries[0]["instrument_type"] == "power_supply"
    assert entries[0]["visa_address"] == KNOWN
    assert entries[0]["instance_name"] == "E36312A"
    assert editor.current_instrument is editor.instruments[0]  # the editor shows it


def test_an_instrument_already_in_the_file_cannot_be_added_twice(app, tmp_path, monkeypatch):
    from PyQt6.QtCore import Qt

    monkeypatch.setattr(module, "pyvisa", idn_visa({KNOWN: ANSWERS[KNOWN]}))
    present = dict(PSU, visa_address=KNOWN)

    def act(window):
        table = window.findChild(QTableWidget)
        assert "already in the file" in table.item(0, 4).text()
        assert not table.item(0, 0).flags() & Qt.ItemFlag.ItemIsUserCheckable

    _, path, _ = open_scan(monkeypatch, tmp_path, [present], 0, found=None, act=act)
    assert len(saved(path)) == 1


def test_checks_survive_hiding_and_showing_a_kind(app, tmp_path, monkeypatch):
    from PyQt6.QtCore import Qt

    monkeypatch.setattr(module, "pyvisa", idn_visa({KNOWN: ANSWERS[KNOWN]}))

    def act(window):
        table = window.findChild(QTableWidget)
        table.item(0, 0).setCheckState(Qt.CheckState.Checked)
        lan = {c.text(): c for c in window.findChildren(QCheckBox)}["LAN"]
        lan.setChecked(False)
        assert table.rowCount() == 0
        lan.setChecked(True)
        assert table.item(0, 0).checkState() == Qt.CheckState.Checked

    open_scan(monkeypatch, tmp_path, [], None, found=None, act=act)
