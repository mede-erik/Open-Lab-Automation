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


def test_one_kind_of_resource_that_fails_does_not_hide_the_others(monkeypatch):
    import pyvisa
    from pyvisa_py.sessions import Session

    class Usb:
        @staticmethod
        def list_resources():
            return ["USB0::1::2::X::INSTR", "USB0::1::2::X::RAW"]

    class Lan:
        @staticmethod
        def list_resources():
            raise RuntimeError("No interfaces to listen on")

    monkeypatch.setattr(
        Session,
        "iter_valid_session_classes",
        classmethod(lambda cls: iter([("lan", Lan), ("usb", Usb)])),
    )
    assert list_resources(pyvisa.ResourceManager("@py")) == ["USB0::1::2::X::INSTR"]


def test_a_vendor_library_that_fails_gives_an_empty_list():
    class Manager:
        visalib = object()

        def list_resources(self):
            raise OSError("no driver")

    assert list_resources(Manager()) == []
