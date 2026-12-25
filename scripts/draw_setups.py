#!/usr/bin/env python3
# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Draw the set-up pictures of the measurements: which instrument goes where.

They are the pictures of docs/wiring-images.md, that the program shows in the connection window
before a measurement and that the guides show too. Each is an SVG in the folder of its module, with
no words but short labels that are the same in every language (``P1``, ``CAL``, ``GND``...).

    python scripts/draw_setups.py                  # draw them all
    python scripts/draw_setups.py --only ripple    # those with this text in their name
    python scripts/draw_setups.py --check          # write nothing; 1 if one is not up to date

A drawing of your own is never overwritten, also if it was made by changing one of these: only the
files that are still as this script wrote them (their mark has a checksum), the placeholders and the
missing ones are written; not a missing one that has a picture of another format in its place.

The SVGs are shown by Qt, which knows a part of the format: no filters, no clips, no style sheets.
"""

import argparse
import hashlib
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULES = ROOT / "ola" / "modules"
MARK = "drawn by scripts/draw_setups.py"
PLACEHOLDER = "OLA-PLACEHOLDER"
OTHER_FORMATS = (".png", ".jpg", ".jpeg", ".webp")

INK, GREY, PALE, BODY, SHADE = "#1f2a33", "#7b8893", "#c5ced6", "#edf0f3", "#d3dae0"
SCREEN, GRID = "#10242f", "#2b4654"
YELLOW, CYAN, GOLD, GOLD_DARK = "#ffd34d", "#56d4f5", "#dcae45", "#8a671a"
RED, BLUE = "#cf3428", "#1f62b5"  # positive and negative (ground)
GREEN, GREEN_DARK, GREEN_PALE = "#4fae63", "#1f7a38", "#e8f6eb"  # the device under test
ORANGE = "#c25e00"  # the calibration plane and the warnings
FONT = "Helvetica, Arial, sans-serif"
SETUPS = {}


def setup(module, width=1600, height=760):
    """Register the drawing of a picture: the name of the function is the name of the file."""

    def add(function):
        SETUPS[function.__name__] = (module, width, height, function)
        return function

    return add


def number(value):
    """A coordinate as text, the same on every machine."""
    text = f"{value:.1f}"
    return "0" if text in ("0.0", "-0.0") else text.removesuffix(".0")


def checksum(text):
    """A short checksum of a file without its mark: a drawing changed by hand has another one."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def bezier(a, b, c, d, steps=40):
    """The points of a cubic curve."""
    points = []
    for k in range(steps + 1):
        t = k / steps
        weights = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3)
        points.append(tuple(sum(w * p[i] for w, p in zip(weights, (a, b, c, d))) for i in (0, 1)))
    return points


