# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Benchmark mode: ola.bench, its hooks in the instrument layer and the runner."""

import threading
import time

import pytest

from ola import bench
from ola.instrument import Instrument
from ola.instrument_handle import InstrumentHandle
from ola.measurement import Role
from ola.runner import Runner, RunState
from ola.runs import RunWriter, read_run
from ola.sim import SimTransport
from tests.measurement_helpers import Scripted, run_to_end


@pytest.fixture(autouse=True)
def clean():
    bench.disable()
    yield
    bench.disable()


def plan(*steps, call="c"):
    return {"call": call, "access": "scpi", "steps": list(steps)}


def test_off_by_default_and_records_nothing():
    assert bench.current() is None and bench.stamp() == 0
    with bench.span("x", "y"):
        pass
    with bench.call_frame("a", "b") as frame:
        with frame.part("plan"):
            pass
    inst = Instrument("i", SimTransport(lambda c: "1.0"))
    inst.run(plan({"op": "query", "text": "A?", "returns": "float"}))
    assert bench.current() is None


def test_numbers_are_normalised_so_values_share_a_row():
    assert bench.normalize("VOLT 5") == bench.normalize("VOLT 12.5") == "VOLT #"
    assert bench.normalize("INST:NSEL 1") == "INST:NSEL #"
    assert len(bench.normalize("X" * 200)) == 60


def test_steps_and_calls_are_measured_with_the_answer_wait_separate():
    b = bench.enable(fresh=True)

    def slow(cmd):
        return "2.0"

    inst = Instrument("psu", SimTransport(slow))
    with bench.call_frame("psu", "read_voltage"):
        inst.run(
            plan(
                {"op": "write", "text": "INST:NSEL 1"},
                {"op": "delay", "ms": 20},
                {"op": "query", "text": "MEAS:VOLT?", "returns": "float"},
            )
        )
    rows = {(r["category"], r["name"]): r for r in b.report()["rows"]}
    assert rows[("step", "psu: write INST:NSEL #")]["n"] == 1
    assert rows[("delay", "psu: delay")]["mean_ms"] >= 19
    assert ("tx", "psu: query MEAS:VOLT?") in rows and ("rx", "psu: query MEAS:VOLT?") in rows
    call = rows[("call", "psu.read_voltage")]
    parts = call["parts_ms"]
    assert parts["delay"] >= 19 and parts["io"] > 0
    assert call["total_ms"] >= parts["delay"] + parts["io"] - 0.01
    assert parts["overhead"] >= 0


def test_a_failed_step_is_still_timed():
    b = bench.enable(fresh=True)
    inst = Instrument("psu", SimTransport(lambda c: None, timeout_ms=10))
    with pytest.raises(Exception):
        inst.run(plan({"op": "query", "text": "A?", "returns": "float", "timeout_ms": 10}))
    assert any(r["category"] == "step" for r in b.report()["rows"])


def test_waiting_for_the_lock_is_a_part_of_the_call():
    b = bench.enable(fresh=True)
    gate = threading.Event()
    inst = Instrument("psu", SimTransport(lambda c: "1"))

    def hold():
        with inst._lock:
            gate.set()
            time.sleep(0.05)

    t = threading.Thread(target=hold)
    t.start()
    gate.wait()
    with bench.call_frame("psu", "c"):
        inst.run(plan({"op": "query", "text": "A?", "returns": "float"}))
    t.join()
    row = next(r for r in b.report()["rows"] if r["category"] == "call")
    assert row["parts_ms"]["lock"] >= 30


def test_driver_calls_are_timed():
    b = bench.enable(fresh=True)

    class Driver:
        def call(self, function, args):
            time.sleep(0.01)
            return 1

    inst = Instrument("ad", driver=Driver())
    inst.run({"call": "c", "access": "driver", "driver": {"function": "scope_read", "args": {}}})
    rows = {(r["category"], r["name"]): r for r in b.report()["rows"]}
    assert rows[("step", "ad: driver scope_read")]["mean_ms"] >= 9


