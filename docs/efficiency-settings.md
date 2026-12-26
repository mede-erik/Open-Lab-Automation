# All the settings of the efficiency

The file of an [efficiency measurement](efficiency.md), field by field, and what the program does with it: the outputs, the cooldown, the
formulas, the checks and the waveforms. To make a measurement start from the [guide](efficiency.md); come here for the details. The same file, with
resistors as the load, is the one of the [efficiency with a resistive load](resistive-efficiency.md).

The measurement does not know about topologies: you describe **parameters** (what you set, what you read), the **sweeps** over them, what to do at
**every point**, and the **formulas** that give input power, output power and efficiency. The file is the `params` of a measurement file with the
extension `.eff` (the old `.eff` format is not read); the engine runs it ([engine.md](engine.md)).

## How a measurement runs

```
start:    set every parameter; switch the outputs on (always-on ones first, then the power order)
for every point of the sweep:
    set the parameters that changed          (in the order of your list)
    wait  settle_s
    take  samples  readings, interval_s apart   -> each one is stored (table "samples")
    average every reading, compute the formulas -> the point (table "points")
    when the innermost sweep has finished its run and an outer parameter advances:
        cooldown: switch some outputs off, wait cooldown_s, switch them on again
end:      switch the outputs off (except the always-on ones)
```

Before the start every call of the file is checked, with every value of the sweep, for the model of its instrument: a call the
model does not have or a value it does not take refuses the run, with the field of the file (`variables.vout.reads.daq`), before
anything is asked or switched on.

What happens to the outputs is **your choice, parameter by parameter** (see "Outputs" below).

## The file

```json efficiency.eff
{
  "variables": [
    {"name": "iout",
     "set": {"instrument": "load1", "call": "set_current_level"},
     "sweep": {"start": 0.5, "stop": 2.5, "points": 3},
     "reads": {"load": {"instrument": "load1", "call": "read_current"}},
     "output": {"on": {"instrument": "load1", "call": "load_on"},
                "off": {"instrument": "load1", "call": "load_off"},
                "state": {"instrument": "load1", "call": "query_input_state"},
                "mode": "off_during_cooldown"}},
    {"name": "vin",
     "set": {"instrument": "psu1", "call": "set_voltage", "args": {"channel_number": 1}},
     "sweep": {"values": [9, 12, 15]},
     "reads": {"psu": {"instrument": "psu1", "call": "read_voltage", "args": {"channel_number": 1}},
               "daq": {"instrument": "daq1", "call": "measure_dc_voltage",
                         "args": {"range": "AUTO", "resolution": "AUTO", "channels": "101"}}},
     "verify": {"read": "daq", "tol_rel": 0.01, "tol_abs": 0.02},
     "limits": {"min": 5, "max": 20},
     "output": {"on": {"instrument": "psu1", "call": "output_on"},
                "off": {"instrument": "psu1", "call": "output_off"},
                "state": {"instrument": "psu1", "call": "output_state_query"},
                "mode": "off_during_cooldown"}},
    {"name": "vaux",
     "set": {"instrument": "psu2", "call": "set_voltage"}, "value": 12,
     "output": {"on": {"instrument": "psu2", "call": "output_on"},
                "state": {"instrument": "psu2", "call": "output_state_query"},
                "mode": "always_on"}},
    {"name": "iin",
     "reads": {"daq": {"instrument": "daq1", "call": "measure_dc_voltage",
                         "args": {"range": "AUTO", "resolution": "AUTO", "channels": "102"}, "scale": 10}}},
    {"name": "vout",
     "reads": {"daq": {"instrument": "daq1", "call": "measure_dc_voltage",
                         "args": {"range": "AUTO", "resolution": "AUTO", "channels": "103"}}}}
  ],
  "timing": {"settle_s": 8, "samples": 5, "interval_s": 10, "cooldown_s": 600},
  "power_order": ["vin", "iout"],
  "derived": {
    "pin": "vin@daq * iin@daq",
    "pout": "vout@daq * iout@load",
    "efficiency": "100 * pout / pin"
  },
  "startup": [],
  "shutdown": []
}
```

The names (`vin`, `vout`, `vaux`...) are yours. The `call` names are those of the instrument library, so the
same file works with any supply, load or data logger the library knows. The instruments (`psu1`, `daq1`...)
are the names of the instruments of the project.

