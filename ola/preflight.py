# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The calls of a measurement, checked before it asks or sends anything (no Qt).

A measurement says which logical calls it is going to make with the parameters of its file
(``Measurement.planned_calls``). Before the first question to the operator, and before anything is
sent, the runner has each of them planned for the model that is bound to it: a call the model does
not have (CALL-001), a value it does not take (CALL-002) or a wrong argument (CALL-003) refuses the
run, with the instrument, its model and the field of the file. Found later, the same error comes
after the operator has made the connections, and with a supply or a generator already on.

A call left out of the list is only not checked. What depends on the answer of an instrument (the
scale chosen from a signal) cannot be in it, and most of the limits a driver finds on the device
are found only by the call.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from .call_errors import CallError, CallNotSupportedError
from .channel_call import calls_on_channel
from .measurement import MeasurementError


@dataclass(frozen=True)
class PlannedCall:
    """A call the measurement is going to make on ``handle``; ``where`` is the field of the file
    that asks for it (``scope.memory_depth``), empty if none does."""

    handle: Any
    call: str
    args: Dict[str, Any] = field(default_factory=dict)
    where: str = ""


class CallsRefusedError(MeasurementError):
    """The instruments cannot do what the file asks; ``problems`` has a sentence for each reason and
    ``code`` is the one of the first (CALL-001, CALL-002, CALL-003)."""

    def __init__(self, problems: List[str], code: str):
        self.problems = problems
        self.code = code
        super().__init__("the measurement was not started: " + "; ".join(problems))


def planned_on_channel(
    handle: Any, name: str, channel: Optional[int], where: str = "", **args: Any
) -> List[PlannedCall]:
    """The calls that ``ola.channel_call.call_on_channel`` makes with these arguments."""
    calls = calls_on_channel(handle, name, channel, args)
    return [PlannedCall(handle, call, call_args, where) for call, call_args in calls]


def waveform_calls(scope: Any, channel: int, bits: int = 8) -> List[PlannedCall]:
    """What ``read_waveform_full`` cannot do without (``ola.waveform``): the first block."""
    args = {"channel_number": channel, "bits": bits, "start": 0, "points": 0}
    return [PlannedCall(scope, "read_waveform", args)]


def refusal(handle: Any, call: str, args: Mapping[str, Any]) -> Optional[CallError]:
    """Why ``handle`` would refuse the call, or None; nothing is sent. A handle that cannot check a
    call (``check_call``) is only asked if it has it (``supports``), one that has neither is
    trusted."""
    check = getattr(handle, "check_call", None)
    if callable(check):
        try:
            check(call, **args)
        except CallError as exc:
            return exc
        return None
    supports = getattr(handle, "supports", None)
    if callable(supports) and not supports(call):
        return CallNotSupportedError(f"call '{call}' is not supported by {handle.name}", call=call)
    return None


def check_calls(calls: Iterable[PlannedCall]) -> None:
    """Raise ``CallsRefusedError`` if an instrument refuses one of the ``calls``. For the values of
    a sweep only the first that is refused is told."""
    problems: List[str] = []
    code = ""
    told: set = set()
    seen: set = set()
    for planned in calls:
        handle = planned.handle
        key: Tuple[Any, ...] = (id(handle), planned.call, repr(sorted(planned.args.items())))
        if key in seen:
            continue
        seen.add(key)
        reason = refusal(handle, planned.call, planned.args)
        if reason is None or (id(handle), planned.call, reason.code) in told:
            continue
        told.add((id(handle), planned.call, reason.code))
        code = code or reason.code
        model = getattr(handle, "model_id", None)
        name = f"{handle.name} ({model})" if model else str(handle.name)
        problems.append(f"{name}{', ' + planned.where if planned.where else ''}: {reason}")
    if problems:
        raise CallsRefusedError(problems, code)
