# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Hardware tests of the WeAct Logic Analyzer V2 (checklist D of Instruments_LIB/TESTING.md).

Run on the computer the device is plugged into, from the repository root::

    python scripts/weact_hwtest.py info
    python scripts/weact_hwtest.py signal --rate 10e6 --samples 100000
    python scripts/weact_hwtest.py rates --channel 1 --freq 100e3
    python scripts/weact_hwtest.py counter --rate 10e6
    python scripts/weact_hwtest.py throughput --seconds 1
    python scripts/weact_hwtest.py trigger --channel 1 --condition RISING --position 1000
    python scripts/weact_hwtest.py threshold --channel 1
    python scripts/weact_hwtest.py stop-restart

Every command prints plain text to copy into the test report (TESTING.md, section 6). The
device is opened through ``ola.drivers.weact_la``, as the application does, so the numbers are
those of the real driver. Needs the native module (``ola_native`` built with the ``python``
feature).
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import List, Optional

import numpy as np

from ola.drivers.weact_la import WeactLaDriver, open_weact

MAX_SAMPLES = 200_000_000  # the largest record the native engine keeps


def open_driver(address: str) -> WeactLaDriver:
    """Open the device of ``address`` (``USB`` is the first WeAct found)."""
    return WeactLaDriver(open_weact(address))


def capture(drv: WeactLaDriver, samples: int, timeout: float = 120.0) -> np.ndarray:
    """One capture without trigger; the 16-bit words of the record."""
    drv.fn_set_record_length(samples)
    drv.fn_start_capture()
    end = time.monotonic() + timeout
    state = drv.fn_query_capture_state()
    while state not in ("DONE", "OVERRUN") and time.monotonic() < end:
        time.sleep(0.005)
        state = drv.fn_query_capture_state()
    if state != "DONE":
        raise RuntimeError(f"capture ended in state {state}")
    return np.frombuffer(drv.fn_read_samples(), dtype="<u2")


def rising_edges(words: np.ndarray, bit: int) -> np.ndarray:
    """Indexes of the samples where channel ``bit + 1`` goes from 0 to 1."""
    level = (words >> bit) & 1
    return np.flatnonzero((level[1:] == 1) & (level[:-1] == 0)) + 1


def parse_rate_list(text: Optional[str], drv: WeactLaDriver) -> List[float]:
    """The rates of ``--rates`` (comma separated) or all those of the device for the width."""
    if text:
        return [float(item) for item in text.split(",")]
    return [float(rate) for rate in drv.device.rates(drv._bits)]


def cmd_info(drv: WeactLaDriver, _args) -> int:
    """D.1: identification, USB speed, rate tables, threshold."""
    print("identification:", drv.fn_identification_query())
    print("USB 3:", drv.device.info()[3])
    print("state after open:", drv.fn_query_capture_state())
    for bits, channels in ((16, "all 16 channels"), (8, "channels 1-8")):
        drv.fn_reset()
        if bits == 8:
            for number in range(9, 17):
                drv.fn_set_channel_state(number, False)
        table = [float(r) for r in drv.device.rates(drv._bits)]
        print(f"rates ({channels}): {len(table)}: " + ", ".join(f"{r:g}" for r in table))
    drv.fn_reset()
    for volts in (0.60, 1.00, 1.50):
        drv.fn_set_threshold(volts)
        print(f"threshold set {volts:.2f} V, read back {drv.fn_query_threshold():.2f} V")
    for bad in (0.50, 1.60):
        try:
            drv.fn_set_threshold(bad)
            print(f"threshold {bad} V accepted (expected a refusal)")
        except Exception as exc:  # the refusal is the expected result
            print(f"threshold {bad} V refused: {exc}")
    return 0


def cmd_signal(drv: WeactLaDriver, args) -> int:
    """D.3, B.5: per channel the edges, frequency and duty of what is connected."""
    drv.fn_reset()
    if args.eight:
        for number in range(9, 17):
            drv.fn_set_channel_state(number, False)
    drv.fn_set_sample_rate(args.rate)
    rate = drv.fn_query_sample_rate()
    words = capture(drv, args.samples)
    print(f"rate {rate:g} Sa/s, {len(words)} words, width {drv._bits} bit")
    print("channel  edges  frequency[Hz]  high[%]")
    seconds = len(words) / rate
    for bit in range(16):
        level = (words >> bit) & 1
        edges = len(rising_edges(words, bit))
        print(f"{bit + 1:7d} {edges:6d} {edges / seconds:14.1f} {100 * level.mean():8.1f}")
    print("first 8 words:", " ".join(f"{int(w):04x}" for w in words[:8]))
    return 0


