# Efficiency with a resistive load (`.rfe`)

Tells the efficiency of a converter when its load is made of **real resistors** instead of an electronic load. The program can choose the
resistors for the currents that you want, says which ones to connect, and checks that none of them gets too much power.

![How the instruments are connected](../ola/modules/resistive_efficiency/resistive_efficiency.svg)

## What you need

- A **power supply** for the input of the converter.
- **Power resistors**, with their value, tolerance and rating. If you use them often, put them in a [kit](resistor-kits.md).
- Something that reads the **output voltage** and the **input current and voltage**: a multimeter, a datalogger, or the supply itself. The output current is not
  read: it is the voltage divided by the resistance.
- You, at the bench: every load is connected by hand.

## How to measure

1. **Create the measurement**: *New measurement...*, type *Efficiency with a resistive load*. The editor is the one of the
   [efficiency](efficiency.md#how-to-measure): the input voltage, the readings, the formulas and the times work in the same way.

   ![The editor of an efficiency with a resistive load](images/editor-resistive-efficiency.png)
2. **Add the load** with *Add load*, and give it its resistors: *Add from a kit...*, *New load...*, or *Plan from a current range...*, which
   [chooses them for you](#loads-for-a-range-of-output-current).
3. **Protect the resistors**: choose the *Output voltage reading*, which checks their power at every reading, and write the *Largest output voltage (V)*, which is
   checked before the run.
4. **Write the formulas**. In them the load has the name of its parameter: with `rload`, the output power is `vout@daq * vout@daq / rload`.
5. **Connect** the supply and the meters. The tab *Connections* shows how.
6. **Save** and press *Start measurement*. At every load the outputs go off, and the program asks to connect it, with its schematic:

   ![The question of the run: connect the load of 10 ohms, then go on](images/question.png)
7. **Read the results** in the window of the run. The outputs are off again.

## What you get

![The window of a run, with a row for each load and input voltage](images/run-resistive-efficiency.png)

The tab *Results* has a row for each load and input voltage, with the efficiency at that current; the tab *Plot* draws it. The tables, the exports and the points in error are those
of the [efficiency](efficiency.md#what-you-get).

## If something is not right

| What you see | What to do |
|---|---|
| the run stops and names a resistor above its rating | the output voltage is higher than you expected, or the resistor is too small: use a larger rating, or more resistors for that load |
| the currents are not equally spaced | the output voltage of the converter changes with the load: tick [*Learn the converter first*](#a-converter-that-is-not-regulated) |
| *the voltage on the load ... is not known, ... is in overload* | the meter is beyond its range: choose a higher one. The power of the resistors cannot be checked, so the measurement stops |
| two loads with the same resistance are refused | the resistance is the value of the point: change one of them |
| there are no kits to choose from | make one in *Tools > Resistor kits*, or type the resistors in and save them as a kit |
| an efficiency of 100 % or more, or another problem of the efficiency | see the [efficiency](efficiency.md#if-something-is-not-right) |

## All the settings

Here are those of the load. The others are those of the [efficiency](efficiency.md#all-the-settings).

| In the editor | In the file | What it does |
|---|---|---|
| *Resistive load* | `variables[].load.loads` | the loads, one for each point of the sweep: a resistor, or some in series or in parallel |
| *Resistance (ohm)*, *Tolerance (%)*, *Power rating (W)* | `r_ohm`, `tol_pct`, `power_w` | the values of a resistor |
| *Connection* | `switching.mode` | *By hand (the program asks)*. The switch matrix is not usable yet |
| *Wait after connecting (s)* | `switching.settle_s` | before reading |
| *Output voltage reading* | `vout` | the reading that checks the power in the resistors, on **every** reading |
| *Largest output voltage (V)* | `max_vout_v` | checked **before** the run against the rating of every resistor |

Where the load sits in the list of parameters is the nesting of the sweep, like any other parameter: put it **after** the input
voltage to try every input voltage on each load (the load changes rarely), before it to change the load at every point.

## Special cases

### Resistors from a kit

A resistor can be `{"kit": "PWR", "ref": "R22"}` instead of its values: the program takes the values from the
[kit](resistor-kits.md) when the measurement starts and writes them in the header of the run, so it is known later which values
were used. In the editor, **Add from a kit...** picks the resistors of a kit (one load each, or all in series or in parallel as
one load), **New load...** types one in, and **Save as a kit...** saves the resistors typed in as a **new** kit: a kit that
exists is never changed.

### Loads for a range of output current

**Plan from a current range...** calculates the loads for you. You give the kit, the output voltage and the currents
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
* **0 A** (no load): if the range starts at 0 the first load is the open output, and the program asks you to *disconnect everything* from it. The measurement is made as for any
  other point (the converter is on, nothing is connected).
* **Speed**: 15 resistors take about 2 s, 20 about 8 s, with the native module; about 15 times more without it.

### A converter that is not regulated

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
measurement are always `vout / rload` as read.

### The tolerance of the resistors

In the formulas, a load parameter called `rload` gives `rload` (nominal ohms), `rload_min` and `rload_max` (the resistance with
the tolerances of all the resistors at their worst), so the efficiency can be given with the range the tolerances allow.

### A converter with several outputs

It has one load parameter for each output (*Add load*), each with its own resistors and
its own `vout` reading; whenever any of them changes the outputs are switched off once, and you are asked to connect only the loads
that changed.

### What happens at every load change

1. The outputs that the program manages (the supply) are **switched off**.
2. You are asked to connect the load, with its schematic, and confirm; then the program waits.
3. The parameters are set again and the outputs switched on; the measurement goes on.

On every reading the power in each resistor is computed from the output voltage; if one is above its rating the measurement
stops with a message that names it. At the end, after an error or a stop, the outputs go off.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

It has the same format, the same tables, the same formulas, outputs, cooldown, golden sample and device card as the
[efficiency](efficiency-settings.md): there are two types (`.eff` and `.rfe`) so that a file says what it is, and one editor. The only difference is that a parameter has a `load`
instead of `set` / `value` / `sweep`. Its **values are the loads**: the sweep goes through the list, and the value of the parameter is the nominal resistance of each load.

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
  nested as needed (see [`ola/resistors.py`](../ola/resistors.py)), or `{"name": "0 A", "open": true}`: **nothing connected**, the
  output left open (0 A; its resistance is infinite, so in the formulas `rload` is `inf` and `vout^2 / rload` is 0). Two loads
  must not have the same resistance.
* `switching`: `manual`. The engine still has a first, simple `mux` mode (the relays of an `instrument` close the
  `channel` of every resistor of the load, so they end up in parallel), which is not offered by the editor and not supported. A **switch matrix**, relays that connect the
  resistors in series or in parallel by themselves, is planned for a future version.
* `load.plan`: the inputs of the plan, kept only to show them again; the measurement uses `loads`. They are `kit`, `kind` (`regulated` or `unregulated`), `vout_v`
  or `ratio`, `vin_v`, `i_min`, `i_max`, `points`, `margin_pct`, `learn`, `learn_points`, `learn_rounds`, `vin_param`.

The search of the combinations is in Rust (`native/src/combos.rs`); without the native module the same steps run in Python, with the same result
([`ola/combinations.py`](../ola/combinations.py)).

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