def test_a_run_publishes_a_report_with_the_time_summary_and_writes_it(tmp_path):
    def run(ctx):
        for i in range(5):
            ctx.sleep(0.02)
            ctx.emit_point({"i": i})

    m = Scripted(run, params={})
    runner = Runner(m, {}, collect=False, run_id="r1", bench=True)
    writer = RunWriter(tmp_path / "run.jsonl", RunWriter.header_for(runner))
    runner.add_listener(writer)
    run_to_end(runner)
    report = read_run(writer.path)["bench"]
    assert report["run_id"] == "r1" and report["version"] == bench.REPORT_VERSION
    summary = report["summary"]
    assert summary["wait_s"] >= 0.09 and summary["wall_s"] >= summary["wait_s"]
    assert (
        abs(sum(summary[k] for k in ("wait_s", "calls_s", "emit_s", "other_s")) - summary["wall_s"])
        < 0.01
    )
    names = {(r["category"], r["name"]) for r in report["rows"]}
    assert ("phase", "run") in names and ("emit", "point") in names
    assert ("listener", "RunWriter") in names and ("wait", "sleep") in names
    assert bench.current() is None  # the run switched it off again
    assert "Measurement thread" in bench.format_report(report)


def test_without_the_benchmark_a_run_has_no_bench_line(tmp_path):
    m = Scripted(lambda ctx: ctx.emit_point({"a": 1}), params={})
    runner = Runner(m, {}, collect=False, bench=False)
    writer = RunWriter(tmp_path / "run.jsonl", RunWriter.header_for(runner))
    runner.add_listener(writer)
    run_to_end(runner)
    assert read_run(writer.path)["bench"] is None and runner.state is RunState.FINISHED


def test_the_environment_variable_turns_it_on(monkeypatch):
    monkeypatch.delenv("OLA_BENCH", raising=False)
    assert not bench.env_enabled()
    for value in ("1", "true", "YES", "on"):
        monkeypatch.setenv("OLA_BENCH", value)
        assert bench.env_enabled()
    monkeypatch.setenv("OLA_BENCH", "0")
    assert not bench.env_enabled()
    monkeypatch.setenv("OLA_BENCH", "1")
    assert Runner(Scripted(lambda ctx: None), {})._bench is True


def test_a_failure_of_the_report_does_not_fail_the_run(monkeypatch):
    monkeypatch.setattr(bench.Bench, "report", lambda self, run_thread=None: 1 / 0)
    runner = Runner(Scripted(lambda ctx: ctx.emit_point({"a": 1})), {}, bench=True)
    run_to_end(runner)
    assert runner.state is RunState.FINISHED


def test_compare_reports_shows_the_change():
    def rep(median):
        return {"rows": [{"category": "call", "name": "psu.x", "median_ms": median}]}

    text = bench.compare_reports(rep(2.0), rep(1.0))
    assert "-50.0%" in text
    assert "new" in bench.compare_reports({"rows": []}, rep(1.0))


def test_the_overhead_of_the_hooks_is_small():
    """A disabled hook costs well under a microsecond-scale: a million of them in a second."""
    t = time.perf_counter()
    for _ in range(100_000):
        with bench.span("a", "b"):
            pass
    assert time.perf_counter() - t < 1.0