class Picture:
    """The marks of a drawing, in pixels."""

    def __init__(self, width, height):
        self.width, self.height, self.marks = width, height, []

    # ----- shapes
    def rect(self, x, y, w, h, fill="none", stroke=INK, sw=4.0, rx=0.0, dash=""):
        """A rectangle."""
        self.marks.append(
            f'<rect x="{number(x)}" y="{number(y)}" width="{number(w)}" height="{number(h)}" '
            f'rx="{number(rx)}" fill="{fill}"{self._stroke(stroke, sw, dash)}/>'
        )

    def circle(self, x, y, r, fill="none", stroke=INK, sw=4.0, dash=""):
        """A circle."""
        self.marks.append(
            f'<circle cx="{number(x)}" cy="{number(y)}" r="{number(r)}" '
            f'fill="{fill}"{self._stroke(stroke, sw, dash)}/>'
        )

    def line(self, points, stroke=INK, sw=4.0, fill="none", dash="", cap="round", close=False):
        """A line through the points."""
        path = "M" + " L".join(f"{number(x)},{number(y)}" for x, y in points)
        self.marks.append(
            f'<path d="{path}{" Z" if close else ""}" fill="{fill}" stroke-linecap="{cap}" '
            f'stroke-linejoin="round"{self._stroke(stroke, sw, dash)}/>'
        )

    def text(self, x, y, text, size=34, fill=INK, anchor="middle", bold=True):
        """A label; ``y`` is the middle of its letters."""
        self.marks.append(
            f'<text x="{number(x)}" y="{number(y + size * 0.36)}" font-size="{number(size)}" '
            f'font-weight="{"bold" if bold else "normal"}" text-anchor="{anchor}" '
            f'fill="{fill}">{text}</text>'
        )

    @staticmethod
    def _stroke(stroke, sw, dash):
        if stroke == "none":
            return ' stroke="none"'
        dashed = f' stroke-dasharray="{dash}"' if dash else ""
        return f' stroke="{stroke}" stroke-width="{number(sw)}"{dashed}'

    def svg(self):
        """The whole file."""
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
            f'viewBox="0 0 {self.width} {self.height}" font-family="{FONT}">\n'
        )
        body = (
            f'<rect width="{self.width}" height="{self.height}" fill="#ffffff"/>\n'
            + "\n".join(self.marks)
            + "\n</svg>\n"
        )
        return f"{head}<!-- {MARK}, checksum {checksum(head + body)} -->\n{body}"

    # ----- small parts
    def tag(self, x, y, text, colour=ORANGE, size=30):
        """A short label in a coloured box."""
        w = len(text) * size * 0.68 + 26
        self.rect(x - w / 2, y - size * 0.75, w, size * 1.5, colour, "none", rx=8)
        self.text(x, y, text, size, "#ffffff")

    def arrow(self, points, stroke=INK, sw=5.0, size=20.0, both=False, dash=""):
        """A line with a head at its end."""
        self.line(points, stroke, sw, dash=dash, cap="butt")
        ends = [(points[-2], points[-1])] + ([(points[1], points[0])] if both else [])
        for (x0, y0), (x1, y1) in ends:
            angle = math.atan2(y1 - y0, x1 - x0)
            corners = [(x1 + size * 0.35 * math.cos(angle), y1 + size * 0.35 * math.sin(angle))]
            for side in (-1, 1):
                turn = angle + side * 2.65
                corners.append((x1 + size * math.cos(turn), y1 + size * math.sin(turn)))
            self.line(corners, stroke, 2, stroke, close=True)

    def ground(self, x, y, colour=INK, size=1.0):
        """The symbol of the ground, hanging from the point."""
        self.line([(x, y), (x, y + 18 * size)], colour, 5)
        for k, half in enumerate((26, 17, 8)):
            level = y + (18 + 11 * k) * size
            self.line([(x - half * size, level), (x + half * size, level)], colour, 5)

    def cross(self, x, y, r, colour=RED):
        """A "not here" sign over something."""
        self.circle(x, y, r, "none", colour, 7)
        d = r * 0.707
        self.line([(x - d, y - d), (x + d, y + d)], colour, 7)

    # ----- cables
    def cable(self, points, width, edge, core, dash=""):
        """A cable drawn piece by piece, so that it passes over itself where it crosses."""
        if dash:
            self.line(points, edge, width, dash=dash, cap="butt")
            self.line(points, core, width - 8, dash=dash, cap="butt")
            return
        piece = 6
        for k in range(0, len(points) - 1, piece):
            part = points[k : k + piece + 1]
            self.line(part, edge, width, cap="butt")
            self.line(points[max(0, k - 1) : k + piece + 2], core, width - 8, cap="butt")

    def lead(self, points, dash=""):
        """A test lead: a black coaxial cable."""
        self.line(points, "#ffffff", 30, cap="butt")
        self.line(points, INK, 18, dash=dash, cap="butt")
        if not dash:
            self.line(points, GREY, 4, cap="butt")

    def plug(self, x, y, way="right", colour=GOLD, edge=GOLD_DARK):
        """The connector at the end of a cable: its face is at the point, looking that way."""
        dx, dy = {"right": (1, 0), "left": (-1, 0), "up": (0, -1), "down": (0, 1)}[way]

        def box(start, end, half, fill):
            xs = sorted((x - dx * start - dy * half, x - dx * end + dy * half))
            ys = sorted((y - dy * start - dx * half, y - dy * end + dx * half))
            self.rect(xs[0], ys[0], xs[1] - xs[0], ys[1] - ys[0], fill, edge, 4, 4)

        box(30, 58, 13, SHADE)
        box(0, 32, 21, colour)
        for along in (11, 21):
            px, py = x - dx * along, y - dy * along
            self.line([(px - dy * 21, py - dx * 21), (px + dy * 21, py + dx * 21)], edge, 3)

    def jack(self, x, y, way="right"):
        """The connector of a device, sticking out of its side: its face is at the point."""
        if way == "right":
            self.rect(x - 30, y - 15, 30, 30, GOLD, GOLD_DARK, 4, 3)
        else:
            self.rect(x, y - 15, 30, 30, GOLD, GOLD_DARK, 4, 3)

    def bnc(self, x, y, label="", used=True, label_at=(0, -44)):
        """A connector on the front of an instrument."""
        self.circle(x, y, 25, SHADE if used else PALE, INK if used else GREY, 4)
        self.circle(x, y, 13, GOLD if used else GREY, GOLD_DARK if used else GREY, 3)
        if label:
            self.text(x + label_at[0], y + label_at[1], label, 32, INK if used else GREY)

    def post(self, x, y, sign):
        """A terminal, red or blue, with its sign beside it."""
        colour = RED if sign == "+" else BLUE
        self.circle(x, y, 20, colour, INK, 4)
        self.circle(x, y, 7, "#ffffff", "none")

    def wire(self, points, colour, sw=12.0, dash="", over=False):
        """A wire; ``over``: it leaves a gap in the wires it passes over."""
        if over:
            self.line(points, "#ffffff", sw + 10, cap="butt")
        self.line(points, colour, sw, dash=dash, cap="butt" if dash else "round")

    # ----- instruments
    def case(self, x, y, w, h):
        """The front of an instrument, on its feet."""
        for foot in (x + 40, x + w - 90):
            self.rect(foot, y + h - 4, 50, 16, INK, INK, 2, 4)
        self.rect(x, y, w, h, BODY, INK, 5, 18)

    def screen(self, x, y, w, h, grid=True):
        """The screen of an instrument."""
        self.rect(x, y, w, h, SCREEN, INK, 4, 8)
        if grid:
            for k in range(1, 8):
                self.line([(x + w * k / 8, y + 6), (x + w * k / 8, y + h - 6)], GRID, 2)
            for k in range(1, 5):
                self.line([(x + 6, y + h * k / 5), (x + w - 6, y + h * k / 5)], GRID, 2)

    def trace(self, x, y, w, h, function, colour=YELLOW, sw=6.0):
        """A curve on a screen; the function goes from 0..1 to 0..1 (upwards)."""
        points = [(x + w * k / 90, y + h * (1 - function(k / 90))) for k in range(91)]
        self.line(points, colour, sw)

    def keys(self, x, y, columns, rows, step=36):
        """A keypad."""
        for row in range(rows):
            for column in range(columns):
                self.rect(
                    x + column * step, y + row * step, step - 12, step - 14, SHADE, GREY, 3, 4
                )

    def knob(self, x, y, r):
        """A knob."""
        self.circle(x, y, r, SHADE, INK, 4)
        self.line([(x, y - r * 0.35), (x, y - r * 0.8)], INK, 5)

    def vna(self, second=True):
        """The network analyzer, at the top in the middle; its ports are at (600, 292) and
        (1000, 292)."""
        self.case(480, 36, 640, 300)
        self.screen(508, 62, 350, 172)
        self.trace(518, 72, 330, 152, lambda t: 0.82 - 0.7 / (1 + math.exp(-22 * (t - 0.66))))
        self.trace(
            518, 72, 330, 152,
            lambda t: 0.16 + 0.1 * math.sin(26 * t) + 0.62 / (1 + math.exp(-22 * (t - 0.7))),
            CYAN, 4,
        )  # fmt: skip
        self.text(975, 86, "VNA", 40)
        self.knob(1060, 180, 32)
        self.keys(890, 128, 3, 3)
        self.bnc(600, 292, "P1", label_at=(-56, 0))
        self.bnc(1000, 292, "P2", used=second, label_at=(-56, 0))
        if not second:  # its cap
            self.circle(1000, 292, 18, GREY, INK, 4)

    def scope(self, x, y, channels, traces):
        """An oscilloscope of 520 x 330; returns the x of its four channels, at y + 290."""
        self.case(x, y, 520, 330)
        self.screen(x + 24, y + 24, 330, 206)
        for function, colour in traces:
            self.trace(x + 32, y + 32, 314, 190, function, colour)
        for row in range(3):
            self.knob(x + 400, y + 56 + 66 * row, 22)
            self.knob(x + 468, y + 56 + 66 * row, 22)
        places = [x + 70 + 125 * k for k in range(4)]
        for k, place in enumerate(places):
            name = f"CH{k + 1}"
            used = name in channels
            self.bnc(place, y + 292, used=used)
            self.text(place, y + 250, name, 28, INK if used else GREY)
        return places

    def supply(self, x, y, side="right", dashed=False):
        """A power supply of 300 x 230 with its terminals on a side: returns their x and y."""
        dash = "16 10" if dashed else ""
        if not dashed:
            for foot in (x + 30, x + 220):
                self.rect(foot, y + 226, 50, 16, INK, INK, 2, 4)
        self.rect(x, y, 300, 230, BODY if not dashed else "#ffffff", INK, 5, 18, dash)
        left = x + 24 if side == "right" else x + 104
        self.rect(left, y + 26, 172, 92, SCREEN, INK, 4, 8)
        self.text(left + 52, y + 72, "V", 48, YELLOW)
        self.text(left + 122, y + 72, "A", 48, CYAN)
        self.knob(left + 42, y + 172, 26)
        self.knob(left + 128, y + 172, 26)
        place = x + 252 if side == "right" else x + 48
        self.post(place, y + 66, "+")
        self.post(place, y + 166, "-")
        return place, y + 66, y + 166

    def load(self, x, y, pulse=False):
        """An electronic load of 330 x 260, terminals on the left: returns their x and y."""
        self.case(x, y, 330, 260)
        self.screen(x + 104, y + 26, 200, 104, grid=pulse)
        if pulse:
            self.trace(x + 114, y + 36, 180, 84, lambda t: 0.82 if 0.3 < t < 0.62 else 0.18)
        else:
            zigzag = [(-70, 0), (-46, 0)]
            zigzag += [(-38 + 15 * k, -16 if k % 2 == 0 else 16) for k in range(6)]
            zigzag += [(46, 0), (70, 0)]
            self.line([(x + 204 + a, y + 82 + b) for a, b in zigzag], YELLOW, 6)
            self.arrow([(x + 172, y + 116), (x + 232, y + 48)], CYAN, 5, 18)
        for k in range(5):  # the grille of the fan
            self.line([(x + 200 + 24 * k, y + 160), (x + 200 + 24 * k, y + 226)], GREY, 9)
        self.knob(x + 142, y + 192, 28)
        self.post(x + 48, y + 80, "+")
        self.post(x + 48, y + 180, "-")
        return x + 48, y + 80, y + 180

    def terminal_signs(self, x, plus, minus):
        """The signs of two terminals."""
        self.text(x, plus, "+", 46, RED)
        self.text(x, minus, "\u2212", 46, BLUE)

    # ----- devices under test
    def dut(self, x, y, w, h, double=True):
        """The frame of the device under test: double and green."""
        self.rect(x, y, w, h, GREEN_PALE, GREEN_DARK, 6, 14)
        if double:
            self.rect(x + 12, y + 12, w - 24, h - 24, "none", GREEN_DARK, 3, 8)

    def converter(self, x, y):
        """A converter of 340 x 290: returns the x of the input and output, the y of + and -."""
        self.dut(x, y, 340, 290)
        cx, cy = x + 170, y + 145
        self.rect(cx - 62, cy - 62, 124, 124, "#ffffff", GREEN_DARK, 5)
        self.line([(cx - 62, cy + 62), (cx + 62, cy - 62)], GREEN_DARK, 5)
        for px, py in ((cx - 30, cy - 32), (cx + 30, cy + 26)):  # direct current, in and out
            self.line([(px - 20, py), (px + 20, py)], INK, 5)
            self.line([(px - 20, py + 12), (px + 20, py + 12)], INK, 5, dash="10 5", cap="butt")
        plus, minus = y + 95, y + 195
        for px in (x, x + 340):
            self.post(px, plus, "+")
            self.post(px, minus, "-")
        return x, x + 340, plus, minus

    def coil(self, x0, x1, y, turns=3, height=70):
        """The cable under test: green, with some turns."""
        start, end, steps = x0 + 50, x1 - 50, 60 * turns
        points = [(x0, y), (x0 + 25, y)]
        for k in range(steps + 1):
            angle = 2 * math.pi * turns * k / steps
            points.append(
                (
                    start + (end - start) * k / steps + 84 * math.sin(angle),
                    y - height * (1 - math.cos(angle)),
                )
            )
        points += [(x1 - 25, y), (x1, y)]
        self.cable(points, 26, GREEN_DARK, GREEN)

    def wavy(self, x0, x1, y, waves=2.0, height=42, dash="", colours=(INK, PALE)):
        """A cable that was measured before: long and wavy."""
        points = []
        for k in range(121):
            t = k / 120
            rise = min(1.0, t / 0.2, (1 - t) / 0.2)
            envelope = rise * rise * (3 - 2 * rise)
            points.append(
                (x0 + (x1 - x0) * t, y - height * envelope * math.sin(2 * math.pi * waves * t))
            )
        self.cable(points, 24, *colours, dash)

    def calibration(self, x, y, half=102, text_up=True):
        """The calibration plane."""
        self.line([(x, y - half), (x, y + half)], ORANGE, 6, dash="16 10", cap="butt")
        self.tag(x, y - half - 18 if text_up else y + half + 18, "CAL")

    def panel_plug(self, x, y):
        """The connector of a cable on the front of an instrument: the cable hangs from it."""
        self.rect(x - 13, y + 18, 26, 48, SHADE, GOLD_DARK, 4, 4)
        self.rect(x - 22, y - 20, 44, 42, GOLD, GOLD_DARK, 4, 5)
        for along in (-7, 7):
            self.line([(x + along, y - 18), (x + along, y + 20)], GOLD_DARK, 3)

    def left_lead(self, x, y):
        """The test lead of port 1, up to a point from the left."""
        bend = min(x - 230, 330)
        points = bezier((600, 354), (600, 460), (bend, 350), (bend, y - 84))
        points += bezier((bend, y - 84), (bend, y - 10), (x - 170, y), (x - 40, y))[1:]
        self.lead(points)
        self.panel_plug(600, 292)
        self.plug(x, y, "right")

    def right_lead(self, x, y, dash=""):
        """The test lead of port 2, up to a point from the right."""
        bend = max(x + 230, 1270)
        points = bezier((1000, 354), (1000, 460), (bend, 350), (bend, y - 84))
        points += bezier((bend, y - 84), (bend, y - 10), (x + 170, y), (x + 40, y))[1:]
        self.lead(points, dash)
        self.panel_plug(1000, 292)
        self.plug(x, y, "left")

    def two_port(self, y=570, w=320, h=190):
        """A device with two connectors, between the leads: returns its left, top and middle."""
        x = 800 - w / 2
        self.vna()
        self.left_lead(x - 30, y)
        self.right_lead(x + w + 30, y)
        self.jack(x - 30, y, "left")
        self.jack(x + w + 30, y, "right")
        self.dut(x, y - h / 2, w, h)
        self.calibration(x - 30, y)
        self.calibration(x + w + 30, y)
        return x, y - h / 2, x + w / 2

    def in_out(self, x, y, w, h):
        """The names of the two sides of a device."""
        self.text(x + 24, y + 36, "IN", 32, GREEN_DARK, "start")
        self.text(x + w - 24, y + 36, "OUT", 32, GREEN_DARK, "end")

    def filter_symbol(self, x, y, w=150):
        """A filter of any type: three waves."""
        for level in (-34, 0, 34):
            wave = [
                (x - w / 2 + w * k / 40, y + level - 14 * math.sin(2 * math.pi * k / 40))
                for k in range(41)
            ]
            self.line(wave, INK, 7)

    def attenuator_symbol(self, x, y, size=1.0):
        """An attenuator: resistors in a pi, and dB."""
        s = size
        self.line([(x - 105 * s, y - 24 * s), (x + 105 * s, y - 24 * s)], INK, 5)
        self.rect(x - 34 * s, y - 37 * s, 68 * s, 26 * s, "#ffffff", INK, 5)
        for side in (-1, 1):
            px = x + side * 66 * s
            self.line([(px, y - 24 * s), (px, y + 56 * s)], INK, 5)
            self.rect(px - 12 * s, y - 10 * s, 24 * s, 50 * s, "#ffffff", INK, 5)
            self.line([(px - 18 * s, y + 56 * s), (px + 18 * s, y + 56 * s)], INK, 5)
        self.text(x, y + 26 * s, "dB", 36 * s)

    def antenna(self, x, y):
        """A vertical antenna on its mast, with its connector to the left at the point."""
        top = y - 130
        self.line([(x, 745), (x, y - 20)], GREY, 14)
        self.line([(x - 70, 750), (x + 70, 750)], INK, 10)
        for dx in (-92, 92):
            self.line([(x, y - 34), (x + dx, y + 34)], GREEN_DARK, 8)
        self.line([(x, y - 34), (x - 40, y + 52)], GREEN_DARK, 6)
        self.line([(x, y - 34), (x + 40, y + 52)], GREEN_DARK, 6)
        self.line([(x, y - 34), (x, top - 90)], GREEN_DARK, 20)
        self.line([(x, y - 34), (x, top - 90)], GREEN, 10)
        self.circle(x, top - 96, 10, GREEN, GREEN_DARK, 5)
        for side in (-1, 1):
            for r in (54, 86):
                arc = [
                    (x + side * r * math.cos(a / 10), top - 60 + r * math.sin(a / 10))
                    for a in range(-7, 8)
                ]
                self.line(arc, CYAN, 6)

    def keep_clear(self, x, y):
        """No people and no metal around an antenna: two signs."""
        self.circle(x, y - 24, 13, INK, "none")
        self.line([(x, y - 2), (x, y + 24)], INK, 22)
        self.cross(x, y, 52)
        y += 128
        for k in range(3):
            self.rect(x - 28, y - 25 + 18 * k, 56, 13, GREY, INK, 3)
        self.cross(x, y, 52)

    def probe(self, x, y, size=1.0):
        """An oscilloscope probe seen from the side, its tip down at the point. Returns where its
        cable starts."""
        s = size
        self.line([(x, y), (x, y - 34 * s)], GREY, 7 * s)
        body = [(-9, -30), (9, -30), (15, -80), (19, -190), (-19, -190), (-15, -80)]
        self.line([(x + a * s, y + b * s) for a, b in body], INK, 4, "#46545f", close=True)
        self.rect(x - 13 * s, y - 62 * s, 26 * s, 22 * s, PALE, INK, 3)
        return x, y - 188 * s

    def pcb(self, x, y, w, h):
        """A small board."""
        self.rect(x, y, w, h, "#dfe9e2", GREY, 4, 10)


