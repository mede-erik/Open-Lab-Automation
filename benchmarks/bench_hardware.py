# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Benchmark of a real instrument: how long it takes to answer and what the software adds.

    python benchmarks/bench_hardware.py --model PSU_OWON_ODP3033 \
        --address TCPIP0::192.168.1.50::inst0::INSTR --arg channel_number=1
    python benchmarks/bench_hardware.py --model PSU_OWON_ODP3033 --address ASRL/dev/ttyUSB0::INSTR \
        --arg channel_number=1 --repeat 100 --calls read_voltage,read_current --json owon.json \
        --compare owon_before.json

Safe by default: only **queries** of the library are run (nothing is set, switched or changed),
those with required arguments only if they are given with ``--arg``. The default calls are
``identification_query``, ``error_query``, ``read_voltage``, ``read_current``,
``read_measurement`` and ``output_state_query``, those of them the model has; ``--calls`` chooses
others. A call that is not a query is refused, and so are ``self_test``, ``reset`` and what empties
the memory of the readings. A ``measure_...`` call of a datalogger or multimeter configures the
channel it reads (on a datalogger it also replaces the scan list and clears the stored readings).
A serial instrument (``ASRL...``) is put in remote mode first, as the program does, and back in
local mode at the end; ``--serial baud=9600`` changes a line setting of the library.

