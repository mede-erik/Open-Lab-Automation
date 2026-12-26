# Project status

What was built, when, and what is still to do: the phases of the plan and the progress log of the
development. It is the status that used to be in sections 9 and 9b of [`PLAN.md`](../PLAN.md); the design decisions
stay there. The README lists what has still to be tried on real hardware ("Software test status").

## Development phases

**Phase 0 – Base** *(done, except the efficiency regression)*
- **Immediate fix of the C transport** *(replaced by the new transport; the C code was not touched)*: `TCP_NODELAY` + a single `send` per command
  (from ~44 ms to ~30 µs per query), with tests.
- Latency/jitter benchmark in the repository and a simulated instrument (mock) to develop
  and test without hardware.
- Regression test on the current efficiency pipeline *(not done: efficiency will be rewritten)*.

**Phase 1 – Core** *(done, for the part in `ola/`)*
- `Transport` interface (Python implementation) and generic instrument layer
  (verbs → SCPI from the library, limit checks, `[INST-xxx]` errors).
- New project format (`measurements[]`), new `ProjectDatabaseManager`.
- `Measurement` interface, `Capability`, execution context, runner in a thread.
- Generic `Run` model.

**Phase 2 – Modules** *(registry done; generic editor, efficiency and Run panel still to do)*
- Module registry/loader (built-in + user + project) with manifest.
- Generic editor from `schema.json`.
- Efficiency rewritten as the first built-in module.
- Single Run panel (live, stop/pause, export).

**Phase 3 – First new measurements** *(only logging over time is done)*
- Logging over time (the simplest: validates the runner and the time data).
- Ripple and noise.
- AWG instrument in the library → Bode (with scope).
- Load transient.

**Phase 3b – Native layer (Rust)** *(done: TCP and serial; USB-TMC/GPIB go through pyvisa)*
- Rust transport (TCP, then serial/USB), exposed to Python via PyO3/maturin.
- No native sequence executor (§4.3).

**Phase 4 – Advanced instruments**
- Spectrum analyzer, VNA, RF measurements (6, 7).
- Bode via VNA.

**Phase 5 – Refinement**
- Documentation to write a module (with an example module) *(done: `docs/measurement-modules.md`, example verified by a test)*.
- Comparison between runs, reports, derived formulas.
- Validation of efficiency on real hardware.

## Progress log

- ✅ **Datalogger channel settings** (`ola/channel_setup.py`, `docs/datalogger-channels.md`): per-channel range, integration time (PLC), offset zero with guided shorted inputs, input impedance; applied at measurement start without changing the modules. Library entries: 34970A/34972A and DAQ970A/973A. Tested on a simulated 34970A; on a real one only the integration time of a DC voltage channel, from the latency script.
- ✅ **Rust transport** (`native/`): TCP (`TCP_NODELAY`), serial, IEEE 488.2 blocks,
  timeouts with deadline, GIL released, `TRN-xxx` errors. 13 Rust tests; complete `///` documentation
  (`#![warn(missing_docs)]`, no warnings).
- ✅ **Python layer** (`ola/`): `ola.transport` uses the native module or, if absent,
  an equivalent Python implementation (same test suite on both).
- ✅ **Benchmark** (`benchmarks/bench_transport.py`), median on loopback: current C backend
  44 ms; Python 55 µs; Rust 34 µs (p99 101 µs); transfer of 1 MB: Python
  552 MB/s, Rust 2124 MB/s.
- ✅ **Step executor** (`ola/instrument.py`, `ola/steps.py`): a call is a
  list of steps `write`/`query`/`delay` (+ `timeout_ms`, `returns` float|int|string|binary)
  run under **one lock per instrument** for the whole call; stop at the first error
  → `CALL-004` with the step index; after an error the pending input is discarded;
  cancellation (`cancel`) also during a `delay`; dispatcher for the `driver` plans
  (AD2/AD3). The maps and the interpretation of the answers stay in the planner
  (they live in the call planner). Simulated instrument: `ola/sim.py`.
- ✅ **pyvisa adapter** (`ola/_visa.py`): same interface as the transport, for
  USB-TMC, GPIB and VXI-11. Tested with `pyvisa-py` on sockets; **not** tested with a real VISA
  library nor on hardware.
- ✅ **Library and planner**: planner and library resolution live in `ola/` (without Qt); a single transport;
  format of the steps and of the plan agreed; item 14 (export of the plan) postponed.
- ✅ **Measurement core** (Phase 1, only new files in `ola/`, without Qt):
  `measurement.py` (class `Measurement`, `MeasurementContext`, roles, events),
  `runner.py` (thread: setup → run → teardown **always**; stop, pause, errors with code and
  traceback; derived values; listeners), `registry.py` (modules from `module.json`: discovery
  **runs no code**, the code of non-built-in modules is loaded only with explicit permission;
  unique id and file extension), `project.py` (project with `measurements[]`, one file per
  measurement, safe file names), `runs.py` (results written during the run, JSON Lines,
  readable even after a crash; CSV export), first module `ola/modules/time_log`
  (`.tlg`, drift-free sampling). Interface to the instruments: `handle.call(name,
  **arguments)`, to be connected to library + planner + executor.