# ----- network analyzer --------------------------------------------------------------------------
ROW = 570  # the height of the devices in the pictures with the network analyzer


@setup("cable")
def cable_transmission(p):
    """The cable under test between the two ports."""
    p.vna()
    p.left_lead(430, ROW)
    p.right_lead(1170, ROW)
    p.coil(482, 1118, ROW)
    p.plug(430, ROW, "left", GREEN, GREEN_DARK)
    p.plug(1170, ROW, "right", GREEN, GREEN_DARK)
    p.calibration(430, ROW)
    p.calibration(1170, ROW)
    p.text(500, ROW + 62, "A", 46, GREEN_DARK)
    p.text(1100, ROW + 62, "B", 46, GREEN_DARK)


def _reflection(p):
    p.vna(second=False)
    p.left_lead(430, ROW)
    p.coil(482, 1118, ROW)
    p.plug(430, ROW, "left", GREEN, GREEN_DARK)
    p.calibration(430, ROW)
    p.text(500, ROW + 62, "A", 46, GREEN_DARK)
    p.text(1100, ROW + 62, "B", 46, GREEN_DARK)
    p.plug(1170, ROW, "right", GREEN, GREEN_DARK)


@setup("cable")
def cable_reflection_open(p):
    """Only port 1; nothing on the far end of the cable."""
    _reflection(p)
    _open_end(p, 1170, ROW)
    p.text(1261, ROW + 72, "OPEN", 42, ORANGE)


