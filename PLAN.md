# PLAN – Open Lab Automation as a generic measurement platform

Design decisions of the project (the status of the work is in [`docs/project-status.md`](docs/project-status.md)).
Items marked ❓ are still to be decided.

## 1. Goal

Move from "remote instruments + one efficiency measurement" to a generic
software in which:

- a **project** contains **several measurements** of different types (e.g. project "Pippo":
  efficiency + transient response + ripple);
- each measurement has **its own file**, with an extension that depends on the type;
- measurements are **modules**: some built in, others written by the user;
- efficiency remains the reference measurement (the project was born for it), but today it is
  **not yet validated on hardware** → it must be tried, not only ported.

Decisions already taken:

- **No backward compatibility** with the old `.eff` / `.was` / existing projects
  (the software is not in use yet). The format can be changed freely.
- Modular architecture: built-in base modules + user modules.
- **One file extension for each measurement type** (easy to recognise, copy, delete).
- **Minimum latency**: evaluated with a benchmark (see §4); orchestration in Python,
  native layer (Rust) for the transport.
- **Modules never speak SCPI**: they ask a generic instrument for actions
  ("supply → 20 V, ON") and the software translates them into the correct commands,
  with limit checks (§5).

## 2. Vocabulary

```
Project ─┬─ Instruments (.inst)             ← shared by all measurements
         ├─ Measurement "Efficiency" (.eff)  ┐
         ├─ Measurement "Transient" (.ltr)   ├─ each = instance of a measurement Type (module)
         └─ Measurement "Ripple" (.rpl)      ┘
                └─ Run (execution) ─ Points / Waveforms / Traces
```

- **Measurement type** = a module (code + parameter schema + editor).
- **Measurement** = configured instance of a type, saved in its own file.
- **Run** = a single execution of a measurement, with the data it produces.

## 3. Project format (new)

> **Implemented** in `ola/project.py` (description: `docs/engine.md`). Differences from this
> initial schema: the project file also has `"format_version": 2`; the old format
> (`eff_files`/`was_files`) is rejected with a clear error; file names
> must be simple names (no paths, `..` is rejected).

