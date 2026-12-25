#!/usr/bin/env python3
# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Draw the diagrams of the documentation (``docs/images/*.svg``) in every language of the site.

Two kinds: the drawings that explain an idea, one function each (``@diagram``), and the connection
diagrams of the measurements, those the program shows (``wiring.json`` of each module). The English
one is ``name.svg``, the others ``name.<language>.svg``: Sphinx takes the one of its language.

The texts are written here in English; ``docs/images/texts.json`` has them in the other languages.
A text that is missing there, or that does not fit in its place, stops the script. The windows of
the program are pictures of ``scripts/docs_windows.py``. ``tests/test_docs_images.py`` checks that
the files are those this script draws.

    python scripts/docs_diagrams.py                 # write them all
    python scripts/docs_diagrams.py --only ripple   # those with a text in their name
    python scripts/docs_diagrams.py --check         # only say which ones are not up to date
"""

import argparse
import json
import math
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "docs" / "_ext")]

from ola_docs import LANGUAGES  # noqa: E402  (docs/_ext)

from ola.labels import render_svg, text_width  # noqa: E402

IMAGES = ROOT / "docs" / "images"
INK, SOFT, LINE = "#1c2733", "#566573", "#8a99a8"
# name: (what is filled, the border)
COLOURS = {
    "blue": ("#e8f1fb", "#1f6fb5"),
    "orange": ("#fdf0e0", "#c96a00"),
    "green": ("#e7f5ea", "#2b7a3d"),
    "red": ("#fdeaea", "#b83232"),
    "grey": ("#f2f4f6", "#8a99a8"),
    "white": ("#ffffff", "#8a99a8"),
}
FONT = "Inter, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "'DejaVu Sans Mono', Consolas, Menlo, monospace"
DIAGRAMS = {}


def diagram(name, width, height):
    """Add a drawing: the function gets a ``Picture`` of that size."""

    def add(function):
        DIAGRAMS[name] = (width, height, function)
        return function

    return add


def width_of(text, size, bold=False, mono=False):
    """The width of a text, on the long side: as wide as in DejaVu Sans, the widest of the usual
    fonts (``text_width`` leaves more room, for a label that is printed)."""
    return len(text) * size * 0.605 if mono else text_width(text, size, bold) * 0.86


def wrapped(text, width, size, bold=False):
    """The lines of a text that has ``width`` of room (a line break in it is kept)."""
    lines = []
    for part in text.split("\n"):
        line = ""
        for word in part.split(" "):
            longer = f"{line} {word}" if line else word
            if line and width_of(longer, size, bold) > width:
                lines.append(line)
                longer = word
            if width_of(longer, size, bold) > width:
                raise ValueError(f"'{word}' does not fit in {width:g} px")
            line = longer
        lines.append(line)
    return lines


class Picture:
    """An SVG drawing in pixels, with the texts in one language."""

    def __init__(self, width, height, translate):
        self.width, self.height, self.t = width, height, translate
        self.items, self.heads = [], set()

    def rect(self, x, y, w, h, colour="white", radius=8, dashed=False, stroke=1.6):
        """A box."""
        fill, line = COLOURS[colour]
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        self.items.append(
            f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{radius}" '
            f'fill="{fill}" stroke="{line}" stroke-width="{stroke}"{dash}/>'
        )

    def text(self, x, y, text, size=15, bold=False, anchor="middle", fill=INK, room=None):
        """A text in the language of the picture, from the line ``y``; ``room`` is the width it
        has. It returns the ``y`` after it."""
        room = room or (2 * min(x, self.width - x) if anchor == "middle" else
                        self.width - x if anchor == "start" else x)  # fmt: skip
        for line in wrapped(self.t(text), room, size, bold):
            self._line(x, y, line, size, bold, anchor, fill, FONT)
            y += size * 1.3
        return y

    def code(self, x, y, text, size=13.5, anchor="middle", fill=INK, bold=False):
        """A text that is the same in every language (a name, a command)."""
        self._line(x, y, text, size, bold, anchor, fill, MONO)

    def _line(self, x, y, text, size, bold, anchor, fill, font):
        weight = ' font-weight="600"' if bold else ""
        self.items.append(
            f'<text x="{x:g}" y="{y:.1f}" font-family="{font}" font-size="{size:g}" '
            f'text-anchor="{anchor}" fill="{fill}"{weight}>{escape(text)}</text>'
        )

    def card(self, x, y, w, h, title, body="", colour="blue", size=15, code="", pad=10):
        """A box with a title, a line of code and a text, in the middle of it."""
        self.rect(x, y, w, h, colour)
        small, room = size - 2, w - 2 * pad
        heads = wrapped(self.t(title), room, size, True) if title else []
        texts = wrapped(self.t(body), room, small) if body else []
        tall = len(heads) * size * 1.3 + (small * 1.55 if code else 0) + len(texts) * small * 1.35
        if tall > h - 4 or width_of(code, small, mono=True) > w - 8:
            raise ValueError(f"'{title or code}' does not fit in {w:g} x {h:g} px")
        at, middle = y + (h - tall) / 2, x + w / 2
        for line in heads:
            self._line(middle, at + size, line, size, True, "middle", INK, FONT)
            at += size * 1.3
        if code:
            self._line(middle, at + small * 1.1, code, small, False, "middle", INK, MONO)
            at += small * 1.55
        for line in texts:
            self._line(middle, at + small, line, small, False, "middle", SOFT, FONT)
            at += small * 1.35

    def path(self, points, colour="grey", arrow=True, both=False, dashed=False, stroke=1.8):
        """A line through some points, with an arrow at the end (or at ``both`` ends)."""
        line = COLOURS[colour][1]
        ends = ""
        if arrow or both:
            self.heads.add(colour)
            ends = f' marker-end="url(#{colour})"'
        if both:
            ends += f' marker-start="url(#{colour})"'
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        where = " ".join(f"{px:.1f},{py:.1f}" for px, py in points)
        self.items.append(
            f'<polyline points="{where}" fill="none" stroke="{line}" '
            f'stroke-width="{stroke}" stroke-linejoin="round"{dash}{ends}/>'
        )

    def dot(self, x, y, colour="blue", radius=4):
        """A point."""
        self.items.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" '
                          f'fill="{COLOURS[colour][1]}"/>')  # fmt: skip

    def number(self, x, y, value, colour="blue"):
        """A number in a full circle."""
        self.dot(x, y, colour, 13)
        self._line(x, y + 5, str(value), 14, True, "middle", "#ffffff", FONT)

    def axes(self, x, y, w, h, across, up):
        """The axes of a plot whose corner is ``(x, y)`` at the bottom left, with their names."""
        self.path([(x, y - h), (x, y), (x + w, y)], "grey", arrow=False)
        self.text(x + w, y + 20, across, 13, anchor="end", fill=SOFT)
        self.text(x - 4, y - h - 10, up, 13, anchor="start", fill=SOFT)

    def svg(self):
        """The file."""
        heads = "".join(
            f'<marker id="{c}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path d="M0 0 10 5 0 10z" '
            f'fill="{COLOURS[c][1]}"/></marker>'
            for c in sorted(self.heads)
        )
        return "\n".join([
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
            f'viewBox="0 0 {self.width} {self.height}">',
            f"<defs>{heads}</defs>",
            f'<rect width="{self.width}" height="{self.height}" fill="#ffffff"/>',
            *self.items, "</svg>", "",
        ])  # fmt: skip


# ----- how the program works ---------------------------------------------------------------------
@diagram("how-it-works", 900, 415)
def how_it_works(p):
    """From the window to the instrument and back."""
    p.card(20, 30, 190, 90, "The window", "you choose the measurement and press Start")
    p.card(250, 30, 190, 90, "Measurement", "it decides what to set and what to read", "blue")
    p.card(480, 30, 190, 90, "Logical call", "the same for every brand", "orange",
           code="set_voltage(5)")  # fmt: skip
    p.card(
        480, 170, 190, 104, "Instrument library", "it knows the commands of each model", "orange"
    )
    p.card(250, 170, 190, 104, "Connection", "LAN, USB, GPIB, serial port", "green")
    p.card(20, 170, 190, 104, "Instruments", "supply, load, oscilloscope, network analyzer...",
           "green")  # fmt: skip
    p.path([(210, 75), (248, 75)])
    p.path([(440, 75), (478, 75)])
    p.path([(575, 120), (575, 168)])
    p.path([(480, 222), (442, 222)])
    p.path([(250, 222), (212, 222)])
    p.text(690, 200, "for example, for one model:", 13, anchor="start", fill=SOFT, room=200)
    p.code(690, 240, "INST:SEL CH1", anchor="start")
    p.code(690, 260, "VOLT 5", anchor="start")
    p.card(250, 310, 190, 90, "Results file", "written while the run is going", "blue",
           code="runs/*.jsonl")  # fmt: skip
    p.card(480, 310, 190, 90, "Tables and plots", "CSV and Touchstone export", "blue")
    p.path([(115, 274), (115, 355), (248, 355)], "blue")
    p.text(125, 345, "the readings", 13, anchor="start", fill=SOFT, room=120)
    p.path([(440, 355), (478, 355)], "blue")


CALLS = (  # what set_voltage(5) on the channel 1 becomes: tests/test_docs_images.py checks it
    ("Keysight E36312A", "PSU_Keysight_E36312A", "INST:SEL CH1 ; VOLT 5"),
    ("OWON ODP3033", "PSU_OWON_ODP3033", "INST:NSEL 1 ; VOLT 5"),
    ("Rohde & Schwarz HMP4040", "PSU_Rohde_Schwarz_HMP4040", "INST:SEL OUT1 ; VOLT 5"),
    ("HP 6034A", "PSU_HP_6034A", "P5V ; G"),
)


@diagram("logical-call", 900, 300)
def logical_call(p):
    """One logical call, the commands of several models."""
    p.card(20, 100, 200, 100, "Logical call", "what the measurement asks", "orange",
           code="set_voltage(5)")  # fmt: skip
    p.card(280, 100, 180, 100, "Instrument library", "one entry for each model", "orange")
    p.path([(220, 150), (278, 150)])
    for row, (name, _model, commands) in enumerate(CALLS):
        y = 20 + row * 68
        p.rect(530, y, 350, 56, "green")
        p._line(545, y + 23, name, 14, True, "start", INK, FONT)
        p.code(545, y + 43, commands, 13, anchor="start")
        p.path([(460, 150), (495, 150), (495, y + 28), (528, y + 28)])


@diagram("first-measurement", 900, 330)
def first_measurement(p):
    """The six steps of the first measurement."""
    steps = (
        ("Project", "a folder with everything in it"),
        ("Instruments", "model, address, limits"),
        ("New measurement", "choose the type and fill in the form"),
        ("Connections", "the program shows where each cable goes"),
        ("Start", "progress, live table and plots"),
        ("Results", "saved in the project: compare them, export them"),
    )
    for i, (title, body) in enumerate(steps):
        x, y = 20 + (i % 3) * 300, 30 + (i // 3) * 155
        p.card(x, y, 250, 115, title, body, "blue" if i < 4 else "green", size=16)
        p.number(x + 4, y + 4, i + 1, "blue" if i < 4 else "green")
        if i % 3 < 2:
            p.path([(x + 250, y + 57), (x + 298, y + 57)])
    p.path([(745, 145), (745, 165), (145, 165), (145, 183)])


@diagram("project-folder", 900, 400)
def project_folder(p):
    """What is in the folder of a project."""
    rows = (
        (0, "Converter/", "the folder of the project", "blue"),
        (1, "Converter.json", "the list of the measurements", "white"),
        (1, "bench.inst", "the instruments: model, address, channels, limits", "white"),
        (1, "scope.was", "the settings of the oscilloscope", "white"),
        (1, "efficiency.eff", "a measurement: the extension says of which type", "orange"),
        (1, "ripple.rpl", "another measurement", "orange"),
        (1, "runs/", "the results, a file for each run", "green"),
        (1, "calibrations/", "the calibrations of the network analyzer", "green"),
        (1, "golden/", "the runs of the units known to be good", "green"),
    )
    p.path([(40, 52), (40, 372)], arrow=False)
    for i, (level, name, what, colour) in enumerate(rows):
        x, y = 20 + level * 50, 14 + i * 42
        if level:
            p.path([(40, y + 17), (x, y + 17)], arrow=False)
        p.rect(x, y, 230, 34, colour, 6)
        p.code(x + 12, y + 22, name, 14, anchor="start", bold=True)
        p.text(330, y + 22, what, 14, anchor="start", fill=SOFT)


@diagram("run-phases", 900, 330)
def run_phases(p):
    """What happens from Start to the end."""
    p.card(20, 40, 180, 110, "Checks", "limits, instruments, parameters", "blue")
    p.card(250, 40, 180, 110, "Preparation", "the instruments are set, the outputs switched on",
           "blue", code="setup")  # fmt: skip
    p.card(480, 40, 180, 110, "Measurement", "set, wait, read: one point after the other", "blue",
           code="run")  # fmt: skip
    p.card(710, 40, 170, 110, "Always at the end", "the outputs are switched off", "green",
           code="teardown")  # fmt: skip
    for x in (200, 430, 660):
        p.path([(x, 95), (x + 48, 95)])
    p.card(20, 220, 180, 80, "Not started", "nothing has been sent to the instruments", "grey",
           size=14)  # fmt: skip
    p.path([(110, 150), (110, 218)], "red", dashed=True)
    p.text(122, 190, "a problem", 13, anchor="start", fill=COLOURS["red"][1])
    p.path([(340, 150), (340, 195), (795, 195), (795, 152)], "red", dashed=True)
    p.path([(570, 150), (570, 195)], "red", arrow=False, dashed=True)
    p.text(567, 218, "Stop, or an error: the points already measured are kept", 13,
           fill=COLOURS["red"][1], room=460)  # fmt: skip


@diagram("layers", 900, 470)
def layers(p):
    """The layers of the program."""
    rows = (
        ("GUI", "frontend/ui/", "windows and dialogs, PyQt6", "blue"),
        ("Core helpers", "frontend/core/", "validation, errors, translations, log", "blue"),
        ("Engine", "ola/", "measurements, runner, call planner, archives: no Qt", "orange"),
        ("Transport", "native/, ola/transport.py, ola/_visa.py", "TCP, serial, VISA, GPIB adapters",
         "green"),
        ("Instruments", "", "real ones, or simulated ones", "green"),
    )  # fmt: skip
    for i, (title, where, what, colour) in enumerate(rows):
        y = 20 + i * 90
        p.rect(20, y, 560, 66, colour)
        p.text(40, y + 27, title, 16, True, "start", room=520)
        if where:
            p.code(560, y + 27, where, 12.5, anchor="end", fill=SOFT)
        p.text(40, y + 50, what, 13.5, anchor="start", fill=SOFT, room=520)
        if i:
            p.path([(300, y - 24), (300, y - 2)])
    p.card(650, 205, 230, 100, "Instrument library", "models and commands: data only, a repository "
           "of its own", "orange", code="Instruments_LIB/")  # fmt: skip
    p.path([(650, 255), (582, 255)])
    p.card(650, 20, 230, 100, "Scripts and tests", "they use the engine without the windows",
           "grey", code="scripts/, tests/")  # fmt: skip
    p.path([(650, 70), (615, 70), (615, 233), (582, 233)])


# ----- power -------------------------------------------------------------------------------------
@diagram("sweep-order", 900, 380)
def sweep_order(p):
    """Two nested sweeps and the cooldown between them."""
    loads, volts, x = (0.5, 1, 2, 3), ("9 V", "12 V", "15 V"), 130
    p.axes(130, 330, 740, 270, "time", "")
    p.text(20, 105, "2nd in the list:\ninput voltage", 14, True, "start", room=108)
    p.text(20, 245, "1st in the list:\nload current", 14, True, "start", room=108)
    steps_v, steps_i = [], []
    for i, volt in enumerate(volts):
        top = 130 - i * 32
        steps_v += [(x, top), (x + 180, top)]
        p._line(x + 90, top - 8, volt, 14, True, "middle", COLOURS["orange"][1], FONT)
        for load in loads:
            level = 315 - load * 32
            steps_i += [(x, level), (x + 45, level)]
            p.dot(x + 33, level, "blue", 5)
            x += 45
        if i < 2:
            p.rect(x, 60, 80, 270, "grey", 0, dashed=True, stroke=1)
            p.text(x + 40, 180, "cooldown", 13, fill=SOFT, room=78)
            steps_i += [(x, 330), (x + 80, 330)]
            steps_v.append((x + 80, top))
            x += 80
    p.path(steps_i, "blue", arrow=False, stroke=2.2)
    p.path(steps_v, "orange", arrow=False, stroke=2.2)
    p.dot(140, 362, "blue", 5)
    p.text(155, 367, "a reading, after the settling time", 13, anchor="start", fill=SOFT)


@diagram("regulation", 900, 330)
def regulation(p):
    """What line and load regulation are."""
    for x, title, across in ((70, "Line regulation", "input voltage"),
                             (510, "Load regulation", "load current")):  # fmt: skip
        p.text(x + 165, 28, title, 16, True, room=330)
        p.axes(x, 270, 330, 180, across, "output voltage")
        p.path([(x, 180), (x + 330, 180)], "grey", arrow=False, dashed=True)
    p.path([(80, 205), (390, 155)], "blue", arrow=False, stroke=2.6)
    p.path([(420, 155), (420, 205)], "orange", both=True)
    p.text(428, 184, "spread", 13, anchor="start", fill=COLOURS["orange"][1], room=80)
    p.path([(515, 140), (835, 225)], "blue", arrow=False, stroke=2.6)
    p.path([(860, 140), (860, 225)], "orange", both=True)
    p.text(852, 134, "drop from no load to full load", 13, anchor="end", room=300,
           fill=COLOURS["orange"][1])  # fmt: skip
    p.text(235, 312, "the load does not change", 13, fill=SOFT)
    p.text(675, 312, "its slope is the output resistance", 13, fill=SOFT)


@diagram("ripple", 900, 340)
def ripple(p):
    """What is read on the ripple of a supply."""

    def wave(x):
        """The triangle of the switching, with a short spike at every edge."""
        turn = (x % 150) / 150
        triangle = 4 * turn - 1 if turn < 0.5 else 3 - 4 * turn
        spike = 26 * math.exp(-(((x % 75) / 3.5) ** 2)) * (1 if turn < 0.5 else -1)
        return 170 - 52 * triangle + spike

    p.path([(60, 170), (720, 170)], "grey", arrow=False, dashed=True)
    p.path([(x, wave(x)) for x in range(60, 721)], "blue", arrow=False, stroke=2.2)
    p.text(60, 40, "The AC part of the output voltage", 15, True, "start")
    p.path([(745, 92), (745, 248)], "orange", both=True)
    p.text(757, 165, "peak-to-peak", 14, True, "start", COLOURS["orange"][1], 140)
    p.path([(225, 285), (375, 285)], "green", both=True)
    p.path([(225, 240), (225, 292)], "green", arrow=False, dashed=True, stroke=1)
    p.path([(375, 240), (375, 292)], "green", arrow=False, dashed=True, stroke=1)
    p.text(300, 308, "one period: the ripple frequency", 13, fill=COLOURS["green"][1])
    p.path([(606, 283), (601, 256)], "grey")
    p.text(560, 298, "spikes at the switching: cut by the 20 MHz limit", 13, anchor="start",
           fill=SOFT, room=330)  # fmt: skip


@diagram("pulse", 900, 330)
def pulse(p):
    """The parameters of the pulse of the electronic load."""
    p.axes(80, 260, 760, 200, "time", "current")
    points = [(80, 220)]
    for x in (140, 420, 700):
        points += [(x, 220), (x + 15, 90), (x + 110, 90), (x + 125, 220)]
    p.path([*points, (840, 220)], "blue", arrow=False, stroke=2.6)
    p.path([(155, 72), (250, 72)], "orange", both=True)
    p.code(262, 77, "width_us", anchor="start", fill=COLOURS["orange"][1])
    p.path([(140, 285), (420, 285)], "green", both=True)
    p.code(280, 308, "1 / frequency_hz", fill=COLOURS["green"][1])
    p.path([(250, 90), (416, 90)], "grey", arrow=False, dashed=True, stroke=1)
    p.path([(310, 92), (310, 258)], "orange", both=True)
    p.code(320, 160, "amplitude_a", 12.5, "start", COLOURS["orange"][1])
    p.path([(630, 222), (630, 258)], "orange", both=True)
    p.code(620, 245, "base_level_a", 12.5, "end", COLOURS["orange"][1])


@diagram("time-log", 900, 270)
def time_log(p):
    """Several sources, each one with its interval."""
    rows = (("daq", 10, "blue", "temperatures"), ("psu", 5, "orange", "voltage and current"),
            ("dmm", 30, "green", "output voltage"))  # fmt: skip
    for i, (name, step, colour, what) in enumerate(rows):
        y = 60 + i * 60
        p.code(20, y + 1, name, 15, "start", bold=True)
        p.text(20, y + 19, what, 13, anchor="start", fill=SOFT, room=190)
        p.path([(230, y), (860, y)], "grey", arrow=False, stroke=1)
        for minute in range(0, 61, step):
            p.dot(230 + minute * 10, y, colour, 5.5)
    for minute in range(0, 61, 10):
        x = 230 + minute * 10
        p._line(x, 235, f"{minute} min", 13, False, "middle", SOFT, FONT)
        p.path([(x, 205), (x, 215)], arrow=False, stroke=1)
    p.path([(230, 210), (865, 210)])
    p.text(230, 24, "Each source reads its instrument at its own interval", 15, True, "start")


@diagram("bode-margins", 900, 420)
def bode_margins(p):
    """Crossover, phase margin and gain margin."""

    def gain(x):
        return 60 - 16 * (x / 100) - 2.4 * max(x / 100 - 4, 0) ** 2

    def phase(x):
        return -90 - 90 / (1 + math.exp(-(x / 100 - 4.6) * 1.7)) - 5 * max(x / 100 - 4, 0) ** 2

    left, xs = 130, range(0, 701, 4)

    def at(x, value, top, scale):
        return left + x, top - value * scale

    crossover = next(x for x in xs if gain(x) <= 0)
    turn = next(x for x in xs if phase(x) <= -180)
    p.axes(left, 200, 720, 160, "", "gain")
    p.axes(left, 385, 720, 150, "frequency", "phase")
    p.path([at(x, gain(x), 120, 1.3) for x in xs if gain(x) > -58], "blue", arrow=False, stroke=2.4)
    p.path([at(x, phase(x), 175, 1.0) for x in xs if phase(x) > -209], "blue", arrow=False,
           stroke=2.4)  # fmt: skip
    p.path([(left, 120), (850, 120)], arrow=False, dashed=True, stroke=1)
    p.path([(left, 355), (850, 355)], arrow=False, dashed=True, stroke=1)
    p._line(left - 8, 125, "0 dB", 13, False, "end", SOFT, FONT)
    p._line(left - 8, 360, "−180°", 13, False, "end", SOFT, FONT)
    p.path([(left + crossover, 120), (left + crossover, 385)], "orange", False, dashed=True)
    p.path([(left + turn, 62), (left + turn, 355)], "green", False, dashed=True)
    bottom = 175 - phase(crossover)
    p.path([(left + crossover, bottom), (left + crossover, 354)], "orange", both=True, stroke=2.4)
    p.path([(left + turn, 121), (left + turn, 120 - gain(turn) * 1.3)], "green", both=True,
           stroke=2.4)  # fmt: skip
    p.dot(left + crossover, 120, "orange", 5)
    p.text(left + crossover + 10, 108, "crossover", 13, True, "start", COLOURS["orange"][1])
    p.text(left + crossover - 10, 340, "phase margin", 14, True, "end", COLOURS["orange"][1])
    p.text(left + turn + 12, 150, "gain margin", 14, True, "start", COLOURS["green"][1])


# ----- radio frequencies -------------------------------------------------------------------------
@diagram("s-parameters", 900, 330)
def s_parameters(p):
    """The four S-parameters of a two-port device."""
    p.card(30, 100, 130, 130, "Port 1", "of the analyzer", "green")
    p.card(740, 100, 130, 130, "Port 2", "of the analyzer", "green")
    p.card(360, 85, 180, 160, "Device", "under test", "orange", size=17)
    p.path([(160, 125), (358, 125)], "blue", stroke=2.4)
    p.path([(345, 125), (300, 60), (180, 60)], "blue", stroke=2.4)
    p.path([(540, 125), (738, 125)], "blue", stroke=2.4)
    p.path([(740, 205), (542, 205)], "orange", stroke=2.4)
    p.path([(555, 205), (600, 270), (720, 270)], "orange", stroke=2.4)
    p.path([(360, 205), (162, 205)], "orange", stroke=2.4)
    p.text(230, 40, "S11: it comes back to port 1", 14, True, fill=COLOURS["blue"][1], room=440)
    p.text(645, 60, "S21: it goes through, from 1 to 2", 14, True, fill=COLOURS["blue"][1])
    p.text(255, 290, "S12: it goes through, from 2 to 1", 14, True, fill=COLOURS["orange"][1])
    p.text(660, 300, "S22: it comes back to port 2", 14, True, fill=COLOURS["orange"][1])


@diagram("reference-plane", 900, 330)
def reference_plane(p):
    """The calibration and the de-embedding: where the measurement starts."""
    x = 20
    for w, title, colour in (
        (120, "Analyzer", "green"),
        (130, "Test lead", "grey"),
        (130, "Cable or adapter", "red"),
        (140, "Device", "orange"),
        (130, "Cable or adapter", "red"),
        (130, "Test lead", "grey"),
    ):
        p.card(x, 110, w, 80, title, colour=colour, size=14)
        x += w + 16
    for left, right, colour, y, up, text in (
        (294, 742, "blue", 285, 80, "after the calibration: from the end of the test leads"),
        (440, 596, "orange", 225, 80, "after the de-embedding: the device alone"),
    ):
        for side in (left, right):
            p.path([(side, up), (side, y + 6)], colour, arrow=False, dashed=True)
        p.path([(left, y), (right, y)], colour, both=True)
        p.text((left + right) / 2, y + 24, text, 14, True, fill=COLOURS[colour][1], room=440)
    p.text(450, 40, "What is measured starts at a plane, and the plane can be moved", 16, True)


@diagram("return-loss", 900, 290)
def return_loss(p):
    """The part of the power that comes back."""
    p.card(30, 90, 140, 100, "Analyzer", "port 1", "green")
    p.card(730, 90, 140, 100, "Antenna or input", colour="orange")
    p.path([(170, 118), (690, 118)], "blue", arrow=False, stroke=9)
    p.path([(680, 118), (728, 118)], "blue", stroke=2)
    p.path([(730, 165), (172, 165)], "red", stroke=2.4)
    p.text(450, 100, "100 % of the power goes to the antenna", 14, True, fill=COLOURS["blue"][1])
    p.text(450, 188, "1 % comes back: return loss 20 dB, VSWR 1.22", 14, True,
           fill=COLOURS["red"][1])  # fmt: skip
    p.text(450, 40, "The higher the return loss, the better the match", 16, True)
    for i, (loss, back, vswr) in enumerate(
        (
            ("6 dB", "25 %", "3.0"),
            ("10 dB", "10 %", "1.9"),
            ("14 dB", "4 %", "1.5"),
            ("20 dB", "1 %", "1.22"),
        )
    ):
        p._line(270 + i * 125, 245, f"{loss} · {back}", 13, i == 3, "middle", INK, FONT)
        p._line(270 + i * 125, 265, f"VSWR {vswr}", 13, False, "middle", SOFT, FONT)


@diagram("filter", 900, 380)
def filter_response(p):
    """What is read on the response of a band-pass filter."""

    def level(f):
        return -10 * math.log10(1 + ((f - 1 / f) * 4.2) ** 6) * 0.9

    points = [(120 + i * 3.6, 95 - level(0.6 * (1.7 / 0.6) ** (i / 200)) * 4.4) for i in range(201)]
    inside = [q for q in points if q[1] <= 95 + 3 * 4.4]
    low, high = inside[0][0], inside[-1][0]
    p.axes(120, 330, 740, 270, "frequency", "S21 (dB)")
    p.path([(120, 70), (860, 70)], arrow=False, dashed=True, stroke=1)
    p._line(112, 75, "0 dB", 13, False, "end", SOFT, FONT)
    p.path([q for q in points if q[1] < 328], "blue", arrow=False, stroke=2.6)
    p.path([(low, 108), (high, 108)], "orange", arrow=False, dashed=True, stroke=1.2)
    for side in (low, high):
        p.dot(side, 108, "orange", 5)
        p.path([(side, 108), (side, 250)], "orange", arrow=False, dashed=True)
    p.path([(low, 240), (high, 240)], "orange", both=True)
    middle = (low + high) / 2
    p.text(middle, 262, "bandwidth", 14, True, fill=COLOURS["orange"][1], room=high - low)
    p.text(low - 12, 112, "lower edge, −3 dB", 13, True, "end", COLOURS["orange"][1], 240)
    p.text(high + 12, 112, "upper edge, −3 dB", 13, True, "start", COLOURS["orange"][1], 240)
    p.path([(middle, 71), (middle, 94)], "green", both=True)
    p.text(middle, 60, "insertion loss", 14, True, fill=COLOURS["green"][1])
    p.path([(middle, 97), (middle, 236)], "grey", arrow=False, dashed=True, stroke=1)
    p.path([(middle, 272), (middle, 330)], "grey", arrow=False, dashed=True, stroke=1)
    p.text(middle, 350, "centre", 13, fill=SOFT)


@diagram("compression", 900, 370)
def compression(p):
    """The 1 dB compression point."""

    def out(x):
        return x - 10 * math.log10(1 + 10 ** ((x - 6.0) / 4.5)) * 0.45

    def at(x, y):
        return 160 + x * 44, 315 - y * 17

    xs = [i / 10 for i in range(0, 131)]
    point = next(x for x in xs if x - out(x) >= 1)
    p.axes(160, 320, 640, 260, "input power", "output power")
    p.path([at(0, 0.0), at(13, 13)], "grey", arrow=False, dashed=True)
    p.path([at(x, out(x)) for x in xs], "blue", arrow=False, stroke=2.6)
    x, y = at(point, out(point))
    p.dot(x, y, "orange", 6)
    p.path([(x, y), (x, 320)], "orange", arrow=False, dashed=True)
    p.text(x + 14, y + 26, "P1dB: the gain is 1 dB less", 14, True, "start", COLOURS["orange"][1])
    p.text(at(10, 0)[0] - 25, at(0, 11.4)[1], "a gain that never changes", 13, anchor="end",
           fill=SOFT)  # fmt: skip


@diagram("tdr", 900, 320)
def tdr(p):
    """An impulse along a cable: every change of impedance sends a part of it back."""
    p.card(20, 30, 120, 70, "Analyzer", "port 1", "green", size=14, pad=4)
    p.rect(140, 55, 660, 20, "grey", 0)
    p.items.append(f'<path d="M420 55 l12 7 -9 6 12 7 h22 l-9 -7 9 -6 -12 -7z" '
                   f'fill="{COLOURS["red"][1]}"/>')  # fmt: skip
    p.text(438, 40, "a damaged spot", 14, True, fill=COLOURS["red"][1])
    p.text(800, 40, "the open end", 14, True, "end", COLOURS["orange"][1])
    p.path([(160, 95), (300, 95)], "blue")
    p.path([(410, 95), (330, 95)], "red")
    p.path([(790, 95), (650, 95)], "orange")
    p.axes(140, 270, 700, 110, "", "reflection")
    p.text(620, 290, "distance", 13, fill=SOFT, room=220)
    points = [(140 + i, 268 - 32 * math.exp(-(((i - 297) / 9) ** 2))
               - 88 * math.exp(-(((i - 660) / 9) ** 2))) for i in range(700)]  # fmt: skip
    p.path(points, "blue", arrow=False, stroke=2.4)
    for x, value, colour in ((437, "2.0 m", "red"), (800, "5.0 m", "orange")):
        p.path([(x, 80), (x, 270)], colour, arrow=False, dashed=True, stroke=1)
        p._line(x, 290, value, 14, True, "middle", COLOURS[colour][1], FONT)


@diagram("crystal", 900, 300)
def crystal(p):
    """The equivalent circuit of a crystal."""
    p.path([(120, 150), (230, 150)], arrow=False)
    p.path([(670, 150), (780, 150)], arrow=False)
    for y, parts in ((90, (("Rm", 300, 90), ("Lm", 420, 90), ("Cm", 540, 60))),
                     (210, (("C0", 420, 60),))):  # fmt: skip
        p.path([(230, 150), (230, y), (670, y), (670, 150)], arrow=False)
        for name, x, w in parts:
            p.rect(x, y - 18, w, 36, "orange" if y == 90 else "blue", 4)
            p.code(x + w / 2, y + 5, name, 15, bold=True)
    p.dot(230, 150, "grey")
    p.dot(670, 150, "grey")
    p.text(450, 48, "the motion of the quartz: the series resonance", 14, True,
           fill=COLOURS["orange"][1])  # fmt: skip
    p.text(450, 260, "the capacitance of the electrodes: with the others, the parallel resonance",
           14, True, fill=COLOURS["blue"][1])  # fmt: skip
    p.card(20, 125, 100, 50, "Port 1", colour="green", size=14)
    p.card(780, 125, 100, 50, "Port 2", colour="green", size=14)


@diagram("component-methods", 900, 300)
def component_methods(p):
    """The three ways to connect a component to the analyzer."""
    for i, (method, title, body) in enumerate((
        ("reflection", "From port 1 to ground", "near 50 Ω"),
        ("series", "Between the two ports", "high impedances: inductors, ferrites"),
        ("shunt", "From the line to ground", "low impedances: large capacitors"),
    )):  # fmt: skip
        x = 20 + i * 295
        p.rect(x, 20, 270, 260, "white")
        p.code(x + 135, 48, method, 15, bold=True, fill=COLOURS["blue"][1])
        p.text(x + 135, 72, title, 14, True, room=250)
        p.text(x + 135, 246, body, 13, fill=SOFT, room=250)
        p.dot(x + 25, 130, "green", 6)
        p._line(x + 25, 115, "1", 13, True, "middle", INK, FONT)
        if method != "reflection":
            p.dot(x + 245, 130, "green", 6)
            p._line(x + 245, 115, "2", 13, True, "middle", INK, FONT)
        if method == "series":
            p.path([(x + 25, 130), (x + 100, 130)], arrow=False)
            p.path([(x + 170, 130), (x + 245, 130)], arrow=False)
            p.rect(x + 100, 116, 70, 28, "orange", 4)
            p.code(x + 135, 135, "Z", 14, bold=True)
            continue
        p.path([(x + 25, 130), (x + (135 if method == "reflection" else 245), 130)], arrow=False)
        p.path([(x + 135, 130), (x + 135, 145)], arrow=False)
        p.rect(x + 121, 145, 28, 48, "orange", 4)
        p.code(x + 135, 174, "Z", 14, bold=True)
        p.path([(x + 135, 193), (x + 135, 206)], arrow=False)
        for w, y in ((18, 206), (11, 211), (4, 216)):
            p.path([(x + 135 - w, y), (x + 135 + w, y)], arrow=False)


# ----- tools -------------------------------------------------------------------------------------
@diagram("codes", 900, 330)
def codes(p):
    """The code of a cable and of a device under test, from the card to the history."""
    p.card(20, 40, 190, 100, "Card", "kind, length, notes", "blue", code="CBL-0042")
    p.card(260, 40, 170, 100, "Label", "stuck on the cable, with a QR code", "blue")
    p.card(480, 40, 180, 100, "Measurement", "you scan or choose the code", "orange")
    p.card(710, 40, 170, 100, "Results file", "it keeps the code", "green", code="runs/*.jsonl")
    for x in (210, 430, 660):
        p.path([(x, 90), (x + 48, 90)])
    p.card(480, 205, 400, 90, "History", "every measurement of that cable or device, and how it "
           "changes with time", "green")  # fmt: skip
    p.path([(795, 140), (795, 203)])
    p.card(20, 205, 190, 90, "Cables and devices", "what is in the signal path", "grey", size=14,
           code="CBL- ADP- ATT-")  # fmt: skip
    p.card(260, 205, 170, 90, "Devices under test", "what is tested", "grey", size=14,
           code="DUT-0001")  # fmt: skip


@diagram("golden", 900, 350)
def golden(p):
    """A run between the limits around a golden sample."""

    def curve(x):
        return 90 + 170 * (x / 700) ** 0.6

    def room(x):
        return 14 + 34 * x / 700

    def run(x):
        return curve(x) + 5 * math.sin(x / 60) + 62 * math.exp(-(((x - 520) / 45) ** 2))

    xs = range(0, 701, 5)
    band = [(130 + x, curve(x) - room(x)) for x in xs] + [
        (130 + x, curve(x) + room(x)) for x in reversed(xs)
    ]
    where = " ".join(f"{x:.1f},{y:.1f}" for x, y in band)
    p.items.append(f'<polygon points="{where}" fill="{COLOURS["green"][0]}" '
                   f'stroke="{COLOURS["green"][1]}" stroke-width="1"/>')  # fmt: skip
    p.axes(130, 320, 720, 270, "frequency", "S21 (dB)")
    p.path([(130 + x, curve(x)) for x in xs], "green", arrow=False, dashed=True)
    p.path([(130 + x, run(x)) for x in xs], "blue", arrow=False, stroke=2.4)
    bad = [(130 + x, run(x)) for x in xs if run(x) > curve(x) + room(x)]
    p.path(bad, "red", arrow=False, stroke=4)
    p.text(330, 80, "the golden sample and its tolerance", 14, True, "start", COLOURS["green"][1])
    p.path([(326, 84), (280, 150)], "green")
    p.text(330, 285, "the new run", 14, True, "end", COLOURS["blue"][1])
    p.path([(300, 268), (330, 212)], "blue")
    p.text(560, 312, "outside: the verdict is FAIL", 14, True, "end", COLOURS["red"][1])
    p.path([(565, 306), (632, 292)], "red")


@diagram("trend", 900, 340)
def trend(p):
    """The loss of a cable against the date, and the day it reaches the limit."""
    slope, end = (252 - 110) / 680, 440
    p.axes(130, 290, 700, 230, "date", "loss (dB)")
    p.path([(130, 110), (830, 110)], "red", arrow=False, dashed=True)
    p.text(140, 100, "limit", 14, True, "start", COLOURS["red"][1])
    p.path([(150, 252), (150 + end, 252 - end * slope)], "blue", arrow=False, stroke=2.2)
    p.path([(150 + end, 252 - end * slope), (830, 110)], "blue", arrow=False, dashed=True)
    for x, off in ((0, 3), (90, -4), (170, 5), (270, -3), (350, 4), (440, -3)):
        p.dot(150 + x, 252 - x * slope + off, "blue", 6)
    p.text(330, 262, "the measurements of the same cable", 13, anchor="start",
           fill=COLOURS["blue"][1], room=400)  # fmt: skip
    p.dot(830, 110, "orange", 6)
    p.text(825, 200, "it will get there on this date: a warning, before the cable is out of use",
           13, True, "end", COLOURS["orange"][1], 290)  # fmt: skip


@diagram("gpib", 900, 300)
def gpib(p):
    """The computer, the adapter and the instruments on the bus."""
    p.card(20, 95, 140, 90, "Computer", colour="blue")
    p.card(230, 95, 150, 90, "GPIB adapter", "USB, serial or LAN", "orange", code="GPIB0")
    p.path([(160, 140), (228, 140)], both=True)
    p.path([(380, 140), (870, 140)], "green", arrow=False, stroke=5)
    p.text(625, 128, "one cable from instrument to instrument", 13, fill=COLOURS["green"][1],
           room=480)  # fmt: skip
    for i, (title, address) in enumerate((("Supply", 5), ("Multimeter", 22), ("Datalogger", 9))):
        x = 420 + i * 155
        p.path([(x + 70, 140), (x + 70, 188)], "green", arrow=False, stroke=3)
        p.card(x, 190, 140, 80, title, colour="green", code=f"GPIB0::{address}")
    p.text(450, 45, "Each instrument has its own address on the bus", 16, True)


# ----- writing -----------------------------------------------------------------------------------
def translator(language):
    """The function that gives the texts of the drawings in a language."""
    if language == "en":
        return lambda text: text
    texts = json.loads((IMAGES / "texts.json").read_text(encoding="utf-8"))

    def translate(text):
        if text and language not in texts.get(text, {}):
            raise KeyError(f"docs/images/texts.json: '{text}' is not there in '{language}'")
        return texts[text][language] if text else text

    return translate


def wiring_diagrams(language):
    """``{name: SVG}`` of the connection diagrams of the measurements that have one."""
    import simulated_campaign
    import simulated_screenshots

    from ola import wiring

    found = {}
    for kind, (params, roles, _device) in simulated_screenshots.measurements(
        simulated_campaign
    ).items():
        described = wiring.load_wiring(ROOT / "ola" / "modules" / kind)
        drawn = described and wiring.diagram_for(described, params, roles, language)
        if drawn and drawn.nodes:
            found[f"wiring-{kind.replace('_', '-')}"] = render_svg(wiring.layout(drawn))
    return found


def draw(language, only=""):
    """``{file name: SVG}`` of every diagram in a language."""
    translate, files = translator(language), {}
    drawings = {}
    for name, (width, height, function) in DIAGRAMS.items():
        if only not in name:
            continue
        picture = Picture(width, height, translate)
        try:
            function(picture)
        except ValueError as exc:
            raise ValueError(f"{name} ({language}): {exc}") from exc
        drawings[name] = picture.svg()
    if only in "wiring" or only.startswith("wiring"):
        drawings.update({n: s for n, s in wiring_diagrams(language).items() if only in n})
    end = ".svg" if language == "en" else f".{language}.svg"
    for name, svg in drawings.items():
        files[name + end] = svg
    return files


def main(argv=None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--only", default="", help="the diagrams with this text in their name")
    parser.add_argument("--check", action="store_true", help="write nothing; 1 if one is old")
    parser.add_argument("--languages", default=",".join(LANGUAGES))
    args = parser.parse_args(argv)
    old = []
    for language in args.languages.split(","):
        for name, svg in draw(language, args.only).items():
            path = IMAGES / name
            if path.is_file() and path.read_text(encoding="utf-8") == svg:
                continue
            old.append(name)
            if not args.check:
                path.write_text(svg, encoding="utf-8", newline="\n")
    print(f"{'Not up to date' if args.check else 'Written'}: {', '.join(old) or 'none'}")
    return 1 if args.check and old else 0


if __name__ == "__main__":
    sys.exit(main())
