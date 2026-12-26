# Line and load regulation (`.reg`)

Tells how much the output voltage of a converter or a regulator changes when the **input voltage** changes (line regulation) and when the **load
current** changes (load regulation), its **output resistance**, and a `PASS` / `FAIL` verdict.

![How the instruments are connected](../ola/modules/regulation/regulation.svg)

## What you need

- A **power supply** for the input of the converter.
- A **multimeter or a datalogger** that reads the output voltage.
- An **electronic load**, for the load regulation, or for a line regulation with some current.
- The converter, and what it can take: the program refuses a test above the limits you write.

## How to measure

1. **Create the measurement**: *New measurement...*, type *Line and load regulation*.
2. **Choose the instruments** in the editor: *Supply*, *Electronic load*, *Voltmeter (multimeter or datalogger)*. For a supply with several outputs
   give the *Supply output channel* too.

   ![The editor of a regulation measurement](images/editor-regulation.png)
3. **Say how the voltage is read**, in *Output reading: arguments*. A new file is right for a multimeter as it is; with a datalogger add the channel
   ([which values](#the-voltmeter-a-multimeter-or-a-datalogger)).
4. **Choose the tests**, one or both:
   - *Line test*: the *input voltages* to try, and the *load current* that stays fixed;
   - *Load test*: the *load currents* to try, and the *input voltage* that stays fixed.
5. **Protect the converter**: write *Safety: highest input voltage* and *Safety: highest load current*. A test that goes above them is refused before
   anything is switched on.
6. **Connect** the supply, the load and the meter. The tab *Connections* shows how.
7. **Save** and press *Start measurement*. The program asks once whether everything is connected; at the end it switches off the load, then the supply.

## What you get

![The window of a run: the output voltage against the input voltage](images/run-regulation.png)

The tab *Curves* draws the output voltage as the points come in, against the input voltage or against the load current: choose one of the two, because
they have different axes. The tab *Results* has the points, and the *Summary* with a row for each test:

| Figure | What it says |
|---|---|
| **line regulation** | how much the output changes over the input voltages: in mV, in percent, and in **mV per volt** |
| **load regulation** | how much the output falls from the lowest to the highest current, in percent |
| **output resistance** | the fall of the output for each ampere, in milliohms |
| **drop in the input cables** | the largest one, if you read the [input at the converter](#the-input-at-the-converter) |
| **verdict** | `PASS` or `FAIL` against your limits |

![Line regulation: the output voltage against the input voltage; load regulation: the output voltage against the load current](images/regulation.svg)

A regulation beyond the limit is a **result**, not an error: the run ends as *finished*, with `FAIL` and a warning in the log.

## If something is not right

| What you see | What to do |
|---|---|
| *needs argument 'range'*, or the run is refused naming `output_reading.args` | the arguments of the reading are not those of your meter: [see the table](#the-voltmeter-a-multimeter-or-a-datalogger) |
| *... not computed, the output is ... V: is the converter on and connected?* | there is no output at any step: check the converter and the cables. It never passes the limits |
| *no output at ... of ... points ...: did the converter stop, or the supply reach its current limit?* | the converter does not start there, or the current limit of the supply is too low |
| *... points have no voltage (overload of the meter: is its range too low?)* | choose a higher range. Nothing is computed from a test with an empty point: the one that is missing could be the worst |
| the input voltage is lower than the one you set | the cables drop some of it: [read it at the converter](#the-input-at-the-converter) |
| the run is refused before the question | an instrument does not have a call, or does not take a value of the test: the message names the instrument, its model and the field |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Converter name* | `device.label` | what is measured; it is saved with every run |
| *Device under test (DUT archive)*, *Version of the DUT*, *Variant of this run* | `device.dut_id`, `device.version`, `device.variant` | the converter as a [DUT](duts.md) of the archive, its version and what you changed for this run |
| *Nominal output voltage* | `device.nominal_v` | the regulation in percent refers to it |
| *Supply output channel* | `supply_channel` | **needed for a supply with several outputs**: only that one is set and switched |
| *Output reading: call*, *Output reading: arguments* | `output_reading.call`, `output_reading.args` | how the output voltage is read |
| *Output reading: scale*, *Output reading: offset* | `output_reading.scale`, `output_reading.offset` | the voltage is `reading * scale + offset`: a 1/2 divider has a scale of 2 |
| *Input reading: instrument*, *Input reading: call*, *Input reading: arguments*, *Input reading: scale* | `input_reading.role`, `input_reading.call`, `input_reading.args`, `input_reading.scale` | the same for the input voltage at the converter |
| *Line test: input voltages*, *Line test: load current* | `line_test.vin_v`, `line_test.load_a` | the voltages to try, and the fixed current (0 by default: no load is needed) |
| *Load test: load currents*, *Load test: input voltage* | `load_test.i_a`, `load_test.vin_v` | the currents to try, and the fixed voltage |
| *Wait after a change* | `timing.settle_s` | before reading (1 s by default) |
| *Readings averaged*, *Interval between readings* | `timing.samples`, `timing.interval_s` | 3 readings, 0.1 s apart, by default |
| *Safety: highest input voltage*, *Safety: highest load current* | `safety.max_vin_v`, `safety.max_load_a` | a test above them is refused before anything is switched on |
| *Limits* | `limits` | `max_line_pct` and `max_load_pct`, the largest regulation; `vout_min_v` and `vout_max_v`, where the output must stay |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good unit of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |
| *Ask to connect before measuring* | `confirm_setup` | untick it for a script |

## Special cases

### The voltmeter: a multimeter or a datalogger

Any instrument that answers `measure_dc_voltage` can read the voltages. The arguments are its own:

| Instrument | Arguments |
|---|---|
| a **datalogger** (Keysight 34970A / 34972A, DAQ970A / DAQ973A) | `{"range": "AUTO", "resolution": "DEF", "channels": "103"}`: the channel is the one wired to the output |
| a **multimeter** (Agilent 34401A) | `{"range": "DEF", "resolution": "DEF"}` (automatic range) or numbers, `{"range": 10, "resolution": 0.001}`: no channels, and `AUTO` is not accepted |

The HP 3478A does not have this call yet.

### The input at the converter

The voltage that you set on the supply is not the one that the converter sees, when the cables drop some of it. Give the *Input reading*: another channel
of the same datalogger, or the supply itself. The line regulation then uses the measured input, and the drop in the cables is given for every point.

### What protects the converter

* The load is set to constant current and to **0 A before the supply is switched on**.
* A test above the *Safety* limits, or that draws current without an electronic load, is refused **before** anything is switched on.
* A call that one of the instruments does not have, or a value it does not take, refuses the run before the question.
* At the end, **also after an error or a stop**, the load goes back to 0 A and is switched off, then the supply is switched off. If one of them cannot be
  switched off the log says so, and the other is still switched off.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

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

The voltages and the currents to try are `{"start", "stop", "points"}` (or `"step"`), or `{"values": [...]}`.

### How it is computed

* **Line**: the spread of the output over the sweep, in percent of `device.nominal_v` or, without it, of the mean output; the slope is a straight-line fit.
* **Load**: `(V at the lowest current - V at the highest current) / reference * 100`, where the reference is `device.nominal_v` or, without it, the output
  at the highest current (the usual "no load to full load"). The output resistance is a straight-line fit of the voltage against the current.
* **No output** is below 5 % of `device.nominal_v`, or below 10 mV without it. The verdict is then `FAIL` if the output is below `vout_min_v`, otherwise there
  is none.

### The tables of a run

`points` has a row for each step: `test` (`line` or `load`), `vin_set_v`, `vin_v` (measured at the converter, if asked), `vin_drop_v`, `load_a`, `vout_v` (the
mean), `vout_spread_mv` (the largest minus the smallest reading) and `samples`. An overload of the meter (it answers `9.9E+37`) leaves the voltage empty, and
the log says which instrument and channel.

`summary` has a row for each test. Line: the input range, `span_mv`, `line_regulation_pct`, `line_regulation_mv_per_v`, the reference and the output range. Load:
the current range, the output at the lowest and at the highest current, `load_regulation_pct`, `output_resistance_mohm`. And `verdict`, and `max_vin_drop_v`
with an input reading. The curves are `vout_vs_vin` and `vout_vs_load`.

### What the instruments must provide

The logical calls `set_voltage` and `output_on` / `output_off` of the supply, `set_mode`, `set_current_level` and `load_on` / `load_off` of the load, and
`measure_dc_voltage` of the meter. A test plans every one of them for models of the library (two supplies, three loads, two dataloggers and a multimeter).
`ola/sim_bench.py` (`SimBench`) is a simulated converter with its supply, load and meter, used by the tests; the figures the module finds are checked against
the line sensitivity and the output resistance of the simulation.

### Not done yet

Tried only with the simulated bench. Not measured yet: the regulation against the temperature, the settling of the output after a step (a different
measurement: the load transient), and the regulation of a converter with several outputs (cross regulation).
