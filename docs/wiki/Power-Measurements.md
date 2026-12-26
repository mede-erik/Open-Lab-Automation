The measurements on power converters and supplies: efficiency (with an electronic load or with real resistors), the kits of resistors, line and load regulation, ripple and noise, a current pulse on an electronic load, and the time log of any value.

**On this page:**

- [Efficiency measurement (.eff)](#efficiency-measurement-eff)
- [Efficiency with a resistive load (.rfe)](#efficiency-with-a-resistive-load-rfe)
- [Kits of resistors](#kits-of-resistors)
- [Line and load regulation (.reg)](#line-and-load-regulation-reg)
- [Ripple and noise (.rpl)](#ripple-and-noise-rpl)
- [Pulse on an electronic load (.pls)](#pulse-on-an-electronic-load-pls)
- [Time log (.tlg)](#time-log-tlg)

---

## Efficiency measurement (`.eff`)

*Source in the repository: [`docs/efficiency.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/efficiency.md).*

The efficiency measurement works for a converter or for anything that needs an efficiency. It does not
know about topologies: you describe **parameters** (what you set, what you read), the **sweeps** over
them, what to do at **every point**, and the **formulas** that give input power, output power and
efficiency. The engine runs it ([The engine: how a measurement runs](Engine#the-engine-how-a-measurement-runs)); the file is the `params` of a measurement file
with the extension `.eff` (the old `.eff` format is not read). If the load is made of resistors instead of
an instrument, use the same file as `.rfe`: see [Efficiency with a resistive load (.rfe)](#efficiency-with-a-resistive-load-rfe).

### How a measurement runs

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

### The file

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

#### A parameter

| Field | Meaning |
|---|---|
| `name` | your name for it: letters, digits and `_`, no two underscores in a row, not a function name |
| `set` | how the program sets it: `instrument`, `call`, `args` (extra arguments, for example the channel), `value_arg` (name of the value argument, default `value`) |
| `value` | a fixed value, set once (for example an auxiliary supply) |
| `sweep` | the values it takes: `{"values": [...]}`, `{"start", "stop", "points"}`, `{"start", "stop", "step"}`; add `"scale": "log"` for a logarithmic axis |
| `reads` | zero or more readings: `{label: {instrument, call, args, scale, offset}}`; the result is `reading * scale + offset` (for a shunt, `scale` is 1 / resistance) |
| `verify` | compare the setpoint with one of its readings (below) |
| `limits` | `{"min", "max"}`: allowed setpoints, checked against every value of the sweep |
| `golden` | optional: check the result against a **golden sample** of the project: `name` and `tolerances` ([Checking against a golden sample](Comparing-Results#as-a-step-of-a-measurement)) |
| `output` | how the output of its instrument is switched on and off: `on`, `off` and `mode` (below) |

A parameter that has `set` needs `value` **or** `sweep`. A parameter without `set` is only read (for
example the input current taken from a shunt).

#### The order of the list matters

The list is **ordered** and you can move parameters up and down. The order is two things at once:

* the order in which parameters are set at every point (the first one is set first);
* the nesting of the sweeps: the **first** swept parameter is the fastest (innermost). The second advances
  one step only when the first has done its whole sweep, the third when the second has done its whole sweep.

With `iout` first and `vin` second in the example above, the points are
`(vin 9, iout 0.5)`, `(9, 1.5)`, `(9, 2.5)`, `(12, 0.5)`, `(12, 1.5)`... Move `vin` to the top and the
supply voltage becomes the fast sweep.

### Outputs, cooldown and power order

Some converters hold state that must not be lost: a microcontroller without non-volatile memory loses its
program when its supply is cut. And a converter that has just been measured needs to cool down. So the
program never decides alone: every parameter that is set can have an `output` block with the calls that
switch its output (`on`, `off`, and optionally `state`) and a `mode`:

| `mode` | At the start | During the cooldown | At the end, after an error or a stop |
|---|---|---|---|
| `keep_on` (default) | switched on | stays on | switched off |
| `off_during_cooldown` | switched on | **switched off**, then on again | switched off |
| `always_on` | switched on **only if it is off** | stays on | **never switched off** |

#### Cooldown between sweeps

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

#### Power order

The order in which the outputs are switched on is its own list, `power_order`, separate from the order of the
sweeps: `["vin", "iout"]` switches the supply on first and the load second. Outputs go off in the reverse
order. If you do not give it, the order of the parameter list is used. Outputs that are always on are **not**
part of this list: they are handled first, before anything in the list.

#### Several outputs of the same supply

Two parameters can be two outputs of the same supply: each has its `channel_number` in the `args` of its `set`, and the
`on`, `off` and `state` calls act on **that output** (it is selected first, with the `select_channel` call of the model).
The calls of the `output` block need no `args` for it.

Some supplies have **one switch for all their outputs** (HP E3631A, OWON ODP): there the first `on` switches on every
output and the first `off` switches off every output, so the power order, a cooldown of one output only and *always on*
do not work between two outputs of the same instrument. Use another supply for the output that must behave differently.

#### Always on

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

#### An output that is already on and will be switched off

If an output is defined to be switched off (it has an `off` call and is not always on) the program switches it
off at the end, **also if it was already on before the measurement**. To make that visible, the measurement
checks the outputs that have a `state` call **before it touches anything**. If some are already on, one
pop-up (a `question` event) says so: *"These outputs are already on and will be switched off when the
measurement ends: 'vin' (psu1). Continue, or stop to change the file?"*, with the choices **continue** and
**abort**. Abort ends the measurement as *stopped* with nothing changed and nothing switched off, so you can
edit the file (for example mark the output as always on). An unattended run (`unattended=...`) answers with
the question's default, which is *abort*: pass `unattended="continue"` to go on. An output without a `state`
call cannot be checked, and the validation warns about it.

#### Other rules

* The setpoint of a parameter whose output was cooled is sent again before it is switched on again, in case
  the instrument forgot it.
* A parameter without an `output` block is never switched on or off by the program.
* An output that has an `off` call but no `on` call is switched off at the end, not switched on at the start.
* `startup` and `shutdown` are optional extra calls: `startup` after the outputs are on, `shutdown` before they
  are switched off. They are for anything else that is not the output of a parameter.

### Names in formulas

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

### At every point

`timing`: `settle_s` (wait after setting), `samples` (how many readings), `interval_s` (time between them),
`cooldown_s` (rest between sweeps, see below; default 0) and `answer_timeout_min` (how long a question can wait with
the outputs on, see [below](#when-nobody-answers); default 10 minutes, 0 = no limit).
The point is the **average of each reading**; the formulas are computed on the averages. "Five readings
every 10 s" is `samples: 5, interval_s: 10`; "one reading after 8 s" is `settle_s: 8, samples: 1`. Every
single reading is also stored, so you can see the converter warming up.

A meter whose input is **beyond its range** (or a thermocouple that is open) answers `9.9E+37`: it is an
**overload**, not a value. The reading is left empty, the average of a point with a sample in overload is empty
too, and so is every formula that uses it; the log names the instrument, the reading and the channel, once
when the overload begins and once when it ends. The sweep goes on.

#### An efficiency of 100 % or more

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

### Checking that the instrument did what was asked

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

### When nobody answers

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

### Checking the file while it is being written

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

### The editor window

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
*Timing*, *Formulas* (double-click a name to insert it), *Power-on order* (and the extra start / end calls) and
a preview of the file. A file with errors can be saved after a confirmation. The texts are in
`frontend/lang/modules/efficiency/<lang>.json`; a test checks that every language has the same keys.

### Waveforms during the measurement

The measurement can take the waveforms of one or more **oscilloscopes** during the sweep, after the readings of a step (the converter
is at its steady state). It is for the converter measurements, `.eff` and `.rfe`; the VNA measurements have no such role. In the file::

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

**What is taken** is decided by the **scope settings files of the project that are switched on** ([The engine: how a measurement runs](Engine#the-engine-how-a-measurement-runs)): at a
capture step they are made **one after another, in the order of the list**, each one an *acquisition* (a long view of the signal,
a rising edge, a falling edge...). A file that names an oscilloscope (`scope` in the list of the project: right click on the file
in the file list, *Oscilloscope this file is for...*) is for that one only; one that names none is for all of them. For each
acquisition every oscilloscope it applies to is **set as the file says and armed first**, then the trigger of each is waited for
and the whole memory of every channel the file enables is read. A project with no file that is on for one of the oscilloscopes
stops the run **before it starts**, with a message.

* **Where it goes**: every capture is a binary file in a folder next to the run file ([The waveform files of a run](Waveforms#the-waveform-files-of-a-run)),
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
  one time axis ([The waveform files of a run](Waveforms#the-waveform-files-of-a-run)).
* A capture can be exported as CSV (`ola.wavefiles.export_csv`). Drawing the waveforms in the Curves tab is not done yet.

### Results

Two tables, written while the measurement runs ([The engine: how a measurement runs](Engine#files)):

* `points`: one row per point: the setpoints, the averaged readings (`vin@daq`...), `n_samples`, the derived
  quantities (`pin`, `pout`, `efficiency`) and, if any, `verify_skipped` and `point_error`;
* `samples`: one row per reading: `point`, `attempt` (1, or 2... after a retry), `sample`, the setpoints
  and the readings.

`ola.runs.export_points_csv(run, csv)` exports `points`; add `table="samples"` for the other one.

### The converter under test

The file can name the converter it measures, in `device`, all optional: `name` (typed by hand), `dut_id` and
`version` (a [DUT of the archive](Cables-Devices-and-DUTs#devices-under-test-dut-the-archive) and its version), and `variant` (what changed since another run, a few
`name = value` lines: `R100 = 100 ohm`, `fan = off`). It is **optional**: an efficiency measurement runs the same
without it. The editor has the boxes under the name of the parameters; choosing a DUT fills the name and the version in
use.

A DUT is not a card of the registry of cables and devices ([Cables and devices: codes, cards and labels](Cables-Devices-and-DUTs#cables-and-devices-codes-cards-and-labels)): a device under test is not part of the
set-up of a measurement (only cables, amplifiers, attenuators and adapters are, see there). With a `dut_id` the card of that
day, with its versions, is saved in the header of the run, and the variant stays with the results: see
[Devices under test (DUT): the archive](Cables-Devices-and-DUTs#the-variant-of-a-run).

### Not done yet

Connecting the project window to the main window and to the real instruments. The measurement
has been tested against simulated instruments only, not on real hardware.

---

## Efficiency with a resistive load (`.rfe`)

*Source in the repository: [`docs/resistive-efficiency.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/resistive-efficiency.md).*

It is the [efficiency measurement](#efficiency-measurement-eff) (`.eff`) with **one difference**: the load of the converter is not an
instrument but **real resistors**, so the output current is not set, it follows from the resistance. The file has the same
format, the same editor, the same `points` and `samples` tables, the same formulas, outputs, cooldown, golden sample and device
card. Everything in [Efficiency measurement (.eff)](#efficiency-measurement-eff) applies; this page is only about the resistors.

Two types of measurement exist (`.eff` and `.rfe`) so that a file says what it is, but both are opened with the same editor.

### The load parameter

A parameter has a `load` instead of `set` / `value` / `sweep`. Its **values are the loads**: the sweep goes through the list,
and the value of the parameter (its name in the formulas) is the nominal resistance of each load.

```json resistive_efficiency.rfe
{
  "variables": [
    {"name": "vin", "set": {"instrument": "psu", "call": "set_voltage"}, "sweep": {"values": [9, 12, 15]},
     "reads": {"daq": {"instrument": "psu", "call": "read_voltage"}},
     "output": {"on": {"instrument": "psu", "call": "output_on"}, "off": {"instrument": "psu", "call": "output_off"}}},
    {"name": "rload",
     "load": {
       "loads": [
         {"name": "10R", "r_ohm": 10, "tol_pct": 1, "power_w": 5, "channel": "201"},
         {"name": "22||47", "parallel": [
            {"r_ohm": 22, "tol_pct": 1, "power_w": 2, "channel": "202"},
            {"kit": "PWR", "ref": "R47"}]}
       ],
       "switching": {"mode": "manual", "settle_s": 0.5},
       "vout": "vout@daq",
       "max_vout_v": 6}},
    {"name": "iin", "reads": {"daq": {"instrument": "psu", "call": "read_current"}}},
    {"name": "vout", "reads": {"daq": {"instrument": "dmm", "call": "measure_voltage"}}}
  ],
  "derived": {
    "pin": "vin * iin@daq",
    "pout": "vout@daq * vout@daq / rload",
    "efficiency": "100 * pout / pin",
    "efficiency_min": "100 * vout@daq * vout@daq / rload_max / pin"
  }
}
```

* `loads`: each load is one resistor (`r_ohm`, `tol_pct`, `power_w`, `channel`) or a `series` / `parallel` group of resistors,
  nested as needed (see [`ola/resistors.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/resistors.py)), or `{"name": "0 A", "open": true}`: **nothing connected**, the
  output left open (0 A; its resistance is infinite, so in the formulas `rload` is `inf` and `vout^2 / rload` is 0). Two loads
  must not have the same resistance.
* `switching`: `manual` (the program asks you to connect each load, showing its schematic). `settle_s` is the wait after connecting.
  A **switch matrix** (relays that connect the resistors in series or in parallel by themselves) is planned for a future version:
  the editor shows it as not yet usable. The engine still has a first, simple `mux` mode (the relays of an `instrument` close the
  `channel` of every resistor of the load, so they end up in parallel), which is not offered by the editor and not supported.
* `vout`: the reading of the output voltage (`vout@daq`) that checks the power in the resistors on **every** reading.
* `max_vout_v`: the largest output voltage you expect; checked **before** the run against the rating of every resistor.
* In the formulas, a load parameter called `rload` gives `rload` (nominal ohms), `rload_min` and `rload_max` (the resistance with
  the tolerances of all the resistors at their worst), so the efficiency can be given with the range the tolerances allow.

A converter with **several outputs** has one load parameter for each (in the editor: **Add load**), each with its own resistors and
its own `vout` reading; whenever any of them changes the outputs are switched off once, and you are asked to connect only the loads
that changed.

Where the load sits in the list of parameters is the nesting of the sweep, like any other parameter: put it **after** the input
voltage to try every input voltage on each load (the load changes rarely), before it to change the load at every point.

### Resistors from a kit

A resistor can be `{"kit": "PWR", "ref": "R22"}` instead of its values: the program takes the values from the
[kit](#kits-of-resistors) when the measurement starts and writes them in the header of the run, so it is known later which values
were used. In the editor, **Add from a kit...** picks the resistors of a kit (one load each, or all in series or in parallel as
one load), **New load...** types one in, and **Save as a kit...** saves the resistors typed in as a **new** kit: a kit that
exists is never changed.

### Loads for a range of output current

In the editor, **Plan from a current range...** calculates the loads for you. You give the kit, the output voltage and the currents
you want, for example 0 to 10 A in 11 points at 12 V, and the program combines **all** the resistors of the kit, in series and in
parallel, nested as far as needed, each physical resistor at most once per load, so that the current at that voltage is as near as
possible to equally spaced targets. It then shows the table (target, combination, resistance, real current, how far it is in
percent of a step, the share of its rating the most loaded resistor carries, and how many resistors must be moved from the previous
point) and, if you accept, **replaces the list of loads** (the resistors stay references to the kit).

* **Output voltage**: *regulated* (a fixed value) or *not regulated*: the conversion ratio times a reference input voltage.
  The plan is only a guide for choosing resistors: in the measurement the current of each point is always the output voltage read
  divided by the resistance, so for a converter that is not regulated the points are equidistant only at the reference voltage.
* **Largest share of the rating** (default 80 %): no resistor of the network carries more than this share of its rating at the
  output voltage, so a resistor of 1 ohm alone is never offered at 12 V with a rating of 100 W (144 W).
* **Fewest moves**: among the combinations near each target the plan prefers the path that moves the fewest resistors from one
  point to the next. The cost of a point is 10 times its distance from the target (in steps) plus the resistors moved.
* **0 A** (no load): if the range starts at 0 the first load is the open output, `{"name": "0 A", "open": true}`. By hand the
  program asks you to *disconnect everything* from the output; with relays it only opens them. The measurement is made as for any
  other point (the converter is on, nothing is connected).
* **Speed**: the search is in Rust (`native/src/combos.rs`): 15 resistors take about 2 s, 20 about 8 s. Without the native module the
  same steps run in Python, with the same result, about 15 times slower. The method is described in
  [`ola/combinations.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/combinations.py).
* The inputs are saved in `load.plan` (only to show them again next time; the measurement uses `loads`).

### Learning a converter that is not regulated

When the output voltage depends on the load, the plan made with the voltage you expect (the conversion ratio times the input) gives
currents that are not the ones you asked for. With **Learn the converter first** checked, at the start of the measurement:

1. a **quick sweep** (`learn_points` loads, default half of the points, the open output included) is made at the **reference
   input voltage** (the parameter you name, `vin_param`; every other swept parameter stays at its first value, one reading per
   point, and the results go to the table `learning`);
2. a **second round** repeats it with loads planned using the voltage found so far, so that it reaches the larger currents too
   when the output sags (`learn_rounds`, default 2);
3. the output voltage as a function of the current is taken from these readings (straight lines between the points measured, the
   open-circuit voltage below the smallest current, the last line continued beyond the largest);
4. the loads are **planned again** with the voltage that belongs to each current (the rating of every resistor is checked at that
   voltage) and **you are shown the plan** (also in the table `plan`): continue, or abort. The kit is read again when the
   measurement starts.
5. the measurement goes on with those loads.

This is an estimate: the points are equidistant only as far as the curve measured at the reference input voltage holds at the
other input voltages, and beyond the largest current the quick sweep reached the curve is extrapolated. The currents of the
measurement are always `vout / rload` as read. The inputs are in `load.plan`: `kit`, `kind` (`regulated` or `unregulated`), `vout_v`
or `ratio`, `vin_v`, `i_min`, `i_max`, `points`, `margin_pct`, `learn`, `learn_points`, `learn_rounds`, `vin_param`.

### What happens at every load change

1. The outputs that the program manages (the supply) are **switched off**.
2. The load is connected: by hand (the operator is asked, with the schematic, and confirms) or by the relays (the previous
   channels are opened, those of the new load closed); then `settle_s`.
3. The parameters are set again and the outputs switched on; the measurement goes on.

On every reading the power in each resistor is computed from the output voltage; if one is above its rating the measurement
stops with a message that names it. At the end, after an error or a stop, the outputs go off first and the relays open after.

### What the instruments must provide

The calls of the efficiency (`set_voltage`, `output_on` / `output_off`, readings) (and, for the not yet supported `mux` mode, `close_channel` and
`open_channels`).

### Not done yet

* The learning sweep measures at one input voltage (the reference one); a converter whose output depends strongly on the input
  is not re-learned at every input voltage.
* The runs with an open output write `rload = inf` (`Infinity` in the run file, `inf` in the CSV): other programs that read the
  JSON Lines files must accept it. The plots of the program with `rload` as a group were not looked at.
* Not tested on real hardware (see the test status list in the README).
* The old `.rfe` files of the previous format (`vin_v`, `loads` at the top, `switching`...) are not read: rewrite them as above.
  The `summary` table and the verdict of the previous module are gone; use the `derived` formulas and the golden sample.

---

## Kits of resistors

*Source in the repository: [`docs/resistor-kits.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/resistor-kits.md).*

The power resistors of a bench are the same from one measurement to the next, so they are kept **once**, in a **kit**, like a cable in the
registry ([Cables and devices: codes, cards and labels](Cables-Devices-and-DUTs#cables-and-devices-codes-cards-and-labels)): a name, the value, the tolerance and the power rating of each resistor, and the relay of the
multiplexer that connects it if it is always wired to the same one. A measurement then says *"the resistor R22 of the kit PWR"* instead of
writing the values again.

The logic is in [`ola/resistor_kits.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/resistor_kits.py) (no Qt); the window is `frontend/ui/ResistorKitsDialog.py`.
Today the [efficiency with a resistive load](#efficiency-with-a-resistive-load-rfe) uses them: its editor picks resistors from a kit and
can save the resistors typed in as a new kit (an existing kit is never changed).

### The window (*Tools* > *Resistor kits...*)

* The list of kits on the left, with **New kit**, **Rename** and **Delete** (after a question).
* The resistors of the selected kit in a table you edit: **name**, **resistance** (in ohms; a value can be typed with a prefix, `4.7k`,
  `2.2M`), **tolerance** (percent), **power** (watts), **relay** (the channel of the multiplexer) and a **note**. *Add resistor* adds a row
  with a free name, *Remove resistor* takes out the selected one.
* **Save** writes the file. A value that is not a number, or that cannot be used (a resistance of 0, a tolerance of 100 %, two resistors
  with the same name), is said and **nothing is written**; the table cannot be left while it has an error.
* **Copy the reference** puts `{"kit": "PWR", "ref": "R22"}` for the selected resistor on the clipboard, to paste into the `loads` of a
  measurement.

### Using a kit in a measurement

```json loads.json
{
  "resistor_kit": "PWR",
  "loads": [
    {"name": "10R", "ref": "R10"},
    {"name": "22||47", "parallel": [{"ref": "R22"}, {"ref": "R47"}]},
    {"name": "10+(22||47)", "series": [{"kit": "PWR", "ref": "R10"},
                                       {"parallel": [{"ref": "R22"}, {"ref": "R47", "channel": "305"}]}]}
  ]
}
```

* `{"kit": "PWR", "ref": "R22"}` names the kit; with `resistor_kit` in the measurement `{"ref": "R22"}` is enough. A resistor that names its
  own kit uses it.
* What the entry says besides `kit` and `ref` **wins over the kit**: `"channel": "305"` above connects R47 to another relay for this
  measurement only, without touching the kit. The name of a load is its own; a load that is only a reference is called as the resistor.
* The project looks the resistors up **when the measurement starts** and writes their values (and `kit` / `ref`, to know where they
  came from) into the **header of the run**: the values that were used stay with the results whatever happens to the kit later. An unknown
  kit or resistor stops the run before anything is switched on and says what there is (*"the kit 'PWR' has no resistor 'R99' (it has: R10,
  R22, R47)"*).
* The editor of the measurement cannot check values it does not have: it accepts the references, says so in a warning on `loads`, and the
  rating and relay checks are done when the measurement starts (with the values from the kit).

### The file

`~/.open_lab_automation/resistor_kits.json` (or the file in `$OLA_RESISTOR_KITS_FILE`), the same folder as the registry of cables. It is
written whole, to a temporary file first, and the previous version is kept as `resistor_kits.json.bak`:

```json resistor_kits.json
{
  "format_version": 1,
  "kits": {
    "PWR": {
      "note": "the power resistors of the bench",
      "resistors": [
        {"name": "R10", "r_ohm": 10, "tol_pct": 1, "power_w": 50, "channel": "201"},
        {"name": "R22", "r_ohm": 22, "tol_pct": 1, "power_w": 50, "channel": "202", "note": "blue one"},
        {"name": "R47", "r_ohm": 47, "tol_pct": 5, "power_w": 25, "channel": "203"}
      ]
    }
  }
}
```

A file that cannot be read is refused with its path and the reason; the program keeps working without the kits.

### Not done yet

A kit is a list of **nominal** values. The resistors do not have a code of their own, are not measured and do not have a history, as the cables
do ([Cables and devices: codes, cards and labels](Cables-Devices-and-DUTs#cables-and-devices-codes-cards-and-labels)); power resistors drift with the currents they carry, so this needs a measurement of each resistor from time to
time, and it is left for later. The kits are in the user's file, not in the project: a project that moves to another computer needs the
file too (the values used in a run are in its header, so the results are never lost).

---

## Line and load regulation (`.reg`)

*Source in the repository: [`docs/regulation.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/regulation.md).*

How much the output voltage of a converter or a regulator changes when the **input voltage** changes (line regulation)
and when the **load current** changes (load regulation). A supply feeds the input, an electronic load draws the current,
and the output voltage is read by a **multimeter or a channel of a datalogger**.

### What it measures

* **Line regulation** (`line_test`): the input voltage is swept at a fixed load current and the output is read at every
  step. Reported as the **spread** of the output over the sweep (mV), in **percent** of the nominal output
  (`device.nominal_v`, otherwise the mean output) and as the **slope** in **mV per volt** (a straight-line fit).
* **Load regulation** (`load_test`): the load current is swept at a fixed input voltage. It is
  `(V at the lowest current - V at the highest current) / reference * 100`, where the reference is `device.nominal_v` or,
  without it, the output at the highest current (the usual "no load to full load"). Also the **output resistance** in
  milliohms: the drop of the output per ampere (a straight-line fit of the voltage against the current).
* The **input at the converter**, if you ask (`input_reading`): the supply setpoint is not the voltage the converter sees
  when the cables drop some. With it the line test uses the measured input, and the drop in the cables is reported for
  every point (`vin_drop_v`) and as `max_vin_drop_v`.
* A **verdict** against `limits`. A regulation beyond the limit is a **result**: the run still ends as *finished*, with
  `FAIL` and a warning in the log.

At least one of the two tests is needed; both can be in one run (the line test first).

### The file

```json regulation.reg
{
  "device": {"label": "5 V buck", "nominal_v": 5.0},
  "supply_channel": 1,
  "output_reading": {"call": "measure_dc_voltage",
                     "args": {"range": "AUTO", "resolution": "DEF", "channels": "103"}},
  "input_reading": {"call": "measure_dc_voltage",
                    "args": {"range": "AUTO", "resolution": "DEF", "channels": "101"}},
  "line_test": {"vin_v": {"start": 9, "stop": 15, "points": 7}, "load_a": 1.0},
  "load_test": {"i_a": {"start": 0, "stop": 2, "points": 5}, "vin_v": 12},
  "timing": {"settle_s": 0, "samples": 2, "interval_s": 0},
  "safety": {"max_vin_v": 20, "max_load_a": 3},
  "limits": {"max_line_pct": 1, "max_load_pct": 2, "vout_min_v": 4.75, "vout_max_v": 5.25},
  "confirm_setup": false
}
```

| Field | Meaning |
|---|---|
| `device.label`, `device.dut_id`, `device.version`, `device.nominal_v` | the converter, its code and version in the DUT archive ([Devices under test (DUT): the archive](Cables-Devices-and-DUTs#devices-under-test-dut-the-archive)) and its output voltage (the regulation in % refers to it) |
| `supply_channel` | the output channel of the supply, **needed for a supply with several outputs**: the voltage is set and read there and only that output is switched on and off |
| `output_reading` | how the output voltage is read: `call` (`measure_dc_voltage`), `args`, and `scale` / `offset` (the voltage is `reading * scale + offset`: a 1/2 divider has `scale` 2) |
| `input_reading` | the same for the input voltage **at the converter**; `role` can be `supply` to take the supply's own reading. Without it the setpoint is the input voltage |
| `line_test.vin_v` | the input voltages to try: `{"start", "stop", "points"}` (or `"step"`) or `{"values": [...]}` |
| `line_test.load_a` | the fixed load current during the line test (0 by default: no load needed) |
| `load_test.i_a` | the load currents to try, as above |
| `load_test.vin_v` | the fixed input voltage during the load test |
| `timing` | `settle_s` (wait after a change, 1 s by default), `samples` (readings averaged, 3) and `interval_s` (between them, 0.1 s) |
| `safety` | `max_vin_v` and `max_load_a`: a test that goes above them is an error and **nothing is switched on** |
| `limits` | `max_line_pct`, `max_load_pct` (the regulation, in absolute value), `vout_min_v`, `vout_max_v` (the output must stay inside) |
| `golden` | optional: check the result against a **golden sample** of the project: `name` and `tolerances` ([Checking against a golden sample](Comparing-Results#as-a-step-of-a-measurement)) |

#### The voltmeter: multimeter or datalogger

The role `meter` is any instrument that answers `measure_dc_voltage`, so **a datalogger works in place of a multimeter**.
The arguments of that call are the instrument's own, and are written in `args`:

| Instrument | `args` |
|---|---|
| a **datalogger** (Keysight 34970A / 34972A, DAQ970A / DAQ973A) | `{"range": "AUTO", "resolution": "DEF", "channels": "103"}`: the channel is the one wired to the output |
| a **multimeter** (Agilent 34401A) | `{"range": "DEF", "resolution": "DEF"}` (automatic range) or numbers, `{"range": 10, "resolution": 0.001}`: no channels, and `AUTO` is not accepted |

The call needs `range` and `resolution`: without them the instrument's library says so (*"needs argument 'range'"*). A new
file starts with `DEF` for both, which works as it is with a multimeter; with a datalogger add `channels`, otherwise the
run is refused before the question and the message names the field (`output_reading.args`). The
HP 3478A does not have this call yet. One datalogger can read the output and the input at the converter on two channels
(`output_reading` and `input_reading` with different `channels`).

### Safety

* The load is set to constant current and to **0 A before the supply is switched on**.
* `safety` refuses a test above `max_vin_v` or `max_load_a` **before** anything is switched on.
* A test that draws current without an electronic load bound to the role `load` is refused before anything is switched on.
* A call that one of the instruments does not have, or a value it does not take (any voltage or current of the test, the arguments
  of a reading), refuses the run **before the question**, with the instrument, its model and the field of the file.
* At the end, **also after an error or a stop**, the load goes back to 0 A and is switched off, then the supply is
  switched off. If one of them cannot be switched off the log says so and the other is still switched off.

The measurement asks once to connect the instruments (and it is shown, with the connection list, in the window of the
connections: [Connection diagrams (wiring.json)](Wiring-Diagrams#connection-diagrams-wiringjson)).

### Results

* **Table `points`**: a row per step: `test` (`line` or `load`), `vin_set_v`, `vin_v` (measured at the converter if asked),
  `load_a`, `vout_v` (the mean), `vout_spread_mv` (max minus min of the readings) and `samples`.
* **Table `summary`**: a row per test. Line: the input range, `span_mv`, `line_regulation_pct`,
  `line_regulation_mv_per_v`, the reference and the output range. Load: the current range, the output at the lowest and at
  the highest current, `load_regulation_pct`, `output_resistance_mohm`. And the `verdict`, and `max_vin_drop_v` with an
  input reading.
* **Curves**: `vout_vs_vin` and `vout_vs_load`, drawn as the points come in. They have a different x axis (V and A), so only one is
  shown at a time: with both tests the first is the line regulation, tick the other one to see it.

If the meter is in **overload** (it answers `9.9E+37`: the voltage is beyond its range) the voltage of that point is empty
and the log says which instrument and channel. The figures and the verdict of a test with an empty point are **not
computed**, and the log says so: the point that is missing could be the worst one.

If the converter gives **no output** at any step (below 5 % of `device.nominal_v`, or below 10 mV without it) the points are
kept, the regulation is left empty and the log asks whether the converter is on and connected. It never passes the limits: the
verdict is `FAIL` if the output is below `vout_min_v`, otherwise there is none. If the output goes away only at some points (the
converter stops, or the supply reaches its current limit) the log says how many and which is the first.

### What the instruments must provide

The logical calls `set_voltage` and `output_on` / `output_off` of the supply, `set_mode`, `set_current_level` and
`load_on` / `load_off` of the load, and `measure_dc_voltage` of the meter. A test plans every one of them for models of
the library (two supplies, three loads, two dataloggers and a multimeter). `ola/sim_bench.py` (`SimBench`) is a
simulated converter with its supply, load and meter, used by the tests; the figures the module finds are checked against
the line sensitivity and the output resistance of the simulation.

### Not done yet

Tried only with the simulated bench. Not measured yet: regulation against temperature, the settling of the output after
a step (a different measurement: the load transient), and the regulation of a converter with several outputs (cross
regulation).

---

## Ripple and noise (`.rpl`)

*Source in the repository: [`docs/ripple.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/ripple.md).*

The ripple and the noise on the output of a supply (a rail of a converter, a linear regulator, a battery charger),
measured with an oscilloscope. The scope channel is put across the output, **AC coupled** and limited to **20 MHz**, the
usual way to quote ripple and noise, and the whole acquisition memory is read and analysed.

### What it measures

From the volts at the probe tip:

* the **peak-to-peak** value, the positive and negative peaks (from the mean) and the **rms** of the AC part;
* the DC level (the mean: meaningful with DC coupling, about 0 with AC coupling) and, with `device.nominal_v`, the
  peak-to-peak as a percentage of the nominal voltage;
* from the **spectrum** (Hann window): the **frequency of the ripple**, the highest peaks (the fundamental and its
  harmonics, with their amplitudes) and the **noise**: the rms of what is left once the peaks are taken away. The
  amplitude of a peak is good to about 3 %;
* with `captures` above 1 the capture is repeated, and the **worst** peak-to-peak and the mean of them are also given;
* with `conditions` (a list of load currents and an electronic load) one row for each current: **ripple against load**;
* a **verdict** against `limits` (`max_pp_v`, `max_rms_v`). Too much ripple is a **result**, the run still ends as
  *finished*, with `FAIL` and a warning in the log.

### The file

```json ripple.rpl
{
  "device": {"label": "5 V rail", "nominal_v": 5.0},
  "scope": {"channel": 1, "probe_attenuation": 1, "coupling": "AC", "bandwidth_limit_hz": 20000000,
            "volts_per_div": 0.01, "time_per_div": 0.000002, "memory_depth": 100000},
  "trigger": {"level_v": 0, "slope": "RISE", "mode": "AUTO"},
  "captures": 3,
  "capture_wait_s": 0,
  "conditions": {"currents_a": [0.0, 1.0, 2.0], "settle_s": 0},
  "limits": {"max_pp_v": 0.05, "max_rms_v": 0.01},
  "confirm_setup": false
}
```

| Field | Meaning |
|---|---|
| `device.label`, `device.dut_id`, `device.version` | what is measured, and its code and version in the DUT archive ([Devices under test (DUT): the archive](Cables-Devices-and-DUTs#devices-under-test-dut-the-archive)); the name is filled from the card |
| `device.nominal_v` | the output voltage, to give the ripple as a percentage (optional) |
| `scope.channel` | the channel of the oscilloscope |
| `scope.probe_attenuation` | 1 for a coax connection or a 1:1 probe, 10 for a 10:1 probe. Set the same on the probe |
| `scope.coupling` | `AC` (the ripple only, the default in the editor) or `DC` |
| `scope.bandwidth_limit_hz` | 20 MHz is the usual way to quote ripple and noise; 0 = full bandwidth (the spikes too) |
| `scope.volts_per_div`, `scope.offset_v` | optional; without them the scope keeps its settings. Use a small scale (10 mV/div) for ripple of some tens of millivolts, so that the converter has enough levels |
| `scope.time_per_div`, `scope.memory_depth` | optional. At least 5 periods of the ripple must fit in the record. Most oscilloscopes accept only some memory depths (`10000`, `100000`, `1000000`...): another value is refused with a message that says so |
| `scope.acquisition` | `NORMAL`, `AVERAGE` or `HIRES` (optional) |
| `scope.bits` | 8 (the default) to 16: the resolution of the transfer |
| `trigger` | `level_v`, `slope` (`RISE`, `FALL`, `EITHER`) and `mode` (`AUTO`, `NORMAL`); optional. With AC coupling 0 V is the middle of the ripple |
| `captures` | number of captures (1 to 100) |
| `capture_wait_s` | seconds to wait after starting an acquisition before reading it (0.5 by default). It is never less than **one screen and a half** at the time base the oscilloscope says it uses (at 100 ms/div: 1.5 s): the time to fill the screen and for the trigger to arrive |
| `conditions` | `currents_a` (load currents, at most 50) and `settle_s`: needs an electronic load bound to the role `load`. It is set to constant current, switched on at the first current and **switched off at the end, also after an error or a stop** |
| `spectrum`, `peaks` | compute the spectrum (the frequency of the ripple and the noise need it) and how many peaks to report (5 by default) |
| `limits` | `max_pp_v` and `max_rms_v`, in volts |
| `confirm_setup` | `false` skips the question |
| `golden` | optional: check the result against a **golden sample** of the project: `name` and `tolerances` ([Checking against a golden sample](Comparing-Results#as-a-step-of-a-measurement)) |

The measurement asks once to connect the probe: **across the output capacitor, with the ground spring and not a long
ground lead**. A long lead picks up the switching spikes and shows them as ripple, which is the most common mistake.

### Results

* **Curves**: `waveform` (the signal against time, thinned to at most 4000 points but keeping every peak), and `spectrum_dbv`
  (dBV rms against frequency on a logarithmic axis), hidden at first. With `conditions` one pair for each current:
  `waveform @ 1 A`.
* **Table `points`**: one row (one per load current with `conditions`) with the figures above, the number of samples and
  the sample rate, the coupling and the bandwidth limit used, and the verdict with the reasons in the log.

**Warnings** in the log say when the figures cannot be trusted: the signal touches the edge of the screen (the peaks are
cut), only a few different levels are in the record (the resolution of the oscilloscope is the limit: use a smaller V/div),
a record shorter than the screen (the oscilloscope was read too early), fewer than 5 periods of the ripple in it, or a sample rate below 5 times the ripple frequency. The edge of the screen is
found with the scale and the offset that the oscilloscope says it uses, so the check works also without `volts_per_div` in the
file; if the oscilloscope does not tell them and the file has no `volts_per_div`, the log says that the check was not made.

### What the oscilloscope must provide

The logical calls of the oscilloscope category ([`Instruments_LIB/COMMAND_NAMES.md`](https://github.com/mede-erik/Instruments_LIB/blob/main/COMMAND_NAMES.md)):
`set_channel_state`, `set_probe_attenuation`, `set_channel_coupling`, `set_channel_bandwidth_limit`, `set_channel_scale`,
`set_channel_offset`, `set_timebase_scale`, `set_acquisition_type`, `set_acquisition_depth`, the trigger calls,
`run_acquisition`, and the transfer of the whole memory (`handle.read_waveform_full`, which stops the acquisition and
reads it in blocks). A test plans every one of them for the Siglent SDS824X HD, the Rigol DS1054Z and the Tektronix MSO54.
All of them, and those of the load, are **checked before the question** for the model that is bound: a call it does not have or a
value it does not take refuses the run, naming the field. The Rigol and the Tektronix models are refused for now: their entry in
the library has no `read_waveform` yet.
`ola/sim_scope.py` (`SimScope`, `SimLoad`) is a simulated oscilloscope on a switching supply, used by the tests; the figures
the module finds are checked against what the simulation contains. The spectrum is computed by [`ola/spectrum.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/spectrum.py).

### Not done yet

Tried only with the simulated oscilloscope. Not measured yet: ripple against input voltage (a power supply on the input
could be swept as the load is), the spikes at the switching edges as figures of their own (the full-bandwidth waveform shows
them), and the check of the scope bandwidth itself.

---

## Pulse on an electronic load (`.pls`)

*Source in the repository: [`docs/pulse-load.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/pulse-load.md).*

A current pulse on an electronic load, as a measurement of the project: the load makes the pulse in its **dynamic mode**
(a high and a low current, a width and a repetition frequency) while the program reads its voltage and current and
records them. It replaces the *Pulse Generator* tool of the *Tools* menu, which is gone: the pulse is created from *New
measurement*, its parameters are saved in a file, and it runs from the project window like the other measurements.

### What it does

1. **Checks before anything is switched on.** The parameters must be valid (the width must fit in the period). The peak
   and the average power of the pulse (power = current × voltage) are compared with the maximum power the library gives
   for the load. The voltage is the larger of the *working voltage* of the file and the voltage the load reads at that
   moment. A pulse above the limit, a current above the maximum of the load, a power limit with no known voltage, or a
   voltage in overload (the load answers `9.9E+37`) is **refused**, with the powers and the limit in the message, and nothing is switched on.
2. **Starts the pulse** with logical calls only: `set_dynamic_level_high`, `set_dynamic_level_low`,
   `set_dynamic_timing` (frequency and duty cycle), `enable_dynamic_mode`, `load_on`. A load model that lacks one of
   them (or `disable_dynamic_mode`, `load_off`) is refused, naming the calls.
3. **Reads** `read_voltage` and `read_current` every `read_interval_s` until `duration_s` has passed or you press *Stop*,
   and records the time, the voltage, the current and their product (table `points`, shown as curves in the run window).
   The run window also draws **the shape of the pulse** that was asked for (the curve `profile`).
4. **Switches the load off at the end**, also after an error or a stop: the load input first, then the dynamic mode. In the
   other order the load would draw, for a moment, the static current that was set before the measurement. If a call fails
   the others are still sent, `load_off` a second time, and the failure is written in the log.

### The file

```json pulse.pls
{
  "amplitude_a": 1.0,
  "base_level_a": 0.0,
  "width_us": 100,
  "frequency_hz": 1000,
  "rise_time_us": 10,
  "fall_time_us": 10,
  "voltage_v": 12.0,
  "duration_s": 10,
  "read_interval_s": 0.5
}
```

| Field | Meaning |
|---|---|
| `amplitude_a`, `base_level_a` | the high and the low current in A, 0 or more |
| `width_us` | the time at the high level in every period, in microseconds (1 or more); it must fit in the period of `frequency_hz` |
| `frequency_hz` | the repetition frequency; with the width it gives the duty cycle sent to the load (`width × frequency / 10000` %) |
| `rise_time_us`, `fall_time_us` | the edges of the **drawing** only; the load makes its own edges. An edge that is not in the file is the **fastest the load can make**: the difference between the two levels divided by the slew rate that the library gives for the model (`current_slew_rate_a_per_ms`). If the library does not give it the value is **required**: the editor marks the field and the run is refused before anything is switched on |
| `voltage_v` | the voltage across the load, which the circuit under test decides. Needed when the load has a power limit and the load cannot read it |
| `duration_s` | optional: how long the pulse runs; without it, until *Stop* |
| `read_interval_s` | the time between two readings, 0.05 s or more (0.5 s by default) |

The role is `load` (category electronic load); the instrument is chosen in the editor.

### The editor

*Edit* in the project window opens the form of the module with the **preview** of the pulse (the trapezoid, two periods)
above it, redrawn at every change; with the values not valid nothing is drawn. The same limits of the old tool act while
you type, using the model of the load chosen in the file:

* a current above the **maximum current** of the load is brought back to it, with a message;
* a pulse whose peak or average power is above the **power limit** has the **parameter changed last** corrected to the
  largest value that keeps it within the limit, and the message says which one and to what (changing the working
  voltage lowers the amplitude, since the voltage comes from the circuit).

Nothing is checked until a load is chosen or when the library gives no limit. The same checks run again when the pulse
starts, with the voltage read from the load.

### What is not done

* The rise and fall times are not sent to the load: the library has current slew rate calls
  (`set_current_slew_rate_rise` / `_fall`), but the old tool never used them and they were not tried on a real load.
* The operating mode (CC, CV, CP) of the old tool was never sent to the load and is not in the file: the pulse is a
  constant-current dynamic mode.
* Not tried on a real electronic load, only with a simulated one.

---

## Time log (`.tlg`)

*Source in the repository: [`docs/time-log.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/time-log.md).*

Reads one or more values from the instruments at a fixed interval and records them against time: the temperatures of a heat run,
the output voltage of a supply over a night, the current of a battery. It is the module for anything that has no sweep, only a
value that changes.

### How it works

The log has one or more **sources**, one for each instrument. Each source reads its instrument at its own **interval**: a
multimeter every hour, a datalogger every ten minutes, the internal readings of a supply every five minutes. For every sample a
source asks its instrument for each of its **readings** (a logical call of the library, with optional arguments) and writes one
row in its own **table**, named after the source, with `t_s` (the time at which the reading of the sample **started**, from the
start of the run) and one column for each reading.

The samples are scheduled **from the start**, not from the end of the previous one: a slow reading shortens the next wait, it does
not move the following samples later, so the log does not drift. If a reading takes longer than the interval of its source, the
samples that fell due in the meantime are **skipped** and a warning is written to the log.

Each source ends after its `samples`, or when its next sample would fall after the common `duration_s`. Without `duration_s` every
source needs `samples`, otherwise the log would never end. If a reading fails the log **stops with an error** and what was recorded
is kept.

A reading in **overload** (the instrument answers `9.9E+37`: the input is beyond the range, or a thermocouple is open) is an empty
cell and the log goes on: a warning names the instrument, the reading and the channel when the overload begins, another line says
when it ends.

### The file

```json temperatures.tlg
{
  "duration_s": 86400,
  "sources": [
    {"name": "dmm", "instrument": "dmm1", "interval_s": 3600,
     "readings": [{"name": "vout", "call": "read_voltage"}]},
    {"name": "daq", "instrument": "daq", "interval_s": 600, "samples": 500,
     "readings": [{"name": "temp1", "call": "measure_temperature", "args": {"channels": "101"}}]},
    {"name": "psu", "instrument": "psu1", "interval_s": 300,
     "readings": [{"name": "v", "call": "read_voltage", "channel": 1}, {"name": "i", "call": "read_current", "channel": 1}]}
  ]
}
```

| Field | Meaning |
|---|---|
| `duration_s` | the whole log: no sample is taken after it. Optional, above 0 |
| `sources` | a non-empty list, one entry per instrument |
| `name` | the name of the source: it is also the name of its table in the results. Unique, not `points` nor `t_s` |
| `instrument` | the name of one of the instruments chosen for the run |
| `interval_s` | the time between two samples of this source, at least 0.001 s |
| `samples` | how many samples the source takes, at least 1. Optional when `duration_s` is given |
| `readings` | a non-empty list. Each reading has a `name` (unique in the source, it becomes the column; `t_s` is reserved), a `call` (a logical call of the library that gives a value, [Instrument calls, steps and transports](Engine#instrument-calls-steps-and-transports)), an optional `channel` (integer, see below) and optional `args` (an object) |

#### The readings an instrument has inside

Any instrument of the project can be read: the voltage, current and power of a supply or of an electronic load, the value of a
multimeter, and so on. The editor offers, for the instrument of a source, **its readings** (`read_...` and `measure_...` calls that
give a number, with their unit), not every command of the model: the status and calibration queries are left out.

A reading can name a **`channel`**. A supply with several outputs takes it as the `channel_number` of the call; a **multichannel
load** has the channel selected first (`select_channel`); an instrument that has no channels refuses a reading that names one, and
the run does not start. A load with one input and a multimeter have no channel. The editor fills in channel 1 when the call takes one.

A datalogger is better read with the scan below: one call reads all its channels. Reading it channel by channel with
`measure_...` calls is possible but needs the arguments of the call (`channels`, `range`...) in `args`.

The `instrument` of a source must be one of the instruments chosen in the editor: if it is not, the run does not start and says which
ones are bound.

#### A datalogger read with one scan

A datalogger can be read **all its channels together**: a source with `"scan": true` has `channels` instead of `readings`. The
channels are the ones of the instrument file (`channel_id`, `meas_type`, optional `range` and `resolution` (`AUTO` or a number, also written as text: `"10"`), `probe_type`,
`sensor_type`, `attenuation`); a channel with an `attenuation` has its value divided by it, as in the remote control tab. The datalogger is configured once at the start of the run, and every sample is one scan whose values go to the
channels in channel-number order. The same channel checks as the remote control tab apply, so a channel the datalogger cannot
configure is refused before the run starts.

```json datalogger.tlg
{
  "sources": [
    {"name": "daq", "instrument": "daq", "interval_s": 600, "samples": 500, "scan": true,
     "channels": [
       {"name": "temp1", "channel_id": "101", "meas_type": "TEMP", "probe_type": "TCouple", "sensor_type": "K"},
       {"name": "vout", "channel_id": "103", "meas_type": "VOLT:DC", "range": "10"}]}
  ]
}
```

#### The editor

The time log has its own editor, opened by the Measurements tab. It lists the sources, one for each instrument of the file, and for
the selected one it shows the name, the instrument, the interval, the samples and either the readings (the calls offered are those
of the instrument's model in the library) or, for a datalogger scan, the **channels defined for it in the instrument file**: they are listed with a tick box (all ticked at
first, with *All* and *None* buttons) and only the ticked ones are logged. Their settings (range, probe, sensor, attenuation...) are
copied from the instrument file when the log is saved, so open and save the editor again after changing them. A channel that the file no
longer has stays in the list, marked, until it is unticked. The duration is at the top. **Save** asks the
time-log module whether the file is valid, and shows the problems instead of saving if it is not.

#### The earlier format

A file with `channels` and a single `interval_s` is still read, as before: all the channels are sampled together at that interval
and written to the main table of the results (`points`). Each channel names its own `instrument`. It cannot be mixed with `sources`
in the same file.

```json old-temperatures.tlg
{
  "interval_s": 1.0,
  "duration_s": 3600,
  "channels": [
    {"name": "vout", "instrument": "dmm1", "call": "read_voltage"},
    {"name": "temp1", "instrument": "daq", "call": "measure_temperature", "args": {"channels": "101"}}
  ]
}
```

### How to use it

1. Choose the instruments in the editor (they are the role `instruments`, any category, as many as you need).
2. Give each source the instrument it reads and an interval that the instrument can follow: a datalogger reading many channels, or
   a DMM at a slow rate, can take seconds for one sample.
3. Watch the progress: the total is the sum of the `samples` of the sources; a source without `samples` counts the samples that fit in `duration_s` at its interval.
4. Stop it at any moment with the stop button; the samples already read stay in the run.
5. The samples of each source are a table with its name: choose it in the *Results* or in the *Plot* tab, which draws any channel
   against the time. *Export CSV* writes the table chosen.

The window of the connections ([Connection diagrams (wiring.json)](Wiring-Diagrams#connection-diagrams-wiringjson)) lists the sources, in order, before the run.

### Not done yet

A limit or an alarm on a value, and a log that continues across a stop, are not there. The readings of a source are not
checked against the instrument's limits before the run.
