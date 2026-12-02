# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The hex / decimal / binary converter: the parsing of what a person types (spaces, underscores,
prefixes, sign) and the three fields that follow each other."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")
pytest.importorskip("pytestqt")

from frontend.ui.HexDecConverterDialog import (  # noqa: E402
    HexDecConverterDialog,
    format_bin,
    format_hex,
    parse_int,
)


@pytest.mark.parametrize(
    "text, base, value",
    [
        ("FF", 16, 255), ("0xff", 16, 255), ("0XFF", 16, 255), (" 0x F F ", 16, 255),
        ("-0x10", 16, -16), ("255", 10, 255), ("-7", 10, -7), ("1_000", 10, 1000),
        ("0b101", 2, 5), ("1010", 2, 10), ("-0b11", 2, -3), ("0", 10, 0),
    ],
)  # fmt: skip
def test_what_a_person_types_is_read(text, base, value):
    assert parse_int(text, base) == value


@pytest.mark.parametrize(
    "text, base", [("", 10), ("   ", 16), ("0x", 16), ("--5", 10), ("-+5", 10), ("12", 2),
                   ("G1", 16), ("1.5", 10), ("+5", 10)],
)  # fmt: skip
def test_what_is_not_a_number_in_the_base_is_refused(text, base):
    with pytest.raises(ValueError):
        parse_int(text, base)


def test_the_formats_keep_the_sign():
    assert format_hex(255) == "0xFF" and format_hex(-255) == "-0xFF" and format_hex(0) == "0x0"
    assert format_bin(5) == "0b101" and format_bin(-5) == "-0b101" and format_bin(0) == "0b0"


@pytest.fixture
def dialog(qtbot, monkeypatch, tmp_path):
    from PyQt6.QtCore import QSettings

    for fmt in (QSettings.Format.NativeFormat, QSettings.Format.IniFormat):
        QSettings.setPath(fmt, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    QSettings("LabAutomation", "App").clear()
    dlg = HexDecConverterDialog()
    qtbot.addWidget(dlg)
    return dlg


def type_in(field, text):
    field.setText(text)
    field.textEdited.emit(text)  # what the keyboard does


def test_the_other_two_fields_follow_the_one_that_is_edited(dialog):
    type_in(dialog.hex_edit, "ff")
    assert (dialog.dec_edit.text(), dialog.bin_edit.text()) == ("255", "0b11111111")
    type_in(dialog.dec_edit, "-10")
    assert (dialog.hex_edit.text(), dialog.bin_edit.text()) == ("-0xA", "-0b1010")
    type_in(dialog.bin_edit, "0b1000")
    assert (dialog.hex_edit.text(), dialog.dec_edit.text()) == ("0x8", "8")
    assert dialog.status_label.text() == ""


def test_a_wrong_value_says_so_and_clears_the_others(dialog):
    type_in(dialog.dec_edit, "42")
    type_in(dialog.hex_edit, "xyz")
    assert dialog.status_label.text() and dialog.dec_edit.text() == ""
    assert dialog.bin_edit.text() == "" and dialog.hex_edit.text() == "xyz"  # what was typed stays
    type_in(dialog.hex_edit, "2a")  # fixed: the message goes
    assert dialog.status_label.text() == "" and dialog.dec_edit.text() == "42"


def test_clearing_a_field_clears_the_others(dialog):
    type_in(dialog.dec_edit, "9")
    type_in(dialog.dec_edit, "  ")
    assert dialog.hex_edit.text() == "" and dialog.bin_edit.text() == ""
    assert dialog.status_label.text() == ""


def test_an_edit_made_by_the_program_does_not_loop(dialog):
    dialog._updating = True
    type_in(dialog.dec_edit, "9")  # ignored while the other fields are being written
    assert dialog.hex_edit.text() == ""


def test_the_title_has_a_default_and_a_translator_can_be_given(qtbot):
    class Plain:
        def t(self, key):
            return key  # no translation: the key comes back

    dlg = HexDecConverterDialog(translator=Plain())
    qtbot.addWidget(dlg)
    assert dlg.windowTitle() == "Hex/Dec Converter"
