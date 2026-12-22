# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The address editor: the WaveForms device list, picking an instrument from the GPIB bus,
choosing the adapter of an existing address, and the errors of building an address (no screen
needed). The other parts are in ``test_gpib_adapter_dialog.py`` and
``test_function_generator_type.py``."""

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtCore import QSettings  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel, QMessageBox  # noqa: E402

from frontend.core import gpib_settings  # noqa: E402
from frontend.core.LoadInstruments import LoadInstruments  # noqa: E402
from frontend.ui import GpibDevicePickerDialog as picker_module  # noqa: E402
from frontend.ui.AddressEditorDialog import AddressEditorDialog  # noqa: E402
from ola.gpib_adapter import BusDevice, GpibAdapterConfig, GpibError  # noqa: E402


class NoLibrary:
    def find_instrument(self, **kwargs):
        return None


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def adapters(tmp_path):
    """Three adapters (GPIB0, GPIB1, a Prologix on COM5) in temporary settings."""
    for fmt in (QSettings.Format.NativeFormat, QSettings.Format.IniFormat):
        QSettings.setPath(fmt, QSettings.Scope.UserScope, str(tmp_path / "app"))
    settings = QSettings("LabAutomation", "App")
    settings.clear()
    gpib_settings.save_adapters(
        [
            GpibAdapterConfig(name="Main", board=0),
            GpibAdapterConfig(name="Second", board=1),
            GpibAdapterConfig(name="Prologix", profile="prologix_usb", port="COM5"),
        ],
        settings,
    )
    yield settings
    settings.clear()


@pytest.fixture
def warnings(monkeypatch):
    seen = []
    monkeypatch.setattr(
        QMessageBox, "warning", staticmethod(lambda parent, title, text: seen.append(text))
    )
    return seen


def editor(address="", library=None, kind="x"):
    entry = {"visa_address": address, "instrument_type": kind}
    return AddressEditorDialog(entry, library or NoLibrary())


def gpib_editor(address=""):
    dialog = editor(address)
    dialog.conn_combo.setCurrentText("GPIB")
    return dialog


# ---------------------------------------------------------------- WaveForms
SERIES = {
    "series_id": "Digilent_AnalogDiscovery_Series",
    "models": [
        {
            "id": "FGEN_Digilent_AnalogDiscovery2",
            "interface": {
                "supported_connection_types": [
                    {"type": "WAVEFORMS", "address_format_example": "DWF::<serial number>"}
                ]
            },
        }
    ],
}


def dwf_library(tmp_path):
    path = tmp_path / "lib.json"
    path.write_text(json.dumps({"function_generators_series": [SERIES]}), encoding="utf-8")
    library = LoadInstruments()
    assert library.load_instruments(str(path))
    return library


def dwf_entry():
    return {
        "instrument_type": "function_generator",
        "series": "Digilent_AnalogDiscovery_Series",
        "model_id": "FGEN_Digilent_AnalogDiscovery2",
    }


def test_the_connected_waveforms_devices_are_suggested_for_the_serial(app, tmp_path, monkeypatch):
    from ola.drivers import waveforms

    class Api:
        def __init__(self, library):
            pass

        def enumerate(self):
            return [{"serial": "SN:210321A1B2C3"}, {"serial": "210321FFFF"}]

    monkeypatch.setattr(waveforms, "load_library", lambda: object())
    monkeypatch.setattr(waveforms, "DwfApi", Api)
    dialog = AddressEditorDialog(dwf_entry(), dwf_library(tmp_path))
    completer = dialog.fields["serial"].completer()
    assert completer is not None
    assert completer.model().stringList() == ["210321A1B2C3", "210321FFFF"]  # without "SN:"


def test_without_the_waveforms_runtime_the_serial_is_just_typed(app, tmp_path, monkeypatch):
    from ola.drivers import waveforms

    def missing():
        raise OSError("libdwf not found")

    monkeypatch.setattr(waveforms, "load_library", missing)
    dialog = AddressEditorDialog(dwf_entry(), dwf_library(tmp_path))
    assert dialog.fields["serial"].completer() is None
    dialog.fields["serial"].setText("ABC")
    assert dialog.get_address() == "DWF::ABC"


# ---------------------------------------------------------------- GPIB bus picker
class FakePicker:
    chosen = None
    answer = 1
    adapter = None

    def __init__(self, adapter, translator, parent):
        type(self).adapter = adapter

    def exec(self):
        return type(self).answer


@pytest.fixture
def picker(monkeypatch):
    FakePicker.chosen = BusDevice(address=7, resource="GPIB1::7::INSTR")
    FakePicker.answer = 1
    FakePicker.adapter = None
    monkeypatch.setattr(picker_module, "GpibDevicePickerDialog", FakePicker)
    return FakePicker


def test_picking_from_the_bus_fills_the_address_of_the_selected_adapter(app, picker):
    dialog = gpib_editor()
    dialog.adapter_combo.setCurrentIndex(1)
    dialog.pick_from_bus()
    assert picker.adapter is dialog.gpib_adapters[1] and picker.adapter.board == 1
    assert dialog.fields["gpib_addr"].text() == "7"


@pytest.mark.parametrize("answer,chosen", [(0, "device"), (1, None)])
def test_cancelling_the_bus_picker_keeps_the_address(app, picker, answer, chosen):
    dialog = gpib_editor()
    dialog.fields["gpib_addr"].setText("3")
    picker.answer = answer
    picker.chosen = BusDevice(address=9, resource="GPIB0::9::INSTR") if chosen else None
    dialog.pick_from_bus()
    assert dialog.fields["gpib_addr"].text() == "3"


# ---------------------------------------------------------------- adapter of an address
def test_a_type_that_is_not_gpib_has_no_adapter(app):
    dialog = editor("TCPIP0::192.168.1.5::inst0::INSTR")
    assert dialog.adapter_combo is None and dialog.gpib_adapter is None
    dialog.select_gpib_adapter("GPIB1::5::INSTR")  # nothing to select: no error


@pytest.mark.parametrize(
    "address",
    [
        "GPIB5::7::INSTR",  # no adapter has board 5: the selection stays
        "GPIB1::INSTR",  # no instrument address
        "PROLOGIX::COM9::7::INSTR",  # no Prologix on COM9
        "PROLOGIX::broken",  # not a valid Prologix address
    ],
)
def test_an_address_no_adapter_matches_leaves_the_selection(app, address):
    dialog = gpib_editor()
    dialog.adapter_combo.setCurrentIndex(1)
    dialog.select_gpib_adapter(address)
    assert dialog.adapter_combo.currentIndex() == 1


def test_the_adapter_of_a_prologix_address_is_found_by_its_port(app):
    dialog = gpib_editor()
    dialog.select_gpib_adapter("prologix::com5::3::INSTR")  # the port is compared ignoring case
    assert dialog.adapter_combo.currentIndex() == 2


# ---------------------------------------------------------------- errors of the address
@pytest.mark.parametrize("value", ["", "0", "31", "abc", "-4"])
def test_a_gpib_address_must_be_between_1_and_30(app, warnings, value):
    dialog = gpib_editor()
    dialog.fields["gpib_addr"].setText(value)
    assert dialog.get_address() is None
    assert warnings and "1 to 30" in warnings[0]


def test_an_adapter_that_cannot_make_the_address_is_reported(app, warnings):
    dialog = gpib_editor()
    dialog.fields["gpib_addr"].setText("5")

    def refuse(pad):
        raise GpibError("[GPIB-006] bad adapter")

    dialog.gpib_adapters[0] = SimpleNamespace(name="Main", address=refuse)
    dialog.adapter_combo.setCurrentIndex(0)
    assert dialog.get_address() is None
    assert warnings == ["[GPIB-006] bad adapter"]


def test_a_template_with_an_unknown_field_is_reported(app, warnings):
    dialog = editor("")
    dialog.conn_combo.setCurrentText("LXI (VXI-11)")
    dialog.templates["LXI (VXI-11)"] = "TCPIP0::{ip}::{no_such_field}::INSTR"
    assert dialog.get_address() is None
    assert warnings and "no_such_field" in warnings[0]


def test_a_serial_port_that_is_not_a_port_is_reported(app, warnings):
    dialog = editor("")
    dialog.conn_combo.setCurrentText("SERIAL")
    dialog.fields["com_port"].setText("not a port!")
    assert dialog.get_address() is None
    assert warnings and "serial port" in warnings[0]


# ---------------------------------------------------------------- the type of an existing address
@pytest.mark.parametrize(
    "address,kind",
    [
        ("ASRL3::INSTR", "SERIAL"),
        ("TCPIP0::192.168.1.5::inst0::INSTR", "LXI (VXI-11)"),
        ("TCPIP0::192.168.1.5::hislip0::INSTR", "LXI (HiSLIP)"),
        ("TCPIP0::192.168.1.5::5025::SOCKET", "LXI (Socket)"),
        ("USB0::0x0957::0x2007::MY1::INSTR", "USB-TMC"),
        ("GPIB0::7::INSTR", "GPIB"),
    ],
)
def test_an_existing_address_opens_on_its_connection_type(app, address, kind):
    dialog = editor(address)
    assert dialog.conn_combo.currentText() == kind
    assert dialog.get_address() == address  # nothing changed: the same address back


def test_an_address_the_model_does_not_list_is_kept_and_reported(app):
    dialog = editor("ASRL3::INSTR")
    dialog.templates = {"LXI (VXI-11)": "TCPIP0::{ip}::inst0::INSTR"}
    dialog.address_type = dialog.type_of_address(dialog.address)
    dialog.conn_combo.clear()
    dialog.conn_combo.addItems(list(dialog.templates))
    assert dialog.address_type is None
    assert dialog.get_address() == "ASRL3::INSTR"  # the empty fields do not replace it
    dialog.fields["ip"].setText("10.0.0.2")
    assert dialog.get_address() == "TCPIP0::10.0.0.2::inst0::INSTR"


def test_the_labels_of_the_fields_are_translated(app):
    dialog = editor("TCPIP0::192.168.1.5::inst0::INSTR")
    labels = [
        dialog.fields_layout.labelForField(edit).text() for edit in dialog.fields.values()
    ]
    assert labels == ["IP address"]


# ---------------------------------------------------------------- USB logic analyzer
def usb_library(tmp_path):
    series = {
        "series_id": "WeAct_LogicAnalyzer_V2_Series",
        "models": [
            {
                "id": "LA_WeAct_LogicAnalyzerV2",
                "interface": {
                    "supported_connection_types": [
                        {
                            "type": "USB",
                            "address_format_example": "USB::1A86::5537::<serial number>",
                        }
                    ]
                },
            }
        ],
    }
    path = tmp_path / "lib.json"
    path.write_text(json.dumps({"logic_analyzers_series": [series]}), encoding="utf-8")
    library = LoadInstruments()
    assert library.load_instruments(str(path))
    return library


def test_the_usb_logic_analyzer_address(app, tmp_path):
    entry = {
        "instrument_type": "logic_analyzer",
        "series": "WeAct_LogicAnalyzer_V2_Series",
        "model_id": "LA_WeAct_LogicAnalyzerV2",
    }
    dialog = AddressEditorDialog(entry, usb_library(tmp_path))
    assert dialog.conn_combo.currentText() == "USB"
    assert dialog.get_address() == "USB"  # empty: the first device found
    dialog.fields["serial"].setText("B5ABCD")
    assert dialog.get_address() == "USB::1A86::5537::B5ABCD"


# ---------------------------------------------------------------- LAN protocols of a model
def lan_editor(tmp_path, connections, address=""):
    series = {
        "series_id": "S",
        "models": [{"id": "M", "interface": {"supported_connection_types": connections}}],
    }
    path = tmp_path / "lib.json"
    path.write_text(json.dumps({"power_supplies_series": [series]}), encoding="utf-8")
    library = LoadInstruments()
    assert library.load_instruments(str(path))
    entry = {
        "instrument_type": "power_supply",
        "series": "S",
        "model_id": "M",
        "visa_address": address,
    }
    return AddressEditorDialog(entry, library)


HISLIP_MODEL = [
    {
        "type": "LXI",
        "address_format_example": "TCPIP0::{IP_ADDRESS}::inst0::INSTR",
        "transports": [
            {"kind": "vxi11"},
            {"kind": "hislip"},
            {"kind": "raw_socket", "port": 8003},
        ],
    },
    {"type": "USB-TMC"},
]


def types_of(dialog):
    return [dialog.conn_combo.itemText(i) for i in range(dialog.conn_combo.count())]


def texts_of(dialog):
    return " ".join(label.text() for label in dialog.findChildren(QLabel))


def test_the_lan_protocols_of_the_library_are_offered(app, tmp_path):
    dialog = lan_editor(tmp_path, HISLIP_MODEL)
    assert types_of(dialog) == ["LXI (VXI-11)", "LXI (HiSLIP)", "LXI (Socket)", "USB-TMC"]
    dialog.conn_combo.setCurrentText("LXI (HiSLIP)")
    dialog.fields["ip"].setText("10.0.0.5")
    assert dialog.get_address() == "TCPIP0::10.0.0.5::hislip0::INSTR"
    assert "⚠️" not in texts_of(dialog)
    dialog.conn_combo.setCurrentText("LXI (Socket)")
    dialog.fields["ip"].setText("10.0.0.5")
    assert dialog.get_address() == "TCPIP0::10.0.0.5::8003::SOCKET"  # the port of the library


def test_a_protocol_the_library_does_not_list_is_offered_with_a_warning(app, tmp_path):
    dialog = lan_editor(tmp_path, [{"type": "LXI"}, {"type": "GPIB"}])
    assert types_of(dialog) == ["LXI (VXI-11)", "GPIB", "LXI (HiSLIP)", "LXI (Socket)"]
    assert "HiSLIP" not in texts_of(dialog)
    dialog.conn_combo.setCurrentText("LXI (HiSLIP)")
    assert "⚠️" in texts_of(dialog) and "HiSLIP" in texts_of(dialog)


def test_an_instrument_with_only_a_raw_socket_gets_a_visa_address(app, tmp_path):
    connections = [{"type": "LXI raw socket", "address_format_example": "{IP_ADDRESS}"}]
    dialog = lan_editor(tmp_path, connections)
    assert types_of(dialog) == ["LXI (Socket)"]
    dialog.fields["ip"].setText("10.0.0.5")
    dialog.fields["port"].setText("3000")
    assert dialog.get_address() == "TCPIP0::10.0.0.5::3000::SOCKET"


@pytest.mark.parametrize(
    "address,kind",
    [
        ("TCPIP::10.0.0.5::hislip0,4880::INSTR", "LXI (HiSLIP)"),  # as the scan writes it
        ("TCPIP::10.0.0.5::INSTR", "LXI (VXI-11)"),
        ("TCPIP0::10.0.0.5::9000::SOCKET", "LXI (Socket)"),
    ],
)
def test_the_form_of_an_existing_lan_address_is_kept(app, tmp_path, address, kind):
    dialog = lan_editor(tmp_path, HISLIP_MODEL, address)
    assert dialog.conn_combo.currentText() == kind
    assert dialog.get_address() == address
    dialog.fields["ip"].setText("10.0.0.6")
    assert dialog.get_address() == address.replace("10.0.0.5", "10.0.0.6")


def test_a_foreign_address_survives_the_port_of_the_library(app, tmp_path):
    dialog = lan_editor(tmp_path, HISLIP_MODEL, "ASRL3::INSTR")
    dialog.conn_combo.setCurrentText("LXI (Socket)")
    assert dialog.get_address() == "ASRL3::INSTR"


# ---------------------------------------------------------------- LAN addresses that are checked
@pytest.mark.parametrize(
    "address",
    [
        "TCPIP0::1.2.3.4::hislip0",  # VISA allows leaving out ::INSTR
        "TCPIP1::1.2.3.4::5025::SOCKET",
        "TCPIP::1.2.3.4::5025::SOCKET",
        "tcpip0::1.2.3.4::INST0::instr",
        "TCPIP0::1.2.3.4::gpib0,7::INSTR",  # a LAN to GPIB gateway
    ],
)
def test_a_lan_address_that_is_not_edited_is_not_rewritten(app, address):
    assert editor(address).get_address() == address


def test_an_address_of_another_protocol_is_kept_until_something_changes(app, tmp_path):
    socket_only = [{"type": "LXI raw socket"}]
    dialog = lan_editor(tmp_path, socket_only, "TCPIP0::1.2.3.4::inst0::INSTR")
    assert dialog.get_address() == "TCPIP0::1.2.3.4::inst0::INSTR"
    dialog.fields["port"].setText("5025")
    assert dialog.get_address() == "TCPIP0::1.2.3.4::5025::SOCKET"


def test_a_new_port_keeps_the_board(app):
    dialog = editor("TCPIP1::1.2.3.4::5025::SOCKET")
    dialog.fields["port"].setText("5555")
    assert dialog.get_address() == "TCPIP1::1.2.3.4::5555::SOCKET"


@pytest.mark.parametrize("port", ["", "0", "99999", "abc"])
def test_a_socket_needs_a_valid_port(app, warnings, port):
    dialog = editor()
    dialog.conn_combo.setCurrentText("LXI (Socket)")
    dialog.fields["ip"].setText("1.2.3.4")
    dialog.fields["port"].setText(port)
    assert dialog.get_address() is None
    assert warnings and "65535" in warnings[0]


@pytest.mark.parametrize("host", ["", "1.2.3", "1.2.3.400", "my scope", "1.2.3.4::inst0"])
def test_a_lan_address_needs_a_valid_host(app, warnings, host):
    dialog = editor()
    dialog.conn_combo.setCurrentText("LXI (HiSLIP)")
    dialog.fields["ip"].setText(host)
    assert dialog.get_address() is None
    assert warnings and "IP address" in warnings[0]


@pytest.mark.parametrize("label", ["LXI (VXI-11)", "LXI (HiSLIP)", "LXI (Socket)"])
@pytest.mark.parametrize("host", [" 1.2.3.4 ", "scope.lab"])
def test_the_validator_accepts_what_the_editor_makes(app, label, host):
    from frontend.core.validator import is_valid_visa_address

    dialog = editor()
    dialog.conn_combo.setCurrentText(label)
    dialog.fields["ip"].setText(host)
    if "port" in dialog.fields:
        dialog.fields["port"].setText("5025")
    address = dialog.get_address()
    assert host.strip() in address and " " not in address
    assert is_valid_visa_address(address)
