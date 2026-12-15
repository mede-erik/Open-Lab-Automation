# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The WeAct Logic Analyzer V2 driver, on a stand-in for the native USB device."""

import pytest

from ola.call_errors import (
    CallNotSupportedError,
    InvalidArgumentError,
    StepFailedError,
    ValueNotHandledError,
)
from ola.drivers import DRIVERS, driver_for, weact_la
from ola.drivers.weact_la import (
    WeactLaDriver,
    is_weact_address,
    open_weact,
    parse_address,
)
from ola.errors import TransportError

RATES_USB3 = [200e6, 187.5e6, 175e6, 162.5e6, 156.25e6, 150e6, 137.5e6, 125e6, 112.5e6, 100e6]
RATES_USB3 += [93.75e6, 87.5e6, 81.25e6, 78.125e6, 75e6, 68.75e6, 50e6, 40e6, 30e6, 20e6]
RATES_USB3 += [16e6, 12e6, 8e6, 6e6, 4e6]
RATES_USB2 = {
    16: [20e6, 16e6, 12e6, 8e6, 6e6, 4e6],
    8: [40e6, 30e6, 20e6, 16e6, 12e6, 8e6, 6e6, 4e6],
}


class FakeDevice:
    """What ``ola_native.WeactDevice`` gives, on a made-up device."""

    def __init__(self, usb3=True):
        self.usb3 = usb3
        self.started = []
        self.stopped = 0
        self._state = "IDLE"
        self.words = [0x0001, 0x0002, 0x0003, 0x8004]
        self.fail = None

    def info(self):
        return ("B5ABCD", 2, 1, self.usb3)

    def rates(self, bits):
        return list(RATES_USB3) if self.usb3 else list(RATES_USB2[bits])

    def start(self, *args):
        self.started.append(args)
        self._state = "ARMED"

    def state(self):
        return self._state

    def error(self):
        return self.fail

    def record(self):
        return b"".join(w.to_bytes(2, "little") for w in self.words)

    def stop(self):
        self.stopped += 1

    def close(self):
        self.stopped += 1


@pytest.fixture
def device():
    return FakeDevice()


@pytest.fixture
def driver(device):
    return WeactLaDriver(weact_la.WeactConnection(device, "USB"))


def test_addresses():
    for address in ("USB", "usb", "USB::1A86::5537", "USB::1a86::5537::B5ABCD"):
        assert is_weact_address(address)
    for address in (
        "USB0::0x1A86::0x5537::B5ABCD::INSTR",
        "USB::0x0957::0x2007::MY123::INSTR",
        "DWF",
        "TCPIP0::1.2.3.4::inst0::INSTR",
        "USB::1A86::5538",
    ):
        assert not is_weact_address(address)
    assert parse_address("USB") is None
    assert parse_address("USB::1A86::5537") is None
    assert parse_address("USB::1A86::5537::B5ABCD") == "B5ABCD"
    with pytest.raises(ValueError):
        parse_address("USB::1234::5678::X")


def test_open_uses_the_native_device():
    opened = []

    class Module:
        class WeactDevice:
            @staticmethod
            def open(serial):
                opened.append(serial)
                return FakeDevice()

    link = open_weact("USB::1A86::5537::B5ABCD", loader=lambda: Module)
    assert opened == ["B5ABCD"] and link.address.endswith("B5ABCD")
    link.close()
    link.close()  # twice is harmless
    assert link.device.stopped == 1


def test_a_native_module_without_usb_is_explained():
    with pytest.raises(TransportError, match="no USB logic analyzer support"):
        open_weact("USB", loader=lambda: object())


def test_open_visa_routes_the_address_to_the_weact_driver(monkeypatch):
    from ola import tester

    opened = []
    monkeypatch.setattr(weact_la, "open_weact", lambda address: opened.append(address) or "link")
    for address in ("USB", "USB::1A86::5537::B5ABCD"):
        assert tester.open_visa(address, None, "LA_WeAct_LogicAnalyzerV2") == "link"
    assert opened == ["USB", "USB::1A86::5537::B5ABCD"]


def test_the_driver_is_registered():
    assert DRIVERS["weact_la"] is WeactLaDriver


def test_identification(driver):
    assert driver.call("identification_query", {}) == (
        "WeAct Studio,Logic Analyzer V2,B5ABCD,FW2 HW1"
    )


def test_sample_rate_is_the_highest_not_above(driver):
    driver.call("set_sample_rate", {"value": 190e6})
    assert driver.call("query_sample_rate", {}) == 187.5e6
    driver.call("set_sample_rate", {"value": 10e6})
    assert driver.call("query_sample_rate", {}) == 8e6
    assert driver.call("query_maximum_sample_rate", {}) == 200e6