@setup("cable")
def cable_reflection_short(p):
    """Only port 1; a short on the far end of the cable."""
    _reflection(p)
    _short_end(p, 1170, ROW)
    p.text(1240, ROW + 72, "SHORT", 42, ORANGE)


def _open_end(p, x, y):
    """Nothing there: an empty place."""
    p.rect(x + 26, y - 34, 130, 68, "none", GREY, 5, 12, "14 10")
    p.line([(x + 50, y), (x + 78, y - 0.1)], GREY, 6)
    p.circle(x + 84, y, 8, "#ffffff", GREY, 5)
    p.circle(x + 126, y, 8, "#ffffff", GREY, 5)


def _short_end(p, x, y):
    """A cap that joins the two contacts."""
    p.rect(x + 4, y - 26, 92, 52, GOLD, GOLD_DARK, 5, 8)
    p.line([(x + 18, y - 12), (x + 66, y - 12), (x + 66, y + 12), (x + 18, y + 12)], INK, 7)


def _device(p, x, y):
    """A device with one connector, of any kind."""
    p.jack(x, y, "left")
    p.dut(x + 30, y - 110, 280, 220)
    p.text(x + 170, y, "DUT", 58, GREEN_DARK)


@setup("return_loss")
def return_loss(p):
    """A device on port 1."""
    p.vna(second=False)
    p.left_lead(700, ROW)
    _device(p, 700, ROW)
    p.calibration(700, ROW, 132)


def _measured_cable(p, x0, x1):
    """The cable that was measured before, after the calibration plane."""
    p.vna(second=False)
    p.left_lead(x0, ROW)
    p.wavy(x0 + 56, x1 - 56, ROW)
    p.plug(x0, ROW, "left")
    p.plug(x1, ROW, "right")
    p.calibration(x0, ROW)
    p.text(x0 + 74, ROW + 62, "A", 46)
    p.text(x1 - 70, ROW + 62, "B", 46)


@setup("return_loss")
def return_loss_with_cable(p):
    """The device at the end of a measured cable."""
    _measured_cable(p, 400, 980)
    _device(p, 980, ROW)


@setup("antenna", height=800)
def antenna(p):
    """An antenna on port 1, far from everything."""
    p.vna(second=False)
    p.left_lead(1160, ROW)
    p.antenna(1270, ROW)
    p.line([(1160, ROW), (1262, ROW)], GOLD_DARK, 30, cap="butt")
    p.line([(1160, ROW), (1262, ROW)], GOLD, 22, cap="butt")
    p.calibration(1160, ROW, text_up=False)
    p.keep_clear(1500, 330)


@setup("antenna", height=800)
def antenna_with_cable(p):
    """An antenna at the end of a measured cable."""
    _measured_cable(p, 400, 1160)
    p.antenna(1270, ROW)
    p.line([(1160, ROW), (1262, ROW)], GOLD_DARK, 30, cap="butt")
    p.line([(1160, ROW), (1262, ROW)], GOLD, 22, cap="butt")
    p.keep_clear(1500, 330)


@setup("filter")
def filter(p):  # pylint: disable=redefined-builtin
    """A filter between the ports."""
    x, y, middle = p.two_port()
    p.filter_symbol(middle, ROW + 14)
    p.in_out(x, y, 320, 190)


@setup("attenuator")
def attenuator(p):
    """An attenuator between the ports."""
    x, y, middle = p.two_port()
    p.attenuator_symbol(middle, ROW + 12)
    p.in_out(x, y, 320, 190)


FIXTURES = {"_with_fixtures": (True, True), "_with_fixture_port1": (True, False),
            "_with_fixture_port2": (False, True)}  # fmt: skip


def _fixtures(p, left, right, first, second, device=True):
    """The leads and the calibration planes of the two ports of a device with its connectors at
    ``left`` and ``right``, and the fixtures (measured before: grey and wavy) after the planes: on
    port 1 if ``first``, on port 2 if ``second`` (None: port 2 is not used). ``device``: it has
    connectors of its own, on its sides."""
    p.vna(second=second is not None)
    a, b = (330 if first else left), (1270 if second else right)
    p.left_lead(a, ROW)
    if first:
        p.wavy(a + 56, left - 56, ROW, 1.0, 40)
    if second is not None:
        p.right_lead(b, ROW)
        if second:
            p.wavy(right + 56, b - 56, ROW, 1.0, 40)
    if device:
        p.jack(left, ROW, "left")
        p.jack(right, ROW, "right")
    if first:
        p.plug(a, ROW, "left")
        p.plug(left, ROW, "right")
    if second:
        p.plug(right, ROW, "left")
        p.plug(b, ROW, "right")
    p.calibration(a, ROW)
    if second is not None:
        p.calibration(b, ROW)


def _for_each_port(module, name, height, drawing):
    """Register the three pictures of a device with fixtures: on both ports, and on one."""
    for ending, (first, second) in FIXTURES.items():

        def function(p, first=first, second=second):
            drawing(p, first, second)

        function.__name__ = name + ending
        setup(module, height=height)(function)


def _filter_with_fixtures(p, first, second):
    _fixtures(p, 630, 970, first, second)
    p.dut(660, ROW - 95, 280, 190)
    p.filter_symbol(800, ROW + 14)
    p.in_out(660, ROW - 95, 280, 190)


def _attenuator_with_fixtures(p, first, second):
    _fixtures(p, 630, 970, first, second)
    p.dut(660, ROW - 95, 280, 190)
    p.attenuator_symbol(800, ROW + 12, 0.95)
    p.in_out(660, ROW - 95, 280, 190)


