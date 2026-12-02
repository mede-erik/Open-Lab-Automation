# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The connection helpers of the Remote control tab: opening a VISA resource once, the serial
settings and the finite timeout of a resource, the remote mode of a serial instrument, the
configuration of a datalogger and of a multimeter (sent again only when it changes) and the
executor of an instrument (one per resource). The resource manager and the calls are fakes."""

import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from frontend.core.LoadInstruments import LoadInstruments  # noqa: E402
from ola.call_errors import CallNotSupportedError  # noqa: E402
from tests.conftest import LIBRARY_PATH  # noqa: E402

needs_library = pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available")
LOGGER = "DL_Keysight_34972A"
ASRL = "ASRL/dev/ttyUSB0::INSTR"
TCP = "TCPIP0::1.2.3.4::inst0::INSTR"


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
    yield tab
    tab.close()


class Resource:
    def __init__(self, timeout=1000):
        self.timeout = timeout


class Manager:
    def __init__(self, error=None):
        self.error, self.opened = error, []

    def open_resource(self, address):
        if self.error:
            raise self.error
        self.opened.append(address)
        return Resource()


# ----- opening a resource ----------------------------------------------------------------------
@needs_library
def test_a_manual_instrument_or_one_without_an_address_has_no_resource(tab):
    tab._ensure_visa_initialized = lambda: True
    assert tab.get_visa_instrument({"instance_name": "A", "is_manual": True}) is None
    assert tab.get_visa_instrument({"instance_name": "A"}) is None  # no address
    tab._ensure_visa_initialized = lambda: False
    assert tab.get_visa_instrument({"instance_name": "A", "visa_address": TCP}) is None


@needs_library
def test_a_resource_is_opened_once_and_a_failure_is_kept_for_the_message(tab):
    tab._ensure_visa_initialized = lambda: True
    tab.rm = Manager()
    inst = {"instance_name": "A", "visa_address": TCP}
    first = tab.get_visa_instrument(inst)
    assert first is tab.get_visa_instrument(inst) and tab.rm.opened == [TCP]  # not opened twice
    assert tab._open_error is None
    broken = {"instance_name": "B", "visa_address": "TCPIP0::9.9.9.9::inst0::INSTR"}
    tab.rm = Manager(error=OSError("VI_ERROR_RSRC_NFOUND"))
    assert tab.get_visa_instrument(broken) is None
    assert "RSRC_NFOUND" in str(tab._open_error)


# ----- the serial settings and the timeout -----------------------------------------------------
@needs_library
def test_a_resource_without_a_finite_timeout_gets_one(tab):
    for timeout in (None, math.inf):
        resource = Resource(timeout)
        tab._configure_serial(resource, TCP, {"model_id": LOGGER})
        assert resource.timeout == 5000
    kept = Resource(2000)
    tab._configure_serial(kept, TCP, {"model_id": LOGGER})
    assert kept.timeout == 2000


@needs_library
def test_serial_settings_come_from_the_library_and_the_project_overrides_them(tab, monkeypatch):
    import ola.serial_config as serial

    applied = []
    monkeypatch.setattr(serial, "apply_serial_settings", lambda r, cfg: applied.append(dict(cfg)))
    resource = Resource()
    tab._configure_serial(resource, ASRL, {"model_id": LOGGER, "serial": {"baud": 9600}})
    assert applied and applied[0]["baud"] == 9600  # the project's value wins
    assert tab._serial_cfg[ASRL]["baud"] == 9600
    applied.clear()
    tab._configure_serial(resource, ASRL, {"model_id": "NO_SUCH_MODEL"})
    assert applied == []  # no model and nothing in the file: no settings to apply


@needs_library
def test_a_value_the_resource_refuses_is_logged_not_raised(tab, monkeypatch):
    import ola.serial_config as serial

    def refuse(resource, cfg):
        raise ValueError("bad parity")

    monkeypatch.setattr(serial, "apply_serial_settings", refuse)
    tab._configure_serial(Resource(), ASRL, {"model_id": LOGGER, "serial": {"parity": "X"}})


# ----- remote mode -----------------------------------------------------------------------------
class Executor:
    def __init__(self, fail=False):
        self.fail, self.ran = fail, []

    def run(self, plan):
        self.ran.append(plan)
        if self.fail:
            raise CallNotSupportedError("no set_remote", call="set_remote")


@needs_library
def test_set_remote_is_sent_once_and_only_to_serial_instruments(tab, library):
    lib = library.get_library()
    model = lib.resolve_model_id(LOGGER)
    executor = Executor()
    tab._set_remote_once(lib, model, TCP, executor)
    assert executor.ran == []  # not a serial resource
    tab._set_remote_once(lib, model, ASRL, executor)
    tab._set_remote_once(lib, model, ASRL, executor)
    assert len(executor.ran) == 1  # once per connection
    failing = Executor(fail=True)
    tab._set_remote_once(lib, model, "ASRL/dev/ttyUSB9::INSTR", failing)  # skipped quietly
    assert len(failing.ran) == 1


# ----- datalogger and multimeter ---------------------------------------------------------------
LOG = {"instance_name": "LOG", "model_id": LOGGER}
CHANNELS = [
    {"enabled": True, "name": "V1", "channel_id": "101", "meas_type": "VOLT:DC", "unit": "V"},
    {"enabled": True, "name": "V2", "channel_id": "102", "meas_type": "VOLT:DC", "unit": "V"},
]


@needs_library
def test_a_datalogger_is_configured_once_until_its_channels_change(tab):
    sent = []
    tab.run_call = lambda inst, ch, name, **args: sent.append((name, args))
    tab._configure_datalogger(LOG, CHANNELS)
    names = [n for n, _ in sent]
    assert names[0] == "configure_dc_voltage" and "select_channels" in names
    assert sent[-1][1]["channels"] == "101,102"
    count = len(sent)
    tab._configure_datalogger(LOG, CHANNELS)
    assert len(sent) == count  # unchanged: not sent again
    tab._configure_datalogger(LOG, CHANNELS[:1])
    assert len(sent) > count  # a channel less: configured again


@needs_library
def test_a_multimeter_is_configured_once_until_its_channel_changes(tab):
    sent = []
    tab.run_call = lambda inst, ch, name, **args: sent.append((name, args))
    from ola import tester

    model = tester.models_of(tab.instruments_manager.get_library(), "multimeters_series")[0][0]
    meter = {"instance_name": "DMM", "model_id": model}
    channel = {"name": "x", "channel_id": "1", "meas_type": "VOLT:DC", "unit": "V"}
    tab._configure_multimeter(meter, channel)
    assert sent and sent[0][0] == "set_function"
    count = len(sent)
    tab._configure_multimeter(meter, channel)
    assert len(sent) == count
    tab._configure_multimeter(meter, {**channel, "meas_type": "VOLT:AC"})
    assert len(sent) > count


# ----- the executor ----------------------------------------------------------------------------
@needs_library
def test_one_executor_per_resource_and_a_new_one_when_the_resource_changes(tab, library):
    lib = library.get_library()
    model = lib.resolve_model_id(LOGGER)
    resource = Resource()
    one = tab._get_instrument_executor(TCP, resource, "LOG", lib, model)
    assert tab._get_instrument_executor(TCP, resource, "LOG", lib, model) is one
    other = tab._get_instrument_executor(TCP, Resource(), "LOG", lib, model)
    assert other is not one  # the resource was opened again
    tab._serial_cfg = {ASRL: {"write_termination": "\r\n", "read_termination": "\n"}}
    serial = tab._get_instrument_executor(ASRL, Resource(), "LOG", lib, model)
    assert serial is not one and serial.name == "LOG"
