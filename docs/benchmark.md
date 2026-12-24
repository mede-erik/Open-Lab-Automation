# Benchmark mode

Answers one question: **where does the time go?** At the end of a measurement (or of any run) the
software tells how long the instruments took to answer, how long each logical call cost and how
much of that is the software itself, so latency can be reduced with numbers instead of guesses
(the rule of `PLAN.md`: optimise only what the benchmark shows to be slow).

It is off by default and then costs a variable check per instrumented place. Every run has its own
collector: two measurements running together, or the Remote control tab used during a run, do not
mix in the reports.

## Turning it on

| How | Use |
|-----|-----|
| The *Measure timing (benchmark)* box of the Measurements tab | The next run started from that tab is measured; its window gets a **Benchmark** tab with the report when it ends. |
| `OLA_BENCH=1 python frontend/launcher.py` | The whole GUI: every run is measured, with or without the box. |
| `build_runner(ref, bench=True)` / `Runner(..., bench=True)` | From code; `bench=None` follows `OLA_BENCH`. |
| `python benchmarks/bench_engine.py` | A repeatable loop on a simulated power supply: no hardware needed. |

The report (in English, a monospace text) is published as a `bench` event, written to the run file as a `{"kind": "bench"}` line
(`read_run(path)["bench"]`) and summed up in one line of the log.
A run that ends as failed is deleted, its report included, unless the settings keep the failed runs
(the window of the run still shows it). Show or compare it later:

```bash
python scripts/bench_report.py runs/efficiency_20261112_101500.jsonl
python scripts/bench_report.py new.jsonl --compare old.jsonl      # median of every row, in %
```

## Measuring a real instrument

Step-by-step guide with examples for LAN, USB, GPIB and serial instruments:
[`latency-test.md`](latency-test.md).

`benchmarks/bench_hardware.py` connects to one instrument and answers: how long does it take, and
how much of that is the software?

```bash
python benchmarks/bench_hardware.py --model PSU_OWON_ODP3033 \
    --address TCPIP0::192.168.1.50::inst0::INSTR --arg channel_number=1 --json owon.json
```

It is safe: only **queries** are run (nothing is set or switched), those that need an argument only
if it is given with `--arg` (e.g. `--calls measure_dc_voltage --arg channels=101 --arg range=AUTO --arg resolution=DEF` on a datalogger:
note that a `measure_...` call configures the channel it reads and, on a datalogger, replaces the scan
list and clears the stored readings), and
`self_test`, `reset`, calibration and clear calls, and those that empty the memory of the readings, are refused. By default it runs
`identification_query`, `error_query`, `read_voltage`, `read_current`,
`read_measurement` and `output_state_query`, those the model has; `--calls a,b` chooses others. `--arg NAME=VALUE` is passed to the calls whose
schema has that argument (some models need `channel_number` although the schema says it is
optional). A call that fails in the warm-up is skipped with the reason.

A serial instrument (`--address ASRL/dev/ttyUSB0::INSTR`, or `ASRL3::INSTR` for COM3) is put in remote
mode first and back in local mode at the end. The line settings are those of the library;
`--serial baud=9600` changes one.

The output has, per call, the mean total, the part spent on the instrument and the part spent in
the software (plan, interpretation, lock, overhead) with its percentage, plus the same question
sent straight to the link without planner and lock (`--raw`, default `*IDN?`): the best the link
can do. `--json` saves the report; `--compare` shows the change against an earlier one, e.g. before
and after a change of transport or of timeouts.

## What is measured

All times are in milliseconds (`time.perf_counter_ns`); every row has `n`, mean, median, p95, min,
max and total.

| Table | Meaning |
|-------|---------|
| **Measurement thread** | Wall time of the thread that runs the measurement, split into *waiting by design* (`ctx.sleep`, pauses, questions to the user, the operator of a manual instrument), *instrument calls*, *publishing results* (writer and listeners) and *the rest* (the measurement's own code). |
| **Slowest calls / commands** | At the top of the report: the five calls and the five commands that take most of the time, with their **share** of the time of the measurement thread (`share_pct` in the JSON; also on every row of the report). Calls contain their commands, so do not add the two lists up. Deliberate delays, waits and the questions asked while connecting are not in them. `ola.bench.hotspots(report)` gives the same lists to code. |
| **Calls** | Every `handle.call`, per instrument. Parts, mean per call: `plan` (library lookup and building the steps), `lock` (waiting for another thread's call on the same instrument), `io` (steps executed on the instrument), `delay` (the `delay` steps of the library), `interp` (raw answer to logical value) and `overhead` (the rest: what the software adds). |
| **Steps** | Every step of every call, per instrument and command; numbers are replaced by `#` (`VOLT 5` and `VOLT 12` are one row). |
| **Instrument response** (`rx`) | For a query, the wait for the answer after the command was sent: the response time of the instrument plus the link. `tx` is the time to send. A `read` step (an instrument that talks without being asked) is all `rx`. |
| **Delays** | Deliberate pauses of the library (settling after a command). They are not latency of the software. |
| **Phases, Publishing, Listeners** | `setup` / `run` / `teardown`; one point or trace published; each listener, e.g. `RunWriter`. |
| **Waits** | `sleep`, `pause`, `question`, and `operator: NAME` for every action asked for on a manual instrument (which has no calls: nothing is sent). |
| **Files** | Writing the waveform files next to the results (`ola/scope_capture.py`); part of *the rest*. |
| **Connections** | Opening each instrument and reading its identity. |

How to read it: a high `rx` is the instrument or the link (change timeouts, address, transport); a
high `plan` or `overhead` is the software and is where to optimise; a high `lock` means two threads
use the same instrument; `delay` and `wait` are time the measurement asks for on purpose.

Limits: the simulated transport answers inside `send`, so with it the response time shows up in
`tx` and not in `rx`; on a real link `rx` is the answer wait. A pause that falls inside a `sleep` is
counted as `sleep`. The simulated handles of the demo lab
(`ola/demo_lab.py`) do not go through the planner and the transport: their time is in *the rest*. Samples are capped at 1 000 000 per run (`dropped` in the report).

## Where it is in the code

`ola/bench.py` holds the collector, the report and the text format. The hooks are
`InstrumentHandle.call` (calls and their parts), `Instrument` (lock wait, steps, drivers),
`Runner` (phases, publishing, listeners, the report), `MeasurementContext.sleep` and questions
(waits) and `ProjectConnector` (connections). A new place to measure is
`with bench.span("category", "name"):`; it is a no-op when the benchmark is off. The collector of a
run is bound to its thread: a module that starts threads of its own takes `collector =
bench.current()` before starting them and runs their code inside `with bench.bound(collector):`.