def _amplifier_with_fixtures(p, first, second):
    _fixtures(p, 640, 960, first, second)
    _amplifier(p, 670)
    _warning(p, 1190, 270, "P2 MAX")


def _cable_with_fixtures(p, first, second):
    left, right = (630 if first else 430), (970 if second else 1170)
    _fixtures(p, left, right, first, second, device=False)
    p.coil(left + 52, right - 52, ROW, turns=2 if first and second else 3)
    p.plug(left, ROW, "left", GREEN, GREEN_DARK)
    p.plug(right, ROW, "right", GREEN, GREEN_DARK)
    p.text(left + 70, ROW + 62, "A", 46, GREEN_DARK)
    p.text(right - 70, ROW + 62, "B", 46, GREEN_DARK)


_for_each_port("filter", "filter", 760, _filter_with_fixtures)
_for_each_port("attenuator", "attenuator", 760, _attenuator_with_fixtures)
_for_each_port("amplifier", "amplifier", 960, _amplifier_with_fixtures)
_for_each_port("cable", "cable_transmission", 760, _cable_with_fixtures)


def _reflection_with_fixture(p):
    _fixtures(p, 630, 1170, True, None, device=False)
    p.coil(682, 1118, ROW)
    p.plug(630, ROW, "left", GREEN, GREEN_DARK)
    p.plug(1170, ROW, "right", GREEN, GREEN_DARK)
    p.text(700, ROW + 62, "A", 46, GREEN_DARK)
    p.text(1100, ROW + 62, "B", 46, GREEN_DARK)


@setup("cable")
def cable_reflection_open_with_fixture(p):
    """Only port 1, with a fixture before the cable; nothing on the far end."""
    _reflection_with_fixture(p)
    _open_end(p, 1170, ROW)
    p.text(1261, ROW + 72, "OPEN", 42, ORANGE)


@setup("cable")
def cable_reflection_short_with_fixture(p):
    """Only port 1, with a fixture before the cable; a short on the far end."""
    _reflection_with_fixture(p)
    _short_end(p, 1170, ROW)
    p.text(1240, ROW + 72, "SHORT", 42, ORANGE)


def _amplifier(p, x):
    """The amplifier (260 x 200) and its supply."""
    y = ROW
    p.jack(x - 30, y, "left")
    p.jack(x + 290, y, "right")
    place, plus, minus = p.supply(90, 700)
    p.wire([(place, plus), (x + 90, plus), (x + 90, y + 98)], RED)
    p.wire([(place, minus), (x + 170, minus), (x + 170, y + 98)], BLUE)
    p.post(place, plus, "+")
    p.post(place, minus, "-")
    p.terminal_signs(place + 82, plus - 36, minus - 34)
    p.dut(x, y - 100, 260, 200)
    p.line([(x + 76, y - 58), (x + 76, y + 58), (x + 188, y)], GREEN_DARK, 6, "#ffffff", close=True)
    p.in_out(x, y - 100, 260, 200)


def _warning(p, x, y, text):
    """A triangle and what not to exceed."""
    corners = [(x, y - 36), (x + 42, y + 34), (x - 42, y + 34)]
    p.line(corners, ORANGE, 7, "#fff1dc", close=True)
    p.text(x, y + 10, "!", 44, ORANGE)
    p.text(x + 62, y + 4, text, 32, ORANGE, "start")


@setup("amplifier", height=960)
def amplifier(p):
    """An amplifier between the ports, with its supply."""
    p.vna()
    p.left_lead(640, ROW)
    p.right_lead(960, ROW)
    _amplifier(p, 670)
    p.calibration(640, ROW)
    p.calibration(960, ROW)
    _warning(p, 1190, 270, "P2 MAX")


@setup("amplifier", height=960)
def amplifier_with_attenuator(p):
    """An attenuator before the amplifier, inside the calibration."""
    p.vna()
    p.left_lead(330, ROW)
    p.right_lead(1130, ROW)
    p.jack(330, ROW, "left")
    p.jack(650, ROW, "right")
    p.rect(360, ROW - 74, 260, 148, "#ffffff", INK, 5, 10)
    p.attenuator_symbol(490, ROW - 10, 0.9)
    p.line([(700, ROW), (760, ROW)], INK, 18, cap="butt")
    p.plug(650, ROW, "left")
    p.plug(810, ROW, "right")
    _amplifier(p, 840)
    p.calibration(810, ROW)
    p.calibration(1130, ROW)
    _warning(p, 1190, 270, "P2 MAX")


@setup("tdr", height=800)
def tdr(p):
    """A line with a fault; its end can be open, shorted or on a device."""
    p.vna(second=False)
    p.left_lead(330, ROW)
    p.wavy(386, 1130, ROW, 3.0, 40, colours=(GREEN_DARK, GREEN))
    p.plug(330, ROW, "left", GREEN, GREEN_DARK)
    p.calibration(330, ROW, 100)
    burst = []
    for k in range(20):
        r = 46 if k % 2 == 0 else 22
        angle = math.pi * k / 10
        burst.append((820 + r * math.cos(angle), ROW + r * math.sin(angle)))
    p.line(burst, RED, 5, "#ffe3df", close=True)
    p.text(820, ROW, "?", 38, RED)
    p.line([(820, ROW + 56), (820, 730)], RED, 4, dash="10 8", cap="butt")
    p.line([(330, ROW + 100), (330, 730)], ORANGE, 4, dash="10 8", cap="butt")
    p.arrow([(338, 712), (812, 712)], INK, 6, 22, both=True)
    p.rect(545, 684, 60, 56, "#ffffff", "none")
    p.text(575, 710, "d", 50)
    for y in (430, ROW, 710):
        p.line(
            bezier((1130, ROW), (1200, ROW), (1180, y), (1236, y)), GREY, 6, dash="10 8", cap="butt"
        )
        p.plug(1290, y, "right", GREEN, GREEN_DARK)
    p.circle(1130, ROW, 14, GREEN, GREEN_DARK, 5)
    _open_end(p, 1290, 430)
    _short_end(p, 1290, ROW)
    p.jack(1290, 710, "left")
    p.rect(1320, 668, 120, 84, "#ffffff", INK, 5, 10)
    p.text(1380, 710, "Z", 46)
    p.text(1464, 430, "OPEN", 30, ORANGE, "start")
    p.text(1406, ROW, "SHORT", 30, ORANGE, "start")


@setup("sparameters")
def sparameters(p):
    """Any device; port 2 only for the parameters that need it."""
    p.vna()
    p.left_lead(610, ROW)
    p.right_lead(990, ROW, "18 9")
    p.jack(610, ROW, "left")
    p.jack(990, ROW, "right")
    p.dut(640, ROW - 95, 320, 190)
    p.text(800, ROW, "DUT", 58, GREEN_DARK)
    p.text(684, ROW, "1", 38, GREEN_DARK)
    p.text(916, ROW, "2", 38, GREEN_DARK)
    p.calibration(610, ROW)
    p.calibration(990, ROW)
    p.text(262, ROW - 14, "S11", 36, GREY)
    for k, name in enumerate(("S21", "S12", "S22")):
        p.text(1340, ROW - 60 + 46 * k, name, 36, GREY)


def _board(p, second=True):
    """A small board with a connector on each side, for a component."""
    p.vna(second=second)
    p.left_lead(530, ROW)
    if second:
        p.right_lead(1070, ROW)
        p.jack(1070, ROW, "right")
    p.jack(530, ROW, "left")
    p.pcb(560, ROW - 90, 480, 270)


def _at_the_pads(p, *places):
    """The calibration planes at the pads of the component: the tracks of the board are inside the
    calibration, or they would be measured with it."""
    for x in places:
        p.calibration(x, ROW, 106)