The project JSON replaces the `eff_files`/`was_files` lists with (`was_files` became `scope_settings` afterwards, issue #95):

```json
{
  "project_name": "Pippo",
  "inst_file": "pippo.inst",
  "measurements": [
    {"id": "m1", "type": "efficiency",     "name": "Efficiency",  "file": "efficiency.eff"},
    {"id": "m2", "type": "load_transient", "name": "Transient",   "file": "transient.ltr"}
  ]
}
```

Each measurement file has a common header
(`type`, `module_version`, `api_version`, `role_bindings`) and a `params` body
defined by the module. Today's global `control_variables`/`measure_variables`
become the responsibility of each individual measurement.

## 4. Latency and layered architecture

### 4.1 Measurement on the current code (loopback, fake SCPI instrument, 300 queries)

| Implementation | Median | Max |
|---|---|---|
| Current C backend (`send` command + `send` "\n", without `TCP_NODELAY`) | **44 000 µs** | 67 ms |
| Pure Python, same scheme (2 `send`, without `TCP_NODELAY`) | **44 000 µs** | 72 ms |
| Pure Python, 1 `send` + `TCP_NODELAY` | **32 µs** | 0.7 ms |

Conclusions:

1. The bottleneck is **not the language**: C and Python give the same result.
   The cost is the combination of Nagle + delayed ACK, which adds ~44 ms to every
   query. It is a bug of the current backend (`instrument_send` makes two `send` calls and lacks
   `TCP_NODELAY`): fixing it gains a factor of ~1000.
2. With the correct transport, Python's overhead is tens of µs. On a real
   instrument a query costs 1–50 ms (network + measurement time / NPLC): the host language
   accounts for less than 1 % of it.
3. Where the language really matters: **jitter** (GIL, GUI thread, GC) when two
   actions must happen at a controlled time distance, and **throughput** in
   fast streaming/logging. For these, native code with its own thread, without the
   GIL, is needed. For true synchronisation, however, the best solution remains
   **delegating to the instrument** (hardware trigger, buffer, list mode), not to the host.
4. The current C backend only does raw TCP: USB, GPIB and serial (mentioned in the README) do not
   exist in the backend, and the SCPI commands of the sweep are hardcoded instead of coming from the
   library. The state is global and not thread-safe.

### 4.2 Choice: hybrid Python + Rust (✅ decided)

| Layer | Language | Task |
|---|---|---|
| Measurement modules, runner, UI | Python | Measurement logic, no tight timing constraints |
| Generic instrument + limits; SCPI translator **or** driver (§7.1) | Python (first version) | Driven by the library, easy to extend |
| Transport (TCP/LXI, then USB, serial, GPIB/VISA) | **Rust** | `TCP_NODELAY`, a single write, buffered reads, timeouts, thread-safe |
| Sequence executor | **Rust**, *not planned* (see §4.3) | Compiled sequence run in a native thread without the GIL; to be reconsidered only if a real case emerges |

Why Rust instead of C: the existing C code is small (≈430 lines) and must be rewritten anyway;
Rust gives memory and thread safety, ready-made crates for serial/USB, and precompiled
wheels (maturin/PyO3) that spare the user from installing a compiler
(today `gcc` is needed). Cost: contributors must be able to read Rust.
The former C backend was replaced by the Rust transport and removed (`backend/` and
`frontend/core/c_backend.py`, 2026-11-10).

Until the native layer exists, the transport can be Python (`socket`
with `TCP_NODELAY`, or `pyvisa` for USB/GPIB). The `Transport` interface is unique, so the
replacement is transparent for the modules.

### 4.3 Critical case: load impulse tests

The only case with tight timing, for now, is the load impulse/step test
(transient module, `.ltr`, and the Pulse Generator). Reasoning:

- The impulse **is not generated by the host**: the electronic load produces it internally
  (dynamic mode: levels, frequency, duty, rise/fall). The host does not have to switch
  anything at a given time, so Python's jitter does not affect the shape of the impulse.
- The timing that matters is between **load and scope**. It is obtained with the
  oscilloscope trigger on the edge (output voltage, current probe or the load's trigger
  output), not with software synchronisation.
- The host is left only with the **order of operations**, which tolerates latencies of ms:
  configure the load (dynamic, still off) → configure and arm the scope →
  wait for "armed" → enable the load → wait for the acquisition → read the waveform.
- For a single step (not periodic) the method is the same: scope in
  single-shot, armed, then step. If the load has no suitable step/dynamic mode,
  it is a limit of the instrument, to be declared in the library as a missing capability
  (and the module rejects the measurement with a clear error).

Conclusion: **no native sequence executor is needed**. Rust is limited to
transport (low latency for queries/waveforms, thread-safe). It will be reconsidered only if a
future module really requires software actions at a controlled time.

**Development rule:** optimise with numbers. A benchmark of latency and jitter is added to the repository (like the one above, plus a simulated instrument), and only what the benchmark shows to be insufficient is moved to native code.

## 5. Module system

> **Implemented** in `ola/measurement.py`, `ola/runner.py`, `ola/registry.py`; guide for
> those who write a module: `docs/measurement-modules.md`. Differences from the initial design
> below: `validate(self)` takes no arguments (it uses `self.params`); the roles are objects
> `Role(name, category, required, multiple)` read from `module.json`, not a map of
> `Capability`; stopping is checked with `ctx.checkpoint()` / `ctx.sleep()` (not
> `should_stop()` / `pause_point()`); the manifest has `entry` (`file.py:Class`); the folder of the
> built-in modules is `ola/modules/` (not `frontend/measurements/builtin/`); `schema.json` and
> `editor.py` do not exist yet (`params_schema` is in the manifest and is not applied).

### 5.1 Structure of a module

```
mymodule/
  module.json     # manifest: id, name, version, api_version, file extension (UNIQUE),
                  #           required instrument roles, Python dependencies
  measurement.py  # class implementing the Measurement interface
  schema.json     # parameter schema → editor generated automatically
  editor.py       # (optional) custom Qt editor
```

**Extensions:** each measurement type has its own (`.eff` efficiency; proposals: `.bode`,
`.rpl` ripple, `.ltr` transient, `.tlg` logging, `.spc` spectrum, `.vna`). The
registry rejects two modules with the same extension; user modules must
declare their own.

Search locations:

1. `frontend/measurements/builtin/` – built-in modules;
2. user folder (e.g. `~/.open_lab_automation/modules/`);
3. `modules/` inside the project (modules specific to that project).

### 5.2 `Measurement` interface

```python
class Measurement:
    required_roles: dict[str, Capability]   # e.g. {"generator": "awg", "scope": "scope"}
    def validate(self, params, bound_instruments) -> list[ValidationError]
    def setup(self, ctx)            # configure instruments, safe initial state
    def run(self, ctx)              # measurement loop; uses ctx.emit_point / ctx.emit_trace,
                                    # checks ctx.should_stop() / ctx.pause_point()
    def teardown(self, ctx)         # ALWAYS called: puts the instruments back in a safe state
    def derived(self, data)         # computed quantities (efficiency, etc.)
```

The `ctx` (context) is provided by the framework: access to instruments, data output,
progress, log, cancellation. The module does **not** open windows nor write
files directly.

### 5.3 Generic instrument, roles and capabilities (the key point)

**The module knows neither SCPI nor the model.** Python (module) → generic API →
OpenLab translates into SCPI from the library **or** passes the call to a driver
(§7.1) → transport:

```python
psu = ctx.instrument("psu")        # role → real instrument from the .inst
psu.set_voltage(20.0)              # OpenLab: checks limits, translates, sends
psu.output(True)
v = dmm.measure_voltage()
```

If the value exceeds the instrument's limits (e.g. 20 V on a 15 V supply)
OpenLab **sends nothing** and raises an error with a standard code
(`[INST-xxx]`, to be added to `ERROR_CODES.md`), which the runner shows and which sends
the measurement to `teardown()`. The module cannot bypass the limits.

A measurement does not say "use the Keysight 34972A": it says "I need a *function
generator*, an *oscilloscope*". The user assigns the roles to the instruments of the
`.inst`. Instruments declare their **capabilities** in the library (e.g.
`awg`, `scope`, `dmm`, `psu`, `eload`, `spectrum`, `vna`, `power_meter`), with
the SCPI commands defined by the library (as today) or, for proprietary
instruments, with a driver (§7.1).
In this way the same module works with different instruments, and a new instrument
is added only by extending the library.

### 5.4 Safety of user modules

A user module is arbitrary Python code that drives hardware: it must be
declared explicitly (warning on first load, list in
Settings, option to disable them). The framework guarantees
`teardown()` even in case of error/stop, and the safety limits of the
instruments (max V/I/P from the library) are applied in the instrument layer,
not left to the module.

### 5.5 UI

- "Add measurement" dialog that lists the available types.
- Generic editor generated from `schema.json` (fields, ranges, units, validation).
- A single **Run** panel for all types: start/stop/pause, progress,
  live chart, data table, export.

## 6. Planned measurements

| # | Measurement | Instruments (roles) | Notes |
|---|-------------|---------------------|-------|
| 1 | **Efficiency** (built in) | PSU/source, eload, DMM/datalogger (or power meter) | Nested sweep as today. **To be validated on hardware.** |
| 2 | **Bode plot** | AWG + scope, or VNA | Frequency sweep, gain/phase. With injection for loop gain; direct VNA mode. |
| 3 | **Ripple and noise** | Scope (opt. spectrum analyzer) | Bandwidth limited to 20 MHz, p-p, RMS, ripple spectrum. |
| 4 | **Logging over time** | Datalogger/DMM/thermocouples | Several channels, configurable interval, incremental writing, live chart. |
| 5 | **Load transient response** | Eload (dynamic) + scope | Reuses the logic of the Pulse Generator; measures overshoot/undershoot and settling time. |
| 6 | Spectrum / emissions | Spectrum analyzer | Traces, markers, peak search. |
| 7 | Network analysis (S-param) | VNA | S11/S21, Touchstone export. |

Next candidates (low cost, reusing the same building blocks): line and load regulation,
PSRR, output impedance, I-V curve, power-on/power-off sequence.

## 6b. RF measurements and roadmap

Decisions of 2026-11-03 (discussion with the user):

- **A real module for each measurement**, separate and updatable separately (no "does-everything" module
  with modes). The common functions live in shared libraries without Qt (`ola/rf.py`...), not in the modules.
- **Measurements with the VNA** (the VNA arrives calibrated from the user, who calibrates on the instrument;
  the module only shows a reminder "is the VNA calibrated?" with Continue/Cancel). The reasoning is general,
  not about the limits of a single VNA: 1. **cable characterisation** (S21 as the main mode, S11 with
  open/short as the second: loss in dB, values at chosen frequencies, dB/m, group delay and velocity
  factor, check against a limit); 2. **return loss / VSWR**; 3. **filter** (passband, -3 dB cut-off,
  ripple, out-of-band attenuation, Q); 4. **antenna impedance** (Z = R + jX, Smith chart,
  resonance, band at VSWR < 2).
- **Common pieces to do first**: measurements that produce curves (traces) in the run window;
  trace chart (logarithmic X axis, amplitude/phase/Re/Im, several curves, markers, limit lines,
  **Smith chart**); **CSV export of the traces and Touchstone** (`.s1p`/`.s2p`); RF calculation
  functions (dB, VSWR, impedance, group delay); pass/fail verdict with limits per
  frequency or band; one editor for each measurement type (today only efficiency).
- **Order**: 1. common pieces; 2. cable; 3. return loss, filter, antenna; 4. (measurement models:
  line/load regulation, I-V curve); 5. ripple, Bode, transient; then spectrum, battery discharge.
- **Report**: for now only **CSV** (and Touchstone). An **HTML report saveable as PDF, with a
  customisable template**, is postponed until the measurements work and the software is in beta (entry
  in the "Future features" section of the README).
- **Comparison of results** (e.g. two cables): not inside the measurement, but as a **tool in the Tools menu**
  (like the Hex/Dec converter): two results are chosen and overlaid.
- **Cable label** (tool in the Tools menu): generate a label template to print with the data that
  identify the cable, to link each measurement to its cable. To be designed **after** the measurements
  of section 3 (return loss, filter, antenna).
- **Measurement models** (pre-filled files chosen from "New measurement"): line/load regulation and I-V
  curve are the efficiency module with other formulas; battery discharge requires a stop condition
  (minimum voltage) which the module does not have today.

Instruments still missing: `vna` category in the library (LiteVNA67 data pending; starting with a
simulated VNA), function generator and spectrum analyser categories, drivers for Analog Discovery,
testing any measurement on real hardware.

## 7. New instruments to add to the library

High priority (needed for measurements 2–7):

- **Function generator / AWG** – essential for Bode and transients.
- **Spectrum analyzer** (required).
- **VNA** (required).

Medium priority:

- **Standalone bench multimeter (DMM)**, in addition to the datalogger.
- **Power meter / power analyzer** (Yokogawa WT, etc.): true power measurement
  for a more accurate efficiency measurement, especially on AC / distorted waveforms.
- **Source-Measure Unit (SMU)**: I-V curves, characterisation.

Low priority / future:

- **LCR meter / impedance analyzer** (characterisation of capacitors and inductors).
- **Programmable AC source**.
- **Frequency counter**.
- **Relay matrix / multiplexer** (several measurement points with a single instrument).

### Categories to add to the library (✅ approved list)

Today the library has: `power_supplies`, `dataloggers` (+ `datalogger_modules`), `switch_units`,
`multimeters`, `oscilloscopes`, `electronic_loads` (keys `*_series`). Proposal of new
categories, each with its own **set of generic actions** (the "verbs" that
the modules will use, mapped to SCPI in the library) and its own declared **limits**:

| Category | Generic actions (examples) | Declared limits |
|---|---|---|
| `function_generator` | waveform, frequency, amplitude, offset, output on/off, 50 Ω/HiZ load, sweep, burst | max Vpp, max f |
| `spectrum_analyzer` | centre/span, RBW/VBW, reference level, trace, marker, peak search | f range, max input level |
| `vna` | f start/stop, points, IFBW, power, S parameter, calibration, complex trace | f range, max power |
| `multimeter` | function (V/I/R…), range, NPLC, trigger, reading | range per function |
| `power_analyzer` | V/I/P/PF, integration, range, filter | max V/I |
| `smu` | force V/I, compliance, measure V/I, sweep | max V/I/P |

Lower priority, but to be created as categories anyway: `lcr_meter`,
`ac_source`, `frequency_counter`. (`multimeter` and `switch_matrix` already exist in the
library as `multimeters_series` and `switch_units_series`.)

**For now only categories, no instrument in the library:** the categories are created
empty. Exceptions, as a test bench (§7.1): the **LiteVNA67** (category `vna`) and,
later, the **Analog Discovery 2** (composite device).

### 7.1 Non-SCPI instruments: LiteVNA67 (commands over serial) and Analog Discovery 2/3 (driver)

Many hobbyist instruments are not SCPI. They are a primary target of the project and
fall into two different cases:

1. **LiteVNA67** (same protocol as the LiteVNA64): it is controlled with **strings over
   serial**. It is compatible with the current structure of the library (like the
   HP datalogger with serial interface): for each action the library contains the
   string to send. No driver is needed.
2. **Analog Discovery 2 and 3** (Digilent): they are driven only with the **WaveForms SDK**
   (runtime installed on the PC), not with text commands. For these a
   **driver** is needed. The same driver family for AD2 and AD3.

> To be verified in the field: the real protocol of the LiteVNA67 (text and/or binary; the
> author will send VID/PID and information) and the functions of the WaveForms SDK.

#### Two access modes

(Vocabulary shared with the instrument library: `access` = `scpi` | `driver`. `scpi` means "text step plan run by the generic executor" and also covers non-SCPI text protocols such as the LiteVNA.)

| `access` | Who speaks to the instrument | What the library describes | Examples |
|---|---|---|---|
| `scpi` | OpenLab's generic translator | Table verb → string to send (SCPI or not), transport (LAN, serial, …), how to interpret the answers, limits | SCPI instruments, HP serial datalogger, **LiteVNA67** |
| `driver` | **A driver** (code, one per family) | Identity, capabilities, limits, detection, **driver name** | **Analog Discovery 2/3** (WaveForms family) |

The key point: **in both cases the measurement module sees the same interface**.
The command translator and the drivers implement the same contracts per category
(`PowerSupply`, `Scope`, `FunctionGenerator`, `Vna`, …):

```python
class Vna(Protocol):                       # contract of the "vna" category
    def set_sweep(self, f_start, f_stop, points, ifbw=None, power_dbm=None): ...
    def read_sparam(self, name: str) -> ComplexTrace: ...   # "S11", "S21", ...
```

The command translator generates strings (SCPI for an oscilloscope, the commands of the
LiteVNA for the VNA); the AD2 driver calls the SDK. The module writes
`vna.read_sparam("S21")` and that is all.

#### Where things live

- **Library (JSON, data only, no code):** identity, categories/capabilities,
  declared limits, detection rules (USB VID/PID, port name) and, for `driver`,
  the **driver id**. For `scpi`: the strings and the rules for interpreting the answers. A data repository must not be able to run code on the user's PC.
- **Drivers (Python code), only for the instruments that need them:** in this repo (`frontend/drivers/`, built in) or in
  a user folder. They use **the same mechanism as the measurement modules**
  (manifest, `api_version`, registry, warning for third-party code): the system has two
  kinds of module, *measurement* and *driver*.
- If the library cites a driver that is not installed, the instrument appears as **not
  supported** with a clear message, not as a runtime error.

Example of an `scpi` entry (LiteVNA67 over serial, indicative schema):

```json
{
  "id": "litevna_67", "name": "LiteVNA67", "access": "scpi",
  "connection": {"transport": "serial", "usb": {"vid": "TODO", "pid": "TODO"},
                 "baud": "TODO", "terminator": "TODO"},
  "capabilities": {
    "vna": {"f_min_hz": "TODO", "f_max_hz": "TODO", "points_max": "TODO"}
  },
  "commands": {
    "vna.set_sweep": "TODO  (command with placeholders {f_start} {f_stop} {points})",
    "vna.read_sparam": {"send": "TODO", "parse": "complex_lines"}
  }
}
```

Example of a `driver` entry (Analog Discovery, indicative schema):

```json
{
  "id": "analog_discovery_2", "name": "Analog Discovery 2", "access": "driver",
  "driver": "digilent_waveforms",
  "requires": ["WaveForms runtime"],
  "capabilities": {
    "scope": {"channels": 2, "...": "from datasheet"},
    "function_generator": {"channels": 2, "...": "from datasheet"}
  }
}
```

Limit of the `scpi` model: if the LiteVNA answers are **binary** or require
parsing that cannot be described with the standard rules (float, list of floats, lines of
complex numbers, binary block with header), an extension of the answer format is needed,
or, as a last resort, a small driver. This is decided when the real answers of the device are seen.

The real values (VID/PID, ranges, points) must be taken from the device and the manual;
here they are placeholders.

#### Composite instruments: one device, several logical instruments

The AD2 is a 2-channel oscilloscope, a 2-channel waveform generator, ± power supplies, a voltmeter, digital I/O, a logic analyser, an
impedance analyser… in **a single USB device**. The library today has "one type per model":
it must be extended to **several capabilities per model**. In the `.inst` the device is inserted
once and **exposes logical instruments** (`ad2.scope`, `ad2.awg`, `ad2.psu`, …) to which the
roles of the measurements are assigned. Two rules follow:

- **Shared session:** the device is opened only once and all the logical instruments
  share it, with a lock (one device = one handle, used by only one measurement
  at a time).
- **Hardware synchronisation:** the AD2 can start scope and generator together
  (cross triggers). The capabilities expose options such as
  `scope.trigger_source = "awg"`, used by modules such as Bode and transient; for
  separate instruments the external trigger is used. This solves in hardware the
  timing problem of the impulse tests (§4.3).

#### What stays the same (and is guaranteed above the driver)

- **Limits:** the check (e.g. voltage > declared maximum) sits in the **generic
  instrument layer, above** the drivers. A driver cannot bypass it, so safety is
  identical for SCPI and for drivers.
- **Errors:** drivers raise the standard `[INST-xxx]` errors; a missing dependency (e.g. WaveForms not
  installed, serial port busy) = explicit error with instructions.
- **Automatic detection:** for USB devices `Add instrument` can list the
  connected ones (VID/PID, WaveForms `enumerate`) instead of asking for an address to be typed.
- **Simulation:** every contract has a simulated implementation to develop and
  test without hardware (already planned in Phase 0).

#### Impact on Rust

- The Rust transport serves all the `scpi` instruments (LiteVNA serial, HP datalogger
  TCP/LXI and serial): serial and binary reads are in scope from the start.
- The `driver`s that **use a third-party SDK** (AD2/AD3, WaveForms) call it
  directly (ctypes/Python binding) and do not go through the Rust transport: there is no
  byte stream to handle.

#### Test bench

The plan uses the author's two real instruments as validation of the architecture:

1. **LiteVNA67** → first `vna` instrument in `scpi` mode over serial (validates
   the format of the answers and the serial transport).
2. **Analog Discovery 2** (then 3) → first `driver`: composite instrument: `scope` + `function_generator`
   (+ `psu`/voltmeter) → allows trying **Bode**, **ripple** and **transient**
   without other hardware.

### 7.2 The existing library already defines the "verbs"

How the instrument library (`instruments_lib`, a separate repository) is used by this plan:

- **The generic verbs are the call names of the library** (`COMMAND_NAMES.md`):
  `set_voltage`, `read_voltage`, `output_on`, `set_mode`, `set_trigger_level`,
  `query_waveform_data`… with *mandatory* and *optional* calls per category.
  There is no need to invent a second vocabulary: the Python contracts of the categories
  (`PowerSupply`, `Scope`, …) are a thin layer on top of these names, and for the
  `driver`s (AD2/AD3) they must implement the same names.
- **Rule of the library, to respect in the code:** the software never builds SCPI
  strings; a missing call means "not supported by this instrument", never replaced by a guessed
  string. It is translated into an explicit error `[INST-xxx]` ("call not supported"), not into an attempt.
- **Structure of a call:** `set` / `query` with `syntax` (placeholders `{name}`),
  `args`, `return_type` (`string|int|float|binary`) and `parameters` (`type`, `values`).
  `return_type: binary` corresponds to `read_block()` of the transport.
- **Per-model override** (`replace` / `null` = removed / `{"patch": …}` deep-merge):
  the resolution is in `LoadInstruments.resolve_model_commands()`. The instrument layer
  must use that resolution, not duplicate it. Today it sits in `frontend/core`, which
  imports PyQt6: it must be extracted into a module without Qt (e.g. `ola/library.py`) with
  `LoadInstruments` as a thin wrapper.
- **Limits** read from `capabilities` (e.g. `voltage_output.min/max` per channel, for power supplies; `max_voltage_v`, `max_current_a`, `max_power_w` for loads): the basis of the
  "20 V on a 15 V supply" check.
- **Calls with several commands** (some instruments need two for the
  same action): the executor must treat a call as a **sequence of steps**, not as a string. Points that had to be decided: (a) exact schema (list of steps? steps with `query`?); (b) the steps must be sent
  **atomically** (e.g. `INST:NSEL 2` then `VOLT 5`: another thread must not be able to change channel in the middle → a lock per instrument in the generic layer,
  not only per single query); (c) whether the library can indicate that the steps can be joined in a single message (separator `;`) to reduce latency, or whether
  they must always be sent separately (safe default: separate).
  Note: the removed `backend/sweep.c` did this by hand (`INST:NSEL` + `VOLT`).
- **Connection types** of the library: `LXI`, `USB-TMC`, `SERIAL`, `GPIB`, with
  VISA-style addresses. The Rust transport covers today **raw TCP (port 5025) and
  serial**. Gaps to close: **USB-TMC** and **GPIB** (via `pyvisa` as an alternative
  implementation of `Transport`, or `rusb` for USB-TMC), and the fact that
  `TCPIP0::ip::inst0::INSTR` is **VXI-11**, not a raw socket: not all LXI instruments
  accept socket 5025 (some only VXI-11/HiSLIP). The library should
  indicate which mode/port to use for each model.

The same work must be done for the existing categories: list the generic verbs that
were scattered across `RemoteControlTab` and the removed `sweep.c`.

Every new instrument requires: type + capabilities in the library, SCPI commands
in the JSON, a configuration dialog and (if needed) an extension of the `.inst` editor.

## 8. Data

- Generic `Run` model (renaming of `SweepSession`), with:
  `run_id`, `measurement_id`, `started_at`, parameters used (snapshot),
  instruments used.
- Three kinds of data besides scalar points: **time series**, **waveforms/traces**
  (scope, spectrum), **complex data** (VNA, Bode).
- Incremental saving during the run (a crash does not lose everything).
- CSV export in every case; other formats (Touchstone, xlsx) per module.
- Derived quantities as formulas between variables (e.g. `eta = Pout/Pin`).

## 9. Development phases and status

The phases and the progress log (what was built, when, what is still to do) are in
[`docs/project-status.md`](docs/project-status.md). This file keeps the design decisions.

## 10. Open points

- ✅ Rust for the native layer (transport).
- ✅ Category list approved; only categories, no instrument except the VNA.
- ✅ Impulse tests: handled by the dynamic mode of the load + scope trigger (§4.3).
- ✅ `thermal_chamber` removed from the categories.
- ✅ LiteVNA67: `scpi` mode over serial, like the current instruments (§7.1).
- ✅ AD2/AD3: `driver` category with mandatory WaveForms runtime.
- ❓ **Design of the driver system** (interface, session lifecycle,
  detection, runtime installation): to be discussed.
- ❓ **Where the drivers live**: proposal = code in the OpenLab repo / user folder,
  JSON library data only. To be confirmed.
- ❓ **LiteVNA67**: the author will send VID/PID, protocol and specifications (pending).
- ❓ **Model of composite devices** in the `.inst` and in the library (§7.1).
- ✅ Generic verbs = library call names (§7.2); only those of the new categories remain to be defined,
  in the library repository.
- ✅ **Calls with several commands** (§7.2): `write`/`query`/`read`/`delay` steps under a lock per
  instrument; joining with `;` is left out of v1.
- ✅ **Connections**: USB-TMC/GPIB/VXI-11 via pyvisa (`ola/_visa.py`, tried only with `pyvisa-py`);
  the mode for each model (raw socket / VXI-11 / serial) is declared by the library in the `interface` block
  (done). Open: `rusb` for native USB-TMC (not necessary now).
- ✅ **Extraction** of `resolve_model_commands()` into a module without Qt: done (`ola/library.py`).
- ❓ **Instrument library**: `Instruments_LIB` is a separate repo (`instruments_lib`):
  the new categories must be created there in coordination with this repo.
- ✅ **User modules**: Python only; loading a non-built-in module requires explicit permission
  (`allow_user_code`), discovering it does not. Documented in `docs/measurement-modules.md`.
- ❓ **Freeze `api_version` 1** (`Measurement` / `ctx` interface): to be done before promising compatibility to modules written by others.
- ❓ **Languages**: each module carries its own optional `lang/` (proposal).
- ❓ **DUT archive** (devices under test: antennas, filters, converters, generic): designed in §12, to be built in stages.
- ❓ **Package signing**: postponed until the repository moves to the Open Lab Instruments organization; the publisher identity and the CI set-up depend on it (§11).
- ❓ **Windows installer**: file associations and the other ideas are listed in §13; what is done is described there.


---

## 11. Package signing

Status: ❓ **postponed until the repository moves to the Open Lab Instruments organization.** Today
the Windows installer and executables are not signed (SmartScreen and some antivirus programs warn)
and the Linux files have no signature; see `packaging/README.md` for how the packages are built.

### Why wait for the move

A signature ties the package to an *identity*. What is tied to what:

| Part | Tied to | Consequence of moving the repository |
|---|---|---|
| Windows code-signing certificate (Authenticode) | the **validated publisher** (a person or a legal organization), shown by Windows as "Publisher" | **Not to the repository URL.** The same certificate keeps working after a move. But the name it shows is the publisher: if the project will be published by the organization, ask for the certificate **for the organization** from the start, or the name users see will change later. A GitHub organization alone may not be accepted as a legal entity: check what the certificate authority asks for. |
| What lets the CI use the certificate: SignPath project / Azure Trusted Signing federated credential (OIDC subject `repo:<owner>/<name>`) / GitHub Environment secrets | the **repository** (owner and name) | Must be set up again after a move or a rename. |
| GitHub build attestations (`actions/attest-build-provenance`) | the repository and the workflow that built the file | Files signed before the move keep the old repository in their attestation; users verify against that name. |
| GPG key that signs `SHA256SUMS` | the **project** (a key identity), not the repository | Independent of the move; publish the public key on the project site. |

So moving the repository does not by itself mean a new certificate, but the publisher decision and
the CI set-up depend on where the project ends up. Doing it once, after the move, avoids packages
signed under a name that changes and a configuration that has to be redone.

### Options for Windows (conditions and prices change: check before choosing)

| Option | Notes |
|---|---|
| **SignPath Foundation** | free for open-source projects; applied for; integrates with GitHub Actions; asks for an open-source license (GPL is fine) and builds made in CI, as ours are. First to try. |
| **Azure Trusted Signing** (Microsoft) | no hardware token, a few euros a month; eligibility depends on country and on person/organization. |
| **OV/EV certificate with cloud signing** (SSL.com eSigner, DigiCert KeyLocker, Sectigo...) | works anywhere, costs more. Since 2023 the private key must live on hardware or in a cloud HSM: a `.pfx` file in a CI secret is no longer possible. EV no longer skips SmartScreen: reputation is built with downloads. |

Whatever is chosen: use an RFC 3161 **timestamp** (the signature stays valid after the certificate expires), and let only `main` and the tags reach the signing credentials (GitHub Environment with required reviewers; secrets are not available to forks).

### Where to sign in the pipeline (`scripts/build_package.py`, `.github/workflows/package.yml`)

1. `OpenLabAutomation.exe` and `ola-selftest.exe` (optionally the `.dll`/`.pyd` of the bundle) **before** the zip is made, so that the zip holds signed files: after `bundle`, before `archive`.
2. The installer `-setup.exe` after `iscc`; with the `SignTool=` directive of Inno Setup the uninstaller is signed too.
3. Linux: detached **GPG signature of `SHA256SUMS`** (`SHA256SUMS.asc`) in the publish job, and the build attestation of all the files. `.deb`/`.rpm` can be signed with nfpm, but that only matters with an apt/dnf repository that publishes the key. The Arch `PKGBUILD` needs nothing (git sources; signed tags can be checked with `validpgpkeys`).

### To do after the move

1. Move the repository and update every URL: `frontend/appinfo.json`, `packaging/` (`nfpm.yaml`, `installer.iss`, `PKGBUILD`, `README.md`), `.gitmodules` if `Instruments_LIB` moves too, the notes in `AGENTS.md` and `CLAUDE.md`, `.github/CODEOWNERS`.
2. Decide the publisher (the organization, if it can be validated; otherwise a person) and write it in `AppPublisher` of `installer.iss`.
3. Apply for SignPath Foundation (or choose another option above).
4. Create the GitHub Environment and the credentials of the chosen service.
5. Add the signing steps (above) to the workflow and to `build_package.py`; create the GPG key for `SHA256SUMS`.
6. Try on a pre-release tag (`vX.Y.Z-rc1`) and check the result on a clean Windows machine (signature details of the file, SmartScreen).
7. Say how to verify the packages in `packaging/README.md`, and remove the "not signed" notes from `AGENTS.md`, `CLAUDE.md` and `packaging/README.md`.


## 12. Devices under test (DUT archive)

Decided with the user (2026-11-17). Two different things were mixed under one name, "cables and devices".

**Components** (`ola/assets.py`, the window *Tools > Cables and devices*): cables, low-noise amplifiers, attenuators and
adapters. They are **not instruments**: they are not in the `.inst` file and are not a role of a module. They sit in the signal
path and **have an effect on the measurement**, so a measurement can name them and use them for a **correction or
de-embedding** (`correction.*`, `ola/fixtures.py`). They have a code (`CBL-0042`), a card, a label and a history. They stay as
they are. The same object can be a component in one measurement (the cable taken out by de-embedding) and the device under
test in another (the cable measured by the `cable` module): the role depends on the use, so the cable module keeps its card.

**DUT** (device under test): what is tested **in that measurement**. It is **optional**: an efficiency run, or any other
measurement, can be made without naming one, and then nothing is remembered about it. A DUT is **not** part of the set-up of a
measurement, so it does not belong in the registry of components.

### The archive

* **Categories**: antenna, filter, converter, generic.
* **Code**: `DUT-0001`, the same four-digit form as the components, never used again; plus a **name** chosen by the user to
  recognise it (`Pippo`), a description and the details of its category.
* **Versions**: a DUT has versions (a board revision, a new design). The version is **free text** (`rev A`, `RFB`, `V01`): the
  user writes it as it is used in the lab, with no numbering imposed. A measurement names the code and, if wanted, the version. The
  header of a run keeps the card and the version of that day, as it does for a component, so the history of a DUT follows it.
* **Window**: the list of the DUTs is in the window called **DUT** (menu *Tools*), apart from the window of the components.
* **File**: one JSON file for all projects, like the registry of components: `~/.open_lab_automation/duts.json`, or the file
  named by `OLA_DUTS_FILE`; written atomically, the previous one kept as `.bak`.
* **Where it is named**: the `device` field of the modules that have one (`bode`, `regulation`, `ripple`, `resistive_efficiency`,
  `return_loss`, `amplifier`, `antenna`) and `filter.asset_id` of `filter` move from the registry of components to the archive.
  The `device` of an efficiency file is today a name typed by hand (`{"name": ...}`) and later accepts a DUT code.
* **Migration**: the antenna and filter cards (and the generic `DUT` ones) of the registry of components pass to the archive the
  first time it is opened, with their data; the registry file is saved first (`.bak`). The runs already made keep the card that
  they saved in their header.

### Same DUT, different set-up: the variant of a run (built, 2026-11-17)

The same DUT, in the same version, is often measured more than once with a small change between the runs: a component changed in the
bill of materials (`R100 = 100 ohm`), a fan switched on or off. These are **variants of a run**, not new versions. The idea:
a few values written with the measurement (`{"R100": "100 ohm", "fan": "on"}`), saved in the header of the run and shown next to the
results, so the runs of a DUT can be compared by variant. **Built**: they are `device.variant` (`filter.variant`) in the measurement
file, written in the editors as `name = value` lines, kept in the header with the parameters, shown in the label of the comparison
and in a *Variant* column of the history of a DUT ([`docs/duts.md`](docs/duts.md#the-variant-of-a-run)). **Still open**: asking for
the variant at the start of a run (with the last values filled in) instead of editing the file, a list of the names already used so
they are written the same way, and a comparison that groups the runs by variant.

### Stages

1. This plan, and the distinction between components and DUT in the documents.
2. ✅ `ola/duts.py` (no Qt): the archive, the categories, the versions, the migration of the cards, with tests (2026-11-17,
   [`docs/duts.md`](docs/duts.md)). Nothing calls the migration yet: the window of stage 3 will.
3. The window of the archive and the fields of the modules that name a DUT, in two steps:
   * ✅ **3a** the window *Tools > DUT* (`DutsDialog`, `DutEditDialog`, `DutVersionsDialog`): create, edit, retire, delete, versions,
     scan of a code, labels with the version and the key figures of the category (2026-11-17, [`docs/duts.md`](docs/duts.md)). It
     only adds: nothing is moved yet.
   * ✅ **3b** (2026-11-17, [`docs/duts.md`](docs/duts.md)) the fields of the modules (`device`, `filter`) take a DUT code
     (`dut_id`) and, if wanted, a version, in two form fields (`dut`, `dut_version`); the card, with its versions, goes in the header of
     the run (`duts`), the comparison names the run after it, the DUT window has the history and the latest measurement on the label;
     the migration runs at the start of the program (with a message) and antenna, filter and generic leave the registry of
     components. A file made before the archive (`asset_id`) keeps working and the editor offers it as a `dut_id`. All together, so
     that the antennas did not disappear from the components before the modules could name them in the archive.
   * Not moved: `amplifier` and `tdr` (their `device` is a component, an amplifier or a cable, that the module characterises), as
     `cable` and `attenuator`. The `device` of `bode`, `regulation`, `ripple`, `resistive_efficiency`, `return_loss`, `antenna` and
     the `filter` of `filter` are the DUT.
4. ✅ Variants of a run, and the efficiency file taking a DUT (`device.dut_id`, `version`) beside the name typed by hand
   (2026-11-17, [`docs/duts.md`](docs/duts.md)).
5. Labels for DUTs, reusing the label system of the components (see below).

### Labels for DUTs

Decided: the DUTs get labels, **with the code of the label system of the components** (`ola/labels.py`, `LabelDialog`, QR
`OLA:DUT-0001`, PDF and sheets), not a second one. What exists, checked on `main` (2026-11-17): the labels of the components are
built, tested and documented ([`docs/assets.md`](docs/assets.md)); the layout reads a card (code, name, description, serial,
owner, notes, date, the details of its kind, the last measurement), so a DUT card with the same fields needs no new layout.
To do for the DUTs: a **version** line, a **category** line (what a DUT of each category shows, the way `specs_text` does for the
components), the last measurement of a DUT taken from its runs (by code and version), and the button *Label...* in the DUT window.
**Still to define**: which lines a DUT label shows by default, and the sizes. Editable label templates, and reading the QR code with
a camera (a USB scanner types the code and works), are not done for the components either: they come with the report templates.

---

## 13. Windows installer

`packaging/windows/installer.iss` (Inno Setup). The decisions, and what is left for later.

**Done**

- **Languages**: the installer has the languages of `frontend/lang` (en, it, fr, es, de); it asks only when the
  language of Windows is not one of them. A test fails when a locale file is added and the installer lacks the language.
- **Requirements**: Windows 10 1809 or later, 64 bit. Setup itself checks the free disk space and shows what it needs.
- **Existing installation**: if the program is already installed (same user or all-users mode), Setup asks
  *Update* or *Repair* before anything else; a first installation goes ahead without a question.
  - *Update*: the old uninstaller runs first and removes the files of the old version, then the new ones are
    installed. Nothing of the old version is left behind.
  - *Repair*: the files of this version are installed again over the existing ones; the missing ones come back and
    nothing is removed.
  - Projects, measurements and settings are not in the installation folder: neither choice touches them.
  - A silent run chooses with `/MODE=UPDATE` or `/MODE=REPAIR`; without it, *Repair* if the installed version is the
    same, *Update* otherwise. The CI tests the three cases (first installation, update, repair) and the uninstaller.

**Not done, on purpose**

- ❓ **File associations** (`.eff`, `.cbl`, `.flt`, `.was`, `.inst`, double-click opens the program): not now. The
  program does not open a single file as a project (a project is a folder with its files), so an association would
  have nothing to open. Do it together with *open a project from the command line / a double click*, if that is ever added.
- ❓ **Release notes page** in the installer: not wanted for now; maybe when the release rhythm is regular.
- ❓ **Components** (for example "examples" or "program only"): not planned.
- ❓ **Installer language as the language of the program**: the installer does not set the language of the program
  (the program has its own setting).
- ❓ **Signing** of the installer and of the program: see §11.
- ❓ **Installations in the other mode** (one per user and one for all users on the same computer) are two separate
  installations, as Inno Setup keeps them: *Update* and *Repair* act on the one of the mode chosen at the start.


## 14. Oscilloscope settings (`.was`) and waveforms inside measurements

Decided with the user (2026-11-19). The project file `.was` **configures the oscilloscope as the user wants it**: time base,
volts per division of each channel, trigger, and the rest of what a scope has (`ola/was_calls.py` turns it into logical calls).
It is **not a measurement**: it has no run and no results. It is a **definition file of the project, like the instrument file
`.inst`**: it may or may not be there. The project names it with a key (`scope_settings`, as `inst_file` names the `.inst`).

**In the alpha**
1. The *Remote control* tab uses it to set the oscilloscope(s) of the project, as it does today. The project format v2 work
   (issue #95: remove `was_files`, move the editor and the application of `.was` into `ola/`) is this: `was_files` becomes the
   `scope_settings` key, and a project without one is valid. **Done** (2026-11): `Project.scope_settings` (an ordered list of `.was` files, each with an `enabled` flag, any of them can be off: decided 2026-11-23 so that several acquisitions can run one after another), `ola.was_calls.check_was` and the `reset` key of the `.was` file (default true), the remote control reads the project through `project_source`, not through the parents of the widget. The format version stays 2; a project with `was_files` is read and the key is not written again. Still to do in the format v2 work: the question and the `.bkp` copy when an old project is opened (#106); #107 is this list with its switches.
2. **A waveform acquired inside a measurement.** (**Done** for the two efficiency measurements, 2026-11: `scope_capture`, `ola/scope_capture.py`; the captures are binary files, `ola/wavefiles.py`; all the scope settings files that are on are made one after another; several oscilloscopes: issue #113.) A measurement can name the scope settings file and say **when** to acquire: at
   every step, or every *N* steps. At that point the oscilloscope is set as the file says and a waveform is acquired and saved
   with the results of that step. It is for the measurements on **converters**: the two efficiency measurements (`efficiency` and
   `resistive_efficiency`) and the load transient (step load, row 5 of the table in section 6). Not for the measurements made with
   a VNA (S-parameters, return loss, antenna, filter, attenuator, cable, TDR, amplifier): they have no use for it.

**After the alpha:** several scope settings files in a project, to set the oscilloscope in different ways (a file per set-up),
chosen from the Remote control tab and, by name, from a measurement. Until then the project has one.

Open, for the waveform in a measurement: which oscilloscope takes part (a role of the measurement, not "every oscilloscope of the
project"); how the waveform is stored in the run (a trace per step, as the VNA traces are, with the CSV export) and how much space it
takes; how the acquisition fits in the time of a step (settling, a single shot or a stop, the trigger waiting for an event that may
not come); what the measurement does if the oscilloscope fails (the run goes on, with a warning); and whether the load regulation
and the ripple measurements, which already read a scope, take the same parameter.
