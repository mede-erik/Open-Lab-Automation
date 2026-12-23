# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The pyvisa adapter over HiSLIP and VXI-11, with pyvisa-py against fake instruments that speak
the real protocols. Each call runs with a limit: over HiSLIP a wrong read never returns."""

import threading

import pytest

pytest.importorskip("pyvisa")
pytest.importorskip("pyvisa_py")

from ola._visa import VisaConnection, list_resources  # noqa: E402
from ola.errors import TransportClosed, TransportTimeout  # noqa: E402
from ola.tester import open_visa  # noqa: E402
from tests.lan_instruments import FakeHislipInstrument, FakeVxi11Instrument  # noqa: E402

BLOCK = bytes(range(256)) * 100  # longer than one pyvisa chunk, with every byte value
ANSWERS = {
    b"*IDN?": b"ACME,X1,0,1.0\n",
    b"BLOCK?": b"#525600" + BLOCK + b"\n",
    b"BARE?": b"#525600" + BLOCK,
    b"TWO?": b"one\r\ntwo\n",
    b"NOEND?": b"3.5",
    b"CRLF?": b"#15hello\r\n",
}


def limited(function, *args, seconds=10):
    """``function(*args)``, failing the test if it does not return."""
    result = {}

    def run():
        try:
            result["value"] = function(*args)
        except Exception as exc:
            result["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    assert not thread.is_alive(), "the call never returned"
    if "error" in result:
        raise result["error"]
    return result["value"]


@pytest.fixture(params=[FakeHislipInstrument, FakeVxi11Instrument], ids=["hislip", "vxi11"])
def instrument(request):
    inst = request.param(ANSWERS.get)
    yield inst
    inst.close()


@pytest.fixture
def link(instrument):
    connection = VisaConnection.open(instrument.address, 400, backend="@py")
    yield connection
    connection.close()


def test_query_twice(link):
    assert limited(link.query, "*IDN?") == "ACME,X1,0,1.0"
    assert limited(link.query, "*IDN?") == "ACME,X1,0,1.0"


@pytest.mark.parametrize("command", ["BLOCK?", "BARE?"])
def test_block_with_and_without_a_final_terminator(link, command):
    link.send(command)
    assert limited(link.read_block) == BLOCK
    assert limited(link.query, "*IDN?") == "ACME,X1,0,1.0"


def test_two_lines_in_one_message(link):
    assert limited(link.query, "TWO?") == "one"
    assert limited(link.read_line) == "two"


def test_the_end_of_the_message_ends_the_answer(link):
    assert limited(link.query, "NOEND?") == "3.5"


def test_reading_more_than_the_answer_is_a_timeout(link):
    link.query("*IDN?")
    with pytest.raises(TransportTimeout, match="TRN-003"):
        limited(link.read_line)
    with pytest.raises(TransportTimeout, match="TRN-003"):
        limited(link.read_exact, 1)


def test_flush_after_an_answer_and_after_a_timeout(link):
    link.query("*IDN?")
    limited(link.flush_input)
    with pytest.raises(TransportTimeout):
        limited(link.query, "NOTHING")
    limited(link.flush_input)
    assert limited(link.query, "*IDN?") == "ACME,X1,0,1.0"


def test_flush_drops_what_was_not_read(link):
    link.query("TWO?")
    limited(link.flush_input)
    assert limited(link.query, "*IDN?") == "ACME,X1,0,1.0"


@pytest.mark.parametrize("first", ["CRLF?", "TWO?"])
def test_what_is_left_of_a_hislip_answer_is_not_the_next_answer(first):
    inst = FakeHislipInstrument(ANSWERS.get)
    link = VisaConnection.open(inst.address, 400, backend="@py")
    if first == "CRLF?":
        link.send(first)
        assert limited(link.read_block) == b"hello"
    else:
        assert limited(link.query, first) == "one"
    assert limited(link.query, "*IDN?") == "ACME,X1,0,1.0"
    link.close()
    inst.close()


def test_the_rest_of_a_message_without_terminator_is_a_line(link):
    link.send("NOEND?")
    assert limited(link.read_exact, 1) == b"3"
    assert limited(link.read_line) == ".5"


def test_a_long_hislip_line_in_many_messages():
    inst = FakeHislipInstrument({b"LONG?": b"x" * 50000 + b"\n"}.get, chunk=1000)
    link = VisaConnection.open(inst.address, 1000, backend="@py")
    assert limited(link.query, "LONG?") == "x" * 50000
    link.close()
    inst.close()


def test_a_hislip_answer_cut_by_a_timeout_never_gives_a_wrong_one():
    resume = threading.Event()
    inst = FakeHislipInstrument(ANSWERS.get, stall=resume)
    link = VisaConnection.open(inst.address, 200, backend="@py")
    resource = link._res
    with pytest.raises(TransportTimeout):
        limited(link.query, "*IDN?")
    resume.set()
    limited(link.flush_input)
    link.timeout_ms = 1000
    with pytest.raises(TransportClosed, match="TRN-004"):  # the place in the stream is lost
        limited(link.query, "*IDN?")
    assert not link.is_open
    with pytest.raises(Exception):  # the resource was closed: its sockets are free
        resource.session
    inst.close()


def test_a_late_hislip_answer_does_not_become_the_next_one():
    release = threading.Event()

    def reply(command):
        if command == b"SLOW?":
            release.wait(5)
            return b"late\n"
        return b"right\n"

    inst = FakeHislipInstrument(reply)
    link = VisaConnection.open(inst.address, 200, backend="@py")
    with pytest.raises(TransportTimeout):
        limited(link.query, "SLOW?")
    limited(link.flush_input)
    release.set()
    link.timeout_ms = 3000
    assert limited(link.query, "NEXT?") == "right"
    link.close()
    inst.close()


def test_a_long_hislip_answer_in_many_messages():
    inst = FakeHislipInstrument(ANSWERS.get, chunk=1000)
    link = VisaConnection.open(inst.address, 1000, backend="@py")
    link.send("BLOCK?")
    assert limited(link.read_block) == BLOCK
    assert inst.sub_address == b"hislip0"
    link.close()
    inst.close()


def test_an_instrument_switched_off_closes_the_hislip_connection():
    inst = FakeHislipInstrument(ANSWERS.get)
    link = VisaConnection.open(inst.address, 400, backend="@py")
    inst.drop_clients()
    with pytest.raises(TransportClosed, match="TRN-004"):
        for _ in range(3):  # the first write can still be accepted by the system
            limited(link.query, "*IDN?")
    assert not link.is_open


def test_the_opener_of_the_application_accepts_both_protocols(instrument):
    link = open_visa(instrument.address, None, "ANY", timeout_ms=400)
    assert limited(link.query, "*IDN?") == "ACME,X1,0,1.0"
    link.close()


# ---------------------------------------------------------------- list of the resources


@pytest.fixture
def offline(monkeypatch):
    """pyvisa-py on a computer without a network: the HiSLIP search fails. A serial port, a GPIB
    board and a VXI-11 instrument are there. Returns the searches that were made."""
    import pyvisa
    from pyvisa.constants import InterfaceType
    from pyvisa_py import tcpip
    from pyvisa_py.sessions import Session

    asked = []

    def finds(kind, *names):
        def search(*_args, **_kwargs):
            asked.append(kind)
            if not names:
                raise RuntimeError("No interfaces to listen on")
            return list(names)

        return staticmethod(search)

    serial = type("Serial", (), {"list_resources": finds("serial", "ASRL3::INSTR")})
    gpib = type("Gpib", (), {"list_resources": finds("gpib", "GPIB0::INTFC", "GPIB0::7::INSTR")})
    monkeypatch.setattr(
        tcpip.TCPIPInstrVxi11, "list_resources", finds("vxi11", "TCPIP::10.0.0.5::INSTR")
    )
    monkeypatch.setattr(tcpip.TCPIPInstrHiSLIP, "list_resources", finds("hislip"))
    classes = {
        (InterfaceType.tcpip, "INSTR"): tcpip.TCPIPInstrSession,
        (InterfaceType.asrl, "INSTR"): serial,
        (InterfaceType.gpib, "INTFC"): gpib,
    }
    monkeypatch.setattr(
        Session, "iter_valid_session_classes", classmethod(lambda cls: iter(classes.items()))
    )
    yield pyvisa.ResourceManager("@py"), asked


def test_a_search_that_fails_does_not_hide_the_others(offline):
    problems = []
    assert list_resources(offline[0], problems=problems) == [
        "TCPIP::10.0.0.5::INSTR",  # VXI-11 is listed even if the HiSLIP search fails
        "ASRL3::INSTR",
        "GPIB0::7::INSTR",
    ]
    assert problems == ["HiSLIP: RuntimeError: No interfaces to listen on"]


def test_the_network_is_not_searched_for_a_serial_port_or_a_gpib_board(offline):
    from ola.gpib_adapter import GpibAdapterConfig, _boards, _listed_addresses

    manager, asked = offline
    assert list_resources(manager, "ASRL?*::INSTR") == ["ASRL3::INSTR"]
    assert _boards(manager) == ["GPIB0::INTFC"]
    assert _listed_addresses(GpibAdapterConfig(name="Main", board=0), lambda _: manager) == [7]
    assert asked == ["serial", "gpib", "gpib"]


def test_the_diagnostics_list_the_serial_ports_without_a_network(offline):
    from ola.tester import visa_diagnostics

    assert "ASRL3::INSTR" in visa_diagnostics()


def test_a_vendor_library_that_fails_gives_an_empty_list():
    class Manager:
        visalib = object()

        def list_resources(self, query):
            raise OSError("no driver")

    problems = []
    assert list_resources(Manager(), "USB?*::INSTR", problems) == []
    assert problems == ["USB?*::INSTR: OSError: no driver"]