def _at_the_line(p, x):
    """The calibration plane at the point of the line where the component goes to ground."""
    p.line([(x, ROW - 106), (x, ROW + 8)], ORANGE, 6, dash="16 10", cap="butt")
    p.tag(x, ROW - 124, "CAL")


def _part(p, x, y, text="Z", upright=False):
    """The component under test."""
    w, h = (76, 104) if upright else (130, 76)
    p.rect(x - w / 2, y - h / 2, w, h, GREEN_PALE, GREEN_DARK, 6, 6)
    p.rect(x - w / 2 + 9, y - h / 2 + 9, w - 18, h - 18, "none", GREEN_DARK, 3, 3)
    p.text(x, y, text, 42, GREEN_DARK)


@setup("component", height=800)
def component_series(p):
    """The component in series between the ports."""
    _board(p)
    p.line([(562, ROW), (1038, ROW)], GOLD_DARK, 16, cap="butt")
    _part(p, 800, ROW)
    _at_the_pads(p, 728, 872)


@setup("component", height=800)
def component_shunt(p):
    """The component from a line between the ports to ground."""
    _board(p)
    p.line([(562, ROW), (1038, ROW)], GOLD_DARK, 16, cap="butt")
    p.line([(800, ROW), (800, ROW + 84)], GOLD_DARK, 14, cap="butt")
    _part(p, 800, ROW + 62, upright=True)
    p.ground(800, ROW + 116)
    _at_the_line(p, 800)


@setup("component", height=800)
def component_reflection(p):
    """The component from port 1 to ground."""
    _board(p, second=False)
    p.line([(562, ROW), (800, ROW), (800, ROW + 40)], GOLD_DARK, 16, cap="butt")
    _part(p, 800, ROW + 62, upright=True)
    p.ground(800, ROW + 116)
    _at_the_line(p, 800)


@setup("crystal", height=800)
def crystal(p):
    """A crystal in series between the ports."""
    _board(p)
    p.line([(562, ROW), (738, ROW)], GOLD_DARK, 16, cap="butt")
    p.line([(862, ROW), (1038, ROW)], GOLD_DARK, 16, cap="butt")
    p.rect(730, ROW - 62, 140, 124, GREEN_PALE, GREEN_DARK, 6, 30)
    p.rect(740, ROW - 52, 120, 104, "none", GREEN_DARK, 3, 22)
    p.rect(786, ROW - 34, 28, 68, "#ffffff", INK, 5)
    for side in (-1, 1):
        p.line([(800 + side * 26, ROW - 28), (800 + side * 26, ROW + 28)], INK, 6)
        p.line([(800 + side * 26, ROW), (800 + side * 58, ROW)], INK, 6)
    _at_the_pads(p, 722, 878)


# ----- power -------------------------------------------------------------------------------------
def _power_row(p, y, shunt=0.0):
    """The supply, the converter and the wires between them: returns the points of the converter.
    ``y`` is the top of the converter."""
    left, right, plus, minus = p.converter(700, y)
    place, up, down = p.supply(50, plus - 66)
    p.wire([(place, up), (left, plus)], RED)
    p.wire([(place, down), (left, minus)], BLUE)
    p.post(place, up, "+")
    p.post(place, down, "-")
    p.post(left, plus, "+")
    p.post(left, minus, "-")
    p.terminal_signs(place + 82, up - 36, down - 34)
    if shunt:
        p.rect(shunt - 60, plus - 22, 120, 44, GOLD, GOLD_DARK, 5, 6)
        p.text(shunt, plus - 56, "SHUNT", 30, GOLD_DARK)
    return left, right, plus, minus


def _thick(p, right, plus, minus, x, up, down):
    """The short thick cables of a load."""
    p.wire([(right, plus), (x, up)], RED, 20)
    p.wire([(right, minus), (x, down)], BLUE, 20)
    for px, a, b in ((right, plus, minus), (x, up, down)):
        p.post(px, a, "+")
        p.post(px, b, "-")


def _logger(p, x, y, names):
    """A data logger with a pair of terminals for each name: returns the x of the pairs. The second
    wire of IIN is black: it is on the positive too, after the shunt, and not on the ground."""
    w = 190 * len(names) + 210
    p.case(x, y, w, 170)
    p.screen(x + 24, y + 28, 150, 104, grid=False)
    for k in range(3):
        p.line([(x + 44, y + 54 + 26 * k), (x + 100 + 18 * k, y + 54 + 26 * k)], YELLOW, 6)
    places = []
    for k, name in enumerate(names):
        cx = x + 290 + 190 * k
        p.rect(cx - 80, y + 18, 160, 134, SHADE, GREY, 3, 6)
        for side, sign in ((-24, "+"), (24, "-")):
            low = INK if name == "IIN" else BLUE
            p.circle(cx + side, y + 48, 12, RED if sign == "+" else low, INK, 3)
        p.text(cx, y + 106, name, 34)
        places.append(cx)
    return places


def _pair(p, places, start, dash="", level=0.0, low=BLUE):
    """The two thin wires of a reading, from the terminals (red, ``low``) up to two points."""
    for (tx, ty), (px, py), colour, step in zip(places, start, (RED, low), (0, 22)):
        turn = level + step
        route = [(tx, ty), (tx, turn), (px, turn), (px, py)] if tx != px else [(tx, ty), (px, py)]
        p.wire(route, colour, 5, dash, over=True)
        p.circle(px, py, 9, colour, INK, 3)
        p.circle(tx, ty, 12, colour, INK, 3)


def _efficiency(p, connect_load):
    """Supply, shunt, converter and data logger; ``connect_load`` draws the load, given the
    terminals of the output."""
    p.supply(720, 24, dashed=True)
    aux, up, down = 720 + 252, 24 + 66, 24 + 166
    p.text(660, 130, "AUX", 34, GREY)
    left, right, plus, minus = _power_row(p, 320, shunt=470)
    p.wire([(aux, up), (1110, up), (1110, 292), (900, 292), (900, 326)], RED, 6, "14 8")
    p.wire([(aux, down), (1080, down), (1080, 266), (850, 266), (850, 326)], BLUE, 6, "14 8")
    p.post(aux, up, "+")
    p.post(aux, down, "-")
    p.text(left - 18, plus - 56, "VIN", 34, RED, "end")
    p.text(left - 117, minus + 40, "GND", 30, BLUE)
    p.text(right + 26, plus - 48, "VOUT", 34, RED, "start")
    p.text(right + 90, minus + 46, "GND", 30, BLUE, "start")
    connect_load(right, plus, minus)
    places = _logger(p, 330, 760, ["IIN", "VIN", "VOUT"])
    ends = [(place + side, 808) for place in places for side in (-24, 24)]
    _pair(p, ends[0:2], [(410, plus), (530, plus)], level=660, low=INK)
    _pair(p, ends[2:4], [(left - 64, plus), (left - 38, minus)], level=660)
    _pair(p, ends[4:6], [(right + 44, plus), (right + 70, minus)], level=660)
    for side in (left, right):
        p.post(side, plus, "+")
        p.post(side, minus, "-")


@setup("efficiency", height=960)
def efficiency(p):
    """An efficiency measurement with an electronic load."""

    def connect_load(right, plus, minus):
        x, up, down = p.load(1230, plus - 80)
        _thick(p, right, plus, minus, x, up, down)

    _efficiency(p, connect_load)


