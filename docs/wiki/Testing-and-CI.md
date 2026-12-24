The automatic tests, the continuous integration, the packages it builds, and the benchmark mode that tells where the time goes. What still has to be tried on real hardware is in [Software test status](Software-Test-Status).

**On this page:**

- [Continuous integration and automatic tests](#continuous-integration-and-automatic-tests)
- [Benchmark mode](#benchmark-mode)

---

## Continuous integration and automatic tests

*Source in the repository: [`docs/CI.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/CI.md).*

The workflow `.github/workflows/ci.yml` runs on **every push to a branch other than `main`**, on
**every pull request** and by hand (*Actions → CI → Run workflow*). On `main` and on the version
tags (`vX.Y.Z`) the workflow *Package* runs these same jobs first and builds the packages only if
they pass (see [Packages](#packages) below). It needs no instrument: the hardware is
replaced by simulated transports, fake TCP instruments on `localhost` and pseudo-terminals.

### Jobs

| Job | What it checks | Fails the build |
|---|---|---|
| **Lint and translations** | `scripts/check_translations.py`; `flake8` on `ola/ tests/ scripts/`; syntax errors and undefined names everywhere; style report of the legacy code | yes (the legacy report does not) |
| **Documentation** | builds the documentation site with Sphinx, every warning is an error (broken link, page in no menu, docstring that cannot be read); the site is uploaded as an artifact. See [Building this documentation](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/documentation.md) | yes |
| **Tests (Python 3.12 / 3.13)** | `pytest` with coverage on the whole suite, but the tests marked `campaign` (the long part of the simulated bench, run by its own job); JUnit and coverage XML are uploaded as artifacts | yes |
| **Simulated bench** | every measurement on simulated instruments in every configuration (`scripts/simulated_campaign.py`) and a tour of every window (`scripts/simulated_screenshots.py`); the report and the pictures are an artifact, the result is in the summary of the run. It fails for a new problem **and** when a known defect is gone | yes |
| **Native transport (Rust)** | `cargo test`; builds the `ola_native` wheel with maturin and runs `pytest tests` with the native transport (serial/pty tests included); `rustfmt`/`clippy` are reported only | yes (fmt/clippy no) |
| **Against Instruments_LIB main** | the suite with the library moved from the pinned submodule commit to `Instruments_LIB` `main`: shows what the next submodule update will break | no (informational) |

The library repository (`Instruments_LIB`) has its own workflow: library data checks,
conformance, generated docs, and this application's test suite run against the library change.

### Stale runs

Two workflows keep the queue of the self-hosted runner short:

- `.github/workflows/cancel-stale.yml` cancels the queued and running runs of a branch when its
  pull request is closed (or merged) or when the branch is deleted, unless the branch still has an
  open pull request.
- `package.yml` builds a nightly only for the newest commit of `main`: an older commit stops in the
  first job (`meta`), and its tests do not run. A newer push to `main` also cancels the queued build
  of the older one (concurrency).

### Documentation site

The workflow `.github/workflows/docs.yml` publishes the site on GitHub Pages at every commit on `main`; it is
skipped until Pages is turned on in the settings of the repository. See
[Building this documentation](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/documentation.md#publishing-it).

### Packages

The workflow `.github/workflows/package.yml` builds the installable packages (Windows: installer
and zip; Linux: `.deb`, `.rpm` and tar.gz) and publishes them as GitHub releases:

- every commit on `main` updates the pre-release **`nightly`**;
- a tag `vX.Y.Z` creates the fixed release `vX.Y.Z`;
- a manual run only leaves the packages as artifacts of the run; ticking `skip_tests` in the form of
  *Run workflow* builds them without waiting for the tests (useful to try a change of the packaging while
  the runner is busy). A push or a tag always runs the tests first.

The package for Arch Linux is a `PKGBUILD` in `packaging/arch/`, checked by the workflow in an Arch
container and built by the user. Everything about the recipes, the checks done on the packages and
how to make a release is in [`packaging/README.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/packaging/README.md).

The build jobs can move to self-hosted runners with the repository variables
`PACKAGE_RUNS_ON_LINUX` and `PACKAGE_RUNS_ON_WINDOWS` (JSON, like `CI_RUNS_ON`). The Linux job
tests the `.deb`/`.rpm` in Docker containers; the Windows job needs Inno Setup 6.3 or newer.

### What the test suite covers

| Area | Files |
|---|---|
| Engine (`ola/`): transport, steps, planner, parsers, measurement runner, projects, registry | `tests/test_*.py` (pre-existing) |
| **Whole instrument library against the engine**: every call of every model plans, every logical value plans or is refused with CALL-002, maps use logical values, parsers and result steps exist, serial settings are valid, example `.was` files plan on every oscilloscope | `tests/test_library_integrity.py` |
| Example projects: valid files, referenced files exist, models are in the library | `tests/test_examples.py`, `tests/test_example_project.py` |
| `frontend/core`: validator, tools (incl. network diagnostics), translator, logger, error handler, `LoadInstruments` against the engine | `tests/test_core_*.py` |
| Error codes: every code used in the source is documented in `ERROR_CODES.md` | `tests/test_core_errorhandler.py` |
| Translation keys used by the code exist in every locale | `tests/test_core_i18n_logging.py` |
| Command-line tools (`check_translations`, `dry_run_call`, `instrument_shell --sim`) run as subprocesses | `tests/test_scripts_cli.py` |
| Documentation stays true to the code: docstrings on public `ola/` items, every `ola/` module in the README engine table, TRN/CALL codes in `ERROR_CODES.md`, relative links of README and `docs/` resolve, the example of `docs/measurement-modules.md` runs | `tests/test_docs.py` |
| Documentation site: every guide is in a menu, every module of `ola/` in the API reference, the links of the guides and of the wiki pages go to a page of the site or to a file that exists | `tests/test_docs_site.py` |
| Packaging files: versions agree (`pyproject.toml`, `appinfo.json`, `PKGBUILD`), the build recipes name files that exist, the version of a release comes from the tag | `tests/test_packaging.py` |
| Simulated instruments that answer the commands on the wire; every scenario of the simulated campaign (with the list of its known problems) and every part of the tour of the windows, see [Simulated bench](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/simulated-bench.md) | `tests/test_simulated_instruments.py` |
| The defects found with the simulated bench that are not in the campaign (run window, theme, limits of the outputs, forms): a guard for each one | `tests/test_known_defects.py` |
| GUI smoke tests: every window/dialog is built and shown offscreen with the example project, without error boxes; the main window opens a project | `tests/test_gui_smoke.py` |

Some checks keep an explicit list of **known gaps** (for example a model used by an example
project that is not in the library yet). The test fails both when a new gap appears and when a
listed gap is fixed, so the list is kept up to date.

### Running the tests locally

```bash
git submodule update --init
pip install -r requirements.txt
QT_QPA_PLATFORM=offscreen pytest            # whole suite
pytest tests/test_library_integrity.py     # only the library checks
pytest -m "not gui"                         # without the Qt widgets
pytest -m "not campaign"                    # without the long part of the simulated bench (over a minute)
OLA_LIBRARY=/path/to/instruments_lib.json pytest tests/test_library_integrity.py  # another library file
```

On Linux the Qt tests need the system libraries `libegl1 libgl1 libxkbcommon0 libdbus-1-3
libfontconfig1 libxcb-cursor0` (installed by the CI).

### Moving the jobs to a self-hosted runner

1. Register the runner (*Settings → Actions → Runners → New self-hosted runner*), Linux x64,
   with a label of your choice.
2. Create the repository variable **`CI_RUNS_ON`** (*Settings → Secrets and variables → Actions →
   Variables*) with a JSON value: `["self-hosted", "linux", "x64"]` or `"my-label"`. Without the
   variable the jobs use `ubuntu-latest`. Do the same in `Instruments_LIB`.
3. The runner must provide:
   * `sudo` without a password **or** the packages above plus `gcc` and `make` already installed
     (the setup step installs them when it can, otherwise it prints a warning);
   * internet access for `actions/setup-python` (downloads Python 3.12/3.13), pip, crates.io and
     the Rust toolchain.
4. For a public repository GitHub recommends not running pull requests from forks on
   self-hosted runners (*Settings → Actions → General → Fork pull request workflows*).

The shared setup (Python, system packages, Python dependencies) is in
`.github/actions/setup-ola/action.yml`.

---

## Benchmark mode

*Source in the repository: [`docs/benchmark.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/benchmark.md).*

Answers one question: **where does the time go?** At the end of a measurement (or of any run) the
software tells how long the instruments took to answer, how long each logical call cost and how
much of that is the software itself, so latency can be reduced with numbers instead of guesses
(the rule of `PLAN.md`: optimise only what the benchmark shows to be slow).

It is off by default and then costs one variable check per instrumented place.

### Turning it on

| How | Use |
|-----|-----|
| The *Measure timing (benchmark)* box of the Measurements tab | The next run started from that tab is measured; its window gets a **Benchmark** tab with the report when it ends. |
| `OLA_BENCH=1 python frontend/launcher.py` | The whole GUI: every run is measured, with or without the box. |
| `build_runner(ref, bench=True)` / `Runner(..., bench=True)` | From code; `bench=None` follows `OLA_BENCH`. |
| `python benchmarks/bench_engine.py` | A repeatable loop on a simulated power supply: no hardware needed. |

The report (in English, a monospace text) is published as a `bench` event, written to the run file as a `{"kind": "bench"}` line
(`read_run(path)["bench"]`) and printed in the log of the run. Show or compare it later:

```bash
python scripts/bench_report.py runs/efficiency_20261112_101500.jsonl
python scripts/bench_report.py new.jsonl --compare old.jsonl      # median of every row, in %
```

### Measuring a real instrument

`benchmarks/bench_hardware.py` connects to one instrument and answers: how long does it take, and
how much of that is the software?

```bash
python benchmarks/bench_hardware.py --model PSU_OWON_ODP3033 \
    --address TCPIP0::192.168.1.50::inst0::INSTR --arg channel_number=1 --json owon.json
```

It is safe: only **queries** that need no argument are run (nothing is set or switched), and
`self_test`, `reset`, calibration and clear calls are refused. By default it runs
`identification_query`, `error_query`, `read_voltage`, `read_current` and `output_state_query`,
those the model has; `--calls a,b` chooses others. `--arg NAME=VALUE` is passed to the calls whose
schema has that argument (some models need `channel_number` although the schema says it is
optional). A call that fails in the warm-up is skipped with the reason.

The output has, per call, the mean total, the part spent on the instrument and the part spent in
the software (plan, interpretation, lock, overhead) with its percentage, plus the same question
sent straight to the link without planner and lock (`--raw`, default `*IDN?`): the best the link
can do. `--json` saves the report; `--compare` shows the change against an earlier one, e.g. before
and after a change of transport or of timeouts.

### What is measured

All times are in milliseconds (`time.perf_counter_ns`); every row has `n`, mean, median, p95, min,
max and total.

| Table | Meaning |
|-------|---------|
| **Measurement thread** | Wall time of the thread that runs the measurement, split into *waiting by design* (`ctx.sleep`, questions to the user), *instrument calls*, *publishing results* (writer and listeners) and *the rest* (the measurement's own code). |
| **Slowest calls / commands** | At the top of the report: the five calls and the five commands that take most of the time, with their **share** of the time of the measurement thread (`share_pct` in the JSON; also on every row of the report). Calls contain their commands, so do not add the two lists up. Deliberate delays and waits are not in them. `ola.bench.hotspots(report)` gives the same lists to code. |
| **Calls** | Every `handle.call`, per instrument. Parts, mean per call: `plan` (library lookup and building the steps), `lock` (waiting for another thread's call on the same instrument), `io` (steps executed on the instrument), `delay` (the `delay` steps of the library), `interp` (raw answer to logical value) and `overhead` (the rest: what the software adds). |
| **Steps** | Every step of every call, per instrument and command; numbers are replaced by `#` (`VOLT 5` and `VOLT 12` are one row). |
| **Instrument response** (`rx`) | For a query, the wait for the answer after the command was sent: the response time of the instrument plus the link. `tx` is the time to send. |
| **Delays** | Deliberate pauses of the library (settling after a command). They are not latency of the software. |
| **Phases, Publishing, Listeners** | `setup` / `run` / `teardown`; one point or trace published; each listener, e.g. `RunWriter`. |
| **Connections** | Opening each instrument and reading its identity. |

How to read it: a high `rx` is the instrument or the link (change timeouts, address, transport); a
high `plan` or `overhead` is the software and is where to optimise; a high `lock` means two threads
use the same instrument; `delay` and `wait` are time the measurement asks for on purpose.

Limits: the simulated transport answers inside `send`, so with it the response time shows up in
`tx` and not in `rx`; on a real link `rx` is the answer wait. Pause time is not counted as a wait
(it ends in the rest). Samples are capped at 1 000 000 per run (`dropped` in the report).

### Where it is in the code

`ola/bench.py` holds the collector, the report and the text format. The hooks are
`InstrumentHandle.call` (calls and their parts), `Instrument` (lock wait, steps, drivers),
`Runner` (phases, publishing, listeners, the report), `MeasurementContext.sleep` and questions
(waits) and `ProjectConnector` (connections). A new place to measure is
`with bench.span("category", "name"):`; it is a no-op when the benchmark is off.
