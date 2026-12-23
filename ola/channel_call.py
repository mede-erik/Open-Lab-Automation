# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""A call that must act on one channel of an instrument that has several.

Many logical calls take the channel as an argument (``set_voltage(channel_number=2, value=5)``).
Others do not (``output_on``, ``output_off``, ``output_state_query`` of a supply, every call of an
electronic load): on an instrument with several channels they act on the one that is **selected**,
the last one that was addressed, which can be another one. So the channel is chosen first with
``select_channel``, when the model has it.

On a model whose switch acts on every output at once (HP E3631A, OWON ODP) the selection changes
nothing: its outputs cannot be switched one by one.
"""

from __future__ import annotations

from typing import Any, Collection, Dict, List, Mapping, Optional, Tuple

Call = Tuple[str, Dict[str, Any]]

CHANNEL = "channel_number"
SELECT = "select_channel"


def channel_calls(
    name: str,
    args: Mapping[str, Any],
    channel: Optional[int],
    arguments: Collection[str],
    can_select: bool,
) -> List[Call]:
    """The calls that make ``name`` act on ``channel``: the call with the channel among its
    arguments if it takes it (``arguments``: those it has), otherwise ``select_channel`` first if
    the model has it (``can_select``), otherwise the call alone (an instrument with one channel).
    A ``channel_number`` already in ``args`` wins over ``channel``."""
    args = dict(args)
    given = args.pop(CHANNEL, None)
    channel = channel if given is None else given
    if channel is None:
        return [(name, args)]
    if CHANNEL in arguments:
        return [(name, {CHANNEL: channel, **args})]
    if can_select and name != SELECT:
        return [(SELECT, {CHANNEL: channel}), (name, args)]
    return [(name, args)]


def calls_on_channel(
    handle: Any, name: str, channel: Optional[int], args: Mapping[str, Any]
) -> List[Call]:
    """``channel_calls`` for the model of ``handle``. A handle that cannot tell the arguments of a
    call (a manual instrument) gets the plain call."""
    known = getattr(handle, "call_arguments", None)
    if not callable(known):
        return [(name, dict(args))]
    return channel_calls(name, args, channel, known(name), handle.supports(SELECT))


def call_on_channel(handle: Any, name: str, channel: Optional[int] = None, **args: Any) -> Any:
    """``handle.call(name, **args)`` on ``channel`` (see ``channel_calls``); None: the call as it
    is."""
    result = None
    for call, call_args in calls_on_channel(handle, name, channel, args):
        result = handle.call(call, **call_args)
    return result