# ---- benchmarks/bench_hardware.py (safe selection of calls, simulated link) ----------------
def _load_hardware_script():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "benchmarks" / "bench_hardware.py"
    spec = importlib.util.spec_from_file_location("bench_hardware", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def library():
    from pathlib import Path

    from ola.library import Library

    path = Path(__file__).resolve().parent.parent / "Instruments_LIB" / "instruments_lib.json"
    return Library.load(str(path))


def test_hardware_benchmark_runs_only_safe_queries(library):
    script = _load_hardware_script()
    ok, refused = script.safe_calls(
        library,
        "PSU_OWON_ODP3033",
        ["read_voltage", "set_voltage", "self_test", "output_on", "no_such_call", "error_query"],
    )
    assert ok == ["read_voltage", "error_query"]
    reasons = dict(refused)
    assert reasons["set_voltage"] == "not a query"
    assert "slow" in reasons["self_test"]
    assert reasons["output_on"] == "not a query"
    assert "does not define" in reasons["no_such_call"]


def test_hardware_benchmark_end_to_end_on_a_simulated_link(library, monkeypatch, capsys, tmp_path):
    script = _load_hardware_script()
    from ola import tester

    link = SimTransport(lambda cmd: "1.5" if cmd.endswith("?") else None)
    link.query = lambda cmd, timeout_ms=None: "ACME,PSU,1,1.0"  # the raw question
    monkeypatch.setattr(tester, "open_visa", lambda *a, **k: link)
    out = tmp_path / "r.json"
    monkeypatch.setattr(
        "sys.argv",
        [
            "bench_hardware.py",
            "--model",
            "PSU_OWON_ODP3033",
            "--address",
            "SIM",
            "--repeat",
            "5",
            "--calls",
            "read_voltage,set_voltage",
            "--arg",
            "channel_number=1",
            "--json",
            str(out),
        ],
    )
    script.main()
    text = capsys.readouterr().out
    assert "skipped set_voltage: not a query" in text
    assert "dut.read_voltage" in text and "Straight to the link" in text
    import json

    report = json.loads(out.read_text())
    call = next(r for r in report["rows"] if r["category"] == "call")
    assert call["n"] == 5  # the warm-up is not counted
    assert bench.current() is None
    assert link.log.count("MEAS:VOLT?") == 5 + 3  # measured + warm-up; set_voltage never sent
    assert not any(c.startswith("VOLT ") for c in link.log)


# ---- slowest calls and commands -----------------------------------------------------------------
def _report_with(rows, wall_s=None):
    return {"rows": rows, "summary": {"wall_s": wall_s} if wall_s else {}}


def _row(category, name, total_ms, n=10, **extra):
    return {
        "category": category,
        "name": name,
        "n": n,
        "total_ms": total_ms,
        "mean_ms": total_ms / n,
        "median_ms": total_ms / n,
        "p95_ms": total_ms / n,
        "min_ms": total_ms / n,
        "max_ms": total_ms / n,
        **extra,
    }


def test_hotspots_rank_calls_and_commands_by_total_time_and_leave_out_waits():
    report = _report_with(
        [
            _row("call", "a.fast", 5.0, share_pct=5.0),
            _row("call", "a.slow", 50.0, share_pct=50.0),
            _row("step", "a: write X #", 30.0, share_pct=30.0),
            _row("step", "a: query Y?", 80.0, share_pct=80.0),
            _row("delay", "a: delay", 900.0),
            _row("wait", "sleep", 700.0),
        ]
    )
    slow = bench.hotspots(report, top=1)
    assert [r["name"] for r in slow["calls"]] == ["a.slow"] and slow["calls"][0]["share_pct"] == 50
    assert [r["name"] for r in slow["commands"]] == ["a: query Y?"]  # delays and waits are not here
    assert [r["name"] for r in bench.hotspots(report)["commands"]] == [
        "a: query Y?",
        "a: write X #",
    ]


def test_the_report_gives_each_row_its_share_of_the_measurement_time(tmp_path):
    def run(ctx):
        for i in range(3):
            ctx.sleep(0.01)
            ctx.emit_point({"i": i})

    runner = Runner(Scripted(run, params={}), {}, collect=False, bench=True)
    writer = RunWriter(tmp_path / "run.jsonl", RunWriter.header_for(runner))
    runner.add_listener(writer)
    run_to_end(runner)
    report = read_run(writer.path)["bench"]
    rows = {(r["category"], r["name"]): r for r in report["rows"]}
    assert 0 < rows[("wait", "sleep")]["share_pct"] <= 100
    assert rows[("phase", "run")]["share_pct"] > 90


def test_the_text_report_has_the_slowest_section_with_and_without_the_share():
    rows = [
        _row("call", "psu.read", 40.0, share_pct=40.0),
        _row("step", "psu: query A?", 30.0, share_pct=30.0),
    ]
    text = bench.format_report(_report_with(rows, wall_s=0.1))
    assert "Slowest calls" in text and "40.0%" in text and "Slowest commands" in text
    no_share = bench.format_report(_report_with([_row("call", "psu.read", 40.0)]))
    assert "Slowest calls" in no_share and "-" in no_share


# ---- every run has its own collector ----------------------------------------------------------
PSU = (Role(name="psu", category="power_supplies_series"),)


def _psu(library, name):
    return InstrumentHandle(
        name, library, "PSU_OWON_ODP3033", Instrument(name, SimTransport(lambda c: "1"))
    )


def _reader(n):
    def run(ctx):
        for _ in range(n):
            ctx.instrument("psu").call("read_voltage", channel_number=1)
            ctx.sleep(0.005)

    return Scripted(run, roles=PSU)


def _bench_of(runner):
    return next((e.data for e in runner.drain() if e.kind == "bench"), None)


def _calls(report):
    return {r["name"]: r["n"] for r in report["rows"] if r["category"] == "call"}


@pytest.mark.parametrize("second", [True, False])
def test_runs_at_the_same_time_do_not_mix(library, second):
    a = Runner(_reader(10), {"psu": _psu(library, "A")}, bench=True)
    b = Runner(_reader(30), {"psu": _psu(library, "B")}, bench=second)
    a.start()
    b.start()
    assert a.join(10) and b.join(10)
    assert _calls(_bench_of(a)) == {"A.read_voltage": 10}
    report = _bench_of(b)
    assert (_calls(report) == {"B.read_voltage": 30}) if second else report is None
    assert bench.current() is None


def test_a_call_from_another_thread_is_recorded_only_if_it_is_bound(library):
    def run(ctx):
        psu, collector = ctx.instrument("psu"), bench.current()

        def work(call, bind):
            with bench.bound(collector if bind else None):
                psu.call(call, channel_number=1)

        for args in (("read_voltage", True), ("read_current", False)):
            t = threading.Thread(target=work, args=args)
            t.start()
            t.join()

    runner = Runner(Scripted(run, roles=PSU), {"psu": _psu(library, "A")}, bench=True)
    run_to_end(runner)
    assert _calls(_bench_of(runner)) == {"A.read_voltage": 1}


def test_a_run_that_cannot_be_built_leaves_nothing_on(tmp_path):
    from ola.measurement import MeasurementError
    from ola.project import Project
    from ola.project_session import ProjectSession
    from ola.registry import default_registry

    def connect(name, cancel=None):
        assert bench.current() is not None  # the opening is measured
        raise RuntimeError("switched off")

    registry = default_registry(user_dir="/nonexistent")
    session = ProjectSession(
        Project.new("P", tmp_path), registry, connect=connect, instruments=["V"]
    )
    ref = session.create("efficiency", "E")
    with pytest.raises(MeasurementError):
        session.build_runner(ref, bench=True)
    assert bench.current() is None and bench.stamp() == 0


# ---- waits that are not slowness of the software ----------------------------------------------
def test_the_operator_of_a_manual_instrument_is_a_wait(library):
    from ola.manual_instrument import ManualInstrumentHandle

    manual = ManualInstrumentHandle(
        "man", library, "power_supply", {}, lambda request: time.sleep(0.05) or True
    )
    m = Scripted(lambda ctx: ctx.instrument("psu").call("set_voltage", value=5), roles=PSU)
    runner = Runner(m, {"psu": manual}, bench=True)
    run_to_end(runner)
    report = _bench_of(runner)
    assert report["summary"]["wait_s"] >= 0.045 and report["summary"]["other_s"] < 0.03
    assert ("wait", "operator: man") in {(r["category"], r["name"]) for r in report["rows"]}


def test_a_sleep_of_the_teardown_and_a_pause_are_waits():
    reached = threading.Event()

    def run(ctx):
        reached.set()
        for _ in range(100):
            time.sleep(0.001)
            ctx.checkpoint()

    runner = Runner(Scripted(run, teardown=lambda ctx: ctx.sleep(0.05)), {}, bench=True)
    runner.start()
    assert reached.wait(5)
    runner.pause()
    time.sleep(0.1)
    runner.resume()
    assert runner.join(10)
    rows = {(r["category"], r["name"]): r for r in _bench_of(runner)["rows"]}
    assert rows[("wait", "sleep")]["total_ms"] >= 45
    assert rows[("wait", "pause")]["total_ms"] >= 50


def test_a_read_step_is_all_wait_for_the_answer():
    b = bench.enable(fresh=True)
    link = SimTransport(lambda c: ["a", "2.0"])
    Instrument("dmm", link).run(
        plan({"op": "query", "text": "A?"}, {"op": "read", "returns": "float"})
    )
    rows = {(r["category"], r["name"]) for r in b.report()["rows"]}
    assert ("rx", "dmm: read") in rows and ("tx", "dmm: read") not in rows


def test_connections_have_no_share_and_are_not_among_the_slowest(library):
    collector = bench.Bench()
    psu = _psu(library, "A")
    with bench.bound(collector), bench.span("connect", "A: identity"):
        psu.call("identification_query")
    runner = Runner(_reader(2), {"psu": psu}, bench=collector)
    run_to_end(runner)
    report = _bench_of(runner)
    assert _calls(report) == {"A.identification_query": 1, "A.read_voltage": 2}
    assert [r["name"] for r in bench.hotspots(report)["calls"]] == ["A.read_voltage"]


def test_the_log_gets_one_line(library):
    runner = Runner(_reader(2), {"psu": _psu(library, "A")}, bench=True)
    run_to_end(runner)
    lines = [e.data["message"] for e in runner.drain() if e.kind == "log"]
    assert len(lines) == 1 and "\n" not in lines[0]
    assert "instrument calls" in lines[0] and "A.read_voltage" in lines[0]


def test_hardware_benchmark_takes_a_call_whose_argument_is_given(library):
    script = _load_hardware_script()
    model = library.categories["dataloggers_series"][0]["models"][0]["id"]
    ok, refused = script.safe_calls(library, model, ["measure_dc_voltage"])
    assert ok == [] and "--arg" in refused[0][1]
    given = script.parse_args_option(["channels=101", "range=AUTO", "resolution=DEF"])
    asked = ["measure_dc_voltage", "remove_readings", "read_and_remove", "read_scan"]
    everything = {**given, "num_rdgs": 1, "max_count": 1}
    ok, refused = script.safe_calls(library, model, asked, everything)
    assert ok == ["measure_dc_voltage"]  # what empties the memory is refused with any argument
    assert {name for name, _ in refused} == set(asked[1:])


def test_hardware_benchmark_switches_the_mode_only_on_a_serial_port(library):
    script = _load_hardware_script()
    sent = []
    handle = InstrumentHandle(
        "dl", library, "DL_Agilent_34970A", Instrument("dl", SimTransport(sent.append))
    )
    script.switch_mode(handle, "GPIB0::9::INSTR", "set_remote")
    assert sent == []
    script.switch_mode(handle, "ASRL/dev/ttyUSB0::INSTR", "set_remote")
    script.switch_mode(handle, "ASRL3::INSTR", "set_local")
    assert sent == ["SYST:REM", "SYST:LOC"]


def test_hardware_benchmark_goes_on_after_a_call_that_fails(capsys):
    done = []

    class Handle:
        def call(self, name, **args):
            if name == "bad" and "bad" in done:
                raise OSError("no answer")
            done.append(name)

    _load_hardware_script().measure(Handle(), ["bad", "good"], {"bad": {}, "good": {}}, 3)
    assert done == ["bad", "good", "good", "good"]
    assert "bad stopped after 1 of 3: no answer" in capsys.readouterr().out


def _guide_commands():
    import pathlib
    import shlex

    text = pathlib.Path("docs/latency-test.md").read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines()]
    return [shlex.split(x)[2:] for x in lines if x.startswith("python benchmarks/bench_hardware")]


