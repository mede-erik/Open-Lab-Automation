#!/usr/bin/env python3
# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Take the pictures of the program for the documentation (``docs/images/*.png``).

They are the real windows, on the simulated instruments of ``scripts/simulated_screenshots.py``, in
the light theme. ``WINDOWS`` says which window goes in which file. As for the diagrams
(``scripts/docs_diagrams.py``) the English picture is ``name.png`` and the others are
``name.<language>.png``: the site takes the English one where there is no other, so a language
gets only the pictures of the guides it has a translation of (``docs/locale/``).

It needs PyQt6, the instrument library and Pillow. Take them again when a window changes:

    python scripts/docs_windows.py                     # every language: some minutes
    python scripts/docs_windows.py --languages fr
    python scripts/docs_windows.py --languages en --only run-filter,run-bode
"""

import argparse
import contextlib
import io
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "docs" / "_ext")]

import simulated_screenshots as screenshots  # noqa: E402
from ola_docs import LANGUAGES  # noqa: E402  (docs/_ext)

IMAGES = ROOT / "docs" / "images"
WIDTH = 1300  # pixels, at most
COLOURS = 128  # a window has few colours: with a palette the file is a third
# name of the file: the picture of the tour (Studio.shot) it is taken from
WINDOWS = {
    "main-window": "results_runs",
    "remote-control": "remote_supply",
    "instruments": "instruments_PSU1",
    "new-measurement": "new_measurement",
    "calibration": "calibration",
    "wiring-window": "wiring_efficiency",
    "question": "run_resistive_efficiency_question1",
    "editor-efficiency": "editor_efficiency",
    "editor-connections": "editor_efficiency_tab4",
    "editor-resistive-efficiency": "editor_resistive_efficiency",
    "editor-regulation": "editor_regulation",
    "editor-ripple": "editor_ripple",
    "editor-pulse-load": "editor_pulse_load",
    "editor-time-log": "editor_time_log",
    "editor-bode": "editor_bode",
    "editor-sparameters": "editor_sparameters",
    "editor-return-loss": "editor_return_loss",
    "editor-filter": "editor_filter",
    "editor-amplifier": "editor_amplifier",
    "editor-attenuator": "editor_attenuator",
    "editor-component": "editor_component",
    "editor-crystal": "editor_crystal",
    "editor-cable": "editor_cable",
    "editor-tdr": "editor_tdr",
    "run-table": "run_efficiency_tab0",
    "run-efficiency": "run_efficiency_tab1",
    "run-resistive-efficiency": "run_resistive_efficiency_tab0",
    "run-regulation": "run_regulation_tab2",
    "run-ripple": "run_ripple_tab2",
    "run-bode": "run_bode_tab2",
    "run-cable": "run_cable_tab2",
    "run-return-loss": "run_return_loss_tab2",
    "run-antenna": "run_antenna_tab2",
    "run-filter": "run_filter_tab2",
    "run-attenuator": "run_attenuator_tab2",
    "run-amplifier": "run_amplifier_tab2",
    "run-component": "run_component_tab2",
    "run-crystal": "run_crystal_tab2",
    "run-tdr": "run_tdr_tab2",
    "run-sparameters": "run_sparameters_tab2",
    "compare": "compare_cables",
    "assets": "tool_assets",
    "duts": "tool_duts",
    "resistor-kits": "tool_resistors",
    "gpib-adapters": "tool_gpib",
}


class Studio(screenshots.Studio):
    """Keeps only the pictures that are wanted, small, with the name they have in the docs."""

    def __init__(self, language, names, home):
        super().__init__(IMAGES, False)
        self.home = str(home)
        self.end = ".png" if language == "en" else f".{language}.png"
        self.wanted = {WINDOWS[name]: name for name in names}
        self.done = []

    def shot(self, widget, name):
        """The picture of a window, if the docs show it."""
        if name not in self.wanted:
            return
        from PIL import Image

        for label in widget.findChildren(self.widgets.QLabel):  # not a temporary folder
            if self.home in label.text():
                label.setText(label.text().replace(self.home, "~"))
        if "_tab" in name and name.startswith("run_"):  # a long message has made it wide
            widget.resize(*Tour.run_size)
        self.pump(0.2)
        picture = widget.grab()
        buffer = self.core.QBuffer()
        buffer.open(self.core.QBuffer.OpenModeFlag.ReadWrite)
        picture.save(buffer, "PNG")
        image = Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGB")
        if image.width > WIDTH:
            image = image.resize((WIDTH, round(image.height * WIDTH / image.width)),
                                 Image.Resampling.LANCZOS)  # fmt: skip
        image = image.quantize(COLOURS, dither=Image.Dither.NONE)
        image.save(self.folder / (self.wanted[name] + self.end), optimize=True)
        self.done.append(name)


class Tour(screenshots.Tour):
    """The tour of the windows, with something in the archives."""

    window_size, run_size = (1100, 720), (900, 600)

    def archives(self):
        """Some cables, devices and resistors, as a bench would have."""
        from ola.resistor_kits import Kit, KitRegistry, KitResistor

        cables, duts = self.window.assets, self.window.duts
        cables.create("cable", "RG316 1 m", "SMA male - SMA male", {"length_m": 1.0})
        cables.create("cable", "RG58 2.5 m", "BNC male - BNC male", {"length_m": 2.5})
        cables.create("attenuator", "10 dB pad", "2 W, DC - 6 GHz", {"nominal_db": 10})
        cables.create("adapter", "N - SMA", "N male - SMA female")
        duts.create("converter", "Buck 5 V 3 A", "9 - 15 V in, 300 kHz", version="rev A")
        duts.create("filter", "SAW 868 MHz", "Band-pass, 2 MHz", version="V01")
        duts.create("antenna", "868 MHz helical", "Printed board V2", version="proto 1")
        kit = Kit("PWR", [KitResistor("R10", 10.0, 1.0, 50.0), KitResistor("R22", 22.0, 1.0, 50.0),
                          KitResistor("R4R7", 4.7, 5.0, 100.0)])  # fmt: skip
        KitRegistry().put(kit)

    def main(self):
        """The main window, its log closed."""
        self.window.log_panel.set_collapsed(True)
        super().main()

    def remote(self):
        """The panel of the power supply, connected and switched on."""
        remote, w = self.window.remote_tab, self.studio.widgets
        self.window.tabs.setCurrentWidget(remote)
        connect = remote._t("rc_connect", name="PSU1")
        button = next(b for b in remote.findChildren(w.QPushButton) if b.text() == connect)
        button.click()
        self.studio.pump(0.5)
        panel = button.parent()
        for edit, value in zip(panel.findChildren(w.QLineEdit), ("5", "2", "12", "0.5")):
            edit.setText(value)
        keys = ("rc_set", "rc_output_off", "rc_read_values")
        for text in (remote._t(key) for key in keys):
            for button in panel.findChildren(w.QPushButton):
                if button.text() == text:
                    button.click()
                    self.studio.pump(0.1)
        area = remote._scroll
        top = panel.mapTo(area.widget(), panel.rect().topLeft()).y()
        area.verticalScrollBar().setValue(top - 6)
        self.studio.shot(self.window, "remote_supply")

    def editors(self):
        """The editors that the docs show."""
        wanted = {name.split("_tab")[0] for name in self.studio.wanted}
        every = self.refs
        self.refs = {kind: ref for kind, ref in every.items() if f"editor_{kind}" in wanted}
        super().editors()
        self.refs = every

    def wiring(self):
        """One connection window: the drawings of the others are SVG files."""
        self.refs, every = {"efficiency": self.refs["efficiency"]}, self.refs
        super().wiring()
        self.refs = every

    def results(self):
        """The runs in the tab; two cables compared."""
        if "compare_cables" in self.studio.wanted:
            plan = self.plan["cable"]
            self.plan["cable"] = (*plan[:2], self.s.SimVna(length_m=4.0))
            self.refs, every = {"cable": self.refs["cable"]}, self.refs
            self.runs()
            self.refs = every
            self.tab.show_measurement(self.refs["cable"].id)
            self.tab._refresh_runs()
            self.tab.compare_runs()
            self.studio.pump(0.3)
            dialog = self.tab._compare_tool
            for run, name in zip(dialog.runs, ("CBL-0001", "CBL-0002")):
                run.label = name
            dialog._fill_list()
            dialog._refresh()
            dialog.resize(980, 620)
            self.studio.shot(dialog, "compare_cables")
            dialog.close()
        super().results()


def take(language, names) -> int:
    """The pictures of a language, in this process (Qt is started once)."""
    folder = Path(tempfile.mkdtemp(prefix=f"ola-docs-{language}-"))
    screenshots.isolate(folder, 1.6, screenshots.SCREEN)
    projects = folder / "Projects"
    projects.mkdir()
    tempfile.mkdtemp = lambda *_a, **_k: str(projects)  # the folder is seen in the main window
    from PyQt6.QtWidgets import QApplication

    app = QApplication([sys.argv[0]])
    kinds = {name[4:].rsplit("_", 1)[0] for name in map(WINDOWS.get, names) if name[:4] == "run_"}
    with contextlib.redirect_stdout(io.StringIO()):
        studio = Studio(language, names, folder)
        tour = Tour(studio, language, "light")
        tour.archives()
        every, runs = tour.refs, kinds | {"efficiency", "cable"}
        parts = [part for part in screenshots.PARTS if part != "remote"]
        for part in (*parts, "remote"):  # the last: it leaves the supply switched on
            tour.refs = {k: r for k, r in every.items() if k in runs} if part == "runs" else every
            getattr(tour, part)()
        tour.window.close()
    app.processEvents()
    missing = [name for name in names if WINDOWS[name] not in studio.done]
    for step, text in studio.failures.items():
        print(f"{language}, {step}: {text.strip().splitlines()[-1]}")
    print(
        f"{language}: {len(studio.done)} pictures" + (f", not taken: {missing}" if missing else "")
    )
    return 1 if missing else 0


def wanted(language: str):
    """The pictures of the guides that a language has."""
    guides = IMAGES.parent
    pages = sorted(guides.glob("*.md"))
    if language != "en":
        folder = guides / "locale" / language / "LC_MESSAGES"
        pages = [page for page in pages if (folder / f"{page.stem}.po").is_file()]
    text = "".join(page.read_text(encoding="utf-8") for page in pages)
    return [name for name in WINDOWS if f"(images/{name}.png)" in text]


def main(argv=None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--languages", default=",".join(LANGUAGES))
    parser.add_argument("--only", default="", help="names of the pictures, comma separated")
    args = parser.parse_args(argv)
    names = [name for name in args.only.split(",") if name]
    languages = args.languages.split(",")
    if unknown := (set(names) - set(WINDOWS)) | (set(languages) - set(LANGUAGES)):
        parser.error(f"unknown: {', '.join(sorted(unknown))}")
    if len(languages) == 1:
        return take(languages[0], names or wanted(languages[0]))
    running = [subprocess.Popen([sys.executable, __file__, "--languages", language, "--only",
                                 args.only]) for language in languages]  # fmt: skip
    return max([process.wait() for process in running])


if __name__ == "__main__":
    sys.exit(main())