For every call you get the time of a call as the measurement sees it, how much of it is the
instrument (``io``) and how much is the software (``plan`` + ``interp`` + ``overhead``). The same
question is also sent straight to the link, without planner and lock (``--raw``, default
``*IDN?``; ``--raw ""`` skips it): that is the best the link can do, and the difference with the
call is what the software costs on this instrument. The first calls are a warm-up and are not
counted. Send the output (or the ``--json`` file) to compare instruments and transports.
"""

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ola import bench  # noqa: E402
from ola.library import Library  # noqa: E402

LIBRARY = os.path.join(ROOT, "Instruments_LIB", "instruments_lib.json")
DEFAULT_CALLS = (
    "identification_query",
    "error_query",
    "read_voltage",
    "read_current",
    "read_measurement",
    "output_state_query",
)
# "remove", "read_scan": they empty the memory of the readings of a datalogger
FORBIDDEN = ("self_test", "reset", "calibrat", "clear", "factory", "remove", "read_scan")
WARMUP = 3


def safe_calls(library, model_id, names, given=()):
    """Split ``names`` into (calls that can be run, [(name, reason)] that cannot)."""
    ref = library.find_model(model_id)
    schema = library.schema(ref.category) or {}
    calls = schema.get("calls", {})
    commands = library.commands(model_id) or {}
    ok, refused = [], []
    for name in names:
        if name not in commands:
            refused.append((name, "the model does not define it"))
        elif any(word in name for word in FORBIDDEN):
            refused.append((name, "slow or changes the instrument"))
        elif calls.get(name, {}).get("kind") != "query":
            refused.append((name, "not a query"))
        elif missing := [
            arg
            for arg, spec in (calls[name].get("args") or {}).items()
            if spec.get("required", True) and arg not in given
        ]:
            refused.append((name, f"needs --arg {missing[0]}=..."))
        else:
            ok.append(name)
    return ok, refused


def call_args(library, model_id, name, extra):
    """The ``--arg`` values the schema of call ``name`` declares (the others are not passed)."""
    schema = library.schema(library.find_model(model_id).category) or {}
    declared = (schema.get("calls", {}).get(name, {}).get("args") or {}).keys()
    return {k: v for k, v in extra.items() if k in declared}


def parse_args_option(items):
    """``["channel_number=1", "x=a"]`` -> ``{"channel_number": 1, "x": "a"}``."""
    out = {}
    for item in items:
        key, _, value = item.partition("=")
        try:
            out[key] = json.loads(value)
        except ValueError:
            out[key] = value
    return out


def list_models(library):
    """One line per model: its id and the connections the library gives for it."""
    lines = []
    for series_list in library.categories.values():
        for series in series_list:
            for model in series.get("models", []) or []:
                kinds = model.get("interface", {}).get("supported_connection_types", [])
                lines.append(f"{model['id']:34s} {', '.join(k['type'] for k in kinds)}")
    return lines


def list_calls(library, model_id):
    """One line per query of the model that can be measured, with the arguments it takes."""
    schema = library.schema(library.find_model(model_id).category) or {}
    lines = []
    for name in library.commands(model_id) or {}:
        args = schema.get("calls", {}).get(name, {}).get("args") or {}
        if safe_calls(library, model_id, [name], args)[0]:
            shown = [a if s.get("required", True) else f"[{a}]" for a, s in args.items()]
            lines.append(f"{name:34s} {' '.join(shown)}".rstrip())
    return lines


def with_nplc(handle, calls, extra, nplc):
    """The handle of a datalogger that reads the channel with the integration time ``nplc``, as in
    a project (``ola.channel_setup``): configured once, then read from the scan list. ValueError
    if the calls, the channel or the model do not allow it."""
    from ola.channel_setup import FUNCTIONS, wrap_if_configured

    kinds = {f.measure: kind for kind, f in FUNCTIONS.items()}
    measures = [name for name in calls if name in kinds]
    if len(measures) != 1:
        raise ValueError("--nplc needs one measure_... call in --calls")
    channel = {
        "enabled": True,
        "channel_id": str(extra.get("channels", "")),
        "meas_type": kinds[measures[0]],
        "range": extra.get("range", "AUTO"),
        "nplc": nplc,
    }
    if not channel["channel_id"].isdigit():
        raise ValueError("--nplc needs one channel, e.g. --arg channels=101")
    return wrap_if_configured(handle, {"channels": [channel]})


def set_vna_sweep(handle, text):
    """Set the linear sweep ``START,STOP,POINTS`` (Hz) of a network analyzer. ValueError if the
    text is wrong or the instrument has no sweep."""
    try:
        start, stop, points = (float(part) for part in text.split(","))
    except ValueError:
        raise ValueError(f"--sweep is START,STOP,POINTS in Hz, not {text!r}") from None
    if not handle.supports("set_frequency_sweep"):
        raise ValueError("--sweep is for a network analyzer")
    handle.call(
        "set_frequency_sweep", start_frequency=start, stop_frequency=stop, points=int(points)
    )


def one_call(handle, name, args):
    """One measured call. The S-parameters are read as the program does: from a new sweep."""
    if name == "read_sparameters" and handle.supports("run_sweep"):
        handle.call("run_sweep")
    handle.call(name, **args)


def switch_mode(handle, address, call):
    """``set_remote`` / ``set_local`` of a serial instrument that has it (others need nothing)."""
    if address.upper().startswith("ASRL") and handle.supports(call):
        try:
            handle.call(call)
        except Exception as exc:
            print(f"{call} not accepted: {exc}")


def measure(handle, calls, args, repeat):
    """``repeat`` times each call; one that fails is left there and the others go on."""
    for name in calls:
        for done in range(repeat):
            try:
                one_call(handle, name, args[name])
            except Exception as exc:
                print(f"{name} stopped after {done} of {repeat}: {exc}")
                break


def summary_lines(report):
    """One line per call: mean total, instrument part and software part."""
    lines = [
        f"{'call':34s} {'n':>5s} {'total':>9s} {'instrument':>11s} {'software':>9s} {'%sw':>6s}"
    ]
    for row in bench.rows_of(report, "call"):
        parts = row.get("parts_ms") or {}
        software = parts.get("plan", 0) + parts.get("interp", 0) + parts.get("overhead", 0)
        software += parts.get("lock", 0)
        pct = 100 * software / row["mean_ms"] if row["mean_ms"] else 0.0
        io = parts.get("io", 0)
        lines.append(
            f"{row['name'][:34]:34s} {row['n']:5d} {row['mean_ms']:9.3f} {io:11.3f} "
            f"{software:9.3f} {pct:5.1f}%"
        )
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", help="library model id")
    ap.add_argument("--address", help="VISA address, as in the instrument file")
    ap.add_argument(
        "--list",
        action="store_true",
        help="connect to nothing: list the models or, with --model, the queries of that model",
    )
    ap.add_argument("--repeat", type=int, default=50, help="measured repetitions of each call")
    ap.add_argument("--calls", help="comma separated calls (default: the safe set above)")
    ap.add_argument(
        "--arg",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="argument passed to every call whose schema has it, e.g. channel_number=1 "
        "(some models need it although the schema says it is optional)",
    )
    ap.add_argument(
        "--serial",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="serial setting that differs from the library: baud, data_bits, parity, stop_bits, "
        "flow_control (none, xon_xoff, rts_cts, dtr_dsr)",
    )
    ap.add_argument(
        "--nplc",
        help="datalogger: integration time in power line cycles (e.g. 0.2, 1, 10, 100). The "
        "channel is configured once and then read, as the program does with a channel of a project",
    )
    ap.add_argument(
        "--sweep",
        metavar="START,STOP,POINTS",
        help="network analyzer: the linear sweep to set before reading, in Hz (e.g. 1e6,3e9,201)",
    )
    ap.add_argument("--raw", default="*IDN?", help='query sent straight to the link ("" = skip)')
    ap.add_argument("--timeout-ms", type=int, default=5000)
    ap.add_argument("--library", default=LIBRARY)
    ap.add_argument("--json", help="write the report to this file")
    ap.add_argument("--compare", help="report of an earlier measurement to compare with")
    a = ap.parse_args()

    library = Library.load(a.library)
    if a.list and not a.model:
        print("\n".join(list_models(library)))
        return
    if not a.model or not (a.address or a.list):
        ap.error("--model and --address are needed (--list shows the models)")
    if library.find_model(a.model) is None:
        sys.exit(f"model {a.model!r} is not in the library")
    if a.list:
        print("\n".join(list_calls(library, a.model)))
        return
    names = [n.strip() for n in a.calls.split(",")] if a.calls else list(DEFAULT_CALLS)
    extra = parse_args_option(a.arg)
    if a.nplc:  # the channel is read as configured: these two are not used by the reading
        extra = {"range": "AUTO", "resolution": "DEF", **extra}
    calls, refused = safe_calls(library, a.model, names, extra)
    for name, why in refused:
        print(f"skipped {name}: {why}")
    if not calls:
        sys.exit("no call to measure")

    from ola import tester
    from ola.channel_setup import wrap_datalogger

    args = {name: call_args(library, a.model, name, extra) for name in calls}
    bench.enable(fresh=True)
    with bench.span("connect", "open"):
        link = tester.open_visa(
            a.address, library, a.model, a.timeout_ms, parse_args_option(a.serial)
        )
    opened = bench.rows_of(bench.current().report(), "connect")[0]["total_ms"]
    handle = tester.make_handle(library, a.model, link, "dut")  # with its driver, if it has one
    try:
        if a.nplc:
            try:
                handle = with_nplc(handle, calls, extra, a.nplc)
            except ValueError as exc:
                sys.exit(str(exc))
        else:  # a datalogger is read as in a measurement: each channel configured once
            handle = wrap_datalogger(handle, {})
        switch_mode(handle, a.address, "set_remote")
        if a.sweep:
            try:
                set_vna_sweep(handle, a.sweep)
            except ValueError as exc:
                sys.exit(str(exc))
        working = []
        for name in calls:  # warm-up: first use wakes the link; a call that fails is left out
            try:
                for _ in range(WARMUP):
                    one_call(handle, name, args[name])
                working.append(name)
            except Exception as exc:
                print(f"skipped {name}: {exc}")
        if not working:
            sys.exit("no call could be run (is the address right? does it need --arg?)")
        bench.enable(fresh=True)  # forget the warm-up
        measure(handle, working, args, a.repeat)
        # text sent to an instrument with a binary protocol could be taken for a command
        if a.raw and library.find_model(a.model).model.get("access") != "driver":
            try:
                for _ in range(WARMUP):
                    link.query(a.raw)
                for _ in range(a.repeat):
                    with bench.span("raw", f"link: {a.raw}"):
                        link.query(a.raw)
            except Exception as exc:
                print(f"the raw query {a.raw!r} was not answered ({exc}): skipped")
        report = bench.current().report()
    finally:
        bench.disable()
        switch_mode(handle, a.address, "set_local")
        try:
            link.close()
        except Exception:
            pass

    print(f"\n{a.model} at {a.address}, {a.repeat} repetitions, opened in {opened:.0f} ms\n")
    print("\n".join(summary_lines(report)))
    raw = bench.rows_of(report, "raw")
    if raw:
        r = raw[0]
        print(
            f"\nStraight to the link ({a.raw}): mean {r['mean_ms']:.3f} ms, median "
            f"{r['median_ms']:.3f}, p95 {r['p95_ms']:.3f}, max {r['max_ms']:.3f}"
        )
    print("\n" + bench.format_report(report))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
    if a.compare:
        with open(a.compare, encoding="utf-8") as f:
            old = json.load(f)
        print("\nCompared with", a.compare)
        print(bench.compare_reports(old, report))


if __name__ == "__main__":
    main()
