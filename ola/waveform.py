# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Whole-memory waveform transfer built from the logical calls.

``read_waveform`` transfers one block (an instrument can send only so many points in one
transfer). ``read_waveform_full`` stops the acquisition, so that every block comes from the same
capture, and reads the blocks one after the other until the whole memory is transferred.

``setting_in_use`` asks the oscilloscope for a setting that a measurement needs to judge the
waveform (the volts per division, the offset): the file may not give it, and the oscilloscope may
have rounded what was asked.

A capture takes the time of the screen: an oscilloscope stopped before has a part of the record, or
the one of before. ``capture_time`` says how long to wait after ``run_acquisition``, and
``short_record`` if the record that came back does not fill the screen.
"""

from __future__ import annotations

import math
import re
from array import array
from typing import Any, Dict, Mapping, Optional

from .call_errors import CallError

SCREEN_DIVISIONS = 10  # horizontal
SCREEN_WAIT = 1.5  # screens: the one to fill, and a half for the trigger to arrive
SHORT_RECORD = 0.9  # of the screen: a record below this part is not whole

_POINTS = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([KkMm]?)\s*(?:pts)?\s*$")
_MULTIPLIER = {"": 1, "K": 1_000, "M": 1_000_000}


def parse_points(value: Any) -> Optional[int]:
    """'10M' -> 10000000, '500k' -> 500000, 1000 -> 1000. None if it is not a point count."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    match = _POINTS.match(str(value))
    if not match:
        return None
    return int(float(match.group(1)) * _MULTIPLIER[match.group(2).upper()])


def setting_in_use(
    handle: Any, query: str, given: Optional[float] = None, **args: Any
) -> Optional[float]:
    """The number that the call ``query`` (``query_channel_scale``...) answers; ``given``, the value
    of the file, if the model does not have the call or does not answer a number."""
    if not handle.supports(query):
        return given
    try:
        value = handle.call(query, **args)
    except CallError:
        return given
    known = isinstance(value, (int, float)) and not isinstance(value, bool)
    return float(value) if known and math.isfinite(value) else given


def capture_time(time_per_div: Optional[float], at_least: float = 0.0) -> float:
    """The seconds to wait between ``run_acquisition`` and the reading for a whole screen, never
    less than ``at_least`` (all there is if the time per division is not known)."""
    return max(at_least, SCREEN_WAIT * SCREEN_DIVISIONS * (time_per_div or 0.0))


def short_record(wave: Mapping[str, Any], time_per_div: Optional[float]) -> Optional[str]:
    """What to write in the log if the record of ``wave`` is shorter than the screen, else None."""
    count, time = len(wave["voltage"]), wave["time"]
    if not time_per_div or count < 2:
        return None
    interval = wave.get("sample_interval") or (time[-1] - time[0]) / (count - 1)
    record, screen = count * interval, SCREEN_DIVISIONS * time_per_div
    if record >= SHORT_RECORD * screen:
        return None
    return (
        f"the record is short, {record:.3g} s of the {screen:.3g} s of the screen: raise "
        "capture_wait_s"
    )


def read_waveform_full(
    handle: Any,
    channel_number: int,
    bits: int = 8,
    stop: bool = True,
    max_blocks: int = 1000,
) -> Dict[str, Any]:
    """Read the whole acquisition memory of a channel as one ``read_waveform`` result.

    * ``stop``: stop the acquisition first (``stop_acquisition``). The acquisition is left
      stopped; start it again with ``run_acquisition``.
    * The block size is the model's ``query_waveform_max_points``; the total is the memory depth
      (``set_acquisition_depth`` read back). Without a depth the blocks are read until one comes
      back shorter than the block size.
    * The result has the keys of ``read_waveform`` plus ``blocks``.
    """
    if stop and handle.supports("stop_acquisition"):
        handle.call("stop_acquisition")

    block = None
    if handle.supports("query_waveform_max_points"):
        block = parse_points(handle.call("query_waveform_max_points"))
    depth = None
    if handle.supports("set_acquisition_depth"):
        try:
            depth = parse_points(handle.readback("set_acquisition_depth"))
        except CallError:
            depth = None

    result: Optional[Dict[str, Any]] = None
    time, voltage = array("d"), array("d")
    blocks = 0
    while blocks < max_blocks:
        got = handle.call(
            "read_waveform",
            channel_number=channel_number,
            bits=bits,
            start=len(voltage),
            points=block or 0,
        )
        if result is None:
            result = got
        n = got["points"]
        if n <= 0:
            break
        time.extend(got["time"])
        voltage.extend(got["voltage"])
        blocks += 1
        if depth is not None and len(voltage) >= depth:
            break
        if block is None or n < block:
            break

    if result is None or not len(voltage):
        raise CallError(
            "read_waveform_full: the instrument returned no points", call="read_waveform"
        )
    full = dict(result)
    full.update(time=time, voltage=voltage, points=len(voltage), blocks=blocks)
    return full