def test_the_commands_of_the_latency_guide_fit_the_library(library):
    """Model, connection, calls and arguments of every example (nothing is opened)."""
    from ola.call_planner import plan_call

    script = _load_hardware_script()
    kinds = {
        "TCPIP": ("LXI", "LXI raw socket"),
        "USB": ("USB-TMC",),
        "GPIB": ("GPIB",),
        "PROLOGIX": ("GPIB",),
        "ASRL": ("SERIAL",),
        "DWF": ("WAVEFORMS",),
    }
    seen = set()
    for argv in _guide_commands():
        if "--list" in argv:
            continue
        options = {}
        for key, value in zip(argv[::2], argv[1::2]):
            assert key.startswith("--"), argv
            options.setdefault(key[2:], []).append(value)
        model, address = options["model"][0], options["address"][0]
        ref = library.find_model(model)
        assert ref is not None, model
        kind = next(k for k in kinds if address.startswith(k))
        types = {t["type"] for t in ref.model["interface"]["supported_connection_types"]}
        assert types & set(kinds[kind]), f"{model} has no {kind}"
        seen.add(kind)
        extra = script.parse_args_option(options.get("arg", []))
        if "nplc" in options:
            extra = {"range": "AUTO", "resolution": "DEF", **extra}
        chosen = options.get("calls")
        names = chosen[0].split(",") if chosen else list(script.DEFAULT_CALLS)
        ok, refused = script.safe_calls(library, model, names, extra)
        assert ok and (not chosen or not refused), (model, refused)
        for name in ok:
            plan_call(library, model, name, script.call_args(library, model, name, extra))
    assert seen == set(kinds)


