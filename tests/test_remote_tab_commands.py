# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The commands of the Remote control tab with a fake instrument layer: the set-points and their
limits, the output switch (verify, retry, give up, manual instrument), the readings, the
automatic refresh of the measurement boxes and the clean-up when the tab closes. The tab is built
without hardware; ``run_call`` and the connection are replaced by recorders."""

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QSlider  # noqa: E402
from PyQt6.QtCore import QTimer  # noqa: E402

from frontend.core.LoadInstruments import LoadInstruments  # noqa: E402
from ola.call_errors import (  # noqa: E402
    CallNotSupportedError,
    InstrumentNotConnectedError,
    ManualActionCancelledError,
    StepFailedError,
)
from tests.conftest import LIBRARY_PATH  # noqa: E402

needs_library = pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available")

PSU = {"instrument_type": "power_supply", "instance_name": "PSU", "model_id": "x",
       "visa_address": "TCPIP0::1.2.3.4::inst0::INSTR"}  # fmt: skip
LOAD = {**PSU, "instrument_type": "electronic_load", "instance_name": "LOAD"}
MANUAL = {**PSU, "instance_name": "BENCH", "is_manual": True}
CH = {"name": "CH1", "channel_id": "1", "max_voltage": 6.0, "max_current": 5.0}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def library():
    li = LoadInstruments()
    assert li.load_instruments(LIBRARY_PATH)
    return li


class Seq(list):
    """Answers for one call, one per use (the last one repeats)."""


class Calls:
    """Records the calls of the tab and answers from a table (a value, or an exception to raise)."""

    def __init__(self):
        self.sent = []
        self.answers = {}

    def __call__(self, inst, ch, call, **args):
        self.sent.append((inst["instance_name"], call, args))
        answer = self.answers.get(call)
        if isinstance(answer, Seq):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, BaseException):
            raise answer
        return answer


@pytest.fixture
def popups(monkeypatch):
    import frontend.ui.RemoteControlTab as module

    seen = []
    monkeypatch.setattr(
        module, "show_problem",
        lambda parent, title, text, code=None, exception=None, level="warning": seen.append(
            (title, text, code, exception)
        ),
    )
    return seen


@pytest.fixture
def now(monkeypatch):
    """Timers fire at once, so the retry logic runs in one pass."""
    import frontend.ui.RemoteControlTab as module

    monkeypatch.setattr(module.QTimer, "singleShot", staticmethod(lambda ms, fn: fn()))


@pytest.fixture
def tab(app, library, popups):
    from frontend.ui.RemoteControlTab import RemoteControlTab

    tab = RemoteControlTab(library)
    tab.run_call = Calls()
    tab._connected = lambda inst, call=None: object()
    yield tab
    tab.close()


def edit_with(text):
    field = QLineEdit()
    field.setText(text)
    return field


def button(checked):
    b = QPushButton()
    b.setCheckable(True)
    b.setChecked(checked)
    return b


# ----- a channel of the instrument, down to the commands ----------------------------------------
@needs_library
@pytest.mark.parametrize(
    "model,number,commands",
    [
        ("PSU_Keysight_E36312A", 2, ["INST:SEL CH2", "OUTP ON", "INST:SEL CH2", "OUTP?"]),
        ("PSU_Rohde_Schwarz_HMP4040", 3,
         ["INST:SEL OUT3", "OUTPut ON", "INST:SEL OUT3", "OUTPut?"]),
        ("PSU_TDK_GEN80_19", 1, ["OUTPut:STATe ON", "OUTPut?"]),  # one output: nothing to select
    ],
)  # fmt: skip
def test_the_output_button_switches_and_asks_the_output_of_its_channel(
    app, library, popups, now, monkeypatch, model, number, commands
):
    from frontend.ui.RemoteControlTab import RemoteControlTab
    from ola.instrument import Instrument
    from ola.sim import SimTransport

    wire = SimTransport(lambda cmd: "1" if cmd.endswith("?") else None)
    executor = Instrument("PSU", wire)
    tab = RemoteControlTab(library)
    monkeypatch.setattr(tab, "_connected", lambda inst, call=None: object())
    monkeypatch.setattr(tab, "_get_instrument_executor", lambda *args: executor)
    inst, b = {**PSU, "model_id": model}, button(True)
    tab.toggle_output(inst, {**CH, "channel_id": f"CH{number}"}, b, True)
    assert wire.log == commands and b.isChecked() and popups == []
    tab.close()


def supply_as_the_editor_writes_it(library, model, series):
    """The entry of a supply with its channels from the library: they have no ``channel_id``."""
    from ola.inst_complete import complete_entry

    entry = {**PSU, "series": series, "model_id": model}
    complete_entry(library, entry)
    assert len(entry["channels"]) == 3 and "channel_id" not in entry["channels"][0]
    return entry


@needs_library
@pytest.mark.parametrize(
    "model,series,volts,commands",
    [
        ("PSU_Keysight_E36311A", "Keysight_E36300_Series", "-5",
         ["INST:SEL CH3", "VOLT -5", "INST:SEL CH3", "CURR 0.5", "INST:SEL CH3", "OUTP ON",
          "INST:SEL CH3", "OUTP?", "MEAS:VOLT? CH3", "MEAS:CURR? CH3"]),
        ("PSU_OWON_ODP3033", "OWON_ODP_Series", "5",
         ["INST:NSEL 3", "VOLT 5", "INST:NSEL 3", "CURR 0.5", "INST:NSEL 3", "OUTP ON",
          "INST:NSEL 3", "OUTP?", "INST:NSEL 3", "MEAS:VOLT?", "INST:NSEL 3", "MEAS:CURR?"]),
    ],
)  # fmt: skip
def test_every_control_acts_on_its_output_with_the_file_of_the_editor(
    app, library, popups, now, monkeypatch, model, series, volts, commands
):
    from frontend.ui.RemoteControlTab import RemoteControlTab
    from ola.instrument import Instrument
    from ola.sim import SimTransport

    wire = SimTransport(lambda cmd: "1" if cmd.endswith("?") or "? " in cmd else None)
    executor = Instrument("PSU", wire)
    tab = RemoteControlTab(library)
    monkeypatch.setattr(tab, "_connected", lambda inst, call=None: object())
    monkeypatch.setattr(tab, "_get_instrument_executor", lambda *args: executor)
    entry = supply_as_the_editor_writes_it(library, model, series)
    third, b = entry["channels"][2], button(True)
    tab.set_voltage(entry, third, edit_with(volts))
    tab.set_current(entry, third, edit_with("0.5"))
    tab.toggle_output(entry, third, b, True)
    tab.read_actual(entry, third, QLabel())
    assert wire.log == commands and popups == []
    tab.close()


@needs_library
def test_a_negative_output_shows_and_takes_its_own_range(tab, library, popups):
    entry = supply_as_the_editor_writes_it(
        library, "PSU_Keysight_E36311A", "Keysight_E36300_Series"
    )
    third = entry["channels"][2]
    box = tab._create_channel_widget(entry, third)
    assert "Voltage (V) [-25 … 0]:" in [label.text() for label in box.findChildren(QLabel)]
    field = box.findChildren(QLineEdit)[0]
    assert field.placeholderText() == "Max: -25V"
    assert (field.validator().bottom(), field.validator().top()) == (-25, 0)
    for text in ("5", "-25.1"):
        tab.set_voltage(entry, third, edit_with(text))
    assert tab.run_call.sent == []
    assert [p[1] for p in popups] == ["Enter a value from -25 to 0 V."] * 2
    third["max_voltage"] = -12.0  # a lower limit written by the user
    tab.set_voltage(entry, third, edit_with("-13"))
    assert tab.run_call.sent == [] and "from -12 to 0 V" in popups[-1][1]
    tab.set_voltage(entry, third, edit_with("-12"))
    assert tab.run_call.sent == [("PSU", "set_voltage", {"value": -12.0})]


# ----- the set-points --------------------------------------------------------------------------
@needs_library
@pytest.mark.parametrize("text", ["", "  ", "abc", "-1", "6.1", "7"])
def test_a_voltage_that_is_empty_wrong_or_over_the_limit_is_told_and_not_sent(tab, popups, text):
    tab.set_voltage(PSU, CH, edit_with(text))
    assert tab.run_call.sent == []
    assert [p[:2] for p in popups] == [("Value not set", "Enter a value from 0 to 6 V.")]


@needs_library
@pytest.mark.parametrize("text", ["", "x", "-0.5", "5.5"])
def test_a_current_that_is_empty_wrong_or_over_the_limit_is_told_and_not_sent(tab, popups, text):
    tab.set_current(PSU, CH, edit_with(text))
    assert tab.run_call.sent == []
    assert [p[:2] for p in popups] == [("Value not set", "Enter a value from 0 to 5 A.")]


@needs_library
def test_a_good_voltage_and_current_are_sent_to_a_supply(tab):
    tab.set_voltage(PSU, CH, edit_with("5.5"))
    tab.set_current(PSU, CH, edit_with(" 2 "))
    tab.set_voltage(PSU, CH, edit_with("3,3"))  # the decimal comma of an Italian keyboard
    assert tab.run_call.sent == [
        ("PSU", "set_voltage", {"value": 5.5}), ("PSU", "set_current", {"value": 2.0}),
        ("PSU", "set_voltage", {"value": 3.3}),
    ]


@needs_library
def test_a_load_takes_its_own_set_point_calls(tab):
    tab.set_voltage(LOAD, CH, edit_with("3"))
    tab.set_current(LOAD, CH, edit_with("1"))
    assert [c[1] for c in tab.run_call.sent] == ["set_voltage_level", "set_current_level"]


@needs_library
def test_a_failed_set_point_is_reported_with_the_reason(tab, popups):
    tab.run_call.answers["set_voltage"] = StepFailedError("set_voltage", 0, OSError("no answer"))
    tab.set_voltage(PSU, CH, edit_with("5"))
    assert len(popups) == 1 and isinstance(popups[0][3], StepFailedError)
    tab.run_call.answers["set_current"] = RuntimeError("boom")
    tab.set_current(PSU, CH, edit_with("1"))
    assert len(popups) == 2 and "boom" in popups[1][1]


@needs_library
def test_a_manual_instrument_cancelled_by_the_operator_is_not_an_error(tab, popups):
    tab.run_call.answers["set_voltage"] = ManualActionCancelledError("cancelled")
    tab.set_voltage(MANUAL, CH, edit_with("5"))
    tab.run_call.answers["set_current"] = RuntimeError("bad")
    tab.set_current(MANUAL, CH, edit_with("1"))
    assert len(popups) == 1  # only the real failure
    tab.run_call.answers.clear()
    tab.set_voltage(MANUAL, CH, edit_with("4"))
    assert tab.run_call.sent[-1] == ("BENCH", "set_voltage", {"value": 4.0})


# ----- the output switch -----------------------------------------------------------------------
@needs_library
def test_the_output_goes_on_when_the_instrument_confirms_it(tab, now):
    tab.run_call.answers["output_state_query"] = True
    b = button(True)
    tab.toggle_output(PSU, CH, b, True)
    assert [c[1] for c in tab.run_call.sent] == ["output_on", "output_state_query"]
    assert "1e7e34" in b.styleSheet() and b.isChecked()
    off = button(False)
    tab.run_call.answers["output_state_query"] = False
    tab.toggle_output(PSU, CH, off, False)
    assert "dc3545" in off.styleSheet()


@needs_library
def test_a_load_input_uses_load_on_and_off(tab, now):
    tab.run_call.answers["output_state_query"] = CallNotSupportedError("no query")
    on, off = button(True), button(False)
    tab.toggle_output(LOAD, CH, on, True)
    tab.toggle_output(LOAD, CH, off, False)
    assert [c[1] for c in tab.run_call.sent if c[1] != "output_state_query"] == [
        "load_on", "load_off"
    ]
    assert "1e7e34" in on.styleSheet()  # a model without the query is trusted


@needs_library
def test_the_output_is_tried_twice_then_given_up_with_a_box(tab, now, popups):
    tab.run_call.answers["output_state_query"] = False  # it never switches on
    b = button(True)
    tab.toggle_output(PSU, CH, b, True)
    assert [c[1] for c in tab.run_call.sent].count("output_on") == 2
    assert len(popups) == 1 and popups[0][2] == "VISA-003"
    assert b.isChecked() is False  # back to off


@needs_library
def test_a_command_that_fails_once_is_tried_again(tab, now, popups):
    tab.run_call.answers["output_on"] = Seq([RuntimeError("busy"), None])
    tab.run_call.answers["output_state_query"] = True
    b = button(True)
    tab.toggle_output(PSU, CH, b, True)
    assert [c[1] for c in tab.run_call.sent].count("output_on") == 2
    assert popups == [] and "1e7e34" in b.styleSheet()


@needs_library
def test_a_command_that_always_fails_ends_with_a_box(tab, now, popups):
    tab.run_call.answers["output_off"] = RuntimeError("dead")
    b = button(False)
    tab.toggle_output(PSU, CH, b, False)
    assert len(popups) == 1 and popups[0][2] == "VISA-003"
    assert b.isChecked() is True  # the switch goes back to on


@needs_library
def test_a_verification_that_raises_counts_as_a_failed_try(tab, now, popups):
    tab.run_call.answers["output_state_query"] = RuntimeError("no reply")
    b = button(True)
    tab.toggle_output(PSU, CH, b, True)
    assert len(popups) == 1 and b.isChecked() is False


@needs_library
def test_an_output_switch_without_connection_is_reverted_without_retry(tab, popups):
    def refuse(inst, call=None):
        raise InstrumentNotConnectedError("not there", call=call, code="INST-006")

    tab._connected = refuse
    b = button(True)
    tab.toggle_output(PSU, CH, b, True)
    assert b.isChecked() is False and len(popups) == 1 and tab.run_call.sent == []
    tab._connected = lambda inst, call=None: object()
    tab.run_call.answers["output_on"] = InstrumentNotConnectedError("lost", code="VISA-002")
    b2 = button(True)
    tab.toggle_output(PSU, CH, b2, True)  # lost during the command: one box, no second try
    assert [c[1] for c in tab.run_call.sent].count("output_on") == 1
    assert b2.isChecked() is False and len(popups) == 2


@needs_library
def test_a_manual_instrument_output_asks_the_operator(tab, popups):
    on, off = button(True), button(False)
    tab.toggle_output(MANUAL, CH, on, True)
    tab.toggle_output(MANUAL, CH, off, False)
    assert "1e7e34" in on.styleSheet() and "dc3545" in off.styleSheet()
    tab.run_call.answers["output_on"] = ManualActionCancelledError("no")
    cancelled = button(True)
    tab.toggle_output(MANUAL, CH, cancelled, True)
    assert cancelled.isChecked() is False and popups == []
    tab.run_call.answers["output_on"] = RuntimeError("broken")
    failed = button(True)
    tab.toggle_output(MANUAL, CH, failed, True)
    assert failed.isChecked() is False and len(popups) == 1


# ----- the readings ----------------------------------------------------------------------------
@needs_library
def test_read_actual_shows_voltage_and_current_or_the_error(tab, popups):
    tab.run_call.answers.update({"read_voltage": 5.0, "read_current": 0.25})
    label = QLabel()
    tab.read_actual(PSU, CH, label)
    assert label.text() == "V: 5  I: 0.25" and popups == []
    tab.run_call.answers["read_current"] = RuntimeError("timeout")
    tab.read_actual(PSU, CH, label)
    assert "timeout" in label.text() and len(popups) == 1


def meas_tab(tab, entries):
    """``entries`` are (instrument, channel); every one gets a label."""
    tab.meas_vars = list(entries)
    tab.meas_labels = {}
    for inst, ch in entries:
        name = ch.get("measured_variable", ch.get("name"))
        tab.meas_labels[(inst["instance_name"], name)] = QLabel()
    tab._configure_multimeter = lambda inst, ch: None
    tab._configure_datalogger = lambda inst, channels: None
    return [tab.meas_labels[k] for k in tab.meas_labels]


DMM = {"instrument_type": "multimeter", "instance_name": "DMM", "visa_address": "x"}


@needs_library
def test_the_refresh_formats_each_value_and_applies_the_attenuation(tab):
    tab.get_visa_instrument = lambda inst: object()
    channels = [
        {"name": "big", "measured_variable": "Vbig", "unit": "V"},
        {"name": "mid", "measured_variable": "Vmid", "unit": "V"},
        {"name": "small", "measured_variable": "Vsmall", "unit": "mV"},
        {"name": "att", "measured_variable": "Vatt", "unit": "V", "attenuation": 10.0},
        {"name": "zero", "measured_variable": "Vzero", "unit": "V", "attenuation": 0},
    ]
    labels = meas_tab(tab, [(DMM, c) for c in channels])
    tab.run_call.answers["read_measurement"] = Seq([1234.5, 2.0, 0.00123, 50.0, 7.0])
    tab.refresh_measurements_auto()
    assert [lab.text() for lab in labels] == [
        "Vbig = 1234.50 V", "Vmid = 2.000 V", "Vsmall = 0.001230 mV",
        "Vatt = 5.000 V", "Vzero = 7.000 V",
    ]  # fmt: skip
    assert labels[0].property("state") == "normal"


@needs_library
def test_an_overload_is_not_shown_as_a_voltage(tab):
    tab.get_visa_instrument = lambda inst: object()
    log = {"instrument_type": "datalogger", "instance_name": "LOG", "visa_address": "x"}
    chans = [{"name": f"c{n}", "channel_id": str(100 + n), "unit": "V", "attenuation": 100.0}
             for n in (1, 2)]  # fmt: skip
    labels = meas_tab(tab, [(log, c) for c in chans] + [(DMM, {"name": "m", "unit": "V"})])
    tab.run_call.answers.update(read_scan=[9.9e37, 250.0], read_measurement=-9.9e37)
    tab.refresh_measurements_auto()
    assert [lab.text() for lab in labels] == ["c1 = OL V", "c2 = 2.500 V", "m = OL V"]
    assert labels[0].property("state") == "error" and labels[1].property("state") == "normal"


@needs_library
def test_the_refresh_marks_what_cannot_be_read(tab, popups):
    tab.get_visa_instrument = lambda inst: None if inst["instance_name"] == "OFF" else object()
    off = {**DMM, "instance_name": "OFF"}
    chans = [{"name": "a", "unit": "V"}, {"name": "b", "unit": "V"}, {"name": "c", "unit": "V"},
             {"name": "d", "unit": "V"}]  # fmt: skip
    labels = meas_tab(tab, [(off, chans[0]), (DMM, chans[1]), (DMM, chans[2]), (DMM, chans[3])])
    tab.run_call.answers["read_measurement"] = Seq([
        CallNotSupportedError("no"),
        InstrumentNotConnectedError("gone", code="VISA-002"),
        RuntimeError("boom"),
    ])
    tab.refresh_measurements_auto()  # automatic: marks the boxes, shows nothing
    assert [lab.text() for lab in labels] == ["a = NC V", "b = N/A V", "c = NC V", "d = ERR V"]
    assert labels[0].property("state") == "error" and popups == []
    tab.run_call.answers["read_measurement"] = Seq([
        CallNotSupportedError("no"), InstrumentNotConnectedError("gone", code="VISA-002"), 1.0,
    ])
    tab.refresh_measurements_manual()  # manual: one box that names the instruments
    assert len(popups) == 1 and popups[0][2] == "INST-006"
    assert "OFF" in popups[0][1] and "DMM" in popups[0][1]


@needs_library
def test_a_datalogger_is_asked_once_and_each_channel_takes_its_reading(tab):
    tab.get_visa_instrument = lambda inst: object()
    log = {"instrument_type": "datalogger", "instance_name": "LOG", "visa_address": "x"}
    chans = [{"name": f"c{n}", "channel_id": str(100 + n), "unit": "V"} for n in (1, 2, 3)]
    labels = meas_tab(tab, [(log, c) for c in chans])
    tab.run_call.answers["read_scan"] = [1.5, 2.5]  # one reading short
    tab.refresh_measurements_auto()
    assert [c[1] for c in tab.run_call.sent] == ["read_scan"]  # once for the three channels
    assert [lab.text() for lab in labels] == ["c1 = 1.500 V", "c2 = 2.500 V", "c3 = N/A V"]


@needs_library
def test_the_refresh_does_nothing_without_measurement_boxes(tab):
    tab.refresh_measurements_auto()  # no meas_vars yet
    assert tab.run_call.sent == []


@needs_library
def test_the_auto_refresh_timer_follows_the_switch_and_the_slider(tab):
    tab.toggle_auto_refresh(True)  # no timer yet: nothing happens
    tab.measurement_timer = QTimer()
    tab.interval_slider = QSlider()
    tab.interval_slider.setRange(1, 60)
    tab.interval_slider.setValue(3)
    tab.interval_value_label = QLabel()
    tab.toggle_auto_refresh(True)
    assert tab.measurement_timer.isActive() and tab.measurement_timer.interval() == 3000
    tab.update_refresh_interval(5)
    assert tab.interval_value_label.text() == "5s" and tab.measurement_timer.interval() == 5000
    tab.toggle_auto_refresh(False)
    assert not tab.measurement_timer.isActive()
    tab.update_refresh_interval(2)  # stopped: only the label changes
    assert tab.interval_value_label.text() == "2s"


@needs_library
def test_closing_the_tab_stops_the_timers_and_closes_the_connections(app, library):
    from frontend.ui.RemoteControlTab import RemoteControlTab

    class Conn:
        closed = False

        def close(self):
            Conn.closed = True

    class Broken:
        def close(self):
            raise OSError("already closed")

    tab = RemoteControlTab(library)
    tab.measurement_timer = QTimer()
    tab.measurement_timer.start(1000)
    timer = QTimer()
    tab.connection_timers["PSU"] = timer
    tab.visa_connections = {"a": Conn(), "b": Broken()}
    tab.connection_retry_counts["PSU"] = 2
    tab.close()
    assert not tab.measurement_timer.isActive()
    assert Conn.closed and tab.visa_connections == {}
    assert tab.connection_timers == {} and tab.connection_retry_counts == {}
