# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The connect button of an instrument in the Remote control tab, on the supplies of the example
project: connecting, the disconnect that releases the resource, the missing address, VISA missing
and the three kinds of failure (refused, timeout, other) with their message codes and the
automatic retry that follows. The resource manager is a fake."""

import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
QtCore = pytest.importorskip("PyQt6.QtCore")
pytest.importorskip("pytestqt")
pyvisa = pytest.importorskip("pyvisa")

from tests.conftest import LIBRARY_PATH, REPO  # noqa: E402

EXAMPLE = os.path.join(REPO, "examples", "test-dcdc-project", "test_instruments.inst")
pytestmark = [
    pytest.mark.gui,
    pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available"),
]
ADDRESS = "TCPIP0::10.0.0.9::inst0::INSTR"


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    for var in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(var, str(home))
    settings = QtCore.QSettings
    for fmt in (settings.Format.NativeFormat, settings.Format.IniFormat):
        settings.setPath(fmt, settings.Scope.UserScope, str(home / "settings"))
    settings("LabAutomation", "App").clear()
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", staticmethod(lambda *a, **k: 0))


class Resource:
    def __init__(self, fail_close=False):
        self.closed, self.fail_close = False, fail_close

    def close(self):
        self.closed = True
        if self.fail_close:
            raise OSError("gone")


class Manager:
    def __init__(self, error=None):
        self.error, self.resources = error, []

    def open_resource(self, address):
        if self.error:
            raise self.error
        self.resources.append(Resource())
        return self.resources[-1]


@pytest.fixture
def popups(monkeypatch):
    import frontend.ui.RemoteControlTab as module

    seen = []
    monkeypatch.setattr(
        module, "show_problem",
        lambda parent, title, text, code=None, exception=None, level="warning": seen.append(
            (code, text)
        ),
    )
    return seen


def build_tab(qtbot, tmp_path, address):
    from frontend.core.LoadInstruments import LoadInstruments
    from frontend.ui.RemoteControlTab import RemoteControlTab

    data = json.load(open(EXAMPLE, encoding="utf-8"))
    data["instruments"] = [
        i for i in data["instruments"] if i.get("instrument_type") == "power_supply"
    ][:1]
    data["instruments"][0]["visa_address"] = address
    path = tmp_path / "one.inst"
    path.write_text(json.dumps(data), encoding="utf-8")
    li = LoadInstruments()
    assert li.load_instruments(LIBRARY_PATH)
    tab = RemoteControlTab(li)
    qtbot.addWidget(tab)
    tab.show()
    tab.load_instruments(str(path))
    QtWidgets.QApplication.processEvents()
    tab._ensure_visa_initialized = lambda: True
    tab._configure_serial = lambda instr, addr, inst: None
    tab.rm = Manager()
    return tab


def close(tab):
    if getattr(tab, "measurement_timer", None):
        tab.measurement_timer.stop()
    tab.close()


@pytest.fixture
def tab(qtbot, tmp_path, popups):
    tab = build_tab(qtbot, tmp_path, ADDRESS)
    yield tab
    close(tab)


def connect_button(tab):
    buttons = [b for b in tab.findChildren(QtWidgets.QPushButton) if b.isCheckable()
               and b.text().startswith(tab._t("rc_connect", name="")[:4])]
    assert buttons
    return buttons[0]


def test_the_connect_button_opens_the_resource_and_turns_green(tab):
    b = connect_button(tab)
    b.click()
    assert b.isChecked() and "green" in b.styleSheet()
    assert ADDRESS in tab.visa_connections and tab.rm.resources


def test_connecting_again_closes_the_old_resource_even_if_it_will_not_close(tab):
    old = Resource(fail_close=True)
    tab.visa_connections[ADDRESS] = old
    b = connect_button(tab)
    b.click()
    assert old.closed and tab.visa_connections[ADDRESS] is not old and "green" in b.styleSheet()


def test_unchecking_the_button_disconnects_and_cancels_the_retry(tab):
    b = connect_button(tab)
    b.click()
    resource = tab.visa_connections[ADDRESS]
    timer = QtCore.QTimer(tab)
    tab.connection_timers[f"HC_{id(b)}"] = timer
    b.click()  # unchecked
    assert resource.closed and ADDRESS not in tab.visa_connections
    assert b.styleSheet() == "" and not b.isChecked()
    assert not tab.connection_timers  # the pending retry is gone


def test_a_failing_close_on_disconnect_is_logged_not_raised(tab):
    b = connect_button(tab)
    tab.visa_connections[ADDRESS] = Resource(fail_close=True)
    b.setChecked(True)
    b.click()  # unchecks
    assert ADDRESS not in tab.visa_connections


def test_without_visa_the_button_goes_back_red(tab, popups):
    tab._ensure_visa_initialized = lambda: False
    b = connect_button(tab)
    b.click()
    assert "red" in b.styleSheet() and not b.isChecked() and popups == []


def test_a_refused_connection_opens_the_diagnostics_and_retries_later(tab, popups, monkeypatch):
    sc = pyvisa.constants.StatusCode
    tab.rm = Manager(error=pyvisa.errors.VisaIOError(sc.error_resource_not_found))
    shown = []
    tab._show_connection_error_with_diagnostics = lambda msg, addr: shown.append((msg, addr))
    b = connect_button(tab)
    b.click()
    assert shown and shown[0][1] == ADDRESS and "VISA-001" in shown[0][0]
    assert "orange" in b.styleSheet() and b.isChecked()  # retrying: the user can cancel
    timers = list(tab.connection_timers.values())
    assert len(timers) == 1 and timers[0].isSingleShot() and timers[0].isActive()
    assert timers[0].interval() == tab._RETRY_BASE_DELAY_MS


def test_a_timeout_and_another_error_have_their_own_codes(tab, popups):
    sc = pyvisa.constants.StatusCode
    b = connect_button(tab)
    tab.rm = Manager(error=pyvisa.errors.VisaIOError(sc.error_timeout))
    b.click()
    assert popups[-1][0] == "VISA-004"
    b.setChecked(False)
    tab.rm = Manager(error=RuntimeError("weird"))
    b.click()
    assert popups[-1][0] == "VISA-003" and "weird" in popups[-1][1]


def test_an_instrument_without_address_is_marked_orange(qtbot, tmp_path, popups):
    tab = build_tab(qtbot, tmp_path, "")
    try:
        b = connect_button(tab)
        b.click()
        assert "orange" in b.styleSheet() and not b.isChecked()
        assert tab.rm.resources == []
    finally:
        close(tab)
