#!/usr/bin/env python3
# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Drive the real program on simulated instruments and save a picture of every window.

The main window is opened (with no display) on a project that has one measurement of every type and
the simulated instruments of ``ola/sim_rack.py``. Every editor and connection diagram is opened,
every measurement is run from the *Measurements* tab, with its questions answered by clicking, and
the tools and the remote control are used. For every window the texts that do not fit in their
place are listed too (``cut_texts.txt``).

The settings, the archives and the projects are in temporary folders: nothing of the user is read
or written.

The exit code is 1 when a window does not open, a measurement does not finish, a message box that
is not in ``EXPECTED`` comes up, an instrument does not understand a command, a text has the colour
of what is behind it, or a defect listed in ``KNOWN`` is gone. The cut texts depend on the fonts of
the computer: they are only told.

Examples:
    python3 scripts/simulated_screenshots.py /tmp/shots
    python3 scripts/simulated_screenshots.py /tmp/shots --language de --theme light
    python3 scripts/simulated_screenshots.py /tmp/shots --parts main,editors --no-pictures
    python3 scripts/simulated_screenshots.py /tmp/shots --parts runs --only ripple,bode
"""

import argparse
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT, ROOT / "scripts", ROOT / "frontend"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

READABLE = 3.0  # the least contrast of a text (the thin letters of a picture have less than drawn)
PARTS = ("main", "remote", "editors", "wiring", "runs", "results", "tools", "files")
LANGUAGES = ("en", "it", "fr", "es", "de")
SCREEN = (1920, 1080)

# The steps that fail for a defect of the program: ``{step: (issue, a text of the failure)}``
KNOWN = {}
# The message boxes that are right, with a text they have in every language: a VNA with no
# calibration, a measurement with no diagram
RF = ("cable", "return_loss", "antenna", "filter", "attenuator", "amplifier", "component",
      "crystal", "tdr", "sparameters")  # fmt: skip
EXPECTED = {
    **{f"run_{kind}": ("warning", "[MEAS-003]") for kind in RF},
    **{f"wiring_{kind}": ("information", "") for kind in ("component", "crystal", "sparameters")},
}


def news(steps, failures, boxes, not_understood, unreadable=()):
    """What is not known: the sentences to print (none: exit code 0). ``steps`` are those done,
    ``failures`` is ``{step: text}``, ``boxes`` a list of ``(step, kind, text)``, ``unreadable`` the
    texts with no contrast (one line for each picture)."""
    found = []
    for step, text in failures.items():
        if step not in KNOWN or KNOWN[step][1] not in text:
            found.append(f"{step} failed: {text.strip().splitlines()[-1]}")
    for step, (issue, _text) in KNOWN.items():
        if step in steps and step not in failures:
            found.append(f"{step} works now: take it out of KNOWN ({issue})")
    for step, kind, text in boxes:
        expected, part = EXPECTED.get(step, ("", ""))
        if kind != expected or part not in text:
            found.append(f"{step}: an unexpected message ({kind}): {' '.join(text.split())}")
    faint = {}
    for line in unreadable:
        faint.setdefault(line.split(":")[0], []).append(line)
    found += [f"a text that cannot be read: {lines[0]}" + (f" (and {len(lines) - 1} more)"
              if len(lines) > 1 else "") for lines in faint.values()]  # fmt: skip
    return found + [f"{name} did not understand: {', '.join(texts[:3])}"
                    for name, texts in not_understood.items()]  # fmt: skip


def isolate(home: Path, scale: float, size) -> None:
    """The settings and the archives of the program in ``home``; a screen of ``size`` that nobody
    sees (the one of Qt is of 800 x 800, too small for the windows). Before Qt starts."""
    for name in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        os.environ[name] = str(home)
    screen = {"name": "simulated", "x": 0, "y": 0, "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1,
              "width": round(size[0] * scale), "height": round(size[1] * scale)}  # fmt: skip
    (home / "screen.json").write_text(json.dumps({"screens": [screen]}), encoding="utf-8")
    os.environ["QT_QPA_PLATFORM"] = f"offscreen:configfile={home / 'screen.json'}"
    os.environ["QT_SCALE_FACTOR"] = str(scale)


class SimResource:
    """What pyvisa gives for an address, on a simulated device (for the remote control tab)."""

    def __init__(self, device):
        self.device, self.timeout = device, 1000
        self.write_termination = self.read_termination = "\n"
        self._inbox = bytearray()

    def write_raw(self, data):
        """Send a command; its answer waits to be read."""
        answer = self.device.respond(bytes(data).decode().strip())
        for item in answer if isinstance(answer, list) else [answer]:
            if item is not None:
                self._inbox += item.encode() + b"\n" if isinstance(item, str) else item
        return len(data)

    def read_bytes(self, count, **_options):
        """Exactly ``count`` bytes, or a time-out."""
        if len(self._inbox) < count:
            raise TimeoutError("nothing to read")
        data = bytes(self._inbox[:count])
        del self._inbox[:count]
        return data

    def read_raw(self, _size=None):
        """The next line."""
        if not self._inbox:
            raise TimeoutError("nothing to read")
        return self.read_bytes(self._inbox.index(b"\n") + 1)

    def write(self, text):
        """Send a line."""
        return self.write_raw(text.encode())

    def read(self):
        """The next line as text."""
        return self.read_raw().decode().strip()

    def query(self, text):
        """Send a line and read the answer."""
        self.write(text)
        return self.read()

    def clear(self):
        """Forget what was not read."""
        self._inbox.clear()

    def close(self):
        """Nothing to close."""


def bench(scenarios):
    """The simulated instruments around a converter, and what is on the network analyzer."""
    lab = scenarios.Lab(Path(tempfile.mkdtemp()))
    converter = scenarios.converter_lab(lab, "PSU_Keysight_E36312A", meter="DL_Keysight_34972A",
                                        output=2)  # fmt: skip
    scope = lab.add("SCOPE1", scenarios.SCOPES["SDS824X HD"])
    lab.add("GEN1", scenarios.GENERATORS["DG1062Z"])
    lab.add("VNA1", scenarios.ANALYZERS["SNA5004A"], device=scenarios.SimVna())
    lab.add("DMM1", "MTR_Agilent_34401A", source=converter.vout)
    scope.signals[1] = converter.ripple
    lab.rack.enable_channels()
    for number, channel in enumerate(lab.rack.entry("PSU1")["channels"], start=1):
        channel["channel_id"] = f"CH{number}"  # as the program writes it
    for channel in lab.rack.entry("PSU1")["channels"][1:]:  # the program gives those of CH1
        channel.update(max_voltage=25.0, max_current=1.0)
    lab.rack.entry("PSU1")["channels"][2]["enabled"] = False
    logger = lab.rack.entry("DAQ1")
    logger["slots"] = [{"slot_number": 1, "module_id": "34901A", "channels": [
        {"name": n, "channel_id": str(c), "enabled": True, "meas_type": "VOLT:DC"}
        for n, c in (("vin", 101), ("iin", 102), ("vout", 103), ("iout", 104))]}]  # fmt: skip
    return lab, converter, scope


def measurements(s):
    """``{type: (parameters, roles, what is connected)}``, one of every type (``s``: the campaign,
    whose parameters are used)."""
    vna, compression = {"vna": ["VNA1"]}, {
        "frequency_hz": 868e6, "start_dbm": -40, "stop_dbm": -5, "step_db": 1}  # fmt: skip
    iouts = (0.1, 0.25, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0)
    resistive = s.resistive_params()
    resistive["variables"][0]["set"]["args"] = {"channel_number": 2}
    regulation = s.regulation_params(supply_channel=2, device={"label": "Buck 5 V"})
    regulation["load_test"]["i_a"] = {"start": 0, "stop": 3, "points": 13}
    regulation["line_test"]["vin_v"]["points"] = 13
    filters = {"start_hz": 50e6, "stop_hz": 150e6, "points": 401, "scale": "linear"}
    return {
        "efficiency": (s.efficiency_params(2, iouts=iouts), s.INSTRUMENTS, None),
        "resistive_efficiency": (resistive, {"instruments": ["PSU1", "DAQ1"]}, None),
        "regulation": (regulation, s.ROLES, None),
        "ripple": (s.defaults("ripple", scope=s.FINE), {"oscilloscope": ["SCOPE1"]}, None),
        "bode": (s.bode_params(loop=True, sweep={"points": 31}), s.BODE, "loop"),
        "pulse_load": (s.pulse_params(duration_s=1.0), {"load": ["LOAD1"]}, None),
        "time_log": ({"sources": [
            {"name": "daq", "instrument": "DAQ1", "interval_s": 0.05, "samples": 20, "scan": True,
             "channels": s.scan_channels()},
            {"name": "load", "instrument": "LOAD1", "interval_s": 0.1, "samples": 10,
             "readings": [{"name": "i", "call": "read_current"}]}]}, s.INSTRUMENTS, None),
        "cable": (s.defaults("cable", cable={"label": "RG58", "length_m": 2.5}), vna,
                  s.SimVna(length_m=2.5)),
        "return_loss": (s.defaults("return_loss", sweep=s.BAND), vna,
                        s.SimVna(termination="antenna")),
        "antenna": (s.defaults("antenna", sweep=s.BAND), vna, s.SimVna(termination="antenna")),
        "filter": (s.defaults("filter", sweep=filters, filter={"type": "bandpass"}), vna,
                   s.SimVna(filter_type="bandpass")),
        "attenuator": (s.defaults("attenuator"), vna, s.SimVna(attenuator_db=10.1)),
        "amplifier": (s.defaults("amplifier", sweep=s.BAND, compression=compression), vna,
                      s.SimAmplifier()),
        "component": (s.defaults("component"), vna,
                      s.SimComponent("series", l_h=100e-9, r_ohm=0.5, cp_f=0.2e-12)),
        "crystal": (s.defaults("crystal"), vna, s.SimCrystal()),
        "tdr": (s.defaults("tdr"), vna,
                s.SimVna(length_m=5, termination="open", fault_at_m=2.0, fault_gamma=0.15)),
        "sparameters": (s.defaults("sparameters", sparameters=["S11", "S21", "S12", "S22"]), vna,
                        s.SimVna(filter_type="lowpass", filter_f0_hz=300e6)),
    }  # fmt: skip


def connect(s, kind, device, lab, converter, scope):
    """Put the instruments of ``bench`` where the measurement ``kind`` wants them (``s``: the
    campaign; ``device``: the third item of ``measurements``)."""
    supply = lab.rack.devices["PSU1"].outputs[2]
    converter.fixed_ohm = 10.0 if kind == "resistive_efficiency" else None
    running = kind in ("ripple", "pulse_load", "time_log")
    supply.on, supply.volts = running, 12.0 if running else 0.0
    load = lab.rack.devices["LOAD1"]
    load.input_on = kind in ("ripple", "time_log")
    load.levels["CC"] = 1.0
    if device == "loop":
        plant = s.sim_bode.integrator_with_pole(1e4, 3e4)
        s.Network(plant).connect(lab.rack.devices["GEN1"], scope)
    elif device is not None:
        lab.rack.devices["VNA1"].device = device
    else:
        scope.signals.clear()
        scope.signals[1] = converter.ripple


class Studio:
    """Takes the pictures; the dialogs of the program are shown, pictured and closed."""

    def __init__(self, folder: Path, pictures: bool):
        from PyQt6 import QtCore, QtWidgets

        self.folder, self.pictures = folder, pictures
        self.core, self.widgets = QtCore, QtWidgets
        self.count, self.next, self.cut, self.boxes, self.failures = 0, "", [], [], {}
        self.unreadable = []
        self.steps = []
        self.before_close = None  # called with the dialog before it is closed
        folder.mkdir(parents=True, exist_ok=True)
        box = QtWidgets.QMessageBox
        for kind, answer in (("critical", "Ok"), ("warning", "Ok"), ("information", "Ok"),
                             ("question", "Yes")):  # fmt: skip
            setattr(box, kind, staticmethod(self._box(kind, getattr(box.StandardButton, answer))))
        QtWidgets.QDialog.exec = lambda dialog: self._dialog(dialog)

    def _box(self, kind, answer):
        def show(*args, **_options):
            text = " | ".join(str(a) for a in args[1:3])
            self.boxes.append((self.next, kind, text))
            return answer

        return show

    def _dialog(self, dialog):
        dialog.show()
        self.pump(0.15)
        self.shot(dialog, self.next or type(dialog).__name__)
        if self.before_close:
            self.before_close(dialog)
        dialog.hide()
        return 0

    def pump(self, seconds=0.05, until=None):
        """Let the program work for a time, or until something is true."""
        end = time.monotonic() + seconds
        while time.monotonic() < end and not (until and until()):
            self.widgets.QApplication.processEvents(
                self.core.QEventLoop.ProcessEventsFlag.AllEvents, 20)  # fmt: skip
            time.sleep(0.005)
        return until is None or until()

    def shot(self, widget, name):
        """Save the picture of a window and look for the texts that are cut."""
        self.pump(0.05)
        self.count += 1
        picture = widget.grab()
        if self.pictures:
            picture.save(str(self.folder / f"{self.count:03d}_{name}.png"))
        self.cut += [f"{name}: {line}" for line in self.cut_texts(widget)]
        self.unreadable += [f"{name}: {line}" for line in self.faint_texts(widget, picture)]

    def texts(self, window):
        """``(what, widget, rectangle)`` of the texts of ``window`` that can be seen: labels,
        buttons that are not disabled, fields, cells of the tables and lines of the lists."""
        w = self.widgets
        for item in window.findChildren(w.QWidget):
            seen = item.visibleRegion().boundingRect()
            if not item.isVisible() or not item.isEnabled() or seen.isEmpty():
                continue
            if isinstance(item, (w.QLabel, w.QPushButton, w.QCheckBox, w.QLineEdit)):
                # (one at the edge of a scroll area may show no letter)
                if item.text().strip() and seen == item.rect():
                    yield f"{type(item).__name__} '{item.text()[:60]}'", item, seen
            elif isinstance(item, (w.QTableWidget, w.QListWidget)):
                table = isinstance(item, w.QTableWidget)
                cells = [item.item(r, c) for r in range(item.rowCount())
                         for c in range(item.columnCount())
                         ] if table else map(item.item, range(item.count()))  # fmt: skip
                area = item.viewport()
                for cell in filter(None, cells):
                    place = item.visualItemRect(cell).adjusted(4, 4, -4, -4)  # not the border
                    if cell.text().strip() and area.rect().contains(place) and place.isValid():
                        yield f"{type(item).__name__} '{cell.text()[:60]}'", area, place

    def faint_texts(self, window, picture):
        """The texts of ``window`` that can hardly be told from what is behind them: in the picture
        no point of the text has a contrast of ``READABLE`` with the most common colour."""
        import numpy as np

        image = picture.toImage().convertToFormat(picture.toImage().Format.Format_RGB32)
        ratio = image.devicePixelRatio()
        raw = np.frombuffer(image.constBits().asstring(image.sizeInBytes()), np.uint8)
        points = raw.reshape(image.height(), image.bytesPerLine() // 4, 4)[:, :, 2::-1]
        for what, widget, place in self.texts(window):
            corner = widget.mapTo(window, place.topLeft())
            left, top = max(int(corner.x() * ratio), 0), max(int(corner.y() * ratio), 0)
            part = points[top : top + int(place.height() * ratio),
                          left : left + int(place.width() * ratio)]  # fmt: skip
            if not part.size:
                continue
            colours, counts = np.unique(part.reshape(-1, 3), axis=0, return_counts=True)
            linear = colours / 255.0
            linear = np.where(linear <= 0.04045, linear / 12.92, ((linear + 0.055) / 1.055) ** 2.4)
            light = linear @ (0.2126, 0.7152, 0.0722) + 0.05
            behind = light[counts.argmax()]
            contrast = max(light.max() / behind, behind / light.min())
            if contrast < READABLE:
                yield f"{what}: contrast {contrast:.2f}"

    def cut_texts(self, window):
        """The texts of ``window`` that need more room than they have."""
        w = self.widgets
        for item in window.findChildren(w.QWidget):
            if not item.isVisible() or not hasattr(item, "text"):
                continue
            if not isinstance(item, (w.QLabel, w.QAbstractButton)) or not item.text().strip():
                continue
            text = item.text().replace("\n", " ")[:90]
            need, have = item.sizeHint(), item.size()
            if isinstance(item, w.QLabel) and item.wordWrap():
                tall = item.heightForWidth(have.width())
                if tall > have.height() + 3:
                    yield f"{type(item).__name__} '{text}' needs {tall} px, has {have.height()}"
            elif need.width() > have.width() + 3 or need.height() > have.height() + 6:
                yield (f"{type(item).__name__} '{text}' needs {need.width()}x{need.height()}, "
                       f"has {have.width()}x{have.height()}")  # fmt: skip

    @contextlib.contextmanager
    def step(self, name):
        """A step with a name for its pictures: a failure is written and the others go on."""
        self.next, self.before_close = name, None
        self.steps.append(name)
        try:
            yield
        except Exception:
            self.failures[name] = traceback.format_exc()
        finally:
            self.next = ""


class Tour:
    """Goes through the windows of the program."""

    window_size, run_size = (1440, 900), (1100, 720)

    def __init__(self, studio: Studio, language: str, theme: str, only=()):
        import simulated_campaign as scenarios

        from frontend.ui.RemoteControlTab import RemoteControlTab
        from ola import connection
        from ola.project import MeasurementFile, Project
        from ola.project_session import ProjectSession
        from ola.registry import default_registry

        self.s, self.studio = scenarios, studio
        self.lab, self.converter, self.scope = bench(scenarios)
        connection._default_opener = self.lab.rack.opener
        RemoteControlTab._ensure_visa_initialized = lambda tab: True
        RemoteControlTab._open_resource = lambda tab, address: SimResource(
            self.lab.rack._by_address[address]
        )
        folder = self.lab.folder / "Converter"
        folder.mkdir()
        self.lab.rack.write_inst(folder / "bench.inst")
        was = {"settings": {"time_per_div": 2e-6}, "channels": [
            {"channel_id": "CH1", "enabled": True, "volt_per_div": "2V"}]}  # fmt: skip
        (folder / "scope.was").write_text(json.dumps(was), encoding="utf-8")
        project = Project.new("Converter", folder)
        project.inst_file = "bench.inst"
        project.add_scope_file("scope.was")
        project.save()
        session = ProjectSession(project, default_registry(user_dir="/nonexistent"))
        self.plan, self.refs = measurements(scenarios), {}
        for kind, (params, roles, _device) in self.plan.items():
            if only and kind not in only:
                continue
            ref = self.refs[kind] = session.create(kind, kind.replace("_", " ").capitalize())
            content = MeasurementFile(type=kind, role_bindings=roles, params=params)
            content.save(session.path(ref))
        settings = studio.core.QSettings("LabAutomation", "App")
        settings.setValue("language", language)
        settings.setValue("theme", theme)
        settings.setValue("keep_failed_runs", True)
        settings.setValue("last_project_path", str(project.path))
        settings.sync()
        from frontend.ui.main_window import MainWindow

        self.window = MainWindow()
        self.window.showNormal()
        self.window.resize(*self.window_size)
        self.tab = self.window.project_tab
        studio.pump(0.3)

    # ----- the parts --------------------------------------------------------------------------
    def main(self):
        """The two tabs of the main window."""
        with self.studio.step("main"):
            self.window.tabs.setCurrentWidget(self.tab)
            self.tab.show_measurement(self.refs["efficiency"].id)
            self.studio.shot(self.window, "main_measurements")
            self.window.tabs.setCurrentWidget(self.window.remote_tab)
            self.studio.shot(self.window, "main_remote")

    def remote(self):
        """The remote control: connect, set, read, a sweep of the analyzer."""
        remote, w = self.window.remote_tab, self.studio.widgets
        with self.studio.step("remote"):
            self.window.tabs.setCurrentWidget(remote)
            for button in remote.findChildren(w.QPushButton):
                if button.isCheckable() and button.isVisible() and not button.isChecked():
                    if button.parent() is not None and "onnect" in button.text().lower() or (
                        button.text() == remote._t("connect")
                    ):
                        button.click()
            self.studio.pump(0.3)
            remote.refresh_measurements_manual()
            self.studio.pump(0.5)
            self.studio.shot(self.window, "remote_connected")
            scroll = remote._scroll.verticalScrollBar()
            for step in range(1, 4):
                scroll.setValue(scroll.maximum() * step // 3)
                self.studio.shot(self.window, f"remote_connected_{step}")

    def editors(self):
        """The editor of every type of measurement."""
        for kind, ref in self.refs.items():
            with self.studio.step(f"editor_{kind}"):
                self.tab.show_measurement(ref.id)
                self.studio.before_close = self._pages(f"editor_{kind}")
                self.tab.edit_measurement()

    def _pages(self, name):
        def turn(dialog):
            for tabs in dialog.findChildren(self.studio.widgets.QTabWidget):
                for number in range(1, tabs.count()):
                    if tabs.isVisible():
                        tabs.setCurrentIndex(number)
                        self.studio.shot(dialog, f"{name}_tab{number}")
            for area in dialog.findChildren(self.studio.widgets.QScrollArea):
                bar = area.verticalScrollBar()
                if area.isVisible() and bar.maximum() > 0:
                    bar.setValue(bar.maximum())
                    self.studio.shot(dialog, f"{name}_end")
                    break

        return turn

    def wiring(self):
        """The connection diagram of every measurement."""
        for kind, ref in self.refs.items():
            with self.studio.step(f"wiring_{kind}"):
                self.tab.show_measurement(ref.id)
                self.tab.show_connections()

    def runs(self):
        """Every measurement, started from the tab, its questions answered with a click."""
        self.tab.wiring_before_run = False
        for kind, ref in self.refs.items():
            with self.studio.step(f"run_{kind}"):
                connect(self.s, kind, self.plan[kind][2], self.lab, self.converter, self.scope)
                self.tab.show_measurement(ref.id)
                known = len(self.tab.run_windows)
                self.tab.run_measurement()
                self.studio.pump(1.0, lambda: len(self.tab.run_windows) > known)
                if len(self.tab.run_windows) == known:
                    raise RuntimeError(f"no run window: {self.studio.boxes[-1:]}")
                self._follow(kind, self.tab.run_windows[-1])

    def _follow(self, kind, window):
        window.resize(*self.run_size)
        asked = 0
        end = time.monotonic() + 90
        done = ("finished", "failed", "stopped")
        while window.model.state not in done and time.monotonic() < end:
            self.studio.pump(0.05)
            dialog = window._dialog
            if dialog is not None and dialog.isVisible():
                if asked < 2:
                    self.studio.shot(dialog, f"run_{kind}_question{asked + 1}")
                asked += 1
                resistor = (dialog.question.get("data") or {}).get("load")
                if resistor:  # the operator connects the resistors
                    self.converter.fixed_ohm = {"10R": 10.0, "5R": 5.0}[resistor]
                dialog.buttons[dialog.question["choices"][0]].click()
        self.studio.pump(0.3)
        for number in range(window.tabs.count()):
            window.tabs.setCurrentIndex(number)
            self.studio.pump(0.25)  # a tab is drawn at the next tick of the window
            self.studio.shot(window, f"run_{kind}_tab{number}")
        if window.model.state != "finished":
            raise RuntimeError(f"{window.model.state}: {window.banner.text()}")
        window.close()

    def results(self):
        """The runs in the tab, their waveforms, their comparison."""
        tab = self.tab
        with self.studio.step("results"):
            self.window.tabs.setCurrentWidget(tab)
            tab.show_measurement(self.refs["efficiency"].id)
            tab._refresh_runs()
            self.studio.shot(self.window, "results_runs")
        with self.studio.step("compare"):
            tab.compare_runs()
            self.studio.pump(0.3)
            self.studio.shot(tab._compare_tool, "compare")
            tab._compare_tool.close()

    def tools(self):
        """The windows of the menus."""
        window = self.window
        for name, action, attribute in (
            ("tool_assets", window.open_assets_tool, "_assets_tool"),
            ("tool_duts", window.open_duts_tool, "_duts_tool"),
            ("tool_resistors", window.open_resistor_kits_tool, "_resistors_tool"),
            ("tool_compare", window.open_compare_tool, "_compare_tool"),
            ("tool_gpib", window.open_gpib_adapter_tool, "_gpib_tool"),
            ("tool_library", window.open_instrument_library_dialog, None),
            ("tool_hexdec", window.open_hexdec_converter, None),
            ("settings", window.open_settings, None),
            ("about", window.show_software_info, None),
            ("new_measurement", self.tab.new_measurement, None),
            ("calibration", self.tab.calibrate_analyzer, None),
        ):
            with self.studio.step(name):
                action()
                self.studio.pump(0.1)
                tool = getattr(window, attribute) if attribute else None
                if tool is not None:
                    self.studio.shot(tool, name)
                    self._pages(name)(tool)
                    tool.close()

    def files(self):
        """The instrument file, the oscilloscope settings, a new instrument."""
        from frontend.ui.AddInstrumentDialog import AddInstrumentDialog

        window = self.window
        with self.studio.step("instruments"):
            self.studio.before_close = self._instruments
            window.edit_project_file(self._item("bench.inst"))
        with self.studio.step("scope_settings"):
            window.edit_project_file(self._item("scope.was"))
        with self.studio.step("add_instrument"):
            AddInstrumentDialog(window.load_instruments, window.translator, window).exec()

    def _item(self, name):
        files = self.window.project_files_list
        return next(files.item(i) for i in range(files.count()) if files.item(i).text() == name)

    def _instruments(self, dialog):
        listed = max(dialog.findChildren(self.studio.widgets.QListWidget), key=lambda x: x.count())
        for row in range(listed.count()):
            listed.setCurrentRow(row)
            self.studio.shot(dialog, f"instruments_{listed.item(row).text().split()[0]}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, help="where the pictures go")
    parser.add_argument("--language", default="en", choices=LANGUAGES)
    parser.add_argument("--theme", default="dark", choices=("dark", "light"))
    parser.add_argument("--parts", default=",".join(PARTS), help=f"some of: {', '.join(PARTS)}")
    parser.add_argument("--only", default="", help="only these types of measurement")
    parser.add_argument("--scale", type=float, default=2.0, help="pixels of a picture for a pixel")
    parser.add_argument("--no-pictures", action="store_true", help="only look for the cut texts")
    args = parser.parse_args(argv)
    wanted = [p.strip() for p in args.parts.split(",") if p.strip()]
    if unknown := set(wanted) - set(PARTS):
        parser.error(f"unknown parts: {', '.join(sorted(unknown))}")
    only = [k.strip() for k in args.only.split(",") if k.strip()]
    if only and not {"main", "results"}.isdisjoint(wanted) and "efficiency" not in only:
        parser.error("the parts main and results need the efficiency")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        isolate(Path(home), args.scale, SCREEN)
        from PyQt6.QtWidgets import QApplication

        app = QApplication([sys.argv[0]])
        studio = Studio(args.folder, not args.no_pictures)
        with contextlib.redirect_stdout(io.StringIO()):  # the program prints a lot
            tour = Tour(studio, args.language, args.theme, only)
            for part in PARTS:
                if part in wanted:
                    getattr(tour, part)()
            tour.window.close()
        app.processEvents()
    lines = list(dict.fromkeys(studio.cut))
    (args.folder / "cut_texts.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{studio.count} windows, {len(lines)} texts that do not fit")
    for step, kind, text in studio.boxes:
        print(f"message in {step} ({kind}): {' '.join(text.split())[:150]}")
    for step, text in studio.failures.items():
        print(f"--- {step}{f' ({KNOWN[step][0]})' if step in KNOWN else ''}\n{text}")
    found = news(studio.steps, studio.failures, studio.boxes, tour.lab.rack.errors(),
                 studio.unreadable)  # fmt: skip
    print(f"{len(studio.steps)} steps, {len(found)} to look at")
    for line in found:
        print(f"LOOK {line}")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