def test_hardware_benchmark_lists_models_and_queries(library):
    script = _load_hardware_script()
    assert any(
        x.startswith("DL_Agilent_34970A ") and "SERIAL" in x for x in script.list_models(library)
    )
    calls = {x.split()[0]: x.split()[1:] for x in script.list_calls(library, "DL_Agilent_34970A")}
    assert calls["query_configuration"] == ["channels"] and calls["identification_query"] == []
    assert not {"self_test", "reset", "read_scan", "set_remote"} & set(calls)


def test_hardware_benchmark_reads_with_the_integration_time_of_the_user(library):
    script = _load_hardware_script()
    sent = []

    def answer(command):
        sent.append(command)
        return "+1.0E+00" if "?" in command else None

    plain = InstrumentHandle(
        "dl", library, "DL_Agilent_34970A", Instrument("dl", SimTransport(answer))
    )
    args = {"channels": 101, "range": 10, "resolution": "DEF"}
    handle = script.with_nplc(plain, ["measure_dc_voltage"], args, "10")
    assert [handle.call("measure_dc_voltage", **args) for _ in range(3)] == [1.0] * 3
    assert sum("NPLC 10" in c for c in sent) == 1 and sent.count("READ?") == 3
    assert not any(c.startswith("MEAS") for c in sent)  # it would put the default back
    for calls, given in (
        (["identification_query"], args),
        (["measure_dc_voltage"], {**args, "channels": "101,102"}),
    ):
        with pytest.raises(ValueError, match="--nplc needs"):
            script.with_nplc(plain, calls, given, "10")


