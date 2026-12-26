# The engine: how a measurement runs

This page explains how the pieces of `ola/` fit together, what happens during a run and which
guarantees you can rely on. The one-page overview is in the [README](../README.md#engine-ola-and-native);
to write a measurement see [measurement-modules.md](measurement-modules.md); for instrument
calls, steps and transports see [instrument-calls.md](instrument-calls.md).

The engine has **no Qt dependency**: `import ola` works without PyQt6, so everything here can be
used from the GUI, from scripts and from tests.

## The layers

```
measurement module        ola/modules/<id>/measurement.py   what to measure
   |  handle.call("set_voltage", value=5)                    logical calls, never SCPI
   v
Runner                    ola/runner.py                      thread, stop/pause, events
   v
instrument layer          ola/instrument.py, ola/steps.py    steps under one lock per instrument
   v
transport                 ola/transport.py                   TCP / serial (Rust or Python)
                          ola/_visa.py                       USB-TMC / GPIB / VXI-11 (pyvisa)
```

A *measurement* never touches a socket or a command string. It asks an **instrument handle** for a
logical call (`set_voltage`, `read_current`, ...) and gets a logical value back. The handle turns the
call into *steps* (write / query / read / delay), the **instrument layer** runs them, the
**transport** moves the bytes. Each layer can be replaced or simulated on its own, which is how
the tests work without hardware (`ola/sim.py`).

## Life of a run

```
Runner(measurement, {role: handle}, stop_event=...)
  start()                          checks, then starts the thread
     1. every required role has an instrument, no unknown role, none too many
     2. measurement.validate() returns no problem
        -> otherwise MeasurementError and NOTHING has been sent to any instrument
  thread:
     state RUNNING
     measurement.setup(ctx)        bring the instruments to the initial state
     measurement.run(ctx)          the measurement; ctx.emit_point / emit_trace / progress / log
     measurement.teardown(ctx)     ALWAYS, also after an error or a stop
     state FINISHED | STOPPED | FAILED
```

### States

| State | Meaning |
|---|---|
| `idle` | created, not started |
| `running` / `paused` | normal operation; `pause()` takes effect at the next checkpoint |
| `waiting` | the measurement asked the user a question and waits for `answer()` (see below) |
| `stopping` | `stop()` was called, the run is winding down |
| `finished` | `run()` returned normally |
| `stopped` | the user stopped it (also when a stop interrupted an instrument call, or the operator pressed Cancel in the prompt of a manual instrument: error code `CALL-006`) |
| `failed` | `setup` / `run` / `teardown` raised; see `runner.error` |

`finished`, `stopped` and `failed` are final. A `Runner` is **single use**.

### Guarantees

* `teardown` runs after every outcome. If both `run` and `teardown` fail, both errors are kept
  (`runner.error`, the first one in the fields, the second one in `error["also"]`).
* `ctx.checkpoint()` and `ctx.sleep()` do not raise inside `teardown`, so cleanup is never cut short
  by the stop request that caused it.
* A stop is cooperative: it is honoured within about 50 ms at a `checkpoint()` / `sleep()`, and it
  also interrupts a long `delay` *inside* an instrument call if the handle was built with the
  runner's stop event (see below). A loop that never calls `checkpoint()` cannot be stopped.
* A broken listener (for example a GUI slot that raises) never stops the measurement.
* `derived()` can add computed values to a point (for example efficiency) but can never overwrite a
  measured key; if it raises, the point is recorded without them and a warning is logged once.

### Asking the user

A measurement can stop and ask, for example when an instrument does not do what it was told:

```python
choice = ctx.ask("vin differs by 20%", ["retry", "abort", "skip"], default="abort",
                 data={"variable": "vin", "error_rel": 0.2})
```

The runner goes to the `waiting` state and publishes a `question` event; the interface shows it (a pop-up
with one button per choice) and calls `runner.answer(question["id"], choice)`. `runner.pending_questions`
lists the open ones for an interface that was not listening yet. `answer()` refuses a choice that is not
offered (`ValueError`) and an unknown id (`MeasurementError`). If the user stops the run while the question
is open, the run ends as `stopped`; nothing stays blocked. The question and the answer are written in the run
file, so the data says what was decided.

If the question comes with something switched on, `ctx.ask(..., idle_s=600, on_idle=make_safe)` calls `make_safe()`
once, in the thread of the measurement, when nobody has answered for that time; the question stays open. What it returns
(`text_key`, `text_args`) is in the pending question as `idle`, for the interface to show. An exception ends the
measurement. The efficiency uses it to [switch the outputs off](efficiency.md#when-nobody-answers).

For scripts and tests without a user: `Runner(..., unattended="skip")` answers every question at once with
that choice (or with the question's default if it is not offered).

### Stop and the shared event

Instrument handles are built before the runner, so the stop event is created by the caller and shared:

```python
cancel = threading.Event()                       # one per run
handle = InstrumentHandle(..., cancel=cancel)    # passed to Instrument.run on every call
runner = Runner(measurement, {"psu": [handle]}, stop_event=cancel)
```

`runner.stop()` sets it. `ctx.cancel_event` and `runner.stop_event` are the same object.

## Events

Everything a run reports is an `Event(kind, data, t)`. Listeners are called **in the runner thread**;
a GUI must hand the event to its own thread (for example a Qt signal, or `runner.drain()` from a
timer when `collect=True`).

| `kind` | `data` |
|---|---|
| `state` | `state`, `run_id` |
| `point` | `table` (`points` by default), `index` (row number in that table), `elapsed_s`, `values` (for `points`: measured + derived) |
| `trace` | `name`, `trace_kind` (`real` / `complex`), `x`, `y`, `meta`; complex `y` are `[re, im]` pairs |
| `progress` | `done`, `total`, `message` |
| `log` | `level` (`info` / `warning` / `error`), `message` |
| `error` | `phase` (`run` / `teardown`), `type`, `message`, `code`, `traceback` |
| `question` | `id`, `text`, `choices`, `default`, `data` (see "Asking the user") |
| `answered` | `id`, `choice`, `auto` (true if given by an unattended run) |
| `bench` | the timing report, once, just before the final `state` (only in benchmark mode, see [`benchmark.md`](benchmark.md)) |

## Files

### Run file (`ola/runs.py`)

Results are written **while the measurement runs**, one JSON object per line (JSON Lines), so a crash
loses nothing. `RunWriter` is a listener; `read_run()` reads a file back (it tolerates a truncated last
line) and `export_points_csv()` writes the rows of one table to CSV. A measurement can keep several
tables of rows (`ctx.emit_point(values, table="samples")`); `"points"` is the main one, the others come
back from `read_run()` under `run["tables"]`; `run["questions"]` has the questions and the answers.

```
{"kind": "run",   "run_id": ..., "measurement": ..., "module_version": ..., "params": {...}, "bindings": {...}}
{"kind": "point", "table": "points", "index": 0, "elapsed_s": 0.5, "values": {...}, "t": ...}
{"kind": "trace", "name": "ch1", "trace_kind": "real", "x": [...], "y": [...], "meta": {...}, "t": ...}
{"kind": "log" | "error", ...}
{"kind": "question", "id": ..., "text": ..., "choices": [...], "data": {...}}
{"kind": "answered", "id": ..., "choice": "retry", "auto": false}
{"kind": "bench", ...}      timing report, only when the benchmark mode was on
{"kind": "end",   "state": "finished" | "stopped" | "failed", "error": null | {...}}
```

A file without the final `end` line is an interrupted run. Traces are stored inline as JSON; very long
waveforms will get a binary sidecar later.

### Project (`ola/project.py`)

A project has several measurements, **one file per measurement**; the file extension identifies the
type (`.tlg` for the time log), so files can be recognised, copied and deleted one by one.

```json
{"format_version": 2, "project_name": "Pippo", "inst_file": "pippo.inst",
 "measurements": [{"id": "m1", "type": "time_log", "name": "Temperatures", "file": "temperatures.tlg"}]}
```

Each measurement file holds `type`, `module_version`, `api_version`, `role_bindings` (role to instrument
name or list of names) and `params`. File names in a project must be plain names; a name with a path
(`../x`) is rejected. Keys the program does not know are kept when the project is saved. A project of the old
format is converted when it is opened, after the program asks (`ola/legacy_project.py`): the project file is copied
to `<name>.json.bkp`, its `eff_files` become measurements (each old file is copied to `<name>.bkp`) and the report says
what is left to do: the old files only had the sweeps and two delays, not the instrument call of each quantity.

**Project definition files.** `inst_file` (the instruments, `.inst`) and `scope_settings` (the settings of the
oscilloscopes, `.was`) name files that are not measurements. `scope_settings` is an **ordered list** of `.was` files, each
`{"file": "rise.was", "enabled": true, "scope": "osc2"}` (`scope`, the oscilloscope the file is for, is optional: without it the file is for every oscilloscope): every file is a different acquisition (a long view of the signal, a rising edge, a
falling edge...). A measurement that acquires waveforms runs the files that are enabled **one after another, in this order**; the
remote control, when several are enabled, opens a menu under the button to choose which one to apply. Any file can be switched off
(not only the last ones) and moved up or down from the file list of the project (right click); a new file starts enabled. A switched
off file stays in the folder and in the list, never deleted or renamed. An empty list is valid (the remote control says there are
no settings). The key `was_files` of the early projects of format 2 is still **read** (its files become the list, all enabled) and
never written again; a project file is changed only when it is saved. The `.was` file may say `"reset": false` to apply only what it
says (default: the oscilloscope is reset first); `ola.was_calls.check_was` says what is wrong with one.

## Errors

| Code | Raised by | Meaning |
|---|---|---|
| `TRN-001`..`TRN-006` | transport | connect, I/O, timeout, closed, protocol, invalid argument (see `ERROR_CODES.md`) |
| `CALL-004` | instrument layer | a step of a call failed; carries `call`, `step_index`, `cause` |
| `MeasurementError` | runner / registry / project | a measurement cannot start: bad parameters, missing role, unknown type |

Every exception has a `code` attribute where it makes sense; the runner copies it into `runner.error`.

## Testing without hardware

* `ola.sim.SimTransport(responder)` records what is sent and answers through a function.
* Measurements are tested with a fake handle (an object with `name` and `call(name, **args)`), see
  `tests/measurement_helpers.py`.
* `tests/fake_instrument.py` is a scriptable fake instrument on a real TCP socket or a pseudo-terminal.
* `pytest tests` runs everything, once with the native transport and once with `OLA_TRANSPORT=python`
  (CI should do both).

## The run window

`frontend/ui/RunWindow.py` runs a `Runner` and shows it live. As with the efficiency editor it is split in two:
`ola/run_view.py` (`RunModel`) follows the events and decides what is shown, so it is tested without a screen;
the window only draws it. A timer takes `runner.drain()` every 100 ms.

* **Top:** the state (ready, running, paused, *waiting for your answer*, finished, stopped, failed), a progress
  bar, the time elapsed and an estimate of the time left (time spent waiting for the user is not counted), and
  the buttons Start, Pause / Resume, Stop and Export CSV. If the measurement cannot start (an instrument is
  missing, the parameters are not valid) the reasons are shown and nothing is sent to any instrument.
* **Results:** the table of points, growing while the measurement runs. When a run has more tables (one for each
  source of a time log, the readings averaged into each point, the reflections of a TDR) a box chooses which one is
  shown here, drawn in *Plot* and written by *Export CSV*. *Export CSV* of the list of the runs writes the table of
  points or, if there is none, asks which table.
* **Plot:** any numeric column against any other, with one line for each value of a third column (by
  default: efficiency against the fastest sweep, one line per slower parameter). Drawn with `QPainter`, so it
  follows the dark or light theme and needs no extra library.
* **Curves:** the traces the measurement emits (S-parameters, spectra, waveforms). A list with a check box for
  each, a view (magnitude, loss, phase, real, imaginary, **Smith chart**), a logarithmic x axis, dashed limit
  lines, a read-out under the mouse (the value of each curve; on the Smith chart the reflection coefficient, the
  impedance and the VSWR), and export to CSV and Touchstone. Curves with a different x axis (volts and amperes, time
  and frequency) are not drawn together: ticking one unticks the others. A measurement that produces only curves opens on
  this tab. What a module can ask of the window is in [`measurement-modules.md`](measurement-modules.md#curves-limits-and-rf-helpers).
* **Log:** messages, warnings and errors, in the language of the program (the file of the run keeps them in English).
* **Benchmark:** only for a run started with the *Measure timing (benchmark)* box checked (or
  with `OLA_BENCH=1`): the timing report of the run, shown when it ends. See [`benchmark.md`](benchmark.md).
* **Questions:** when the measurement asks something (`ctx.ask`) a pop-up shows the question with one button per
  choice; the safe choice (for example *abort*) is the default and is in bold. The pop-up cannot be closed
  without an answer; if the run is stopped meanwhile it closes by itself. The answer goes to `runner.answer`.
  Closing the window while the run is going asks first, then stops the run.

`python -m frontend.ui.RunWindow` runs an efficiency measurement on the simulated lab of `ola/demo_lab.py`
(`--fault` makes the data logger disagree with the supply for a few readings, to see the pop-up). Strings are
in `frontend/lang/modules/run/<lang>.json`.

## The project window

`frontend/ui/ProjectWindow.py` is the window of a project, split like the others: `ola/project_session.py`
(`ProjectSession`, no Qt) does the work and is tested without a screen.

* The list shows every measurement (name, type, file) and, if one cannot be used, *why*: the file is missing,
  the extension does not match the type, the module of that type is not installed.
* **New** asks for the type (the measurement modules found) and a name, and creates a file with the extension of
  the type in the project folder; a new efficiency measurement starts from the template of its editor.
* **Edit** (or double-click) opens the editor of the type: the efficiency editor for `.eff`; for the types
  without an editor of their own, the parameters as JSON, checked by the measurement module before saving.
* **Start measurement** builds the runner (`ProjectSession.build_runner`), opens the run window and starts it.
  Results are written to `runs/<file>_<date>_<time>.jsonl` in the project folder; the list below shows the runs
  of the selected measurement (state, points) and exports one to CSV.
* **Rename** changes the displayed name only. **Remove** asks whether to keep or delete the file.

**Instruments.** The names come from the project's `.inst` file (`instance_name`); a measurement uses the ones
named in its file (`role_bindings`, written by its editor) or, if none, all of them. The window does not know how
to reach an instrument: the application gives it `connect(name) -> handle` (an object with `.name` and
`.call(call_name, **args)`, see [`instrument-calls.md`](instrument-calls.md)). Without it, **Start** says that the
instruments are not connected and sends nothing; an instrument that cannot be reached is named in the message.

**In the main window.** `frontend/ui/main_window.py` shows the project window as the *Measurements* tab (it replaces
the old "Avvia Efficienza - in arrivo" placeholder). The left list of the main window shows the files of the
project (instruments, oscilloscope settings and the measurements); its old `.eff` editor was removed.

## Connecting the instruments

`ola/connection.py` (`ProjectConnector`) is the `connect(name, cancel)` of the project window. It reads the
project's `.inst` file (entries by `instance_name`) and returns the handle of the instrument:

* **manual instrument** (`is_manual`: a bench supply or load without remote control): a handle that asks the
  operator to do each action by hand. `frontend/ui/manual_prompt.py` (`ManualPrompter`) shows the pop-up
  ("Set 'VIN' 12.0 V" - *Done* / *Cancel*) from the thread of the run without blocking the GUI; *Cancel* ends the
  run as *stopped* (not failed); *Stop* closes the pop-up by itself. Values above the limits of the instrument
  are refused before the operator is asked;
* **any other instrument**: found in the library by `model_id`, opened at its `visa_address` (USB-TMC, LAN, GPIB,
  serial; a serial instrument is put in remote mode with `set_remote` if the library has it) and wrapped in an
  `InstrumentHandle`.

Connections stay open between runs; the handle is new for every run because it carries that run's *Stop* event, so
Stop also interrupts a long instrument call. Every problem is one sentence that says what to check: *"'PSU' has no
address (visa_address)"*, *"the model of 'DAQ' (...) is not in the instrument library"*, *"cannot open 'OSC' at
TCPIP0::...: timed out. Check that it is switched on, connected, and that the address is right"*.
`frontend/ui/connector_setup.py` (`make_connector`) builds it for the application from
`Instruments_LIB/instruments_lib.json`; if the library or the engine cannot be loaded it gives a function that
says why, so the window still opens and *Start measurement* explains instead of crashing.

The engine part (`ola.library`, `ola.instrument_handle`, `ola.manual_instrument`) lives on another branch; the
tests of `ola/connection.py` are skipped where it is missing and run once it is merged.

`python -m frontend.ui.ProjectWindow [project.json]` opens a project; with no argument it creates a demo project
with simulated instruments in a temporary folder. A project in the old format (`eff_files`) is converted by the main window
after asking; opened here directly it is refused with a message.

## Not done yet

The measurement modules other than `time_log` and `efficiency`, trying the connection on real instruments, the driver system
for Analog Discovery and the serial-text step fields for the LiteVNA67 (`until`, `lines`, `size`, `flush`).
The old C backend has been retired. The design is in [`PLAN.md`](../PLAN.md) and the status in [`project-status.md`](project-status.md).
