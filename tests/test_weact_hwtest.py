# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The hardware test script of the WeAct Logic Analyzer, on a stand-in device."""

import importlib.util
from pathlib import Path

import numpy as np

from ola.drivers import weact_la
from ola.drivers.weact_la import WeactLaDriver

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