- 📌 **User decisions (2026-11-03):** no backward compatibility with the old
  `.eff` (it will be rewritten and rethought: no reader nor converter) and with the old
  project format; the "Start measurement" button in the GUI will be made when the measurement types
  are defined.
- ✅ **`backend/` (C) retired** (2026-11-10): the folder, `frontend/core/c_backend.py`, its test, the
  build step of the CI and of `run.sh` were removed. `backend/sweep.c` used fixed SCPI
  (`INST:NSEL`, `VOLT`, `MEAS:VOLT?`...) against the rule "only library commands", and nothing in
  `frontend/` or `ola/` called it. The transport of `ola/` (`ola.transport`, Rust or Python) replaces it.
- ✅ **Documentation** (2026-11-03): "Engine" section in `README.md`; guides in `docs/`
  (`engine.md`, `measurement-modules.md`, `instrument-calls.md`); docstrings on all public
  elements of `ola/`; `Transport` contract (`ola/transport.py`) verified on
  all implementations. **Documentation kept aligned by tests**
  (`tests/test_docs.py`, `tests/test_transport_contract.py`): they fail if a docstring is missing,
  if a file of `ola/` is not in the README, if a `TRN-xxx` code is not in `ERROR_CODES.md`, if
  a relative link is broken or if the example of `docs/measurement-modules.md` does not work.
  Total: 201 Python tests (with the native transport and with `OLA_TRANSPORT=python`).