def test_sample_rate_out_of_range_is_refused(driver):
    with pytest.raises(InvalidArgumentError, match="above the highest"):
        driver.call("set_sample_rate", {"value": 250e6})
    with pytest.raises(InvalidArgumentError, match="below the lowest"):
        driver.call("set_sample_rate", {"value": 1e6})


def test_the_rates_follow_usb_speed_and_width():
    device = FakeDevice(usb3=False)
    driver = WeactLaDriver(weact_la.WeactConnection(device, "USB"))
    assert driver.call("query_maximum_sample_rate", {}) == 20e6  # 16 channels on USB 2
    with pytest.raises(InvalidArgumentError):
        driver.call("set_sample_rate", {"value": 40e6})
    for channel in range(9, 17):  # only channels 1 to 8: the 8-bit table
        driver.call("set_channel_state", {"channel_number": channel, "state": False})
    assert driver.call("query_maximum_sample_rate", {}) == 40e6
    driver.call("set_sample_rate", {"value": 40e6})
    driver.call("start_capture", {})
    bits, index = device.started[0][0], device.started[0][1]
    assert (bits, index) == (8, 0)


def test_record_length_and_trigger_position(driver):
    assert driver.call("query_record_length", {}) == 1_000_000
    driver.call("set_record_length", {"value": 5000})
    driver.call("set_trigger_position", {"value": 1000})
    assert driver.call("query_record_length", {}) == 5000
    with pytest.raises(InvalidArgumentError):
        driver.call("set_trigger_position", {"value": 5000})
    with pytest.raises(InvalidArgumentError):
        driver.call("set_record_length", {"value": 1000})  # not above the pre-trigger
    with pytest.raises(InvalidArgumentError):
        driver.call("set_record_length", {"value": 0})


def test_start_sends_the_settings(driver, device):
    driver.call("set_sample_rate", {"value": 100e6})
    driver.call("set_record_length", {"value": 2000})
    driver.call("set_trigger_position", {"value": 100})
    driver.call("set_trigger_condition", {"channel_number": 1, "condition": "RISING"})
    driver.call("set_trigger_condition", {"channel_number": 3, "condition": "HIGH"})
    driver.call("set_trigger_condition", {"channel_number": 4, "condition": "LOW"})
    driver.call("set_threshold", {"value": 1.0})
    driver.call("set_trigger_timeout", {"value": 0.5})
    driver.call("start_capture", {})
    bits, index, length, pre, masks, enabled, threshold, timeout = device.started[0]
    assert (bits, index, length, pre) == (16, 9, 2000, 100)
    assert masks == (0b0100, 0b1000, 0b0001, 0, 0)  # high, low, rising, falling, either
    assert (enabled, threshold, timeout) == (0xFFFF, 1.0, 0.5)
    assert driver.call("query_capture_state", {}) == "ARMED"


def test_trigger_conditions(driver, device):
    driver.call("set_trigger_condition", {"channel_number": 2, "condition": "FALLING"})
    driver.call("set_trigger_condition", {"channel_number": 5, "condition": "EITHER"})
    driver.call("start_capture", {})
    assert device.started[-1][4] == (0, 0, 0, 0b10, 0b10000)
    driver.call("set_trigger_condition", {"channel_number": 2, "condition": "NONE"})
    driver.call("start_capture", {})
    assert device.started[-1][4] == (0, 0, 0, 0, 0b10000)
    with pytest.raises(ValueNotHandledError):
        driver.call("set_trigger_condition", {"channel_number": 1, "condition": "BLINK"})
    with pytest.raises(InvalidArgumentError):
        driver.call("set_trigger_condition", {"channel_number": 17, "condition": "HIGH"})


def test_a_trigger_channel_must_be_enabled(driver):
    driver.call("set_channel_state", {"channel_number": 4, "state": False})
    driver.call("set_trigger_condition", {"channel_number": 4, "condition": "RISING"})
    with pytest.raises(InvalidArgumentError, match="not enabled"):
        driver.call("start_capture", {})


def test_the_last_channel_cannot_be_disabled(driver):
    for channel in range(2, 17):
        driver.call("set_channel_state", {"channel_number": channel, "state": False})
    with pytest.raises(InvalidArgumentError):
        driver.call("set_channel_state", {"channel_number": 1, "state": False})


def test_threshold(driver):
    with pytest.raises(InvalidArgumentError, match="not set"):
        driver.call("query_threshold", {})
    driver.call("set_threshold", {"value": 1.25})
    assert driver.call("query_threshold", {}) == 1.25
    for volts in (0.5, 1.6):
        with pytest.raises(InvalidArgumentError):
            driver.call("set_threshold", {"value": volts})


