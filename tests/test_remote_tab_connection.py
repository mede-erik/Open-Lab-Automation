# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""How the Remote control tab reaches the instruments: the VISA resource manager (the backends it
tries), the automatic retry of a failed connection (back-off, cap, cancel by the user) and the
error window that offers the diagnostics. No instrument: the resource manager and the network
check are fakes. The diagnostics window itself runs a worker thread and is not started here (a
test with the real thread crashed the whole suite)."""

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtCore import QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication, QDialog, QPushButton, QTextEdit  # noqa: E402

from frontend.core.LoadInstruments import LoadInstruments  # noqa: E402
from tests.conftest import LIBRARY_PATH  # noqa: E402

needs_library = pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available")

INST = {"instance_name": "PSU", "visa_address": "TCPIP0::1.2.3.4::inst0::INSTR"}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def library():
    li = LoadInstruments()
    assert li.load_instruments(LIBRARY_PATH)
    return li


@pytest.fixture
def tab(app, library):
    from frontend.ui.RemoteControlTab import RemoteControlTab

    tab = RemoteControlTab(library)
    tab._configure_serial = lambda instr, addr, inst: None
    yield tab
    tab.close()


class Resource:
    def __init__(self, fail_close=False):
        self.closed = False
        self.fail_close = fail_close

    def close(self):
        self.closed = True
        if self.fail_close:
            raise OSError("already gone")


class Manager:
    """A resource manager that opens what it is told to or fails."""

    def __init__(self, error=None):
        self.error = error
        self.opened = []

    def open_resource(self, address):
        if self.error:
            raise self.error
        resource = Resource()
        self.opened.append(address)
        return resource


class FakeVisa:
    """The ``pyvisa`` module: the backends that work and the ones that raise."""

    def __init__(self, works):
        self.works = works
        self.tried = []

    def ResourceManager(self, backend=None):  # noqa: N802
        self.tried.append(backend)
        if backend not in self.works:
            raise OSError(f"no backend {backend}")
        return Manager()


# ----- the VISA resource manager ---------------------------------------------------------------
@needs_library
def test_visa_missing_disables_the_control(tab, monkeypatch):
    import frontend.ui.RemoteControlTab as module

    monkeypatch.setattr(module, "PYVISA_AVAILABLE", False)
    assert tab._ensure_visa_initialized() is False
    assert tab._ensure_visa_initialized() is False  # asked once: the answer is kept


@needs_library
@pytest.mark.parametrize(
    "works, tried, ok",
    [({None}, [None], True), ({"@py"}, [None, "@py"], True), (set(), [None, "@py"], False)],
)
def test_the_system_visa_is_tried_first_then_the_py_backend(tab, monkeypatch, works, tried, ok):
    import frontend.ui.RemoteControlTab as module

    fake = FakeVisa(works)
    monkeypatch.setattr(module, "PYVISA_AVAILABLE", True)
    monkeypatch.setattr(module, "pyvisa", fake)
    tab.rm = None
    assert tab._ensure_visa_initialized() is ok
    assert fake.tried == tried and (tab.rm is not None) is ok
    assert tab._ensure_visa_initialized() is ok  # the second call does not start it again
    assert fake.tried == tried


class SystemAndPy:
    """The ``pyvisa`` module with a system library that refuses a resource and pyvisa-py."""

    class errors:  # noqa: N801
        class VisaIOError(Exception):
            pass

    def __init__(self, system_error=None, py_error=None):
        self.system = Manager(error=system_error)
        self.py = Manager(error=py_error)
        self.tried = []

    def ResourceManager(self, backend=None):  # noqa: N802
        self.tried.append(backend)
        return self.py if backend == "@py" else self.system


@needs_library
def test_a_resource_the_system_visa_refuses_is_tried_with_pyvisa_py(tab, monkeypatch):
    import frontend.ui.RemoteControlTab as module

    fake = SystemAndPy(system_error=SystemAndPy.errors.VisaIOError("VI_ERROR_RSRC_NFOUND"))
    monkeypatch.setattr(module, "PYVISA_AVAILABLE", True)
    monkeypatch.setattr(module, "pyvisa", fake)
    tab.rm = None
    assert tab._ensure_visa_initialized()
    assert tab._open_resource("USB0::1::2::3::INSTR") is not None
    assert fake.tried == [None, "@py"] and fake.py.opened == ["USB0::1::2::3::INSTR"]
    tab._open_resource("USB0::1::2::4::INSTR")
    assert fake.tried == [None, "@py"]  # the pyvisa-py manager is made once


@needs_library
def test_when_both_libraries_refuse_the_error_of_the_system_library_is_raised(tab, monkeypatch):
    import frontend.ui.RemoteControlTab as module

    system_error = SystemAndPy.errors.VisaIOError("system: not found")
    fake = SystemAndPy(system_error=system_error, py_error=OSError("No module named 'gpib'"))
    monkeypatch.setattr(module, "PYVISA_AVAILABLE", True)
    monkeypatch.setattr(module, "pyvisa", fake)
    tab.rm = None
    assert tab._ensure_visa_initialized()
    with pytest.raises(SystemAndPy.errors.VisaIOError) as raised:
        tab._open_resource("GPIB0::5::INSTR")
    assert raised.value is system_error


@needs_library
def test_a_failure_that_is_not_a_visa_error_is_not_retried(tab, monkeypatch):
    import frontend.ui.RemoteControlTab as module

    fake = SystemAndPy(system_error=OSError("boom"))
    monkeypatch.setattr(module, "PYVISA_AVAILABLE", True)
    monkeypatch.setattr(module, "pyvisa", fake)
    tab.rm = None
    assert tab._ensure_visa_initialized()
    with pytest.raises(OSError):
        tab._open_resource("GPIB0::5::INSTR")
    assert fake.tried == [None]


@needs_library
def test_with_pyvisa_py_as_the_only_library_there_is_no_second_try(tab):
    tab.rm = Manager(error=OSError("VI_ERROR_RSRC_NFOUND"))  # _rm_is_system stays False
    with pytest.raises(OSError):
        tab._open_resource("GPIB0::5::INSTR")


# ----- the automatic retry ---------------------------------------------------------------------
def checked_button(checked=True):
    b = QPushButton()
    b.setCheckable(True)
    b.setChecked(checked)
    return b


def pending_timer(tab, key):
    timer = QTimer(tab)
    timer.setSingleShot(True)
    tab.connection_timers[key] = timer
    tab.connection_retry_counts[key] = 1
    return timer


@needs_library
def test_a_retry_for_a_button_that_is_gone_or_unchecked_stops(tab):
    pending_timer(tab, "k")
    tab.safe_retry_connection(INST, None, "k")
    assert tab.connection_timers == {} and tab.connection_retry_counts == {}
    pending_timer(tab, "k")
    tab.rm = Manager()
    tab._visa_init_attempted = True
    tab.safe_retry_connection(INST, checked_button(False), "k")  # the user cancelled
    assert tab.connection_timers == {} and tab.rm.opened == []


@needs_library
def test_a_retry_without_visa_or_without_address_marks_the_button(tab):
    tab._visa_init_attempted = True
    tab.rm = None
    b = checked_button()
    tab.safe_retry_connection(INST, b, "k")
    assert "orange" in b.styleSheet() and not b.isChecked() and b.toolTip()
    tab.rm = Manager()
    b2 = checked_button()
    tab.safe_retry_connection({"instance_name": "PSU"}, b2, "k")
    assert "red" in b2.styleSheet() and not b2.isChecked()


@needs_library
def test_a_retry_that_connects_closes_the_old_connection_and_cancels_the_timer(tab):
    tab._visa_init_attempted = True
    tab.rm = Manager()
    old = Resource(fail_close=True)  # a stale connection that cannot even close
    tab.visa_connections[INST["visa_address"]] = old
    timer = pending_timer(tab, "k")
    b = checked_button()
    tab.safe_retry_connection(INST, b, "k")
    assert old.closed and tab.rm.opened == [INST["visa_address"]]
    assert "green" in b.styleSheet() and b.isChecked()
    assert tab.visa_connections[INST["visa_address"]] is not old
    assert tab.connection_timers == {} and tab.connection_retry_counts == {}
    assert not timer.isActive()


@needs_library
def test_a_failed_retry_waits_longer_each_time_and_gives_up_at_the_cap(tab):
    tab._visa_init_attempted = True
    tab.rm = Manager(error=OSError("VI_ERROR_RSRC_NFOUND"))
    b = checked_button()
    delays = []
    for _ in range(tab._MAX_RETRY_ATTEMPTS - 1):
        tab.safe_retry_connection(INST, b, "k")
        timer = tab.connection_timers["k"]
        delays.append(timer.interval())
        assert timer.isSingleShot() and timer.isActive()
        assert "orange" in b.styleSheet() and b.isChecked()  # retrying: the user can cancel
    base = tab._RETRY_BASE_DELAY_MS
    assert delays == [min(base * 2**n, 60000) for n in range(len(delays))]
    tab.safe_retry_connection(INST, b, "k")  # the last allowed failure: stop
    assert "red" in b.styleSheet() and not b.isChecked()
    assert tab.connection_timers == {} and tab.connection_retry_counts == {}


@needs_library
def test_an_unexpected_error_in_a_retry_cleans_up_instead_of_crashing(tab):
    class Dead(QPushButton):
        def isChecked(self):  # noqa: N802
            raise RuntimeError("wrapped C/C++ object of type QPushButton has been deleted")

    ui_errors = []  # the handler of a UI error would open a box: it is only recorded here
    tab.error_handler.handle_ui_error = lambda exc, where: ui_errors.append(where)
    pending_timer(tab, "k")
    tab.safe_retry_connection(INST, Dead(), "k")
    assert tab.connection_timers == {} and tab.connection_retry_counts == {}
    assert ui_errors == ["retry connection timer"]

    class Odd(QPushButton):
        def isChecked(self):  # noqa: N802
            raise ValueError("odd")

    pending_timer(tab, "k")
    tab.safe_retry_connection(INST, Odd(), "k")
    assert tab.connection_timers == {}


# ----- the diagnostics windows -----------------------------------------------------------------
@needs_library
def test_the_diagnostics_use_the_core_function(tab, monkeypatch):
    import frontend.core.tools as tools

    seen = {}

    def fake(address, translate=None):
        seen["address"] = address
        seen["translate"] = translate
        return {"ok": True}

    monkeypatch.setattr(tools, "diagnose_connection", fake)
    assert tab.diagnose_connection("A::B") == {"ok": True}
    assert seen["address"] == "A::B" and seen["translate"] == tab._t


@needs_library
def test_the_connection_error_window_offers_the_diagnostics(tab, monkeypatch):
    shown = []

    def fake_exec(self):
        shown.append(self.findChild(QTextEdit).toPlainText())
        for b in self.findChildren(QPushButton):
            if "🔍" in b.text():
                b.click()  # the user asks for the diagnostics
        return 0

    monkeypatch.setattr(QDialog, "exec", fake_exec)
    asked = []
    tab.show_connection_diagnostics = asked.append
    tab._show_connection_error_with_diagnostics("it did not answer", INST["visa_address"])
    assert shown == ["it did not answer"] and asked == [INST["visa_address"]]


# ----- a connection that broke -----------------------------------------------------------------
@needs_library
def test_a_connection_that_broke_is_opened_again(tab):
    address = INST["visa_address"]
    tab.rm = Manager()
    tab._ensure_visa_initialized = lambda: True
    first = tab.get_visa_instrument(INST)
    executor = tab._get_instrument_executor(address, first, "PSU")
    assert tab.get_visa_instrument(INST) is first  # still good: kept
    executor.transport.close()  # what the transport does when the instrument is switched off
    second = tab.get_visa_instrument(INST)
    assert second is not None and second is not first
    assert tab._get_instrument_executor(address, second, "PSU") is not executor
    assert tab.rm.opened == [address, address]
