# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""How the Remote control tab reaches the instruments: the VISA resource manager (the backends it
tries), the automatic retry of a failed connection (back-off, cap, cancel by the user) and the
two diagnostics windows. No instrument: the resource manager and the network check are fakes."""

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
    [({"@py"}, ["@py"], True), ({None}, ["@py", None], True), (set(), ["@py", None], False)],
)
def test_the_py_backend_is_tried_first_then_the_default(tab, monkeypatch, works, tried, ok):
    import frontend.ui.RemoteControlTab as module

    fake = FakeVisa(works)
    monkeypatch.setattr(module, "PYVISA_AVAILABLE", True)
    monkeypatch.setattr(module, "pyvisa", fake)
    tab.rm = None
    assert tab._ensure_visa_initialized() is ok
    assert fake.tried == tried and (tab.rm is not None) is ok
    assert tab._ensure_visa_initialized() is ok  # the second call does not start it again
    assert fake.tried == tried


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
RESULT = {
    "visa_address": INST["visa_address"], "visa_available": True, "address_valid": True,
    "host": "1.2.3.4", "port": 5025, "resolved_addresses": ["1.2.3.4"],
    "host_resolves": True, "host_reachable": False, "port_open": False,
    "recommendations": ["check the cable", "check the address"],
}  # fmt: skip


def dialog_text(tab):
    dialogs = tab.findChildren(QDialog)
    assert dialogs
    return dialogs[-1].findChild(QTextEdit).toPlainText(), dialogs[-1]


@needs_library
def test_the_diagnostics_window_fills_with_the_results_in_the_background(tab, qtbot):
    tab.diagnose_connection = lambda address: dict(RESULT)
    tab.show_connection_diagnostics(INST["visa_address"])
    qtbot.waitUntil(lambda: bool(dialog_text(tab)[0]), timeout=5000)
    text, dialog = dialog_text(tab)
    assert INST["visa_address"] in text and "1.2.3.4" in text and "5025" in text
    assert "1. check the cable" in text and "2. check the address" in text
    qtbot.waitUntil(lambda: dialog._diagnostics_thread is None, timeout=5000)  # references dropped
    dialog.close()


@needs_library
def test_a_diagnostic_that_raises_still_reports_something(tab, qtbot):
    def boom(address):
        raise RuntimeError("socket exploded")

    tab.diagnose_connection = boom
    tab.show_connection_diagnostics(INST["visa_address"])
    qtbot.waitUntil(lambda: bool(dialog_text(tab)[0]), timeout=5000)
    text, dialog = dialog_text(tab)
    assert "socket exploded" in text
    dialog.close()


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