def test_state_and_samples(driver, device):
    assert driver.call("query_capture_state", {}) == "IDLE"
    with pytest.raises(InvalidArgumentError, match="no capture"):
        driver.call("read_samples", {})
    driver.call("start_capture", {})
    with pytest.raises(InvalidArgumentError, match="not complete"):
        driver.call("read_samples", {})
    device._state = "DONE"
    assert driver.call("query_capture_state", {}) == "DONE"
    raw = driver.call("read_samples", {})
    assert raw == b"\x01\x00\x02\x00\x03\x00\x04\x80"
    assert driver.call("read_channel_samples", {"channel_number": 1}) == [1, 0, 1, 0]
    assert driver.call("read_channel_samples", {"channel_number": 16}) == [0, 0, 0, 1]
    with pytest.raises(InvalidArgumentError):
        driver.call("read_channel_samples", {"channel_number": 0})


def test_an_overrun_is_an_error(driver, device):
    driver.call("start_capture", {})
    device._state, device.fail = "OVERRUN", "no data from the instrument for 500 ms"
    assert driver.call("query_capture_state", {}) == "OVERRUN"
    with pytest.raises(StepFailedError, match="no data"):
        driver.call("read_samples", {})


def test_stop_and_reset(driver, device):
    driver.call("set_record_length", {"value": 10})
    driver.call("start_capture", {})
    driver.call("stop_capture", {})
    driver.call("reset", {})
    assert driver.call("query_record_length", {}) == 1_000_000
    assert driver.call("query_capture_state", {}) == "IDLE"
    assert device.stopped == 2


def test_the_device_errors_become_call_errors(driver, device):
    def refuse(*args):
        raise TransportError("[TRN-003] timeout waiting for the instrument")

    device.start = refuse
    with pytest.raises(StepFailedError, match="timeout"):
        driver.call("start_capture", {})


def test_unknown_and_unsupported_calls(driver):
    with pytest.raises(CallNotSupportedError):
        driver.call("set_trigger_level", {})
    with pytest.raises(CallNotSupportedError):
        driver.call("unsupported_self_test", {})


# ----- the real native engine (skipped when ola_native is not built) -----------------------
native = pytest.importorskip("ola_native")
needs_engine = pytest.mark.skipif(
    not hasattr(native, "WeactEngine"), reason="ola_native has no logic analyzer support"
)


@needs_engine
def test_native_rates_and_threshold_match_the_driver_tables():
    assert native.weact_rates(True, 16) == RATES_USB3
    assert native.weact_rates(False, 16) == RATES_USB2[16]
    assert native.weact_rates(False, 8) == RATES_USB2[8]
    assert bytes(native.weact_threshold(0.6)) == b"\x80\x0a"
    with pytest.raises(Exception):
        native.weact_threshold(2.0)


@needs_engine
def test_native_engine_triggers_with_pre_trigger():
    words = [0] * 100 + [1] * 100
    data = b"".join(w.to_bytes(2, "little") for w in words)
    engine = native.WeactEngine(16, 50, 20, (0, 0, 1, 0, 0), 0xFFFF)
    for start in range(0, len(data), 37):  # chunks that split the samples
        engine.feed(data[start : start + 37])
    assert engine.state() == "DONE"
    record = engine.record()
    out = [int.from_bytes(record[i : i + 2], "little") for i in range(0, len(record), 2)]
    assert out == words[80:130] and out[20] == 1 and out[19] == 0


@needs_engine
def test_native_engine_refuses_a_bad_configuration():
    with pytest.raises(Exception):
        native.WeactEngine(16, 10, 10)
    with pytest.raises(Exception):
        native.WeactEngine(12, 10)


@needs_engine
def test_native_engine_counter_without_a_jump():
    n = 300_000
    data = b"".join((i & 0xFFFF).to_bytes(2, "little") for i in range(n))
    engine = native.WeactEngine(16, n)
    engine.feed(data)
    assert engine.state() == "DONE"
    record = engine.record()
    words = [int.from_bytes(record[i : i + 2], "little") for i in range(0, len(record), 2)]
    assert all((b - a) % 65536 == 1 for a, b in zip(words, words[1:]))


@needs_engine
def test_a_missing_device_is_a_transport_error():
    # no instrument (and, in a container, no USB bus at all): a clear error, not a crash
    with pytest.raises(native.TransportError):
        native.WeactDevice.open("DOESNOTEXIST")


def test_driver_for_the_library_model(library):
    ref = library.find_model("LA_WeAct_LogicAnalyzerV2")
    if ref is None:
        pytest.skip("the library has no logic analyzer models yet")
    link = weact_la.WeactConnection(FakeDevice(), "USB")
    assert isinstance(driver_for(library, "LA_WeAct_LogicAnalyzerV2", link), WeactLaDriver)