@setup("resistive_efficiency", height=960)
def resistive_efficiency(p):
    """An efficiency measurement with a kit of resistors: one at a time."""

    def connect_load(right, plus, minus):
        middle = (plus + minus) / 2
        p.wire([(right, plus), (1290, plus)], RED, 20)
        p.wire([(right, minus), (1290, minus)], BLUE, 20)
        _resistor(p, 1290, middle, 1)
        for k in (2, 3):
            _resistor(p, 1290 + 105 * (k - 1), middle, k, spare=True)
        curve = [(1395, plus - 46), (1385, plus - 120), (1310, plus - 120), (1296, plus - 56)]
        p.arrow(bezier(*curve), ORANGE, 7, 24)

    _efficiency(p, connect_load)


def _resistor(p, x, y, index, spare=False):
    """A power resistor of the kit, upright; the spare ones wait."""
    edge = GREY if spare else INK
    p.line([(x, y - 62), (x, y - 44)], edge, 12)
    p.line([(x, y + 44), (x, y + 62)], edge, 12)
    p.rect(x - 32, y - 48, 64, 96, BODY if spare else GOLD, edge, 5, 6, "12 8" if spare else "")
    p.text(x, y, f"R{index}", 32, edge)


@setup("regulation", height=900)
def regulation(p):
    """A converter between a supply and a load, its output read at its own terminals."""
    left, right, plus, minus = _power_row(p, 110)
    x, up, down = p.load(1230, plus - 80)
    p.text(left - 18, plus - 50, "VIN", 34, RED, "end")
    p.text(left - 117, minus + 40, "GND", 30, BLUE)
    p.text(right + 26, plus - 50, "VOUT", 34, RED, "start")
    p.text(right + 90, minus + 46, "GND", 30, BLUE, "start")
    _thick(p, right, plus, minus, x, up, down)
    p.case(640, 610, 460, 220)
    p.screen(668, 640, 220, 104, grid=False)
    p.text(778, 692, "V", 60, YELLOW)
    p.knob(778, 786, 24)
    for k, name in enumerate(("VIN", "VOUT")):
        p.text(944 + 100 * k, 790, name, 30, GREY if k == 0 else INK)
    _pair(p, [(1030, 670), (1064, 730)], [(right + 44, plus), (right + 78, minus)], level=490)
    _pair(p, [(930, 670), (962, 730)], [(left - 64, plus), (left - 38, minus)], "12 8", level=540)


@setup("pulse_load", height=570)
def pulse_load(p):
    """An electronic load on the output of a circuit."""
    p.dut(130, 170, 420, 320)
    p.text(330, 330, "DUT", 64, GREEN_DARK)
    x, up, down = p.load(1140, 200, pulse=True)
    _thick(p, 550, up, down, x, up, down)
    p.text(586, up - 48, "VOUT", 34, RED, "start")
    p.text(586, down + 52, "GND", 34, BLUE, "start")
    p.text(772, 130, "I", 44)
    p.trace(800, 90, 240, 80, lambda t: 0.95 if 0.35 < t < 0.65 else 0.05, INK, 6)
    p.arrow([(850, up - 40), (980, up - 40)], INK, 6, 22)


# ----- oscilloscope ------------------------------------------------------------------------------
def _ripple_wave(t):
    """The ripple of a converter: a slow triangle."""
    phase = (t * 4) % 1
    return 0.3 + 0.4 * (phase / 0.4 if phase < 0.4 else (1 - phase) / 0.6)


def _capacitor(p, x, y, size=1.0):
    """The output capacitor: a chip between the two pads of the output, - and +. Returns their
    places."""
    s = size
    for side, colour in ((-1, BLUE), (1, RED)):
        p.rect(x + side * 62 * s - 34 * s, y - 14 * s, 68 * s, 40 * s, colour, INK, 4)
    p.rect(x - 58 * s, y - 34 * s, 116 * s, 48 * s, "#c9a77c", INK, 4, 4)
    for side in (-1, 1):
        p.rect(x + side * 47 * s - 13 * s, y - 34 * s, 26 * s, 48 * s, PALE, INK, 4, 3)
    return x - 78 * s, x + 78 * s, y - 14 * s


def _spring(p, tip, ground, y, size):
    """The ground spring of a probe, from the ring over its tip to the ground beside it."""
    s = size
    turns = [(tip - 12 * s, y - 51 * s)]
    turns += [(tip - (14 + 0.9 * k) * s, y - (52 - 9 * math.sin(k * 0.8)) * s) for k in range(40)]
    p.line([*turns, (ground + 20 * s, y - 54 * s), (ground, y)], BLUE, 6 * s)


def _ripple(p):
    """The supply under test, the probe on its output capacitor, the oscilloscope and a zoom.
    Returns the terminals of the output."""
    places = p.scope(980, 40, ("CH1",), [(_ripple_wave, YELLOW)])
    p.tag(1250, 100, "20 MHz", ORANGE, 28)
    p.dut(110, 560, 620, 290)
    p.rect(160, 650, 110, 110, INK, INK, 4, 6)
    for k in range(4):
        for px in (150, 270):
            p.rect(px, 662 + 24 * k, 10, 12, GREY, INK, 2)
    p.rect(320, 650, 110, 110, SHADE, INK, 4, 20)
    p.circle(375, 705, 38, "none", GOLD_DARK, 9)
    p.wire([(600, 660), (730, 660)], RED, 10)
    p.line([(498, 660), (498, 760), (730, 760)], BLUE, 10)
    p.post(730, 660, "+")
    p.post(730, 760, "-")
    p.terminal_signs(782, 618, 806)
    ground, tip, pad = _capacitor(p, 556, 662, 0.8)
    x, y = p.probe(tip, pad, size=0.8)
    _spring(p, tip, ground, pad, 0.8)
    p.lead(bezier((places[0], 392), (places[0], 520), (x, 330), (x, y)))
    p.panel_plug(places[0], 332)
    # the zoom
    p.circle(556, 630, 92, "none", ORANGE, 5)
    p.line([(516, 547), (420, 366)], ORANGE, 4, dash="12 8", cap="butt")
    p.line([(466, 612), (120, 372)], ORANGE, 4, dash="12 8", cap="butt")
    p.circle(270, 230, 206, "#ffffff", ORANGE, 7)
    ground, tip, pad = _capacitor(p, 270, 330, 1.5)
    p.probe(tip, pad, size=1.3)
    _spring(p, tip, ground, pad, 1.3)
    return 730, 660, 760


@setup("ripple", height=900)
def ripple(p):
    """The probe on the output capacitor of a supply."""
    _ripple(p)


@setup("ripple", height=900)
def ripple_with_load(p):
    """The same with the electronic load on the output."""
    right, plus, minus = _ripple(p)
    x, up, down = p.load(1130, 580)
    _thick(p, right, plus, minus, x, up, down)


def _generator(p):
    """A function generator; its output is at (420, 310)."""
    p.case(60, 60, 440, 310)
    p.screen(88, 88, 260, 150)
    p.trace(98, 98, 240, 130, lambda t: 0.5 + 0.38 * math.sin(4 * math.pi * t))
    p.keys(374, 92, 3, 4)
    p.knob(130, 300, 30)
    p.bnc(420, 310)


def _bode_scope(p):
    """An oscilloscope with the two signals: returns the x of its channels."""
    return p.scope(
        1030, 40, ("CH1", "CH2"),
        [(lambda t: 0.5 + 0.38 * math.sin(4 * math.pi * t), YELLOW),
         (lambda t: 0.5 + 0.2 * math.sin(4 * math.pi * t - 1.1), CYAN)],
    )  # fmt: skip


