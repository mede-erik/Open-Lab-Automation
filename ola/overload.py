# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""A reading in overload is not a value (no Qt).

A multimeter or a datalogger whose input is beyond the range, or whose thermocouple is open, does
not answer with an error: it answers a number that no measurement can give. It is ``9.9E+37`` for
the instruments that speak SCPI (``9.91E+37`` is their "not a number"), with the sign of the input;
the HP 3478A, older than SCPI, answers ``+9.99999E+9`` (it is written in its entry of the library).

Whoever reads a meter gives the number **as the instrument answered it**, before any scale or
attenuation, to an ``OverloadWatch``: the value comes back as it is, or ``None`` for an overload,
and the log of the run says it, once when the overload begins and once when it ends (a log of a
day with an open thermocouple has one line, not one for each sample). What is computed from a
missing value is missing too: ``mean`` of some readings, one of them in overload, is ``None`` and
not the mean of the others, which would be a value nobody measured.
"""

from __future__ import annotations

import statistics
from typing import Any, Callable, Dict, Mapping, Optional, Sequence, Tuple

OVERLOAD = 9.0e37  # this and above, of either sign: 9.9E+37, 9.91E+37, infinity
OTHER_ANSWERS = (9.99999e9,)  # the HP 3478A: all the digits of its display


def is_overload(value: Any) -> bool:
    """True if ``value`` is the number an instrument answers when it has none to give (also "not a
    number"). Text, booleans and ``None`` are not overloads."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return value != value or abs(value) >= OVERLOAD or abs(value) in OTHER_ANSWERS


def mean(values: Sequence[Optional[float]]) -> Optional[float]:
    """The mean, or ``None`` if one of the values is missing (or there is none)."""
    if not values or any(v is None for v in values):
        return None
    return statistics.fmean(values)  # type: ignore[arg-type]


def reading_name(name: str, args: Optional[Mapping[str, Any]] = None) -> str:
    """``name`` with the channel that the arguments of the call give: ``vout (channel 103)``."""
    for key in ("channels", "channel_number", "channel"):
        value = (args or {}).get(key)
        if value not in (None, ""):
            return f"{name} (channel {value})"
    return name


class OverloadWatch:
    """The overloads of one run: ``value(...)`` for every number read from an instrument."""

    def __init__(self, log: Callable[..., None]):
        """``log(message, level)`` writes in the log of the run (``ctx.log``)."""
        self._log = log
        self._count: Dict[Tuple[str, str], int] = {}  # (instrument, reading) in overload -> times

    def value(self, answer: Any, instrument: str, reading: str) -> Any:
        """``answer``, or ``None`` if it is an overload; the log names ``instrument`` and
        ``reading`` when an overload begins and when it ends."""
        key = (instrument, reading)
        if is_overload(answer):
            if key not in self._count:
                self._log(
                    f"{instrument}, {reading}: overload (the instrument answered {answer:g}: the "
                    "input is beyond the range, or a sensor is open); the value is left empty",
                    "warning",
                )
            self._count[key] = self._count.get(key, 0) + 1
            return None
        times = self._count.pop(key, 0)
        if times:
            self._log(f"{instrument}, {reading}: no more overload, after {times} reading(s)")
        return answer
