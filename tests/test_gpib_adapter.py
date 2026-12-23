# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""GPIB adapters engine (``ola.gpib_adapter``): configuration, driver check, bus scan and bus
operations, against a fake VISA resource manager and a fake Prologix adapter."""

import json
import os
import re
import threading
import time
from contextlib import closing

import pytest

pytest.importorskip("pyvisa")

from ola import gpib_adapter as ga  # noqa: E402
from ola.errors import TransportTimeout  # noqa: E402
from ola.gpib_adapter import GpibAdapterConfig, GpibError  # noqa: E402
from tests.fake_instrument import FakePrologix  # noqa: E402

LANG_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend", "lang", "modules", "gpib")


# ----- a fake VISA library with a GPIB bus -------------------------------------------------------
class FakeBus:
    """Board ``GPIB<board>`` with instruments: address -> reply(command) -> bytes or None."""

    def __init__(self, devices, board=0, listed=(), library="Visa Library at ktvisa32.dll"):
        self.devices, self.board, self.listed = dict(devices), board, list(listed)
        self.library = library
        self.ifc = 0
        self.ren = []
        self.opened = []


class FakeResource:
    def __init__(self, bus, name):
        self.bus, self.name = bus, name
        self.timeout = 1000
        self.read_termination = None
        self.write_termination = None
        m = re.match(r"GPIB\d+::(\d+)::INSTR", name)
        self.addr = int(m.group(1)) if m else None
        self._out = b""

    def write_raw(self, data):
        reply = self.bus.devices.get(self.addr)
        answer = reply(bytes(data).rstrip(b"\n")) if reply else None
        if answer:
            self._out += answer

    def read_raw(self):
        if not self._out:
            raise TransportTimeout("[TRN-003] timeout waiting for the instrument")
        term = (self.read_termination or "\n").encode()
        i = self._out.find(term)
        end = len(self._out) if i < 0 else i + len(term)
        data, self._out = self._out[:end], self._out[end:]
        return data

    def read_bytes(self, n, break_on_termchar=False):
        if len(self._out) < n:
            raise TransportTimeout("[TRN-003] timeout waiting for the instrument")
        data, self._out = self._out[:n], self._out[n:]
        return data

    def send_ifc(self):
        self.bus.ifc += 1

    def control_ren(self, mode):
        self.bus.ren.append(mode)

    def close(self):
        pass


class FakeRM:
    def __init__(self, bus):
        self.bus = bus
        self.visalib = bus.library

    def list_resources(self, query="?*::INSTR"):
        b = self.bus.board
        if query == "GPIB?*::INTFC":
            return (f"GPIB{b}::INTFC",)
        if query == f"GPIB{b}::?*::INSTR":
            return tuple(f"GPIB{b}::{a}::INSTR" for a in self.bus.listed)
        return ()

    def open_resource(self, name):
        if not name.upper().startswith(f"GPIB{self.bus.board}::"):
            raise ValueError(f"VI_ERROR_RSRC_NFOUND: {name}")
        self.bus.opened.append(name)
        return FakeResource(self.bus, name)


def answers(table):
    """reply() of an instrument that answers ``table[command]``."""

    def reply(cmd):
        text = table.get(cmd.decode())
        return (text + "\n").encode() if text else None

    return reply


@pytest.fixture
def bus():
    return FakeBus(
        {
            5: answers({"*IDN?": "KEYSIGHT,34461A,MY1,A.02"}),
            22: answers({"ID?": "HP3478A"}),  # an old instrument: no *IDN?
        }
    )


def rm_of(bus):
    return lambda backend="": FakeRM(bus)


def fast(**kw):
    values = dict(scan_timeout_ms=50, timeout_ms=200)
    values.update(kw)
    return GpibAdapterConfig(**values)


# ----- configuration -------------------------------------------------------------------------
def test_default_config_is_a_keysight_82357b_on_gpib0():
    cfg = GpibAdapterConfig().validate()
    assert cfg.profile == "keysight_82357b"
    assert ga.profile(cfg.profile).name.startswith("Keysight 82357B")
    assert cfg.family == ga.FAMILY_VISA
    assert cfg.address(7) == "GPIB0::7::INSTR"
    assert GpibAdapterConfig(board=2).address(7, 3) == "GPIB2::7::3::INSTR"


def test_every_family_has_profiles():
    families = {p.family for p in ga.PROFILES.values()}
    assert families == {ga.FAMILY_VISA, ga.FAMILY_PROLOGIX}
    assert {"keysight_82357b", "ni_gpib_usb_hs", "prologix_usb", "ar488"} <= set(ga.PROFILES)
    for p in ga.PROFILES.values():
        assert p.hint_windows in ga.MESSAGES and p.hint_linux in ga.MESSAGES


def test_prologix_address():
    cfg = GpibAdapterConfig(name="P", profile="prologix_usb", port="COM5")
    assert cfg.address(9) == "PROLOGIX::COM5::9::INSTR"


@pytest.mark.parametrize(
    "change",
    [
        {"name": " "},
        {"profile": "nope"},
        {"board": 40},
        {"profile": "prologix_usb", "port": ""},
        {"backend": "@xx"},
        {"scan_first": 20, "scan_last": 3},
        {"scan_last": 31},
        {"scan_timeout_ms": 1},
        {"idn_commands": [" "]},
    ],
)
def test_invalid_config(change):
    with pytest.raises(GpibError) as exc:
        GpibAdapterConfig(**change).validate()
    assert exc.value.code == "GPIB-006"


def test_address_out_of_range():
    with pytest.raises(GpibError):
        GpibAdapterConfig().address(31)


def test_json_round_trip():
    configs = [
        GpibAdapterConfig(name="Bench", board=1, idn_commands=["ID?"]),
        GpibAdapterConfig(name="Prologix", profile="prologix_ethernet", port="10.0.0.9"),
    ]
    again = ga.configs_from_json(ga.configs_to_json(configs))
    assert again == configs
    assert ga.configs_from_json("") == []
    # a single object, unknown keys ignored, numbers given as text
    one = ga.configs_from_json(json.dumps({"name": "X", "board": "3", "colour": "red"}))
    assert one[0].board == 3 and one[0].name == "X"


def test_json_errors():
    for text in ("{", "[1]", "5", json.dumps([{"name": "A"}, {"name": "a"}])):
        with pytest.raises(GpibError):
            ga.configs_from_json(text)


def test_unique_name():
    configs = [GpibAdapterConfig(name="GPIB0"), GpibAdapterConfig(name="GPIB0 (2)")]
    assert ga.unique_name("GPIB0", configs) == "GPIB0 (3)"
    assert ga.unique_name("GPIB1", configs) == "GPIB1"


# ----- scan ----------------------------------------------------------------------------------
def test_scan_finds_instruments_and_uses_the_fallback_command(bus):
    calls = []
    devices = ga.scan_bus(
        fast(scan_first=1, scan_last=30),
        progress=lambda a, done, total: calls.append((a, done, total)),
        rm_factory=rm_of(bus),
    )
    assert [(d.address, d.idn, d.command) for d in devices] == [
        (5, "KEYSIGHT,34461A,MY1,A.02", "*IDN?"),
        (22, "HP3478A", "ID?"),
    ]
    assert devices[0].resource == "GPIB0::5::INSTR"
    assert calls[0] == (1, 0, 30) and calls[-1] == (-1, 30, 30)


def test_scan_range(bus):
    devices = ga.scan_bus(fast(scan_first=10, scan_last=30), rm_factory=rm_of(bus))
    assert [d.address for d in devices] == [22]


def test_scan_tries_only_the_listed_addresses(bus):
    bus.listed = [5, 9]  # 9 is a listener that does not answer to identification
    devices = ga.scan_bus(fast(), rm_factory=rm_of(bus))
    assert [(d.address, d.idn, d.listed) for d in devices] == [
        (5, "KEYSIGHT,34461A,MY1,A.02", True),
        (9, "", True),
    ]
    assert bus.opened == ["GPIB0::5::INSTR", "GPIB0::9::INSTR"]


def test_scan_can_be_cancelled(bus):
    cancel = threading.Event()

    def progress(address, done, total):
        if address == 3:
            cancel.set()

    devices = ga.scan_bus(fast(), progress=progress, cancel=cancel, rm_factory=rm_of(bus))
    assert devices == []
    assert bus.opened[-1] == "GPIB0::3::INSTR"


def test_scan_without_the_board(bus):
    with pytest.raises(GpibError) as exc:
        ga.scan_bus(fast(board=3), rm_factory=rm_of(bus))
    assert exc.value.code == "GPIB-001"


def test_scan_prologix():
    fake = FakePrologix({4: answers({"*IDN?": "TEKTRONIX,TDS 210,0,CF:91.1CT"})})
    try:
        cfg = fast(name="P", profile="prologix_ethernet", port=fake.port, scan_last=6)
        devices = ga.scan_bus(cfg)
        assert [(d.address, d.resource) for d in devices] == [
            (4, f"PROLOGIX::{fake.port}::4::INSTR")
        ]
        assert fake.commands.count("++ver") == 1  # the link is set up once for the whole scan
    finally:
        fake.close()


def test_scan_prologix_without_adapter():
    cfg = fast(name="P", profile="prologix_ethernet", port="127.0.0.1:9")
    with pytest.raises(GpibError) as exc:
        ga.scan_bus(cfg)
    assert exc.value.code == "GPIB-001"


def test_open_device_and_query(bus):
    c = ga.open_device(fast(), 5, rm_factory=rm_of(bus))
    assert c.query("*IDN?").startswith("KEYSIGHT")
    c.close()


# ----- bus operations ---------------------------------------------------------------------------
def test_interface_clear_and_ren(bus):
    ga.interface_clear(fast(), rm_factory=rm_of(bus))
    assert bus.ifc == 1
    ga.remote_enable(fast(), False, rm_factory=rm_of(bus))
    import pyvisa

    assert bus.ren == [pyvisa.constants.RENLineOperation.deassert]
    with pytest.raises(GpibError) as exc:
        ga.interface_clear(fast(board=4), rm_factory=rm_of(bus))
    assert exc.value.code == "GPIB-001"


def test_ren_not_on_prologix():
    cfg = GpibAdapterConfig(name="P", profile="ar488", port="/dev/ttyACM0")
    assert not ga.supports_ren(cfg)
    with pytest.raises(GpibError) as exc:
        ga.remote_enable(cfg, True)
    assert exc.value.code == "GPIB-007"


def test_interface_clear_prologix():
    fake = FakePrologix({})
    try:
        ga.interface_clear(GpibAdapterConfig(name="P", profile="prologix_ethernet", port=fake.port))
        deadline = time.monotonic() + 2
        while "++ifc" not in fake.commands and time.monotonic() < deadline:
            pass
        assert "++ifc" in fake.commands
    finally:
        fake.close()


# ----- driver check ------------------------------------------------------------------------------
def keys(items):
    return [i.key for i in items]


def test_check_ready_keysight_on_windows(bus):
    items = ga.check_environment(
        GpibAdapterConfig(),
        rm_factory=rm_of(bus),
        usb_devices=lambda: [(0x0957, 0x0718)],
        platform="win32",
    )
    assert "diag_usb_found" in keys(items)
    assert "diag_board_found" in keys(items)
    assert any(
        i.key == "diag_backend_vendor" and i.values["vendor"] == "Keysight VISA" for i in items
    )
    assert items[-1].key == "hint_windows_keysight"
    assert ga.worst_level(items) == "ok"
    for item in items:
        assert item.text  # every message formats with its values


def test_check_firmware_not_loaded_on_linux(bus):
    bus.library = "Visa Library at py"
    items = ga.check_environment(
        GpibAdapterConfig(),
        rm_factory=rm_of(bus),
        usb_devices=lambda: [(0x0957, 0x0518)],
        platform="linux",
        path_exists=lambda p: False,
        find_spec=lambda name: None,
    )
    k = keys(items)
    assert "diag_no_firmware" in k
    assert "diag_py_no_gpib" in k and "diag_no_dev_gpib" in k
    assert k.count("diag_backend_ok") == 1  # the default already is pyvisa-py
    assert items[-1].key == "hint_linux_keysight"
    assert ga.worst_level(items) == "error"
    assert "GPIB-003" in next(i.text for i in items if i.key == "diag_no_firmware")


def test_check_board_missing(bus):
    items = ga.check_environment(
        GpibAdapterConfig(board=1),
        rm_factory=rm_of(bus),
        usb_devices=lambda: None,
        platform="win32",
    )
    k = keys(items)
    assert "diag_usb_unknown" in k and "diag_board_missing" in k and "diag_board_not_found" in k


def test_check_without_visa_library(bus):
    def rm_factory(backend=""):
        if backend == "":
            raise OSError("Could not locate a VISA implementation")
        return FakeRM(bus)

    items = ga.check_environment(
        GpibAdapterConfig(), rm_factory=rm_factory, usb_devices=lambda: [], platform="win32"
    )
    k = keys(items)
    assert "diag_backend_failed" in k and "diag_usb_missing" in k and "diag_board_found" in k


def test_check_prologix():
    fake = FakePrologix({})
    try:
        cfg = GpibAdapterConfig(name="P", profile="prologix_ethernet", port=fake.port)
        items = ga.check_environment(cfg, usb_devices=lambda: [], platform="linux")
        ok = next(i for i in items if i.key == "diag_prologix_ok")
        assert "Prologix GPIB-ETHERNET" in ok.text
        assert items[-1].key == "hint_prologix_ethernet"
    finally:
        fake.close()
    items = ga.check_environment(
        GpibAdapterConfig(name="P", profile="prologix_ethernet", port="127.0.0.1:9"),
        usb_devices=lambda: [],
    )
    assert "diag_prologix_failed" in keys(items)


def test_check_prologix_missing_serial_port():
    cfg = GpibAdapterConfig(name="P", profile="prologix_usb", port="COM9")
    items = ga.check_environment(
        cfg,
        usb_devices=lambda: [],
        serial_ports=lambda: [("COM3", None, None, "")],
        prologix_opener=None,
    )
    assert "diag_port_missing" in keys(items)
    assert "diag_prologix_failed" in keys(items)


# ----- detection ---------------------------------------------------------------------------------
def test_detect_adapters(bus):
    found = ga.detect_adapters(
        existing=[],
        rm_factory=rm_of(bus),
        usb_devices=lambda: [(0x0957, 0x0718)],
        serial_ports=lambda: [
            ("/dev/ttyUSB0", 0x0403, 0x6001, "FT232R USB UART"),
            ("/dev/ttyACM0", 0x2341, 0x0043, "AR488 GPIB"),
            ("/dev/ttyS0", None, None, "n/a"),
        ],
    )
    assert [(c.profile, c.board, c.port) for c in found] == [
        ("keysight_82357b", 0, ""),
        ("prologix_usb", 0, "/dev/ttyUSB0"),
        ("ar488", 0, "/dev/ttyACM0"),
    ]
    assert len({c.name for c in found}) == 3
    # already configured: nothing new
    assert (
        ga.detect_adapters(
            existing=found, rm_factory=rm_of(bus), usb_devices=lambda: [], serial_ports=lambda: []
        )
        == []
    )


# ----- translations ------------------------------------------------------------------------------
@pytest.mark.parametrize("lang", ["it", "en", "fr", "es", "de"])
def test_every_message_is_translated(lang):
    with open(os.path.join(LANG_DIR, f"{lang}.json"), encoding="utf-8") as f:
        catalog = json.load(f)
    missing = [k for k in ga.MESSAGES if k not in catalog]
    assert missing == []
    placeholder = re.compile(r"\{(\w+)\}")
    for key, text in ga.MESSAGES.items():
        assert set(placeholder.findall(catalog[key])) == set(placeholder.findall(text)), key


# ----- AR488 ESP32 --------------------------------------------------------------------------------
def test_esp32_profile_default_port_is_23():
    cfg = GpibAdapterConfig(name="E", profile="ar488_esp32", port="192.168.5.186").validate()
    assert cfg.address(7) == "PROLOGIX::192.168.5.186:23::7::INSTR"
    cfg.port = "ar488-f1b5ce.local"
    assert cfg.address(7) == "PROLOGIX::ar488-f1b5ce.local:23::7::INSTR"
    cfg.port = "ar488-f1b5ce.local:2323"  # an explicit port is kept
    assert cfg.address(7) == "PROLOGIX::ar488-f1b5ce.local:2323::7::INSTR"
    cfg.port = "/dev/ttyACM0"  # USB: the port is not touched
    assert cfg.address(7) == "PROLOGIX::/dev/ttyACM0::7::INSTR"


def test_other_prologix_models_keep_1234_implicit():
    eth = GpibAdapterConfig(name="P", profile="prologix_ethernet", port="10.0.0.9")
    assert eth.address(3) == "PROLOGIX::10.0.0.9::3::INSTR"
    assert GpibAdapterConfig(name="A", profile="ar488", port="COM5").address(3) == (
        "PROLOGIX::COM5::3::INSTR"
    )


def test_detect_esp32_by_vendor_id():
    found = ga.detect_adapters(
        existing=[],
        rm_factory=lambda backend: (_ for _ in ()).throw(RuntimeError("no VISA")),
        usb_devices=lambda: [],
        serial_ports=lambda: [
            ("/dev/ttyACM0", 0x303A, 0x4001, "AR488 GPIB-USB"),
            ("/dev/ttyACM1", 0x2341, 0x0043, "AR488 GPIB"),
        ],
    )
    assert [(c.profile, c.port) for c in found] == [
        ("ar488_esp32", "/dev/ttyACM0"),
        ("ar488", "/dev/ttyACM1"),
    ]


def test_scan_through_an_ar488_does_not_write_its_memory():
    fake = FakePrologix(
        {4: answers({"*IDN?": "TEKTRONIX,TDS 210,0,CF:91.1CT"})},
        b"AR488 GPIB controller, ver. 0.49.17, 23/11/2026",
        True,
        128,
    )
    with closing(fake):
        cfg = fast(name="E", profile="ar488_esp32", port=fake.port, scan_last=6)
        found = ga.scan_bus(cfg)
        assert [(f.address, f.idn) for f in found] == [(4, "TEKTRONIX,TDS 210,0,CF:91.1CT")]
        assert fake.saves == 0


def test_check_ar488_reports_firmware_and_warns_about_slow_wifi():
    fake = FakePrologix({}, b"AR488 GPIB controller, ver. 0.49.15, 01/10/2026", True, 128)
    with closing(fake):
        cfg = GpibAdapterConfig(name="E", profile="ar488_esp32", port=fake.port)
        items = ga.check_environment(cfg, usb_devices=lambda: [], platform="linux")
    assert "diag_ar488_note" in keys(items)
    assert "diag_ar488_slow_wifi" in keys(items)  # 127.0.0.1:port is a network address
    assert items[-1].key == "hint_ar488_esp32"


# ----- Kofen PoE Ethernet adapter, Prologix mode -------------------------------------------------
KOFEN_VER = b"AR488 GPIB controller, ver. 0.53.39, 29/01/2026"  # what firmware 2.5 answers


def test_kofen_profile_is_network_only():
    cfg = GpibAdapterConfig(name="K", profile="kofen_poe_prologix", port="192.168.7.105")
    assert cfg.validate().address(7) == "PROLOGIX::192.168.7.105::7::INSTR"  # port 1234 implicit
    cfg.port = "kofen-gpib.lan"
    assert cfg.validate().address(7) == "PROLOGIX::kofen-gpib.lan::7::INSTR"
    for serial in ("COM5", "/dev/ttyACM0"):
        cfg.port = serial
        with pytest.raises(GpibError, match="GPIB-006"):
            cfg.validate()


def test_kofen_scan_with_two_instruments_never_saves_and_splits():
    fake = FakePrologix(
        {3: answers({"*IDN?": "HP,34401A,0,1"}), 9: answers({"*IDN?": "KEITHLEY,2000,1,A"})},
        KOFEN_VER,
        True,
        127,  # the firmware holds 127 characters per write
    )
    with closing(fake):
        cfg = fast(name="K", profile="kofen_poe_prologix", port=fake.port, scan_last=10)
        assert [(d.address, d.idn) for d in ga.scan_bus(cfg)] == [
            (3, "HP,34401A,0,1"),
            (9, "KEITHLEY,2000,1,A"),
        ]
        assert fake.saves == 0


def test_kofen_long_command_is_split_below_127_characters():
    fake = FakePrologix({3: lambda cmd: None}, KOFEN_VER, True, 127)
    with closing(fake):
        cfg = GpibAdapterConfig(name="K", profile="kofen_poe_prologix", port=fake.port)
        conn = ga.open_device(cfg, 3, 1000)
        conn.send("LIST:DATA " + "1," * 150)
        deadline = time.monotonic() + 2
        # the last chunk arrives after "++eoi 1": wait for the terminator itself
        while not (fake.lines and fake.lines[-1][1].endswith(b"\n")):
            assert time.monotonic() < deadline
            time.sleep(0.01)
        conn.close()
        assert fake.overflows == 0
        assert (
            b"".join(line for _, line, _ in fake.lines)
            == ("LIST:DATA " + "1," * 150 + "\n").encode()
        )


def test_kofen_check_current_firmware_is_quiet():
    fake = FakePrologix({}, KOFEN_VER, True, 127)
    with closing(fake):
        cfg = GpibAdapterConfig(name="K", profile="kofen_poe_prologix", port=fake.port)
        items = ga.check_environment(cfg, usb_devices=lambda: [], platform="linux")
    assert "diag_prologix_ok" in keys(items) and "diag_ar488_note" in keys(items)
    assert "diag_kofen_old_firmware" not in keys(items)
    assert items[-1].key == "hint_kofen_poe"


def test_kofen_check_old_firmware_warns():
    fake = FakePrologix({}, b"AR488 GPIB controller, ver. 0.53.03, 01/01/2025", True, 127)
    with closing(fake):
        cfg = GpibAdapterConfig(name="K", profile="kofen_poe_prologix", port=fake.port)
        items = ga.check_environment(cfg, usb_devices=lambda: [], platform="linux")
    assert "diag_kofen_old_firmware" in keys(items)


def test_kofen_unreachable_explains_single_client():
    cfg = GpibAdapterConfig(name="K", profile="kofen_poe_prologix", port="127.0.0.1:9")
    items = ga.check_environment(cfg, usb_devices=lambda: [], platform="linux")
    assert "diag_prologix_failed" in keys(items)
    assert "diag_single_client" in keys(items)
    other = GpibAdapterConfig(name="P", profile="prologix_ethernet", port="127.0.0.1:9")
    assert "diag_single_client" not in keys(
        ga.check_environment(other, usb_devices=lambda: [], platform="linux")
    )