def check_square(words: np.ndarray, bit: int, rate: float, freq: float) -> dict:
    """Measured frequency and number of periods that differ from the expected by more than 2."""
    edges = rising_edges(words, bit)
    periods = np.diff(edges)
    expected = rate / freq
    bad = np.flatnonzero(np.abs(periods - expected) > 2 + 0.02 * expected)
    return {
        "periods": len(periods),
        "measured": rate / periods.mean() if len(periods) else 0.0,
        "bad": len(bad),
        "last_bad": int(edges[bad[-1]]) if len(bad) else -1,
    }


def cmd_rates(drv: WeactLaDriver, args) -> int:
    """D.2: every rate, a square wave of known frequency; wrong periods mean lost or stale data."""
    bit = args.channel - 1
    print(f"square wave of {args.freq:g} Hz on channel {args.channel}")
    print("rate[Sa/s]  periods  measured[Hz]  bad  last_bad_index")
    failed = 0
    drv.fn_reset()
    rates = parse_rate_list(args.rates, drv)
    order = rates + rates[::-1] if args.both_ways else rates
    for rate in order:
        if rate / args.freq < 4:
            print(f"{rate:11g}  skipped: fewer than 4 samples per period")
            continue
        drv.fn_set_sample_rate(rate)
        real = drv.fn_query_sample_rate()
        samples = int(min(args.samples, args.periods * real / args.freq))
        words = capture(drv, max(samples, 1000))
        res = check_square(words, bit, real, args.freq)
        failed += res["bad"] > 0
        print(
            f"{real:11g} {res['periods']:8d} {res['measured']:13.1f} {res['bad']:4d}"
            f" {res['last_bad']:8d}"
        )
    print("result:", "all clean" if not failed else f"{failed} rates with wrong periods")
    return 1 if failed else 0


def count_jumps(words: np.ndarray) -> int:
    """Places where a 16-bit counter does not advance by the same step as the first pair."""
    steps = np.diff(words.astype(np.int64)) & 0xFFFF
    return int(np.count_nonzero(steps != steps[0])) if len(steps) else 0


def cmd_counter(drv: WeactLaDriver, args) -> int:
    """D.2/D.5: a 16-bit counter on the 16 pins; every jump is a lost or repeated sample."""
    drv.fn_reset()
    drv.fn_set_sample_rate(args.rate)
    rate = drv.fn_query_sample_rate()
    words = capture(drv, args.samples)
    steps = np.diff(words.astype(np.int64)) & 0xFFFF
    print(f"rate {rate:g} Sa/s, {len(words)} words, step {int(steps[0])}")
    print(f"jumps: {count_jumps(words)}")
    return 1 if count_jumps(words) else 0


def cmd_throughput(drv: WeactLaDriver, args) -> int:
    """D.5: records at the rates; OVERRUN or a jump (with --counter) is a loss."""
    print("rate[Sa/s]  samples  seconds  state  jumps")
    drv.fn_reset()
    worst = 0
    for rate in parse_rate_list(args.rates, drv):
        drv.fn_set_sample_rate(rate)
        real = drv.fn_query_sample_rate()
        samples = int(min(args.seconds * real, MAX_SAMPLES))
        started = time.monotonic()
        try:
            words = capture(drv, samples, timeout=args.seconds * 3 + 30)
            state, jumps = "DONE", (count_jumps(words) if args.counter else "-")
        except Exception as exc:
            state, jumps = str(exc).split()[-1], "-"
        took = time.monotonic() - started
        worst += state != "DONE" or (isinstance(jumps, int) and jumps > 0)
        print(f"{real:11g} {samples:8d} {took:8.2f}  {state}  {jumps}")
        if samples < args.seconds * real:
            print(f"            (record limited to {MAX_SAMPLES} samples)")
    print("result:", "lossless at every rate" if not worst else f"{worst} rates with losses")
    return 1 if worst else 0


