# Efficiency measurement (`.eff`)

Tells the efficiency of a converter at every load current and input voltage that you want. It works for anything with a power that goes in and one that goes
out: you say what to set and what to read, and write the formulas. If the load is made of resistors instead of an instrument, use the
[efficiency with a resistive load](resistive-efficiency.md).

![How the instruments are connected](../ola/modules/efficiency/efficiency.svg)

## What you need

- A **power supply** for the input of the converter.
- An **electronic load** on its output.
- Something that reads the **input current and the two voltages at the converter**: a datalogger with a shunt, or multimeters. The readings of the supply
  and of the load can do, but they include the drop of the cables.
- The converter, and what it can take, for its safety limits.

## How to measure

1. **Create the measurement**: *New measurement...*, type *Efficiency*.
2. **Add the parameters** in the tab *Parameters*, one for each thing that is set or read. For a converter they are usually four:

   | Name | It is set on | It is read by |
   |---|---|---|
   | `iout`, the output current | the load, with the values to try | the load |
   | `vin`, the input voltage | the supply, with the values to try | the datalogger, at the converter |
   | `iin`, the input current | nothing: it is only read | the datalogger, on the shunt (*Scale* is 1 / resistance) |
   | `vout`, the output voltage | nothing: it is only read | the datalogger |

   The names are yours. **The order matters**: the first parameter is set first, and is the fastest sweep; the second advances when the first has done all its
   values.

   ![The editor of an efficiency file](images/editor-efficiency.png)
3. **Say how the outputs are switched**: tick *Output switching* for the load and for the supply, and choose the calls that switch them on and off. In the tab
   *Power-on order* put the supply first and the load second.
4. **Set the limits** of the converter in *Safety limits*: a value outside them is refused before anything is switched on.
5. **Write the formulas** in the tab *Formulas*. A reading is `name@label`: `vin@daq` is `vin` read by the one that you called `daq`.

   | Name | Formula |
   |---|---|
   | `pin` | `vin@daq * iin@daq` |
   | `pout` | `vout@daq * iout@load` |
   | `efficiency` | `100 * pout / pin` |
6. **Choose the times** in the tab *Timing*: how long to wait at every point before reading, and how many readings to average.
7. **Connect** the instruments. The tab *Connections* shows what goes where, for the parameters as they are now.
8. **Save** and press *Start measurement*. The top line of the editor says how many points there are and how long they take, or how many errors are left.
9. **Read the results** in the window of the run. The outputs are off again.

## What you get

![The window of a run: the efficiency of a converter against the load current](images/run-efficiency.png)

The tab *Plot* draws what you choose on its two axes, for example the efficiency against the load current, with a curve for each input voltage. The tab *Results*
has a row for every point, while the measurement goes on: the values that were set, the mean of every reading, and the results of the formulas.

![The window of a run, with the table of the results](images/run-table.png)

The table *Readings of each point* has every single reading, so you can see the converter warming up. Both are exported with *Export CSV*.

## If something is not right

