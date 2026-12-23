# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""LAN addresses and the protocols a model of the library can use."""

import pytest

from ola.lan_address import (
    HISLIP,
    RAW_SOCKET,
    VXI11,
    LanOption,
    lan_options,
    parse_lan_address,
    same_instrument,
)

VXI_EXAMPLE = "TCPIP0::{IP_ADDRESS}::inst0::INSTR"


@pytest.mark.parametrize(
    "address,protocol,port",
    [
        ("TCPIP0::10.0.0.5::inst0::INSTR", VXI11, 111),
        ("TCPIP::scope.lab::INSTR", VXI11, 111),
        ("TCPIP0::10.0.0.5::hislip0::INSTR", HISLIP, 4880),
        ("tcpip::10.0.0.5::HISLIP1,4999::instr", HISLIP, 4999),
        ("TCPIP0::10.0.0.5::5025::SOCKET", RAW_SOCKET, 5025),
        ("TCPIP0::10.0.0.5::5025::INSTR", VXI11, 5025),
    ],
)
def test_parse(address, protocol, port):
    lan = parse_lan_address(address)
    assert (lan.protocol, lan.port) == (protocol, port)
    assert lan.with_host(lan.host).upper() == address.upper()


@pytest.mark.parametrize(
    "address",
    [
        None,
        "",
        "GPIB0::7::INSTR",
        "TCPIP0::1.2.3.4::SOCKET",
        "TCPIP0::h::inst0::SOCKET",
        "TCPIP0::1.2.3.4::5025",
    ],
)
def test_not_a_lan_address(address):
    assert parse_lan_address(address) is None


def test_the_final_instr_can_be_left_out():
    lan = parse_lan_address("TCPIP0::1.2.3.4::hislip0")
    assert (lan.host, lan.protocol) == ("1.2.3.4", HISLIP)
    assert lan.with_host("1.2.3.5") == "TCPIP0::1.2.3.5::hislip0::INSTR"


@pytest.mark.parametrize(
    "one,other,same",
    [
        ("TCPIP::1.2.3.4::INSTR", "TCPIP::1.2.3.4::hislip0,4880::INSTR", True),
        ("TCPIP0::1.2.3.4::inst0::INSTR", "TCPIP::1.2.3.4::INSTR", True),
        ("TCPIP::1.2.3.4::INSTR", "TCPIP::1.2.3.5::INSTR", False),
        ("TCPIP::1.2.3.4::inst0::INSTR", "TCPIP::1.2.3.4::inst1::INSTR", False),
        ("TCPIP::1.2.3.4::5025::SOCKET", "TCPIP::1.2.3.4::INSTR", False),
        ("GPIB0::7::INSTR", "GPIB0::7::INSTR", True),
        (None, "GPIB0::7::INSTR", False),
    ],
)
def test_same_instrument(one, other, same):
    assert same_instrument(one, other) is same


def test_with_host_keeps_the_rest():
    lan = parse_lan_address("TCPIP2::10.0.0.5::hislip1,4999::INSTR")
    assert lan.with_host("10.0.0.6") == "TCPIP2::10.0.0.6::hislip1,4999::INSTR"


def test_options_of_a_model_with_transports():
    options = lan_options(
        [
            {"type": "USB-TMC"},
            {
                "type": "LXI",
                "address_format_example": VXI_EXAMPLE,
                "transports": [
                    {"kind": "hislip"},
                    {"kind": "vxi11"},
                    {"kind": "raw_socket", "port": 8003},
                ],
            },
        ]
    )
    assert options == [
        LanOption(VXI11, 111, True),
        LanOption(HISLIP, 4880, True),
        LanOption(RAW_SOCKET, 8003, True),
    ]


def test_the_protocol_of_the_example_is_not_declared_if_the_transports_leave_it_out():
    connection = {
        "type": "LXI",
        "address_format_example": VXI_EXAMPLE,
        "transports": [{"kind": "raw_socket", "port": 5025}],
    }
    assert lan_options([connection]) == [
        LanOption(RAW_SOCKET, 5025, True),
        LanOption(VXI11, None, False),
        LanOption(HISLIP, None, False),
    ]


def test_an_lxi_connection_without_transports_is_vxi11():
    options = lan_options([{"type": "LXI"}])
    assert [(o.protocol, o.declared) for o in options] == [
        (VXI11, True),
        (HISLIP, False),
        (RAW_SOCKET, False),
    ]


def test_an_instrument_with_only_a_socket_is_offered_only_that():
    for example in ("{IP_ADDRESS}", "TCPIP0::{IP_ADDRESS}::{PORT}::SOCKET"):
        connection = {"type": "LXI raw socket", "address_format_example": example}
        assert lan_options([connection]) == [LanOption(RAW_SOCKET, None, True)]


def test_an_instrument_without_lan_has_no_options():
    assert lan_options([{"type": "GPIB"}, {"type": "SERIAL"}]) == []
