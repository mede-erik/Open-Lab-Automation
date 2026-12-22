# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The Analog Discovery logic analyzer (DigitalIn) driver, on a stand-in for the ``dwf`` library."""

import ctypes

import pytest

from ola.call_errors import InvalidArgumentError, StepFailedError, ValueNotHandledError
from ola.drivers import waveforms
from ola.drivers.waveforms import WaveformsDriver, open_dwf


@pytest.fixture(autouse=True)
def fast_polls(monkeypatch):
    monkeypatch.setattr(waveforms, "POLL_S", 0)
    waveforms._OPEN.clear()
    yield
    waveforms._OPEN.clear()


def put(ref, value):
    ref._obj.value = value


class FakeDll:
    """The DigitalIn functions of ``dwf``, on a device with 16 inputs and a 16384 sample buffer."""

    clock = 100e6
    divider_max = 2**32 - 1
    buffer_max = 16384

    def __init__(self):
        self.calls = []
        self.state = 0  # ready
        self.polls_until_done = 0
        self.never_done = False
        self.polls = 0
        self.size = self.buffer_max
        self.words = None  # what the device captured: 16-bit words
        self.fail = None

    def _ok(self, name, *args):
        self.calls.append((name,) + tuple(getattr(a, "value", a) for a in args))
        return 0 if self.fail == name else 1

    def names(self):
        return [c[0] for c in self.calls]

    def FDwfGetLastErrorMsg(self, buffer):
        buffer.value = b"device error"

    def FDwfDigitalInReset(self, handle):
        return self._ok("reset")

    def FDwfDigitalInConfigure(self, handle, reconfigure, start):
        self.state = 1 if start.value else 0  # armed or ready
        self.polls = 0
        return self._ok("configure", reconfigure, start)

    def FDwfDigitalInStatus(self, handle, read_data, state):
        self.calls.append(("status", read_data.value))
        if self.state == 1 and not self.never_done:
            if self.polls >= self.polls_until_done:
                self.state = 2
            else:
                self.polls += 1
                put(state, 3 if self.polls > 1 else 1)  # armed, then triggered
                return 1
        put(state, self.state)
        return 1

    def FDwfDigitalInStatusData(self, handle, buffer, count):
        words = self.words or [i & 0xFFFF for i in range(count.value // 2)]
        data = b"".join(w.to_bytes(2, "little") for w in words)[: count.value]
        ctypes.memmove(buffer, data, len(data))
        return self._ok("data", count)

    def FDwfDigitalInInternalClockInfo(self, handle, hz):
        put(hz, self.clock)
        return 1

    def FDwfDigitalInDividerInfo(self, handle, top):
        put(top, self.divider_max)
        return 1

    def FDwfDigitalInDividerSet(self, handle, divider):
        return self._ok("divider", divider)

    def FDwfDigitalInSampleFormatSet(self, handle, bits):
        return self._ok("format", bits)

    def FDwfDigitalInBufferSizeInfo(self, handle, top):
        put(top, self.buffer_max)
        return 1

    def FDwfDigitalInBufferSizeSet(self, handle, size):
        self.size = size.value
        return self._ok("buffer", size)

    def FDwfDigitalInTriggerPositionSet(self, handle, after):
        return self._ok("position", after)

    def FDwfDigitalInTriggerSourceSet(self, handle, source):
        return self._ok("source", source)

    def FDwfDigitalInTriggerSet(self, handle, low, high, rise, fall):
        return self._ok("trigger", low, high, rise, fall)

    def FDwfDigitalInTriggerAutoTimeoutSet(self, handle, seconds):
        return self._ok("timeout", seconds)

    # ---- the device itself
    def FDwfEnum(self, flt, count):
        put(count, 1)
        return 1

    def FDwfEnumDeviceName(self, index, buffer):
        buffer.value = b"Analog Discovery 2"
        return 1

    def FDwfEnumSN(self, index, buffer):
        buffer.value = b"SN:210321A1B2C3"
        return 1

    def FDwfDeviceOpen(self, index, handle):
        put(handle, 77)
        return 1

    def FDwfDeviceClose(self, handle):
        return 1


@pytest.fixture
def dll():
    return FakeDll()


@pytest.fixture
def driver(dll):
    return WaveformsDriver(open_dwf("DWF", loader=lambda: dll))


def last(dll, name):
    return [c for c in dll.calls if c[0] == name][-1]


def test_sample_rate_is_the_internal_clock_over_a_divider(driver, dll):
    driver.call("logic_set_sample_rate", {"value": 100e6})
    assert driver.call("logic_query_sample_rate", {}) == 100e6
    driver.call("logic_set_sample_rate", {"value": 30e6})  # divider 4 gives 25 MHz (not above)
    assert driver.call("logic_query_sample_rate", {}) == 25e6
    driver.call("logic_start_capture", {})
    assert last(dll, "divider") == ("divider", 4)
    assert driver.call("logic_query_maximum_sample_rate", {}) == 100e6


def test_sample_rate_out_of_range_is_refused(driver, dll):
    with pytest.raises(InvalidArgumentError, match="above the internal clock"):
        driver.call("logic_set_sample_rate", {"value": 200e6})
    dll.divider_max = 1000
    with pytest.raises(InvalidArgumentError, match="below the lowest"):
        driver.call("logic_set_sample_rate", {"value": 1000.0})


def test_record_length_is_limited_by_the_buffer(driver, dll):
    assert driver.call("logic_query_record_length", {}) == 16384  # the whole buffer by default
    driver.call("logic_set_record_length", {"value": 4000})
    assert driver.call("logic_query_record_length", {}) == 4000
    for value in (0, 16385):
        with pytest.raises(InvalidArgumentError):
            driver.call("logic_set_record_length", {"value": value})
    driver.call("logic_set_trigger_position", {"value": 1000})
    with pytest.raises(InvalidArgumentError):
        driver.call("logic_set_record_length", {"value": 1000})
    with pytest.raises(InvalidArgumentError):
        driver.call("logic_set_trigger_position", {"value": 4000})


def test_start_without_a_trigger(driver, dll):
    driver.call("logic_set_record_length", {"value": 2000})
    driver.call("logic_start_capture", {})
    assert ("format", 16) in dll.calls and last(dll, "buffer") == ("buffer", 2000)
    assert last(dll, "source") == ("source", waveforms.TRIGSRC_NONE)
    assert "trigger" not in dll.names()
    assert last(dll, "configure") == ("configure", 1, 1)
    assert driver.call("logic_query_capture_state", {}) in ("ARMED", "DONE")


def test_start_with_a_trigger_and_pre_trigger(driver, dll):
    driver.call("logic_set_record_length", {"value": 2000})
    driver.call("logic_set_trigger_position", {"value": 500})
    driver.call("logic_set_trigger_condition", {"channel_number": 1, "condition": "RISING"})
    driver.call("logic_set_trigger_condition", {"channel_number": 2, "condition": "HIGH"})
    driver.call("logic_set_trigger_condition", {"channel_number": 3, "condition": "LOW"})
    driver.call("logic_set_trigger_timeout", {"value": 0.25})
    driver.call("logic_start_capture", {})
    assert last(dll, "trigger") == ("trigger", 0b100, 0b010, 0b001, 0)  # low, high, rise, fall
    assert last(dll, "source") == ("source", waveforms.TRIGSRC_DETECTOR_DIGITAL_IN)
    assert last(dll, "position") == ("position", 1499)  # samples after the trigger one
    assert last(dll, "timeout") == ("timeout", 0.25)


def test_either_edge_sets_both_masks(driver, dll):
    driver.call("logic_set_trigger_condition", {"channel_number": 4, "condition": "EITHER"})
    driver.call("logic_start_capture", {})
    assert last(dll, "trigger") == ("trigger", 0, 0, 0b1000, 0b1000)
    driver.call("logic_set_trigger_condition", {"channel_number": 4, "condition": "FALLING"})
    driver.call("logic_start_capture", {})
    assert last(dll, "trigger") == ("trigger", 0, 0, 0, 0b1000)


def test_two_edge_channels_are_not_handled(driver, dll):
    """The device ORs the edges of different channels; the call says AND, so it is refused."""
    driver.call("logic_set_trigger_condition", {"channel_number": 1, "condition": "RISING"})
    driver.call("logic_set_trigger_condition", {"channel_number": 2, "condition": "FALLING"})
    with pytest.raises(ValueNotHandledError, match="OR"):
        driver.call("logic_start_capture", {})
    driver.call("logic_set_trigger_condition", {"channel_number": 2, "condition": "NONE"})
    driver.call("logic_start_capture", {})  # one edge and any number of levels: fine


def test_bad_trigger_arguments(driver):
    with pytest.raises(ValueNotHandledError):
        driver.call("logic_set_trigger_condition", {"channel_number": 1, "condition": "BLINK"})
    with pytest.raises(InvalidArgumentError):
        driver.call("logic_set_trigger_condition", {"channel_number": 17, "condition": "HIGH"})
    with pytest.raises(InvalidArgumentError):
        driver.call("logic_set_trigger_timeout", {"value": -1})


def test_samples_are_read_when_the_capture_is_done(driver, dll):
    dll.polls_until_done = 2
    dll.words = [0x0001, 0x0003, 0x8002, 0x0001]
    driver.call("logic_set_record_length", {"value": 4})
    driver.call("logic_start_capture", {})
    states = []
    while not states or states[-1] != "DONE":
        states.append(driver.call("logic_query_capture_state", {}))
        assert len(states) < 20
    assert states[0] in ("ARMED", "TRIGGERED") and "TRIGGERED" in states
    assert ("status", 1) in dll.calls  # the buffer is read when the capture is done
    assert driver.call("logic_read_samples", {}) == b"\x01\x00\x03\x00\x02\x80\x01\x00"
    assert driver.call("logic_read_channel_samples", {"channel_number": 1}) == [1, 1, 0, 1]
    assert driver.call("logic_read_channel_samples", {"channel_number": 16}) == [0, 0, 1, 0]
    assert driver.call("logic_query_capture_state", {}) == "DONE"


def test_disabled_channels_read_zero(driver, dll):
    dll.words = [0xFFFF, 0x0005]
    driver.call("logic_set_record_length", {"value": 2})
    driver.call("logic_set_channel_state", {"channel_number": 2, "state": False})
    driver.call("logic_start_capture", {})
    assert driver.call("logic_read_samples", {}) == b"\xfd\xff\x05\x00"


def test_reading_before_the_capture_is_done(driver, dll):
    dll.never_done = True
    with pytest.raises(InvalidArgumentError, match="IDLE"):
        driver.call("logic_read_samples", {})
    driver.call("logic_start_capture", {})
    assert driver.call("logic_query_capture_state", {}) == "ARMED"
    with pytest.raises(InvalidArgumentError, match="not complete"):
        driver.call("logic_read_samples", {})


def test_a_capture_that_never_finishes_is_given_up(driver, dll, monkeypatch):
    dll.never_done = True
    driver.call("logic_start_capture", {})
    monkeypatch.setattr(waveforms.time, "monotonic", lambda: 1e12)
    with pytest.raises(StepFailedError, match="did not finish"):
        driver.call("logic_query_capture_state", {})
    assert last(dll, "configure") == ("configure", 0, 0)
    assert driver.call("logic_query_capture_state", {}) == "IDLE"


def test_without_a_trigger_timeout_the_capture_stays_armed(driver, dll, monkeypatch):
    dll.never_done = True
    driver.call("logic_set_trigger_condition", {"channel_number": 1, "condition": "RISING"})
    driver.call("logic_start_capture", {})
    monkeypatch.setattr(waveforms.time, "monotonic", lambda: 1e12)
    assert driver.call("logic_query_capture_state", {}) == "ARMED"
    driver.call("logic_stop_capture", {})
    assert driver.call("logic_query_capture_state", {}) == "IDLE"


def test_a_length_set_during_a_capture_is_for_the_next_one(driver):
    driver.call("logic_set_record_length", {"value": 10})
    driver.call("logic_start_capture", {})
    driver.call("logic_set_record_length", {"value": 20})
    assert len(driver.call("logic_read_samples", {})) == 2 * 10
    driver.call("logic_start_capture", {})
    assert len(driver.call("logic_read_samples", {})) == 2 * 20


def test_stop_and_reset(driver, dll):
    dll.never_done = True
    driver.call("logic_start_capture", {})
    driver.call("logic_stop_capture", {})
    assert last(dll, "configure") == ("configure", 0, 0)
    assert driver.call("logic_query_capture_state", {}) == "IDLE"
    driver.call("logic_set_record_length", {"value": 10})
    driver.call("logic_reset", {})
    assert "reset" in dll.names()
    assert driver.call("logic_query_record_length", {}) == 16384


def test_identification(driver):
    assert "Analog Discovery 2" in driver.call("logic_identification_query", {})


def test_library_calls_have_a_driver_function(library):
    """Every logic analyzer call of the Analog Discovery series names a function the driver has."""
    ref = library.find_model("LA_Digilent_AnalogDiscovery2")
    if ref is None:
        pytest.skip("the library has no logic analyzer models yet")
    names = {
        c["driver"]["function"]
        for c in ref.series["common_scpi_commands"].values()
        if "driver" in c
    }
    assert names
    assert all(hasattr(WaveformsDriver, f"fn_{n}") for n in names), sorted(
        n for n in names if not hasattr(WaveformsDriver, f"fn_{n}")
    )
