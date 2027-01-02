# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Driver of the WeAct Studio Logic Analyzer V2 (USB, 16 channels, up to 200 MHz).

The device has no text commands and no VISA resource: it is a USB device (1A86:5537) that streams
its samples on a bulk endpoint, up to 400 MB/s. The stream is read by the Rust module
``ola_native`` (``WeactDevice``, the pure Rust ``nusb`` crate: no libusb to install), which also
runs the software trigger and fills the record. This file is the thin Python part:

* ``open_weact`` opens the device of an address ``USB`` (the first one found) or
  ``USB::1A86::5537::<serial number>`` and gives a ``WeactConnection``.
* ``WeactLaDriver`` implements the logical calls of the logic analyzer category (the schema
  ``Instruments_LIB/schema/logic_analyzer.json``) on a connection: the settings are kept here and
  sent when the capture starts; the sample rate is the highest one of the device not above the
  request (the table depends on the USB speed and on the number of channels: 8 or 16 bit).

The protocol is the one of the open source host driver of the U3LogicAnalyzer software, written
in ``Instruments_LIB/docs/WeAct/LogicAnalyzerV2/PROTOCOL.md``; the points that are not verified
on the instrument (bit and byte order of the 16-bit samples) are listed there.
"""

from __future__ import annotations

import re
import sys
from array import array
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..call_errors import (
    CallNotSupportedError,
    InvalidArgumentError,
    StepFailedError,
    ValueNotHandledError,
)
from ..errors import TransportError

VENDOR_ID = "1A86"
PRODUCT_ID = "5537"
CHANNELS = 16
DEFAULT_RECORD_LENGTH = 1_000_000
THRESHOLD_RANGE = (0.60, 1.50)  # volts at the pin
_ADDRESS = re.compile(rf"^USB::{VENDOR_ID}::{PRODUCT_ID}(::(?P<serial>[^:]+))?$", re.IGNORECASE)


def is_weact_address(address: str) -> bool:
    """True for ``USB`` and ``USB::1A86::5537[::<serial number>]``, the addresses of this device.
    A VISA USB resource (``USB0::0x....::INSTR``) is not one."""
    text = str(address).strip()
    return text.upper() == "USB" or bool(_ADDRESS.match(text))


def parse_address(address: str) -> Optional[str]:
    """The serial number of the address, or None for ``USB`` alone (the first device found).
    ``ValueError`` if it is not the address of this device."""
    text = str(address).strip()
    if text.upper() == "USB":
        return None
    match = _ADDRESS.match(text)
    if not match:
        raise ValueError(
            f"not a WeAct Logic Analyzer address: {address!r} "
            f"(use USB or USB::{VENDOR_ID}::{PRODUCT_ID}::<serial number>)"
        )
    return match.group("serial")


class WeactConnection:
    """The open device: what ``WeactLaDriver`` is given as its connection."""

    def __init__(self, device: Any, address: str):
        self.device = device
        self.address = address
        self.closed = False

    def close(self) -> None:
        """Stop a running capture and release the device."""
        if not self.closed:
            self.closed = True
            try:
                self.device.close()
            except Exception:  # the device may be gone already
                pass


def open_weact(address: str, loader: Optional[Callable[[], Any]] = None) -> WeactConnection:
    """Open the device of ``address``. ``loader`` returns the module with ``WeactDevice`` (the
    default is ``ola_native``; a test passes a fake). ``TransportError`` if the device is not
    found or the native module has no USB support."""
    serial = parse_address(address)
    if loader is None:
        try:
            import ola_native as module
        except ImportError as exc:
            raise TransportError(
                "[TRN-001] the native module ola_native is not installed: the WeAct Logic "
                "Analyzer is read by it (see native/README.md)"
            ) from exc
    else:
        module = loader()
    if not hasattr(module, "WeactDevice"):
        raise TransportError(
            "[TRN-001] this build of ola_native has no USB logic analyzer support: build it "
            "with maturin (see native/README.md)"
        )
    return WeactConnection(module.WeactDevice.open(serial), address)


_CONDITIONS = ("NONE", "RISING", "FALLING", "EITHER", "HIGH", "LOW")


class WeactLaDriver:
    """The logical calls of the logic analyzer category on a WeAct Logic Analyzer V2."""

    def __init__(self, transport: WeactConnection):
        self.connection = transport
        self.device = transport.device
        self._started = False
        self._defaults()

    def _defaults(self) -> None:
        self._rate: Optional[float] = None  # None: the highest rate of the device
        self._record_length = DEFAULT_RECORD_LENGTH
        self._pre_trigger = 0
        self._conditions: Dict[int, str] = {}
        self._enabled = (1 << CHANNELS) - 1
        self._threshold: Optional[float] = None
        self._timeout = 0.0

    # ----- entry point of the executor --------------------------------------------------
    def call(self, function: str, args: dict) -> Any:
        """Run the logical call ``function``; the errors are CALL-xxx exceptions."""
        if function.startswith("unsupported_"):
            name = function[len("unsupported_") :]
            raise CallNotSupportedError(
                f"call '{name}' has no equivalent on the WeAct Logic Analyzer", call=name
            )
        handler = getattr(self, f"fn_{function}", None)
        if handler is None:
            raise CallNotSupportedError(
                f"call '{function}' is not available on the WeAct Logic Analyzer", call=function
            )
        try:
            return handler(**args)
        except TransportError as exc:  # the device or the native core refused
            raise StepFailedError(function, 0, exc) from exc

    # ----- helpers ------------------------------------------------------------------------
    @property
    def _bits(self) -> int:
        """Width on the wire: 8 bit when only channels 1 to 8 are enabled, else 16."""
        return 8 if self._enabled & 0xFF00 == 0 else 16

    def _channel_bit(self, channel_number: Optional[int], call: str) -> int:
        number = 1 if channel_number is None else int(channel_number)
        if not 1 <= number <= CHANNELS:
            raise InvalidArgumentError(
                f"channel {number} does not exist: the device has channels 1 to {CHANNELS}",
                call=call,
            )
        return number - 1

    def _resolve_rate(self, call: str) -> Tuple[int, float]:
        """(index, rate) of the rate in use for the current width and USB link."""
        table = list(self.device.rates(self._bits))
        if self._rate is None:
            return 0, table[0]
        for index, rate in enumerate(table):
            if rate <= self._rate * (1 + 1e-9):
                return index, rate
        raise InvalidArgumentError(
            f"sample rate {self._rate:g} Sa/s is below the lowest rate of the device "
            f"({table[-1]:g} Sa/s)",
            call=call,
        )

    def _check_rate(self, hertz: float, call: str) -> None:
        highest = list(self.device.rates(self._bits))[0]
        lowest = list(self.device.rates(self._bits))[-1]
        if hertz > highest * (1 + 1e-9):
            raise InvalidArgumentError(
                f"sample rate {hertz:g} Sa/s is above the highest rate of the device with this "
                f"USB link and {self._bits} channels ({highest:g} Sa/s)",
                call=call,
            )
        if hertz < lowest * (1 - 1e-9):
            raise InvalidArgumentError(
                f"sample rate {hertz:g} Sa/s is below the lowest rate of the device "
                f"({lowest:g} Sa/s)",
                call=call,
            )

    def _masks(self) -> Tuple[int, int, int, int, int]:
        high = low = rising = falling = either = 0
        for bit, condition in self._conditions.items():
            mask = 1 << bit
            if condition == "HIGH":
                high |= mask
            elif condition == "LOW":
                low |= mask
            elif condition == "RISING":
                rising |= mask
            elif condition == "FALLING":
                falling |= mask
            elif condition == "EITHER":
                either |= mask
        return high, low, rising, falling, either

    # ----- identification and reset -------------------------------------------------------
    def fn_identification_query(self) -> str:
        """Call ``identification_query``: manufacturer, model, serial number, versions."""
        serial, firmware, hardware, _usb3 = self.device.info()
        return f"WeAct Studio,Logic Analyzer V2,{serial},FW{firmware} HW{hardware}"

    def fn_reset(self) -> None:
        """Call ``reset``: stop a running capture and restore the default settings."""
        self.device.stop()
        self._started = False
        self._defaults()

    # ----- sample rate and record ---------------------------------------------------------
    def fn_set_sample_rate(self, value: float) -> None:
        """Call ``set_sample_rate``: the highest sample rate of the device not above ``value``."""
        hertz = float(value)
        self._check_rate(hertz, "set_sample_rate")
        self._rate = hertz

    def fn_query_sample_rate(self) -> float:
        """Call ``query_sample_rate``: the sample rate in use."""
        return self._resolve_rate("query_sample_rate")[1]

    def fn_query_maximum_sample_rate(self) -> float:
        """Call ``query_maximum_sample_rate``: the highest sample rate with the current settings."""
        return float(list(self.device.rates(self._bits))[0])

    def fn_set_record_length(self, value: int) -> None:
        """Call ``set_record_length``: the number of samples of one record."""
        length = int(value)
        if length < 1:
            raise InvalidArgumentError(
                f"record length {length} is below 1", call="set_record_length"
            )
        if length <= self._pre_trigger:
            raise InvalidArgumentError(
                f"record length {length} is not above the pre-trigger samples "
                f"({self._pre_trigger})",
                call="set_record_length",
            )
        self._record_length = length

    def fn_query_record_length(self) -> int:
        """Call ``query_record_length``: the number of samples of one record."""
        return self._record_length

    # ----- channels and threshold ---------------------------------------------------------
    def fn_set_channel_state(self, channel_number: int, state: bool) -> None:
        """Call ``set_channel_state``: enable or disable the capture of a channel (1-based)."""
        mask = 1 << self._channel_bit(channel_number, "set_channel_state")
        enabled = self._enabled | mask if state else self._enabled & ~mask
        if enabled == 0:
            raise InvalidArgumentError(
                "at least one channel must stay enabled", call="set_channel_state"
            )
        self._enabled = enabled

    def fn_set_threshold(self, value: float) -> None:
        """Call ``set_threshold``: the input threshold in volts at the pin. On the real device the
        settings from 0.6 to 1.0 V all switch at 1.1 to 1.2 V, so the low end is not reliable
        (issue 175; ``scripts/weact_hwtest.py switching-level`` measures it)."""
        volts = float(value)
        low, high = THRESHOLD_RANGE
        if not low - 1e-9 <= volts <= high + 1e-9:
            raise InvalidArgumentError(
                f"threshold {volts:g} V is outside {low:g} to {high:g} V (at the pin)",
                call="set_threshold",
            )
        self._threshold = volts

    def fn_query_threshold(self) -> float:
        """Call ``query_threshold``: the input threshold set in this session."""
        if self._threshold is None:
            raise InvalidArgumentError(
                "the threshold was not set in this session and the device cannot report it: "
                "call set_threshold first",
                call="query_threshold",
            )
        return self._threshold

    # ----- trigger ------------------------------------------------------------------------
    def fn_set_trigger_condition(self, channel_number: int, condition: str) -> None:
        """Call ``set_trigger_condition``: the trigger condition of a channel (NONE removes it)."""
        bit = self._channel_bit(channel_number, "set_trigger_condition")
        name = str(condition).upper()
        if name not in _CONDITIONS:
            raise ValueNotHandledError(
                f"trigger condition {condition!r} is not handled (use {', '.join(_CONDITIONS)})",
                call="set_trigger_condition",
            )
        if name == "NONE":
            self._conditions.pop(bit, None)
        else:
            self._conditions[bit] = name

    def fn_set_trigger_position(self, value: int) -> None:
        """Call ``set_trigger_position``: the number of samples of the record before the trigger."""
        pre = int(value)
        if pre < 0 or pre >= self._record_length:
            raise InvalidArgumentError(
                f"trigger position {pre} is outside 0 to {self._record_length - 1} "
                f"(the record has {self._record_length} samples)",
                call="set_trigger_position",
            )
        self._pre_trigger = pre

    def fn_set_trigger_timeout(self, value: float) -> None:
        """Call ``set_trigger_timeout``: seconds before it starts without a trigger (0: wait)."""
        seconds = float(value)
        if seconds < 0:
            raise InvalidArgumentError(
                "the trigger timeout cannot be negative", call="set_trigger_timeout"
            )
        self._timeout = seconds

    # ----- capture ------------------------------------------------------------------------
    def fn_start_capture(self) -> None:
        """Call ``start_capture``: arm the capture; it returns at once."""
        index, _rate = self._resolve_rate("start_capture")
        masks = self._masks()
        used = masks[0] | masks[1] | masks[2] | masks[3] | masks[4]
        if used & ~self._enabled:
            raise InvalidArgumentError(
                "a channel of the trigger is not enabled (set_channel_state)", call="start_capture"
            )
        self.device.start(
            self._bits,
            index,
            self._record_length,
            self._pre_trigger,
            masks,
            self._enabled,
            self._threshold,
            self._timeout or None,
        )
        self._started = True

    def fn_stop_capture(self) -> None:
        """Call ``stop_capture``: stop the capture that is running."""
        self.device.stop()

    def fn_query_capture_state(self) -> str:
        """Call ``query_capture_state``: IDLE, ARMED, TRIGGERED, DONE or OVERRUN."""
        return str(self.device.state()) if self._started else "IDLE"

    def _record(self, call: str) -> bytes:
        if not self._started:
            raise InvalidArgumentError("no capture was started", call=call)
        state = self.device.state()
        if state == "OVERRUN":
            raise StepFailedError(
                call, 0, TransportError(f"[TRN-002] {self.device.error() or 'samples were lost'}")
            )
        if state != "DONE":
            raise InvalidArgumentError(
                f"the capture is not complete (state {state}): wait for DONE", call=call
            )
        return bytes(self.device.record())

    def fn_read_samples(self) -> bytes:
        """Call ``read_samples``: the record as 16-bit LE words, bit 0 = channel 1."""
        return self._record("read_samples")

    def fn_read_channel_samples(self, channel_number: int) -> List[int]:
        """Call ``read_channel_samples``: the record as the 0 and 1 of one channel."""
        bit = self._channel_bit(channel_number, "read_channel_samples")
        words = array("H")
        words.frombytes(self._record("read_channel_samples"))
        if sys.byteorder == "big":
            words.byteswap()
        return [(word >> bit) & 1 for word in words]