| What you see | What to do |
|---|---|
| *Efficiency ... (≥ 100 %)* | a reading is wrong: an ammeter with an offset, the *Scale* of another shunt, two channels exchanged, a range that is too low. The program asks: measure again, skip the point or abort ([more](#an-efficiency-of-100--or-more)) |
| *'vin' read by daq (...) differs from the set value (...)* | the instrument did not do what was asked, or the cables drop the voltage. *Retry*, *Abort* or *Skip the check* ([more](efficiency-settings.md#checking-that-the-instrument-did-what-was-asked)) |
| *These outputs are already on and will be switched off when the measurement ends* | go on, or abort and mark the output as *always on* |
| an **empty cell**, and *overload* in the log | the input of the meter is beyond its range (it answers `9.9E+37`): choose a higher range |
| an empty efficiency at 0 A | it is a division by zero: the point is right, the figure does not exist |
| *unknown name ...* at a formula | the message suggests the name: a reading needs its label, `iin@daq` |
| the measurement does not start: *Cannot start yet: ... error(s) to fix* | the problems are listed at the bottom of the editor: double-click one to go to its field |

## All the settings

This table says what each tab is for. The fields of the file, one by one, are in [All the settings of the efficiency](efficiency-settings.md).

| In the editor | In the file | What it does |
|---|---|---|
| *Converter under test (optional)*, *DUT (archive)*, *DUT version*, *Variant of this run* | `device` | the converter as a [DUT](duts.md) of the archive, its version and what you changed for this run ([more](efficiency-settings.md#the-converter-under-test)) |
| *This parameter is set on an instrument* | `variables[].set` | the instrument, the call that sets it and its arguments. Left off, the parameter is only read |
| *Value*, *Values* | `variables[].value`, `variables[].sweep` | a fixed value, a list, or a range with a number of points or a step |
| *Readings* | `variables[].reads` | who reads it, with a *Scale* and an *Offset* |
| *Check that the value was applied* | `variables[].verify` | compares the value with one of its readings at every point |
| *Safety limits* | `variables[].limits` | the lowest and the highest value allowed |
| *Output switching* | `variables[].output` | the calls that switch the output, and when ([more](efficiency-settings.md#outputs-cooldown-and-power-order)) |
| *Settling time before reading (s)* | `timing.settle_s` | the wait at every point |
| *Readings to average*, *Interval between readings (s)* | `timing.samples`, `timing.interval_s` | five readings every 10 s are 5 and 10 |
| *Cooldown between sweeps (s)* | `timing.cooldown_s` | [below](#let-the-converter-cool-down) |
| *Switch the outputs off if nobody answers for (min)* | `timing.answer_timeout_min` | [below](#when-nobody-answers); empty is 10 minutes, 0 is never |
| *Waveforms* | `scope_capture` | [below](#the-waveforms-during-the-sweep) |
| *Formulas* | `derived` | the results; plain arithmetic ([which functions](efficiency-settings.md#names-in-formulas)) |
| *Power-on order* | `power_order` | the outputs are switched on in this order and off in the reverse one |
| *Extra calls at the start*, *Extra calls at the end* | `startup`, `shutdown` | for anything that is not the output of a parameter |

## Special cases

### An efficiency of 100 % or more

A converter always loses something, so an efficiency of 100 % or more is an **error of that point**, not a result. The measurement stops there and asks, with the
readings it comes from: *Measure again*, *Skip the point* or *Abort*. A point that you skip is saved with its values and marked: its row is red, and it is a red cross in the
plot. **The other points are not proved good**: they come from the same instruments. Find the cause, then measure again.

What is checked, and how a formula is recognised as an efficiency, is in [the settings](efficiency-settings.md#an-efficiency-of-100--or-more).

### When nobody answers

A question can appear when nobody is in the laboratory, with the converter on. After 10 minutes without an answer the program switches the **outputs off**, the load first, and
keeps the question open: with the answer it switches them on again and goes on from that point. The time is in the tab *Timing*. An output that is *always on* is not touched
([more](efficiency-settings.md#when-nobody-answers)).

### Let the converter cool down

Give a *Cooldown between sweeps (s)*, and choose *also off during cooldown* in the *Mode* of the outputs to switch off. Every time the first parameter has done all its values and
another one advances, those outputs are switched off, the program waits, and switches them on again. Nothing is switched off between the points of a sweep.

![The first parameter of the list changes at every point, the second at the end of each sweep, with a cooldown between two sweeps](images/sweep-order.svg)

### A supply that must never be switched off

An auxiliary supply that keeps a microcontroller alive must stay on: choose *always on (never switched off)* in its *Mode*. The program switches it on only if it is off, and
**never** switches it off, not even after an error or a stop ([more](efficiency-settings.md#always-on)).

### The waveforms during the sweep

An oscilloscope can take the waveforms at some steps: every *N* steps, or when a quantity goes beyond a limit, for example when the efficiency is below 85 %. Choose it in the tab
*Timing*, section *Waveforms*; what it takes is decided by the oscilloscope settings files of the project that are switched on. The window of the run draws them in the tab *Waveforms*
([more](efficiency-settings.md#waveforms-during-the-measurement)).

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument. The file, the outputs, the tables of a run and the checks are in
[All the settings of the efficiency](efficiency-settings.md).

### Not done yet

The measurement has been tested against simulated instruments only, not on real hardware.