The data logger of the example is a Keysight 34972A: its reading of a voltage is `measure_dc_voltage`, with
the arguments `range`, `resolution` and `channels` (`AUTO` lets the instrument choose). `read_ch` exists only
in the simulated laboratory used by the tests. For another model, look at the calls of its entry in the
instrument library (`Instruments_LIB/TESTING.md` explains how they are written).

### A parameter

| Field | Meaning |
|---|---|
| `name` | your name for it: letters, digits and `_`, no two underscores in a row, not a function name |
| `set` | how the program sets it: `instrument`, `call`, `args` (extra arguments, for example the channel), `value_arg` (name of the value argument, default `value`) |
| `value` | a fixed value, set once (for example an auxiliary supply) |
| `sweep` | the values it takes: `{"values": [...]}`, `{"start", "stop", "points"}`, `{"start", "stop", "step"}`; add `"scale": "log"` for a logarithmic axis |
| `reads` | zero or more readings: `{label: {instrument, call, args, scale, offset}}`; the result is `reading * scale + offset` (for a shunt, `scale` is 1 / resistance) |
| `verify` | compare the setpoint with one of its readings (below) |
| `limits` | `{"min", "max"}`: allowed setpoints, checked against every value of the sweep |
| `golden` | optional: check the result against a **golden sample** of the project: `name` and `tolerances` ([`golden.md`](golden.md#as-a-step-of-a-measurement)) |
| `output` | how the output of its instrument is switched on and off: `on`, `off` and `mode` (below) |

A parameter that has `set` needs `value` **or** `sweep`. A parameter without `set` is only read (for
example the input current taken from a shunt).

### The order of the list matters

The list is **ordered** and you can move parameters up and down. The order is two things at once:

* the order in which parameters are set at every point (the first one is set first);
* the nesting of the sweeps: the **first** swept parameter is the fastest (innermost). The second advances
  one step only when the first has done its whole sweep, the third when the second has done its whole sweep.

With `iout` first and `vin` second in the example above, the points are
`(vin 9, iout 0.5)`, `(9, 1.5)`, `(9, 2.5)`, `(12, 0.5)`, `(12, 1.5)`... Move `vin` to the top and the
supply voltage becomes the fast sweep.

## Outputs, cooldown and power order

Some converters hold state that must not be lost: a microcontroller without non-volatile memory loses its
program when its supply is cut. And a converter that has just been measured needs to cool down. So the
program never decides alone: every parameter that is set can have an `output` block with the calls that
switch its output (`on`, `off`, and optionally `state`) and a `mode`:

| `mode` | At the start | During the cooldown | At the end, after an error or a stop |
|---|---|---|---|
| `keep_on` (default) | switched on | stays on | switched off |
| `off_during_cooldown` | switched on | **switched off**, then on again | switched off |
| `always_on` | switched on **only if it is off** | stays on | **never switched off** |

### Cooldown between sweeps

`timing.cooldown_s` is a rest for the converter. It happens **between sweeps, not between points**: every
time the innermost sweep (the first swept parameter of your list) has finished its whole run and an outer
parameter advances, the outputs marked `off_during_cooldown` are switched off (in reverse power order), the
measurement waits `cooldown_s`, then those parameters are set again and the outputs are switched on again (in
power order). Between the points of the innermost sweep nothing is switched off. With three swept parameters
there is a cooldown every time the first one has finished, whichever outer parameter moves. There is no
cooldown after the last sweep: the measurement ends. A stop during the cooldown ends the measurement at once.

The validation warns when the pieces do not fit: outputs marked for the cooldown but `cooldown_s` 0, a
`cooldown_s` with no output marked (the converter keeps running while the program waits), or only one sweep
(there is no second sweep, so the cooldown is never used).

![The first parameter of the list changes at every point, the second at the end of each sweep, with a cooldown between two sweeps](images/sweep-order.svg)

### Power order

The order in which the outputs are switched on is its own list, `power_order`, separate from the order of the
sweeps: `["vin", "iout"]` switches the supply on first and the load second. Outputs go off in the reverse
order. If you do not give it, the order of the parameter list is used. Outputs that are always on are **not**
part of this list: they are handled first, before anything in the list.

### Several outputs of the same supply

Two parameters can be two outputs of the same supply: each has its `channel_number` in the `args` of its `set`, and the
`on`, `off` and `state` calls act on **that output** (it is selected first, with the `select_channel` call of the model).
The calls of the `output` block need no `args` for it.

Some supplies have **one switch for all their outputs** (HP E3631A, OWON ODP): there the first `on` switches on every
output and the first `off` switches off every output, so the power order, a cooldown of one output only and *always on*
do not work between two outputs of the same instrument. Use another supply for the output that must behave differently.

### Always on

`always_on` is the "never switch this off" tick: an auxiliary supply that keeps a microcontroller alive, or an
input that must stay up. Such instruments are usually switched on from the instruments' own interface before
the measurement, so:

* if the output has a `state` call (for example the library call `output_state_query`) the program **asks
  first**: an output that is already on is **left alone**; one that is off is switched on;
* without a `state` call the `on` call is sent anyway (the validation warns about it);
* the program **never** switches it off: not between points, not in the cooldown, not at the end, also when the
  measurement fails, is stopped or is aborted from the pop-up. Leaving it on is then your decision, and the
  editor shows a warning to remind you. An `off` call given to an always-on output is ignored, and a
  `shutdown` call that switches it off is refused as an error.

The answer of the `state` call can be a boolean, a number (0 / not 0) or the text ON/OFF/1/0.

### An output that is already on and will be switched off

If an output is defined to be switched off (it has an `off` call and is not always on) the program switches it
off at the end, **also if it was already on before the measurement**. To make that visible, the measurement
checks the outputs that have a `state` call **before it touches anything**. If some are already on, one
pop-up (a `question` event) says so: *"These outputs are already on and will be switched off when the
measurement ends: 'vin' (psu1). Continue, or stop to change the file?"*, with the choices **continue** and
**abort**. Abort ends the measurement as *stopped* with nothing changed and nothing switched off, so you can
edit the file (for example mark the output as always on). An unattended run (`unattended=...`) answers with
the question's default, which is *abort*: pass `unattended="continue"` to go on. An output without a `state`
call cannot be checked, and the validation warns about it.

### Other rules

* The setpoint of a parameter whose output was cooled is sent again before it is switched on again, in case
  the instrument forgot it.
* A parameter without an `output` block is never switched on or off by the program.
* An output that has an `off` call but no `on` call is switched off at the end, not switched on at the start.
* `startup` and `shutdown` are optional extra calls: `startup` after the outputs are on, `shutdown` before they
  are switched off. They are for anything else that is not the output of a parameter.

## Names in formulas

| Name | Meaning |
|---|---|
| `vin` | the value that was **set** (the setpoint of that point) |
| `vin@daq` | the **reading** labelled `daq` of `vin`; `vin@psu` is the reading made by the supply |
| `pin`, `efficiency`... | another derived quantity |

You choose which reading goes into a calculation by writing it: `vin@daq * iin@daq` computes the input power
from the data logger, `vin@psu * iin@psu` from the supply's own readback. A parameter that is only read has no
setpoint, so plain `iin` is an error with the fix in the message ("use iin@daq").

A formula is plain arithmetic: numbers, `+ - * / **`, parentheses and `abs min max sqrt log log10 exp`. It
is never run as code. If a formula cannot be computed at a point (division by zero when `iout` is 0, a
missing value), that value is stored empty and the measurement goes on.

## At every point

`timing`: `settle_s` (wait after setting), `samples` (how many readings), `interval_s` (time between them),
`cooldown_s` (rest between sweeps, see above; default 0) and `answer_timeout_min` (how long a question can wait with
the outputs on, see [below](#when-nobody-answers); default 10 minutes, 0 = no limit).
The point is the **average of each reading**; the formulas are computed on the averages. "Five readings
every 10 s" is `samples: 5, interval_s: 10`; "one reading after 8 s" is `settle_s: 8, samples: 1`. Every
single reading is also stored, so you can see the converter warming up.

A meter whose input is **beyond its range** (or a thermocouple that is open) answers `9.9E+37`: it is an
**overload**, not a value. The reading is left empty, the average of a point with a sample in overload is empty
too, and so is every formula that uses it; the log names the instrument, the reading and the channel, once
when the overload begins and once when it ends. The sweep goes on.

### An efficiency of 100 % or more

A converter always loses something, so an efficiency of 100 % or more is an **error of that point**, not a result: a
reading is wrong. It can be a disturbance, an ammeter with an offset, the `scale` of another shunt, two channels exchanged
or a range that is too low. The measurement stops at that point and **asks**, with the value and the readings it comes from:

| Button | What happens |
|---|---|
| **Measure again** | every parameter is set again, the measurement waits `settle_s` and takes the readings again. If the efficiency is still 100 % or more it asks again, with the values found so far: values that change are a disturbance, always the same one is a connection, a scale or a range |
| **Skip the point** | the point is **saved with all its values** and marked as an error; the measurement goes on with the next one |
| **Abort** | the point is saved in the same way, the outputs are switched off and the measurement ends (state *stopped*) |

A point in error:

* has the reason in the column `point_error` (`efficiency 104.3 % >= 100 %`), also in the CSV, and its row is red in the
  *Results* tab;
* is a **red cross** in the *Plot* tab and in the comparison window, apart from the curve, which goes on without it. The
  mouse on the cross shows the point, its efficiency and its coordinates; a click keeps them on show. A cross that is far
  beyond the curve is drawn at the edge of the plot, with an arrow: the text has the true value;
* has an error `[MEAS-011]` in the log, with the readings and their instruments, for every time it was measured;
* does not pass the check against a golden sample, and is not used if the golden sample itself has one.

While the question waits the outputs stay **on**, as they were at that point, for 10 minutes at most: see
[When nobody answers](#when-nobody-answers). A script with no user (`unattended`) skips the point.

**The other points are not proved good**: they come from the same instruments. An ammeter that reads 50 mA too little
gives 107 % at a light load, which is an error, and 95 % instead of 90 % at a heavier one, which nobody can tell from
the numbers. Find the cause, then measure again.

* The efficiency is recognised by its **name** in `derived`: one of its words must be `efficiency`,
  `efficienza`, `rendimento`, `rendement`, `eficiencia`, `rendimiento`, `effizienz` or `wirkungsgrad`
  (`efficiency_out2` is checked too). The short names `eff` and `eta` must be the **first** word (`eff`, `eff_out2`) or be
  in a name that ends with `pct` (`boost_eff_pct`): `i_eff` and `v_eff` are effective (RMS) values, and are not checked.
  A formula with any other name is not checked.
* The limit is 100 if the formula multiplies by 100 or the name ends with `pct`, and 1 for a plain ratio
  (`pout / pin`).
* There is **no tolerance**: 100 % is an error too. With a converter that is very efficient, or at a very light load,
  the uncertainty of the meters alone can give it: that point is not measured well enough.

## Checking that the instrument did what was asked

With `verify` the program compares the setpoint (`vin`) with the reading you name (`vin@daq`) on every
sample. The tolerance is `tol_abs + tol_rel * |setpoint|`. If the reading is off:

| `on_fail` | What happens |
|---|---|
| `ask` (default) | the measurement **stops and asks**: *"vin read by daq (10.8) differs from the set value (9) by 20.0%"* with the buttons **Retry**, **Abort**, **Skip** |
| `warn` | a warning in the log, the measurement goes on |
| `stop` | the measurement fails without asking |

A reading in overload cannot be compared, so it is treated like one that is off (it asks, warns or stops).

* **Retry** sets every parameter again, waits, and measures the point again.
* **Abort** ends the measurement (state *stopped*); the shutdown calls are made.
* **Skip** goes on. It is remembered while the setpoint of that parameter stays the same, and the affected
  points have a `verify_skipped` column; a new setpoint is checked and asked about again.

The question reaches the interface as a `question` event (with the numbers in `data`, so a dialog can format
and translate it); the interface answers with `runner.answer(id, choice)`. In scripts without a user,
`Runner(..., unattended="skip")` answers by itself. The question and the answer are written in the run file.

## When nobody answers

A question that comes with the converter on (an efficiency of 100 % or more, a value that is not the one that was set, the
loads planned again after the learning) can appear when nobody is in the laboratory. After `answer_timeout_min` minutes
without an answer (10 if the file does not say it; *Timing* tab of the editor):

1. the outputs are **switched off** in the reverse power order: the load first, then the supply. The outputs marked
   `always_on` are not touched;
2. the measurement **does not end**: the question stays open, with a line that says that the outputs are off, and the log
   has a warning;
3. with the answer the measurement goes on **from that point**: every parameter is set again, the outputs are switched on
   again in the power order and the measurement waits `settle_s`. *Skip* on a value that is not the one that was set takes
   all the readings of that point again, so that none of them is from before the switch-off. *Abort* leaves the outputs off
   and ends the measurement.

`"answer_timeout_min": 0` means never: the outputs stay on for as long as nobody answers.

* The converter had time to **cool down**: if its temperature matters, give a `settle_s` that is long enough.
* Only the **outputs of the parameters** with both an `on` and an `off` call are switched off: the others could not be
  switched on again. An output that is switched on and off by the `startup` and `shutdown` calls stays **on**: move it to the
  `output` of its parameter.
* If an output cannot be switched off, the others are switched off all the same and the measurement ends with the error.
* A skipped point has no waveforms if the outputs were switched off.
* The question asked before the start (outputs that are already on) has no limit: the measurement has not touched anything
  yet. The one that asks to connect a load comes with the converter already off.

## Checking the file while it is being written

`ola.efficiency_spec.validate_params(params, bound_instruments, checker)` returns the list of problems, each
with the **path of the field** (`variables[1].set.call`, `derived.pin`, `timing.samples`...), a message that
says what to do, and a severity (`error` stops the measurement, `warning` does not). It does no I/O and is
meant to be called at every edit of the dialog, so a mistake is shown next to the field where it is made:

* names that do not exist, with a suggestion ("unknown name 'pot' (did you mean 'pout'?)");
* a reading label that does not exist, with the available ones;
* a formula that does not parse, or that depends on itself;
* a sweep that does not make sense, a setpoint outside `limits`, a missing value;
* an instrument that is not in the project (with a suggestion).

`bound_instruments` are the instruments of the project. The optional `checker` is the second level: the
application asks the instrument library whether each call exists and whether each value (the extremes of
every sweep) is acceptable for that instrument, so *"20 V is above the 15 V maximum of psu1"* appears while the
value is typed. The same check is made again before the measurement starts, for files edited by hand.

## The editor window

`python -m frontend.ui.EfficiencyEditorDialog [file.eff]` opens the editor (the application opens it with the
instruments of the project). It is split in two so that it can be tested without a screen:

* `ola/efficiency_editor.py` (`EfficiencyEditor`) owns the data: add, duplicate, remove, move and rename a
  parameter (formulas that use the name are rewritten), readings, sweeps, formulas, power order, extra calls,
  and `problems()` / `summary()` after every change;
* `frontend/ui/EfficiencyEditorDialog.py` only shows it. Every field is bound to a path of the parameters
  (`variables[1].set.call`); a mistake gives a **red border** (error) or **amber** (warning) and a tooltip on
  the field, and is listed at the bottom (double-click goes to the field). The top line says what the file
  would do: points, sweeps, cooldowns and the time spent waiting.

Tabs: *Parameters* (the ordered list, with up / down: the first is set first and is the fastest sweep; for the
selected one: the set call, the value or sweep, the readings, the check, the limits, the output switching),
*Timing*, *Formulas* (double-click a name to insert it), *Power-on order* (and the extra start / end calls),
*Connections* (the picture of the set-up and what goes where, for the parameters as they are now: see
[`wiring.md`](wiring.md)) and a preview of the file. A file with errors can be saved after a confirmation. The texts are in
`frontend/lang/modules/efficiency/<lang>.json`; a test checks that every language has the same keys.

## Waveforms during the measurement

The measurement can take the waveforms of one or more **oscilloscopes** during the sweep, after the readings of a step (the converter
is at its steady state). It is for the converter measurements, `.eff` and `.rfe`; the VNA measurements have no such role. In the file:

```json
"scope_capture": {"instruments": ["osc1", "osc2"], "every": 2,
                  "when": [{"name": "efficiency", "below": 85}], "max": 20}
```

* **`instruments`**: the oscilloscopes (the role `scope`; the editor, *Timing* tab, *Waveforms*, binds them for you). Two are used
  when the circuit is probed at points one oscilloscope has no channels for.
* **When**: `every` (a capture every *N* steps, 1 = every step, the first step included) and/or `when`, a list of conditions
  `{"name", "below", "above"}` on a quantity of the step: a parameter (`vin`), a reading (`vout@daq`) or a `derived` one
  (`efficiency`). The waveforms are also taken at **any step where one of the conditions holds**, to catch an anomaly without
  filling the disk with the steps that are fine. `max` is the most steps that are captured (a condition that always holds must
  not fill the disk). The row of each capture says why it was taken (`why`: `every 2`, or `efficiency = 83.2 below 85`).
* Optional `channels` (a list of channel numbers instead of those the settings file switches on), `bits` (8 or 16) and `wait_s`
  (how long to wait for the trigger, default 2 s). Without `scope_capture`, or with `{}`, nothing is taken.

**What is taken** is decided by the **scope settings files of the project that are switched on** ([`engine.md`](engine.md)): at a
capture step they are made **one after another, in the order of the list**, each one an *acquisition* (a long view of the signal,
a rising edge, a falling edge...). A file that names an oscilloscope (`scope` in the list of the project: right click on the file
in the file list, *Oscilloscope this file is for...*) is for that one only; one that names none is for all of them. For each
acquisition every oscilloscope it applies to is **set as the file says and armed first**, then the trigger of each is waited for
and the whole memory of every channel the file enables is read. A project with no file that is on for one of the oscilloscopes
stops the run **before it starts**, with a message.

* **Where it goes**: every capture is a binary file in a folder next to the run file ([`waveform-files.md`](waveform-files.md)),
  and the run file gets one row of the table `waves` for it (`file`, `step`, `acquisition`, `scope`, `channels`, `points`, `dt`,
  `forced`, `bytes`, `why` and the setpoints of the step). Deleting the folder does not break the results.
* **The trigger**: if the model can tell its trigger status, the program waits for the trigger up to `wait_s` and, if it did not
  arrive, **forces it** and marks the capture `forced` (and says so in the log); a model that cannot tell just waits `wait_s`.
* **A failure** of an oscilloscope at a step is a warning in the log: the measurement goes on and the other oscilloscopes,
  acquisitions and steps are still captured.
* **Size**: the editor says how many steps are captured and how much space one acquisition of one channel takes at one million
  points; before a run that will take more than about a gigabyte the program asks to confirm (with conditions the estimate takes
  every step, up to `max`).
* **Two oscilloscopes do not share a time origin** unless they share a trigger. If both measure the same signal, give the channel
  the same name on the two (the `name` of the channel in the `.was` file, it comes from the channel of the `.inst`): after the
  run `ola.wave_align.align_run` finds the shift between their time axes from that signal and `export_aligned_csv` writes both on
  one time axis ([`waveform-files.md`](waveform-files.md)).
* A capture can be exported as CSV (`ola.wavefiles.export_csv`). The window of the run draws the waveforms in its *Waveforms* tab, from the first capture on.

## The tables of a run

Two tables, written while the measurement runs ([engine.md](engine.md#files)):

* `points`: one row per point: the setpoints, the averaged readings (`vin@daq`...), `n_samples`, the derived
  quantities (`pin`, `pout`, `efficiency`) and, if any, `verify_skipped` and `point_error`;
* `samples`: one row per reading: `point`, `attempt` (1, or 2... after a retry), `sample`, the setpoints
  and the readings.

`ola.runs.export_points_csv(run, csv)` exports `points`; add `table="samples"` for the other one.

## The converter under test

The file can name the converter it measures, in `device`, all optional: `name` (typed by hand), `dut_id` and
`version` (a [DUT of the archive](duts.md) and its version), and `variant` (what changed since another run, a few
`name = value` lines: `R100 = 100 ohm`, `fan = off`). It is **optional**: an efficiency measurement runs the same
without it. The editor has the boxes under the name of the parameters; choosing a DUT fills the name and the version in
use.

A DUT is not a card of the registry of cables and devices ([assets.md](assets.md)): a device under test is not part of the
set-up of a measurement (only cables, amplifiers, attenuators and adapters are, see there). With a `dut_id` the card of that
day, with its versions, is saved in the header of the run, and the variant stays with the results: see
[`duts.md`](duts.md#the-variant-of-a-run).
