# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""VISA addresses of LAN instruments. Qt-free.

LXI is the name of the standard for instruments on a network, not a protocol: the commands (SCPI)
travel over one of three protocols, and the address says which one::

    TCPIP0::192.168.1.50::inst0::INSTR      VXI-11      (port mapper on port 111)
    TCPIP0::192.168.1.50::hislip0::INSTR    HiSLIP      (port 4880), newer and faster
    TCPIP0::192.168.1.50::5025::SOCKET      raw socket  (the port depends on the instrument)

``lan_options`` tells which of them a model of the instrument library can use.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional

VXI11 = "vxi11"
HISLIP = "hislip"
RAW_SOCKET = "raw_socket"

DEFAULT_PORTS = {VXI11: 111, HISLIP: 4880, RAW_SOCKET: 5025}
"""TCP port of each protocol (for a raw socket: the most common one)."""

PROTOCOL_NAMES = {VXI11: "VXI-11", HISLIP: "HiSLIP", RAW_SOCKET: "SCPI socket"}
"""Name of each protocol for the user (the same in every language)."""

_ADDRESS = re.compile(
    r"^TCPIP(?P<board>\d*)::(?P<host>[^:]+)"
    r"(?:::(?P<device>(?:inst|hislip)\d*(?:,\d+)?|\d+))?(?:::(?P<resource>INSTR|SOCKET))?$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LanAddress:
    """The parts of a LAN address. ``device`` is the text after the host, as written (``inst0``,
    ``hislip0,4880``, a port), empty if there is none."""

    host: str
    protocol: str
    port: int
    device: str = ""
    board: str = ""

    def with_host(self, host: str) -> str:
        """The same address on another host: the device name and the port are kept."""
        device = f"::{self.device}" if self.device else ""
        resource = "SOCKET" if self.protocol == RAW_SOCKET else "INSTR"
        return f"TCPIP{self.board}::{host}{device}::{resource}"


@dataclass(frozen=True)
class LanOption:
    """A protocol that can be offered for a model. ``declared``: the library lists it (or, for a
    model without ``transports``, its address example uses it); otherwise the instrument may
    support it, but nobody has checked. ``port``: None if
    the library does not say it (a raw socket whose port is chosen on the instrument)."""

    protocol: str
    port: Optional[int]
    declared: bool


def parse_lan_address(address: Any) -> Optional[LanAddress]:
    """The parts of a ``TCPIP...`` address, or None if it is not a LAN address. VISA allows leaving
    out the final ``::INSTR``."""
    match = _ADDRESS.match(str(address or "").strip())
    if match is None:
        return None
    device = match["device"] or ""
    resource = (match["resource"] or "").upper()
    if not resource and device.isdigit():
        return None  # a port alone does not say which protocol
    if resource == "SOCKET":
        if not device.isdigit():
            return None
        protocol, port = RAW_SOCKET, int(device)
    else:
        protocol = HISLIP if device.lower().startswith(HISLIP) else VXI11
        port = DEFAULT_PORTS[protocol]
        if "," in device:
            port = int(device.split(",")[1])
        elif device.isdigit():
            port = int(device)
    return LanAddress(match["host"], protocol, port, device, match["board"])


def same_instrument(one: Any, other: Any) -> bool:
    """True if two addresses reach the same instrument: the same address, or the main device of
    the same host over VXI-11 and over HiSLIP (a search finds such an instrument twice)."""
    if one == other:
        return True
    a, b = parse_lan_address(one), parse_lan_address(other)
    if a is None or b is None or RAW_SOCKET in (a.protocol, b.protocol):
        return False
    main = ("", "inst0", "hislip0")
    return a.host.lower() == b.host.lower() and all(
        lan.device.lower().split(",")[0] in main for lan in (a, b)
    )


def lan_options(connections: Iterable[Dict[str, Any]]) -> List[LanOption]:
    """The LAN protocols of a model, from its ``supported_connection_types`` in the library.

    The declared ones come first: the ``transports`` in the order of the library, starting from
    the protocol of the address example; without ``transports``, the protocol of the example
    alone (VXI-11 if there is no example). For an ``LXI`` instrument the
    other protocols follow as not declared; an instrument that only has a raw socket
    (``LXI raw socket``) is not offered anything else."""
    ports: Dict[str, Optional[int]] = {}
    is_lxi = False
    for connection in connections:
        kind = str(connection.get("type", "")).upper()
        if not kind.startswith("LXI"):
            continue
        is_lxi = is_lxi or kind == "LXI"
        example = parse_lan_address(connection.get("address_format_example"))
        first = example.protocol if example else (VXI11 if kind == "LXI" else RAW_SOCKET)
        transports = connection.get("transports") or [{"kind": first}]
        for transport in sorted(transports, key=lambda t: t.get("kind") != first):
            protocol = transport.get("kind")
            if protocol not in DEFAULT_PORTS:
                continue
            standard = None if protocol == RAW_SOCKET else DEFAULT_PORTS[protocol]
            ports[protocol] = transport.get("port") or ports.get(protocol) or standard
    options = [LanOption(protocol, port, True) for protocol, port in ports.items()]
    if is_lxi:
        options += [LanOption(p, None, False) for p in DEFAULT_PORTS if p not in ports]
    return options