def test_hardware_benchmark_reads_a_new_sweep_every_time(library):
    from ola.drivers import driver_for
    from tests.litevna_sim import SimLiteVna

    script, sim = _load_hardware_script(), SimLiteVna()
    model = "VNA_Zenko_LiteVNA67"
    handle = InstrumentHandle(
        "vna", library, model, Instrument("vna", sim, driver_for(library, model, sim))
    )
    script.set_vna_sweep(handle, "1e6,6e9,201")
    clear = bytes([0x20, 0x30, 0x00])
    # the first reading (the warm-up) also chooses the channels, which clears the FIFO once more
    script.one_call(handle, "read_sparameters", {"sparameters": "S11,S21"})
    sim.log.clear()
    b = bench.enable(fresh=True)
    script.measure(
        handle, ["read_sparameters"], {"read_sparameters": {"sparameters": "S11,S21"}}, 4
    )
    assert sim.log.count(clear) == 4
    assert _calls(b.report()) == {"vna.read_sparameters": 4, "vna.run_sweep": 4}
    with pytest.raises(ValueError, match="START,STOP,POINTS"):
        script.set_vna_sweep(handle, "1e6,6e9")
    with pytest.raises(ValueError, match="network analyzer"):
        script.set_vna_sweep(_psu(library, "A"), "1e6,6e9,201")
