# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The hardware test script of the WeAct Logic Analyzer, on a stand-in device."""

import importlib.util
from pathlib import Path

import numpy as np

from ola.drivers import weact_la
from ola.drivers.weact_la import WeactLaDriver
from tests.test_waveforms import FakeDll

_spec = importlib.util.spec_from_file_location(
    "weact_hwtest", Path(__file__).resolve().parents[1] / "scripts" / "weact_hwtest.py"
)
hw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hw)

RATES = [200e6, 100e6, 10e6, 4e6]


class Device:
    """A device that sees a 100 kHz square wave on channel 1 and a counter on none."""

    def __init__(self, counter=False, skip=0):
        self.counter, self.skip, self.n, self.rate = counter, skip, 0, 0.0
        self.pos = 0

    def info(self):
        return ("B5TEST", 2, 1, True)

    def rates(self, bits):
        return list(RATES)

    def start(self, bits, index, length, pre, masks, enabled, threshold, timeout):
        self.n, self.rate, self.pos = length, RATES[index], pre

    def state(self):
        return "DONE"

    def error(self):
        return None

    def record(self):
        t = np.arange(self.n)
        if self.counter:
            words = (t + (t >= 500) * self.skip) & 0xFFFF
        else:
            words = ((t * 100e3 / self.rate) % 1.0 < 0.5).astype(np.uint16)
        return words.astype("<u2").tobytes()

    def stop(self):
        pass

    def close(self):
        pass


def driver(**kw):
    return WeactLaDriver(weact_la.WeactConnection(Device(**kw), "USB"))


def test_square_wave_is_clean():
    drv = driver()
    words = hw.capture(drv, 20000)
    res = hw.check_square(words, 0, 200e6, 100e3)
    assert res["bad"] == 0 and abs(res["measured"] - 100e3) < 1e3


def test_counter_jump_is_found():
    assert hw.count_jumps(hw.capture(driver(counter=True), 2000)) == 0
    assert hw.count_jumps(hw.capture(driver(counter=True, skip=3), 2000)) == 1


def test_commands_run(capsys):
    drv = driver()
    parser = hw.build_parser()
    for argv in (
        ["info"],
        ["signal", "--rate", "10e6"],
        ["rates", "--freq", "100e3", "--rates", "10e6,4e6"],
    ):
        args = parser.parse_args(argv)
        assert args.func(drv, args) == 0
    assert "all clean" in capsys.readouterr().out


class Bench(Device):
    """A device with the triangle of ``source`` on channel 2. Its inputs switch at the threshold,
    but not below ``floor``; a lower threshold is reached only after ``slow`` captures."""

    def __init__(self, floor=0.0, hysteresis=0.0, slow=0):
        super().__init__()
        self.floor, self.hysteresis, self.slow = floor, hysteresis, slow
        self.triangle = None
        self.level, self.waiting = 0.0, 0

    def start(self, bits, index, length, pre, masks, enabled, threshold, timeout):
        super().start(bits, index, length, pre, masks, enabled, threshold, timeout)
        target = max(threshold, self.floor)
        self.waiting = self.waiting + 1 if target < self.level else 0
        if target >= self.level or self.waiting > self.slow:
            self.level, self.waiting = target, 0

    def record(self):
        low, high, freq = self.triangle
        phase = (np.arange(self.n) * freq / self.rate + 0.3) % 1.0
        rising = phase < 0.5
        volts = low + (high - low) * np.where(rising, 2 * phase, 2 - 2 * phase)
        edge = self.level + np.where(rising, 1, -1) * self.hysteresis / 2
        return ((volts > edge).astype("<u2") << 1).tobytes()


def switching_level(capsys, *options, **device):
    """Run the command on a ``Bench``: its exit code, its lines and the source."""
    bench = Bench(**device)

    class Source:
        closed = False

        def __init__(self, address):
            assert address == "DWF"

        def start(self, low, high, freq):
            bench.triangle = (low, high, freq)

        def close(self):
            Source.closed = True

    drv = WeactLaDriver(weact_la.WeactConnection(bench, "USB"))
    args = hw.build_parser().parse_args(
        ["switching-level", "--channel", "2", "--settle", "0", "--long-wait", "0.01", *options]
    )
    code = hw.cmd_switching_level(drv, args, Source)
    return code, capsys.readouterr().out.splitlines(), Source


def test_the_switching_level_of_a_good_input_is_its_threshold(capsys):
    code, lines, source = switching_level(capsys, hysteresis=0.2)
    rows = [line.split() for line in lines if line.startswith("        ")]
    assert len(rows) == 19 and rows[0][0] == "0.60" and rows[-1][0] == "1.50"
    assert all(abs(float(level) - float(setting)) < 0.005 for setting, level, _ in rows)
    assert code == 0 and lines[-1].endswith("none") and source.closed


def test_a_threshold_that_does_not_go_below_a_level_is_found(capsys):
    """What was seen on the real device (issue 175)."""
    code, lines, _ = switching_level(capsys, "--values", "0.6,0.8,1.0,1.2,1.5", floor=1.15)
    assert code == 1 and lines[-1] == "difference above 0.1 V: 0.60, 0.80, 1.00"
    assert "0.60 V after 0.01 s: switches at 1.150" in lines


def test_a_threshold_that_goes_down_slowly_is_told_apart_from_a_floor(capsys):
    _, lines, _ = switching_level(capsys, "--values", "0.6,1.5", slow=1)
    assert "0.60 V right after 1.50 V: switches at 1.500" in lines
    assert "0.60 V after 0.01 s: switches at 0.600" in lines


def test_an_input_that_never_switches_is_not_given_a_level(capsys):
    code, lines, _ = switching_level(capsys, "--values", "0.6,1.5", "--high", "1.0", floor=1.15)
    assert code == 1 and sum("no switching" in line for line in lines) == 4


def test_levels_an_input_cannot_take_are_refused_before_the_output_is_on(capsys):
    code, _, source = switching_level(capsys, "--high", "5")
    assert code == 2 and not source.closed


def test_the_source_makes_the_triangle_and_switches_it_off():
    dll = FakeDll()
    source = hw.TriangleSource("DWF", lambda: dll)
    source.start(0.0, 3.0, 100.0)
    wave = dll.output[0]
    assert (wave["function"], wave["frequency"]) == (3, 100.0)
    assert (wave["amplitude"], wave["offset"]) == (1.5, 1.5)  # the amplitude is the peak
    source.close()
    assert dll.output == {}