- ✅ **Efficiency measurement** (new `.eff`; `ola/modules/efficiency/`, `ola/efficiency_spec.py`,
  `ola/formula.py`, `ola/sweep.py`; guide `docs/efficiency.md`). User decisions (2026-11-03):
  parameters with names chosen by the user, each with a *setting* and/or *readings* (also several
  readings of the same parameter, for example from the power supply and from the datalogger); in the formulas
  `vin` is the set value and `vin@daq` the reading with that label (the choice of the reading
  is explicit); **ordered list** of parameters that can be reordered: the first one changes first and is
  the innermost sweep; for each point: wait, N readings at a chosen interval, **average of the
  readings** and formulas on the averages; if the independent reading deviates from the setting beyond the
  tolerance the measurement **stops and asks** (Retry / Cancel / Skip); validation happens
  **while the dialog is being filled in** (`validate_params`, errors with the path of the field).
  In the core: several tables of rows (`points`, `samples`), `ctx.ask` / `runner.answer`, state
  `waiting`. Tried only on simulated instruments.
  **Outputs, cooldown and power-on order** (2026-11-03): each set parameter can have an
  `output` block (calls `on`, `off` and, optionally, `state`; and `mode`): `keep_on` (default),
  `off_during_cooldown` and `always_on` ("always active"). The **cooldown** (`timing.cooldown_s`) is a
  rest of the converter **between one sweep and the next, not between points**: when the innermost sweep
  has finished its round and an outer parameter advances, the `off_during_cooldown` outputs switch off,
  it waits, then the parameters are set again and the outputs switched back on; there is no cooldown after the last
  sweep. The **power-on order** is a separate list (`power_order`, reorderable; switch-off in
  reverse order; default = order of the parameters) that **excludes** the always-active outputs: these switch on
  before everything else. If the output has a `state` call the program asks whether it is already
  on: if it is, it leaves it as is; if it is off, it switches it on; an always-active output is **never**
  switched off (neither in the cooldown nor at the end, after an error, a stop or a cancellation). A `shutdown`
  that switches it off is a validation error. An output managed by the program (to be switched off at the end of the measurement) that
  is already on at start is still switched off at the end of the measurement (user decision), but **before touching
  any instrument** a pop-up appears listing it and asks Continue / Cancel (to modify the
  file); Cancel ends the measurement as "stopped" without changing or switching off anything. The `state`
  call is needed; without it, validation warns that the check is not possible.
  **GUI, efficiency editor** (2026-11-03): Qt-free model `ola/efficiency_editor.py` (29 tests) +
  thin PyQt6 window `frontend/ui/EfficiencyEditorDialog.py` (offscreen tests with pytest-qt). Each
  field is linked to a path of the parameters; errors in red/warnings in amber on the field, list of
  problems with double click to go to the field, summary line (points, sweeps, cooldowns, time).
  Tabs: Parameters (list sortable with Up/Down), Times, Formulas, Power-on order (+ extra calls),
  File preview. Strings in `frontend/lang/modules/efficiency/{en,it,fr,es,de}.json`
  (test: same keys in all languages). Saving with errors only after confirmation.
  **GUI, run window** (2026-11-03): Qt-free model `ola/run_view.py` (`RunModel`: state,
  progress and remaining time without counting the user's waits, table, log, open questions, series
  for the charts) + thin window `frontend/ui/RunWindow.py` (Start/Pause/Resume/Stop, live table, QPainter chart without external libraries with one line for each value of a parameter, log,
  CSV export) and **pop-up for the measurement's questions** (one button per choice, the safe one is
  the default and in bold, it cannot be closed without an answer, it closes by itself if the measurement is stopped).
  Strings in `frontend/lang/modules/run/{en,it,fr,es,de}.json`. Demo with simulated instruments
  (`ola/demo_lab.py`): `python -m frontend.ui.RunWindow [--fault]`.
  **GUI, connection with the project** (2026-11-03): `ola/project_session.py` (`ProjectSession`, without
  Qt, tested) + `frontend/ui/ProjectWindow.py`: list of the project's measurements (format 2) with the
  reason if one cannot be used, New (type chosen among the modules), Edit (efficiency editor for
  `.eff`, validated JSON editor for the other types), **Start measurement** (opens the run window; results in
  `runs/` in the project folder), Rename, Remove (file kept or deleted on request), list of the runs
  with CSV export. The instruments come from the application through `connect(name) -> handle`; without it, "Start" explains that they are not connected.
  **Integration in `main_window.py`** (2026-11-03): the placeholder "Avvia Efficienza - in arrivo" is
  replaced by the **Measurements** tab (`ProjectWindow`; it does not touch the parts modified by the
  `wonderful-mccarthy` branch). The old flow (`eff_files`, list on the left) stays as it is.
  **Real `connect`** (2026-11-03): `ola/connection.py` (`ProjectConnector`, without Qt) reads the `.inst`
  and returns the handle: manual instrument (pop-up `ManualPrompter`: Done/Cancel, Cancel stops the
  measurement as "stopped", Stop closes the pop-up) or library instrument opened at its
  `visa_address` (remote mode `set_remote` for serial ones); connections kept open between the
  runs, new handle at each run with the stop event; errors in one sentence that says what to
  check. `frontend/ui/connector_setup.py` builds it for the application from the library; if the library
  or the engine is missing it gives a function that explains why. **Tried** with the real code of the
  `charming-bell` branch merged in a local worktree (45 tests + full test: project → `.inst` → library
  → simulated instrument → run finished with the data); on the branch the tests of `connection.py` are
  skipped until `ola.library`/`instrument_handle` are merged. **Not tried on real instruments.**
  Status of the branches (2026-11-03, verified): `main` contains PRs #3 and #4; PR #5 (`charming-bell`, with
  library, handle and manual instruments used by `ola/connection.py`) is open. The conflict between
  `charming-bell` and `wonderful-mccarthy` (`ci.yml`, `check_translations.py`) is resolved. This branch merges
  into `main` without conflicts: it is best to open the PR **after** PR #5, so that the tests of `connection.py` are
  not skipped.
  **Update**: PR #5 is merged into `main` and `main` is merged into this branch (without conflicts): the tests of
  `connection.py` now run (717 tests pass with the `Instruments_LIB` submodule initialised; without it,
  the library tests fail). README rows added for the files of the library.
  **Common pieces for the RF measurements** (2026-11-03, 1st part of the roadmap §6b): `ola/rf.py` (dB, insertion and
  return loss, VSWR, impedance, group delay, velocity factor, value at a frequency, level crossings, Touchstone `.s1p/.s2p` read and write),
  `ola/limits.py` (pass/fail limits: constant, line, bands; `Verdict`), CSV export of the traces and Touchstone from a
  run file (`ola/runs.py`), traces in the `RunModel`, **"Curves" tab** in the run window
  (list with checkboxes, views module/loss/phase/Re/Im/**Smith**, logarithmic X axis, limit lines
  from the trace `meta`, reading under the mouse, export) with `frontend/ui/trace_plot.py`
  (`TracePlot`, `SmithChart`, without external libraries). **Still missing among the common pieces**: an editor for each measurement type
  (today only efficiency; the others use JSON) and the comparison tool in the Tools menu.
  **Cable measurement + module-based editor** (2026-11-03, point 2 of the roadmap §6b): module `cable` (`.cbl`):
  loss of an RF cable with a VNA (calibrated beforehand by the user) in transmission (S21) or reflection
  (S11 with open/short, loss = half), in dB and dB/m, at chosen frequencies, group delay and velocity
  factor, return loss/VSWR, PASS/FAIL verdict against a limit (a failed limit is a **result**, not
  an error). Initial question about calibration and connection (pop-up with a summary of the sweep).
  Warning if the sweep is too coarse for the cable length (the phase wraps: delay and velocity factor
  cannot be computed, the loss can; the module does not invent the number). Logical calls required from the
  VNA: `set_sweep` and `read_sparameter` (contract of the `vna` category, to be written in the library).
  `ola/sim_vna.py` = simulated VNA with a cable. **Editor without code**: `form.json` next to the `module.json`
  + `ola/form_model.py` + `frontend/ui/FormEditorDialog.py` (fields with SI prefixes, module problems
  beside each field, required role without an instrument = error, conditional fields, 5 languages): the
  other RF modules reuse it. Traces with `meta.hidden` start unselected in the Curves tab.
  **Tried only with the simulated VNA**; the `vna` category in the library and the LiteVNA67 are missing.
  **Return loss / VSWR** (2026-11-03, point 3 of the roadmap §6b): module `return_loss` (`.rtl`): S11 of a
  device (antenna, adapter...) with a VNA calibrated at the port: return loss, VSWR (capped at 100),
  impedance, best and worst match, **usable bands** where the VSWR stays below a threshold
  (the band of an antenna), PASS/FAIL verdict on the return loss (minimum limit). Editor from `form.json`.
  The parts common to the modules with a VNA are in `ola/vna_common.py` (check of sweep and common parameters,
  question about calibration and connection, `set_sweep`, reading and averaging of `read_sparameter`,
  normalisation of the data); the cable module was rebuilt on them. `rf.bands_where`; `SimVna`
  now also has a resonant antenna. **Contract of the `vna` category for the library**:
  `docs/vna-calls.md` (the two calls `set_sweep` and `read_sparameter`, shape of the answer, draft of
  `schema/vna.json`), with a test that keeps it aligned with `SimVna`. Still to do: filter, antenna
  impedance (Smith chart) and the `vna` category in the library (added to the library afterwards).
  **Filter** (2026-11-03, point 3 of the roadmap §6b): module `filter` (`.flt`): response of a
  low-pass/high-pass/band-pass/band-stop filter with a VNA (S21): insertion loss, cut-off frequency or -3 dB edges
  **relative to the peak** (or to the maximum of the given passband), bandwidth, centre, Q,
  notch depth, in-band ripple, gain at chosen frequencies, group delay, return loss
  (S11 optional) and a **pass/fail mask on the gain in dB** (minimum in band, maximum out of band;
  drawn on the dB view). An edge outside the sweep is declared in the log and omitted, not
  invented. `rf.level_crossings` (crossings with direction); `SimVna` now has a Butterworth filter
  (low-pass/high-pass/band-pass/band-stop): the figures found are compared with the filter formulas.
  Run window: the Curves tab opens by itself when the result is a curve (≤ 1 row in the
  table) and the `*_hz` columns show the unit (868 MHz). Still to do: roll-off, shape factor and
  **antenna impedance** (Smith chart), then the comparison tool and the cable label.
  **Antenna impedance** (2026-11-03, point 3 of the roadmap §6b): module `antenna` (`.ant`): S11 read
  as impedance: `R + jX` as a function of frequency, **Smith chart** as the opening view (the trace asks for
  `default_view: "smith"`), series resonances (X from negative to positive: where the antenna is
  matched) and anti-resonances, best match, usable band and fractional band, and at the chosen frequencies
  the impedance and the **series component that cancels the reactance** (capacitor if X > 0,
  inductor if X < 0). It does not design a matching network nor do port extension.
  **RF amplifier** (2026-11-03, user request): module `amplifier` (`.amp`) with a two-port VNA:
  gain (peak, flatness, -3 dB band), input and output return loss, reverse isolation,
  **stability** (K, |Δ|, μ: `rf.two_port_stability`; not unconditionally stable = warning with the bands)
  and, if requested, **1 dB compression point** from a power sweep at one frequency. **Protections**:
  low `sweep.power_dbm` (warning if missing), `input_attenuation_db`, `max_input_dbm` (a power that exceeds it is an error and nothing starts),
  initial question with the reminder about the output limits, and the source power is **restored** after the
  compression test even if it fails or is stopped. It needs S11, S21, S12, S22 (updated `vna` contract) and many `set_sweep` calls with `power`.
  `SimAmplifier` (known compression) for the tests. Not measured: noise figure, IP3, harmonics.
  **Comparison tool** (2026-11-03, requested by the user as a tool in the Tools menu, not inside
  the measurement): `ola/compare.py` (without Qt) + `frontend/ui/CompareDialog.py`. Two or more run files are chosen; each run has the name saved with it (cable/filter/device) and the date. **Curves**:
  overlaid in any view (dB, loss, phase, Smith) or **difference from the reference** (other −
  reference, only where both have data) with maximum, mean and RMS; **Summary**: the figures side by side with
  the change from the reference; **Tables**: for runs with many points (efficiency) one column
  against another. Exports CSV and PNG. Entry in the Tools menu and a *Compare...* button in the project window.
  Verified on real runs of simulated cables (the differences follow the cable length).
  Still to do: comparison with a reference sample saved in the project, and the cable label.
  **Cable label and register of cables and devices** (2026-11-04, discussed and decided with the user:
  "as you recommend, use a sign and make the general version"): `ola/assets.py` (single JSON register for all
  projects, `~/.open_lab_automation/assets.json` or `OLA_ASSETS_FILE`; codes `CBL-0042` per type, **never
  reused**; atomic writing with `.bak`; damaged file reported and not overwritten; lookup from a
  scanner `OLA:cbl-2`), `ola/labels.py` (layout in mm: single, **flag** for thin cables, **sheets** with the
  positions already used skipped; normal QR with `segno`, never Micro QR; rows that do not fit are dropped from the end **and
  reported**; SVG), `frontend/ui/label_paint.py` (preview, PNG, PDF at real size; a test checks **every
  module of the QR** in the image) and the windows `AssetsDialog` (Tools > Cables and devices: cards, scanning,
  retire/delete, history with Compare, labels), `AssetEditDialog`, `LabelDialog`. The RF measurements have the
  "from the register" field (choose/write/scan; the name fills in by itself; unknown code = warning) and each
  run saves **that day's card** in the header; the comparison recognises the cables from the code.
  Choices: the loss is not a fixed datum on the label but an optional "last measurement" line to reprint; no
  direct printing (PDF at 100 %); general register (cable, antenna, filter, amplifier, adapter,
  other). Defect found from the screenshot and fixed: the estimate of the text width was too
  optimistic for capitals (now per character, checked in the tests against the real Qt width).
  **Label design per kind** (2026-11-24, with the user): one label size, a ready-made design per kind (cable, attenuator, amplifier,
  adapter, antenna, filter, converter, generic), automatic (lines) or manual (elements with position and size in mm, drag in the preview);
  the lines of the devices under test are to be refined by the user in the tool.
  Added (2026-11-25, user request): **boxes and lines** as elements of a manual design, and the layout **cable flag** (label size +
  cable diameter -> blank wrap part of pi x diameter + overlap, two equal faces with the same design, dashed base and fold lines).
  Added (2026-11-25, user request): the QR code **left out when it does not fit** + guidance under the preview (`advise`), small labels,
  **rotation** of texts (per element) and of a whole automatic design, export for other programs (SVG in mm, PNG at the printer's dpi with
  the real size, one file per label). gLabels templates are not written (a format that could not be tested here).
  Editable label templates are done (2026-11-24, `ola/label_templates.py`, `LabelTemplateDialog`): own formats with free lines and
  `{field}` places, not tied to the HTML report system. Still to do: the trend of a cable's loss
  over time, reading the QR with the camera.
  **Attenuator** (2026-11-04, user request): module `attenuator` (`.att`): attenuation (positive) of an attenuator
  as a function of frequency with the VNA, mean/minimum/maximum, flatness, slope, deviation from the nominal value,
  return loss of the two ports, verdict on nominal ± tolerance or on a mask (out of tolerance = result, not
  error); one setting per measurement (`setting`). In the register the new type **ATT** (nominal value, tolerance, maximum power and
  frequency, connectors) and the label line "main data" (`10 dB, 6 GHz, 2 W`; also `20 dB gain` for the
  amplifiers). `SimVna(attenuator_db=, attenuator_slope_db_per_ghz=)`. Guide: `docs/attenuator.md`.
  **To discuss/to do: de-embedding** (removing from the result a cable or attenuator already measured): planned first step =
  subtraction in dB on S21 only, with the warning "corrected in magnitude only" (approximation: reflections not removed);
  then possibly the complex version with Touchstone files (full S-parameters). The measured values stay saved
  and the correction is applied on top, indicating the code of the object removed.
  **Ripple and noise** (2026-11-04, before the measurements "to do" chosen by the user): module `ripple` (`.rpl`) with an
  oscilloscope (and an optional electronic load): peak-to-peak, RMS of the AC part (AC coupling and 20 MHz limit by default),
  ripple frequency and harmonics from the spectrum (Hann window), noise = RMS of what remains after removing the peaks,
  the worst among several acquisitions, verdict on `max_pp_v`/`max_rms_v` (out of limit = result),
  and **ripple as a function of the load current** (the load is switched off in teardown even after an error).
  Warnings: signal touching the edge of the screen, few converter levels (scale too coarse), fewer than 5 periods in the record, sampling below 5× the frequency. New common pieces: `ola/spectrum.py` (FFT, peaks, noise; reusable for the spectrum) and `ola/sim_scope.py`. The test against the real library showed that the memory depth accepts only discrete values per model (10k, 100k, 1M...): documented, the planner error is clear.
  Guide: `docs/ripple.md`. Not tried on hardware. To add: ripple as the input voltage varies, switching peaks as figures of their own.
  **Wiring diagram** (2026-11-04, user request: "when the measurement is initialised, a wiring diagram of the devices is shown"): `ola/wiring.py` (without Qt) reads a `wiring.json` that each module carries
  with it (it is updated together with the module): nodes (instruments and the device under test) on a grid, ports, connections with
  the cable label, notes; the texts in the 5 languages with `{parameter|default}` and `when` conditions (the amplifier
  shows the attenuator only if there is one, the cable port 2 or the open/short end, the ripple the load only with
  `conditions`); under each instrument the names linked to the role. Drawing in mm with the same primitives as the labels
  (also SVG). `frontend/ui/WiringDialog.py`: before the start a Start/Cancel question with the tick "show before
  each measurement" (remembered in QSettings), the "Connections..." button in the project window, Save SVG.
  Available for the RF, ripple and efficiency measurements (here a **typical** diagram); the time log does not have one. Guide:
  `docs/wiring.md`. To do: the pins inside the device, the datalogger channels and the shunt in the
  efficiency diagram, a printable version in the report.
  **Wiring diagram, second version** (2026-11-04, user request: better drawings, his own images, and the written list "connect X to Y"):
  `wiring.json` now has `steps` (numbered sentences, also with `foreach` over the parameters of the file:
  for efficiency "Connect channel 101 of daq1 to «vin» of the converter", for each set parameter and for each
  reading with a channel; likewise for the time log) and `images` (drawings of the user next to `wiring.json`, chosen according to the
  parameters, without extension = .svg/.png/.jpg/.webp, `{lang}` for the language, `optional` to avoid a warning if missing:
  the modules already list the expected names, see `docs/wiring.md`). Without an image the program's drawing remains. The window
  shows the image, the numbered list and the notes; `python -m frontend.ui.WiringDialog <module> [file] [language]` to try it.
  To do: a free text per parameter in the efficiency editor ("converter input, pin +") so that the sentences
  say where the cable goes instead of only the name of the parameter.
  **Line and load regulation** (2026-11-04, user choice: "let's go with 3, a datalogger can also be used instead of the multimeter"):
  a real module `regulation` (`.reg`), not a model of the efficiency measurement. Power supply + electronic load +
  voltmeter (role `meter`: any instrument that answers `measure_dc_voltage`, so
  **datalogger or multimeter**, with its own `args`: the datalogger wants `range`, `resolution` and `channels`, the multimeter
  numbers and no channels). Line test (variable Vin at fixed current: deviation in mV, % and mV/V) and load test
  (variable current at fixed Vin: % "no load → full load" and output resistance in mΩ), input read **at the converter**
  on request (it shows the drop in the cables), verdict on limits. Safety: load at 0 A before switching on
  the power supply, `safety` (maximum Vin/current) refuses before switching on anything, load and power supply
  switched off in teardown even after an error. The test on the real library found that `measure_dc_voltage` requires
  `range` and `resolution` (and the 34401A numbers, not `AUTO`/`DEF`; the HP 3478A does not have the call): documented in the form and
  in the guide. `ola/sim_bench.py` (simulated bench). Guide: `docs/regulation.md`. Not tried on hardware. To do: cross
  regulation (several outputs), over temperature, load transient (separate measurement).
  **VSWR corrected for the cable loss** (2026-11-05, user choice among the VSWR variants: "VSWR corrected for the
  cable loss"; it is the first step of the de-embedding discussed): `ola/deembed.py` (without Qt). An antenna measured at the
  end of a cable looks better matched than it is (the cable attenuates the reflection twice); with the cable already
  measured it is removed: `Γ = S11 measured / T²`. The cable is indicated with the **register code** (the project takes the last
  finished measurement of that cable and saves in the header which file it used; if there is none, the measurement does not start),
  with a cable measurement file or with a Touchstone file (.s2p in transmission, .s1p with open/short). Two modes: **complex** (with the
  phase: also corrects impedance and Smith) and **magnitude only** (only the loss: enough for VSWR and return loss; the antenna
  rejects it because the impedance needs the phase). Used by `return_loss` and `antenna` with `correction`; the raw curves stay
  next to the corrected ones. Declared assumption: well-matched cable (its reflections do not enter). If the corrected
  reflection exceeds 1 it is limited and reported. `SimVna(termination="antenna_via_cable")`. Wiring diagram and
  images 14-15. Still to do the same for the S21 parameters (filter, attenuator) and the version with transfer matrices
  (cable not well matched).
  **Two-port de-embedding** (2026-11-06, "go ahead with deembedding ideas"): `ola/fixtures.py`. A device measured
  through cables, adapters or attenuators on port 1, port 2 or both; the accessory already measured is removed (by
  **register code**: cable or attenuator, the last finished measurement of the project, saved in the header; or a
  measurement file or a `.s2p` written "as seen by the VNA", port 2 is flipped by the program). Two models:
  **matched** (`S21/(T1·T2)`, reflections divided by the round trip: right for a cable only) and **full**
  (transfer matrices `T = T1·Tdut·T2`: exact for any accessory, even unmatched; it reads all four S parameters and wants accessories with reflections: .s2p or an attenuator measurement); two modes: **complex** and **magnitude only**
  (if only the loss is known). Used by `filter` and `attenuator` with `correction`; raw curves next to the corrected ones
  (`S21_raw`, `attenuation_raw_db`); warnings if the corrected reflection exceeds 1 or the S21 exceeds 0 dB. The tests compare
  both models with exact synthetic networks (the full one recovers the device to 1e-6 with accessories misaligned on
  both ports). `SimVna(fixture1_m, fixture2_m)`. Single guide `docs/deembedding.md` (also for the one-port case).
  Images 16-17. The amplifier and the cable with accessories came later (images 32-39). To do: chains of adapters measured in pieces.
  **Placeholders for the wiring images** (2026-11-06): `docs/wiring-images.md` updated (17 images, section
  on the placeholders) and a placeholder `.svg` file for each one in the module folder, written by
  `scripts/make_picture_placeholders.py` from the list (it never overwrites a real drawing; `--check` says how far it has gone). The program **ignores** a placeholder (it contains `OLA-PLACEHOLDER`) and shows its own
  diagram until the user replaces it with their drawing (same name, or a `.png` next to it).
  **Pictures of the set-ups** (2026-12-25): the 19 pictures, and 7 more (S-parameters, component in the three connections, crystal,
  pulse on a load, efficiency with resistors), are drawn by `scripts/draw_setups.py`; the three modules that had no `wiring.json` have
  one. After a review (2026-12-25) they are 39: a loop gain, and the fixtures of a `correction` on each port of the filter, the
  attenuator, the amplifier and the cable; the calibration planes of a component are at its pads. A drawing of the user with the same
  name is never overwritten. The window writes the names of the instruments under the picture,
  and the editors of the measurements have the same in a tab *Connections*, for the parameters being edited.
  **RF measurements and the real VNA library** (2026-11-06): the library category in `main` is `network_analyzers_series` with
  `set_frequency_sweep`, `run_sweep`, `read_sparameters(sparameters=[...])` (and optional `set_if_bandwidth`, `set_source_power`; linear sweep), while my six measurements used `set_sweep`/`read_sparameter` (scale, IF bandwidth, power): with a real LiteVNA they would have failed.
  Adapter in `ola/vna_common.py` (`uses_library_calls`: checks `set_frequency_sweep` and `read_sparameters`): if the instrument
  has the library calls they are used (one sweep for all the parameters, the list goes with the reading,
  `calibrated: false` warns; `set_if_bandwidth`, `set_source_power` and `set_sweep_type` if the instrument has them), otherwise the
  simple ones (simulation). What the instrument cannot do (the LiteVNA does not have the three optional ones) is reported in the log and
  left as it is; the amplifier's **compression test**, which varies the power, works with `set_source_power` and is otherwise
  rejected before switching anything on. Corrected after checking against the real schema in the library's `main` (the draft had
  `select_sparameters`, removed). `SimVna(library_calls=True)`; a test checks
  that the six measurements give the same numbers with the two contracts and that the calls exist for the LiteVNA 62/64/67.
  `docs/vna-calls.md` rewritten (correct category). The logarithmic sweep (`set_sweep_type`) is added by the library.
  **Bode plot** (2026-11-07, user choice: "go ahead with the Bode plot, then with the VNA"): module `bode` (`.bod`) with a
  function generator and an oscilloscope. At each frequency: generator, timebase to show N periods, **one acquisition,
  two channels** (`read_waveform_full` with `stop=False` for the second) and **fit of a sine at the known frequency** on each
  (`ola.spectrum.fit_sine`, least squares: gain = ratio of the amplitudes, phase = difference of the phases; it also copes with
  noise 5 times the signal); **automatic vertical scales** (recapture if it saturates or fills too little, also taking the
  noise into account). Phase continuous along the sweep. Results: complex curve `H` (Bode), -3 dB band, peak and, with `loop`,
  crossover frequency, **phase margin** and **gain margin**, verdict on the limits (a value that is not found is not
  invented: the limit fails with the reason). Safety: generator off while preparing, maximum amplitude refused before
  switching on, switched off in teardown. The library lacks the **function_generator** category: calls proposed in
  `docs/bode.md` (`set_output_state`, `set_frequency`, `set_amplitude`, opt. `set_waveform_shape`, `set_offset`) to be added to the library. `ola/sim_bode.py` (simulated bench). Image 18. To do: different amplitude at different frequencies,
  output impedance (current injection), the oscilloscope's internal AWG as the source.
  **Time domain (TDR) with the VNA** (2026-11-07, "then with the VNA": the first of the extensions): module `tdr` (`.tdr`) and `ola/tdr.py`
  (without Qt). From S11 on a linear sweep, impulse response with a window (Hann by default) and zero padding: each reflection is a
  peak at `d = c·vf·t/2`; for each peak the complex reflection by summing the data at the exact delay (magnitude, **sign**: higher
  impedance = open, lower = short) and the impedance; **resolution** `c·vf/(2B)` and **range** `c·vf/(2·df)` declared; expected
  length → length error and **velocity factor** that fits; step response and impedance profile for a cable in
  sections (requires start = multiple of the step; below the start the phase of the first point continued backwards, DC = real part),
  verdict on the reflections **before the end** (the one at `expected_length_m`; without the length a last peak above the limit gives no verdict). `SimVna(fault_at_m, fault_gamma)`.
  Guide `docs/tdr.md`, image 19. To do: removing the cable loss from the amplitude of the far reflections, multiple echoes,
  gating to measure a single reflection. The other two VNA extensions are done (2026-11-07):
  **comparison with a "good" sample** (`ola/golden.py`, `scripts/golden_check.py`, `docs/golden.md`: tolerance on the curves as a number,
  a line over frequency or asymmetric, absolute/relative tolerance on the summary figures, minimum coverage of the sweep, verdict with
  the reasons, sample saved in `<project>/golden/`) and **trend over time of a cable's loss** (`ola/trend.py`,
  `scripts/cable_trend.py`, `docs/trend.md`: least-squares line, a real change only if the slope exceeds twice its
  uncertainty, verdict PASS/WARNING/FAIL/NOT ENOUGH DATA with the date on which the limit is reached). Then (2026-11-08): the **Reference
  sample** tab in the comparison window (the ★ reference is the sample, tolerance on the curve with the side, tolerances on the figures,
  save/open in `golden/`), the **golden-sample step of the cable measurement** (`golden.name` + `tolerances`, resolved from the project into `golden.run`, table
  `golden` and `golden_verdict` in the summary, fields in the editor) and the **Trend...** window from the cable's history (`TrendDialog`: chart
  with measurements, line and limit, verdict, CSV). Then: the sample step in all the VNA measurements (filter,
  amplifier, attenuator, return loss, antenna) with `GoldenRecorder` (one line in `run`), and the **tolerances derived from several good
  pieces** (`derive_tolerances`: maximum deviation × factor, a minimum floor, piecewise-flat line that is never narrower than the pieces
  used; button *Propose from the ticked results* and `golden_check.py --derive`). Then the step also in Bode, TDR and in the measurements with
  a table of rows (ripple, regulation, efficiency, S-parameters): `rows` = rows matched by columns (`match`) and tolerance per
  column, verdict in the `golden_result` table (`summary_row=False` + `finish(ctx)`). Also `derive_tolerances` for `rows` (from Python).
  **Redesigned (2026-11):** `.rfe` is now the efficiency engine with a `load` parameter (same file format and editor as `.eff`, kits resolved inside the load, `LoadPanel` in the editor); the description below is the previous design, of which the schematic, the relays and the power check remain. Still to do: the generator of resistor combinations for a range of output current.
  **Efficiency with a resistive load** (2026-11, `resistive_efficiency`, `.rfe`, `ola/resistors.py`, `ola/resistor_kits.py`): the efficiency of a
  converter on real resistors written down by the user (single, series / parallel, nested), each with tolerance, power rating and the relay
  of a multiplexer. The load is connected by hand (the question gives the values in words and a **schematic**, drawn by `ola.resistors.schematic`
  and shown in the question dialog) or through the relays of a datalogger module / switch unit, with the supply off while it changes. `Pout =
  Vout^2 / R` with the range the tolerances allow (verdict on the lowest efficiency), or **measured** with a shunt in the output line
  (`iout_reading`): then the resistors are a check (`r_measured_ohm`, `r_in_tolerance`). The power in each resistor is checked against its
  rating before the run (`safety.max_vout_v`) and on every reading. **Kits of resistors** (`Tools > Resistor kits...`): the bench's power
  resistors saved once and used as `{"kit": "PWR", "ref": "R22"}`; the project writes the values into the header of the run. To do later:
  resistors with a **code of their own and a measured value** like the cables (power resistors drift with the currents they carry, so the
  value needs measuring again from time to time), a reading of the relays back, and derating of the power with temperature.
- ⏳ Not done yet: trying the `connect` on real instruments (requires the library/handle branch to be merged),
  module and fields for the LiteVNA67 text serial (`until`/`lines`/`size`/`flush`, awaiting the device data), driver system for AD2/AD3, wheel pipeline and CI.

```{toctree}
:hidden:

Design plan <plan>
Proposal: instrument identity <proposals/instrument-identity>
Proposal: shared archive <proposals/shared-archive>
```