def cmd_trigger(drv: WeactLaDriver, args) -> int:
    """B.6: the edge must be at index ``position`` of the record."""
    drv.fn_reset()
    drv.fn_set_sample_rate(args.rate)
    drv.fn_set_trigger_condition(args.channel, args.condition)
    drv.fn_set_trigger_position(args.position)
    words = capture(drv, args.samples)
    bit = args.channel - 1
    level = (words >> bit) & 1
    if args.condition == "RISING":
        hits = rising_edges(words, bit)
    elif args.condition == "FALLING":
        hits = np.flatnonzero((level[1:] == 0) & (level[:-1] == 1)) + 1
    elif args.condition == "EITHER":
        hits = np.flatnonzero(level[1:] != level[:-1]) + 1
    elif args.condition == "HIGH":
        hits = np.flatnonzero(level == 1)
    else:
        hits = np.flatnonzero(level == 0)
    first = int(hits[0]) if len(hits) else -1
    print(f"{args.condition} on channel {args.channel}, position {args.position}")
    print(f"first matching sample at index {first} (expected {args.position})")
    return 0 if first == args.position else 1


def cmd_threshold(drv: WeactLaDriver, args) -> int:
    """D.4 / issue 175: percentage of high samples for each threshold. Move the DC level of the
    source between runs (or use ``--wait`` and change it while it counts down)."""
    drv.fn_reset()
    drv.fn_set_sample_rate(args.rate)
    print("threshold[V]  high[%]   (source level: write it down)")
    for step in args.values.split(","):
        drv.fn_set_threshold(float(step))
        if args.wait:
            print(f"-- {step} V: {args.wait:g} s to set the level", flush=True)
            time.sleep(args.wait)
        words = capture(drv, args.samples)
        level = (words >> (args.channel - 1)) & 1
        print(f"{float(step):12.2f} {100 * level.mean():8.1f}")
    return 0


def cmd_stop_restart(drv: WeactLaDriver, args) -> int:
    """D.6: stop a long capture, then start another right away; then the state must be DONE."""
    drv.fn_reset()
    drv.fn_set_sample_rate(args.rate)
    drv.fn_set_record_length(args.samples)
    drv.fn_start_capture()
    time.sleep(0.5)
    print("state before stop:", drv.fn_query_capture_state())
    drv.fn_stop_capture()
    print("state after stop:", drv.fn_query_capture_state())
    words = capture(drv, 100_000)
    print(f"new capture right away: {len(words)} words")
    print("Now unplug the cable during a capture: the run must end with an error, not a hang.")
    drv.fn_set_record_length(args.samples)
    drv.fn_start_capture()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        state = drv.fn_query_capture_state()
        if state in ("DONE", "OVERRUN"):
            print("ended in state", state)
            return 0
        time.sleep(0.1)
    print("still", drv.fn_query_capture_state(), "after 30 s")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """The command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--address", default="USB", help="USB or USB::1A86::5537::<serial>")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, func, **defaults):
        item = sub.add_parser(name, help=func.__doc__.splitlines()[0])
        item.set_defaults(func=func)
        item.add_argument("--rate", type=float, default=defaults.get("rate", 10e6))
        item.add_argument("--samples", type=int, default=defaults.get("samples", 100_000))
        return item

    add("info", cmd_info)
    item = add("signal", cmd_signal)
    item.add_argument("--eight", action="store_true", help="only channels 1-8 enabled (8 bit)")
    item = add("rates", cmd_rates, samples=2_000_000)
    item.add_argument("--channel", type=int, default=1)
    item.add_argument("--freq", type=float, required=True, help="square wave frequency [Hz]")
    item.add_argument("--periods", type=int, default=5000)
    item.add_argument("--rates", help="comma separated list; default all of the device")
    item.add_argument("--both-ways", action="store_true", help="then again in reverse order")
    add("counter", cmd_counter, samples=1_000_000)
    item = add("throughput", cmd_throughput)
    item.add_argument("--seconds", type=float, default=1.0)
    item.add_argument("--rates")
    item.add_argument("--counter", action="store_true", help="a 16-bit counter is connected")
    item = add("trigger", cmd_trigger)
    item.add_argument("--channel", type=int, default=1)
    item.add_argument("--condition", default="RISING")
    item.add_argument("--position", type=int, default=1000)
    item = add("threshold", cmd_threshold)
    item.add_argument("--channel", type=int, default=1)
    item.add_argument("--values", default="0.60,0.80,1.00,1.20,1.40,1.50")
    item.add_argument("--wait", type=float, default=0.0)
    add("stop-restart", cmd_stop_restart, rate=1e6, samples=100_000_000)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Open the device and run the command."""
    args = build_parser().parse_args(argv)
    drv = open_driver(args.address)
    try:
        return args.func(drv, args)
    finally:
        drv.connection.close()


if __name__ == "__main__":
    sys.exit(main())