@setup("bode", height=860)
def bode(p):
    """A generator into a circuit, an oscilloscope on its input and on its output."""
    _generator(p)
    places = _bode_scope(p)
    p.dut(700, 560, 340, 240)
    zigzag = [(-120, 0), (-90, 0)] + [(-80 + 16 * k, -16 if k % 2 == 0 else 16) for k in range(6)]
    p.line([(870 + a, 640 + b) for a, b in zigzag + [(10, 0), (120, 0)]], INK, 6)
    p.line([(920, 640), (920, 686)], INK, 6)
    for y in (686, 704):
        p.line([(892, y), (948, y)], INK, 7)
    p.line([(920, 704), (920, 750)], INK, 6)
    p.line([(750, 750), (990, 750)], BLUE, 6)
    for x in (700, 1040):
        p.line([(x, 640), (x + (50 if x < 800 else -50), 640)], INK, 6)
        p.line([(x, 750), (x + (50 if x < 800 else -50), 750)], BLUE, 6)
    # the generator to the input of the circuit
    p.lead(bezier((420, 374), (420, 560), (430, 640), (590, 640)))
    p.panel_plug(420, 310)
    p.line([(590, 640), (700, 640)], INK, 8)
    p.line([(560, 652), (560, 750), (700, 750)], BLUE, 8)
    # the probes
    for x, channel in ((650, 0), (1090, 1)):
        px, py = p.probe(x, 640, size=0.72)
        p.line([(x + 9, 604), (x + 30, 604), (x + 30, 750)], BLUE, 5)
        cx = places[channel]
        p.lead(bezier((cx, 392), (cx, 470 if channel == 0 else 480), (px, 380), (px, py)))
        p.panel_plug(cx, 332)
        p.circle(x, 640, 9, INK, INK, 3)
        p.circle(x + 30, 750, 8, BLUE, INK, 3)
    p.line([(1040, 640), (1090, 640)], INK, 8)
    p.line([(1040, 750), (1120, 750)], BLUE, 8)
    for x in (700, 1040):
        p.circle(x, 640, 14, "#ffffff", INK, 5)
        p.circle(x, 750, 14, BLUE, INK, 5)
    p.text(724, 596, "IN", 34, GREEN_DARK, "start")
    p.text(1016, 596, "OUT", 34, GREEN_DARK, "end")
    p.text(520, 790, "GND", 34, BLUE)
    p.text(600, 470, "CH1", 34)
    p.text(1160, 560, "CH2", 34)


@setup("bode", height=920)
def bode_loop(p):
    """A loop gain: the signal goes in series with the loop, through a transformer and across a
    small resistor; a probe on each side of it."""
    a, b, level, low, top = 600, 900, 580, 655, 735  # ends of the resistor, wires, board
    _generator(p)
    places = _bode_scope(p)
    # the circuit: feedback divider, error amplifier, power stage
    p.dut(380, top, 740, 170)
    y = top + 92
    p.line([(a, top), (a, y), (650, y)], INK, 6)
    p.line([(b, top), (b, y), (850, y)], INK, 6)
    p.line([(650, y - 42), (650, y + 42), (722, y)], INK, 6, "#ffffff", close=True)
    p.arrow([(722, y), (760, y)], INK, 6, 18)
    p.rect(766, y - 42, 84, 84, "#ffffff", INK, 6)
    p.line([(766, y + 42), (850, y - 42)], INK, 5)
    p.text(a - 26, y, "FB", 36, GREEN_DARK, "end")
    p.text(b + 26, y, "VOUT", 36, GREEN_DARK, "start")
    # the injection transformer: the generator is not on the loop
    p.case(90, 518, 250, 200)
    for x, way in ((180, 1), (238, -1)):
        coil = [
            (x + way * 20 * abs(math.sin(math.pi * n / 10)), 564 + 3.6 * n) for n in range(31)
        ]  # fmt: skip
        p.line([(x - way * 28, 564), *coil, (x - way * 28, 672)], INK, 6)
    for x in (203, 215):
        p.line([(x, 558), (x, 678)], GREY, 5)
    p.line([(266, 564), (266, level), (316, level)], INK, 6)
    p.line([(266, 672), (266, low), (316, low)], INK, 6)
    p.lead(bezier((420, 374), (420, 480), (152, 370), (152, 462)))
    p.panel_plug(420, 310)
    p.rect(130, 458, 44, 60, GOLD, GOLD_DARK, 4, 5)
    # the resistor in the loop, and the secondary across it
    for x in (a, b):
        p.line([(x, level), (x, top)], INK, 8)
    p.line([(a - 40, low), (a + 40, low)], "#ffffff", 20, cap="butt")
    p.line([(316, low), (b, low)], INK, 6)
    p.line([(316, level), (b, level)], INK, 8)
    p.rect(688, level - 24, 124, 48, "#ffffff", INK, 6, 4)
    p.text(750, level, "R", 38)
    # the probes: tips on the two ends of R, grounds on the ground of the circuit
    for x, channel, side in ((a, 0, -1), (b, 1, 1)):
        px, py = p.probe(x, level, size=0.72)
        ground = x + side * 84
        route = [(x + side * 9, level - 36), (ground, level - 36), (ground, top)]
        p.wire(route, BLUE, 5, over=True)
        cx = places[channel]
        bend = (200, 470) if channel == 0 else (350, 570)  # the cables do not cross
        p.lead(bezier((cx, 392), (cx, bend[1]), (px, bend[0]), (px, py)))
        p.panel_plug(cx, 332)
        p.circle(ground, top, 14, BLUE, INK, 5)
        p.text(ground + side * 26, top - 26, "GND", 30, BLUE, "end" if side < 0 else "start")
        p.circle(x, top, 14, "#ffffff", INK, 5)
        p.circle(x, level, 10, INK, INK, 3)
    p.circle(b, low, 10, INK, INK, 3)
    for y in (level, low):
        p.circle(316, y, 12, "#ffffff", INK, 5)
    p.text(a - 36, 480, "CH1", 34, INK, "end")
    p.text(b - 36, 480, "CH2", 34, INK, "end")


# ----- files -------------------------------------------------------------------------------------
def draw(name):
    """The SVG of a picture."""
    _module, width, height, function = SETUPS[name]
    picture = Picture(width, height)
    function(picture)
    return picture.svg()


def path_of(name):
    """Where a picture goes."""
    return MODULES / SETUPS[name][0] / f"{name}.svg"


def is_ours(path):
    """True if the file can be written: missing (with no picture of another format in its place), a
    placeholder, or still as this script wrote it."""
    if not path.is_file():
        return not any(path.with_suffix(ending).is_file() for ending in OTHER_FORMATS)
    data = path.read_bytes().replace(b"\r\n", b"\n")  # Git can change the ends of the lines
    if PLACEHOLDER.encode() in data[:4096]:
        return True
    text = data.decode("utf-8", errors="replace")
    mark = re.search(rf"<!-- {re.escape(MARK)}, checksum (\w+) -->\n", text)
    return bool(mark) and mark[1] == checksum(text.replace(mark[0], "", 1))


def main(argv=None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--only", default="", help="the pictures with this text in their name")
    parser.add_argument("--check", action="store_true", help="write nothing; 1 if one is old")
    args = parser.parse_args(argv)
    old = []
    for name in SETUPS:
        path = path_of(name)
        if args.only not in name or not is_ours(path):
            continue
        svg = draw(name)
        if path.is_file() and path.read_text(encoding="utf-8") == svg:
            continue
        old.append(name)
        if not args.check:
            path.write_text(svg, encoding="utf-8", newline="\n")
    print(f"{'Not up to date' if args.check else 'Written'}: {', '.join(old) or 'none'}")
    return 1 if args.check and old else 0


if __name__ == "__main__":
    sys.exit(main())
