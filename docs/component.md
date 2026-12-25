# Component impedance: inductors, capacitors, resistors (`.cmp`)

Tells the real value of a component at every frequency: an inductor, a capacitor with its ESR, a resistor, a ferrite bead or a choke. It
gives the impedance, the inductance or the capacitance, the quality factor `Q` and the **self-resonance**, and checks a nominal value.

![The three ways to connect a component: to ground at port 1, between the two ports, from the line to ground](images/component-methods.svg)

## What you need

- A **network analyzer (VNA)** in the project. A VNA that measures in one direction only (the LiteVNA) is enough.
- A **test fixture**, or a small board, where the component is soldered or clamped with leads as short as possible: every millimetre is
  inductance in series with it.
- A calibration kit with an **open, a short, a load** and, for the ways *series* and *shunt*, a **thru**.

## How to measure

1. **Choose how to connect the component**, from the impedance that you expect:

   | Way | Connection | Good for |
   |---|---|---|
   | *Series* | between port 1 and port 2 | **high** impedances, tens of ohm to tens of kilohm: inductors, small capacitors, ferrites, chokes |
   | *Shunt* | from the line between the ports to ground | **low** impedances, milliohm to a few ohm: large capacitors and their ESR |
   | *Reflection* | from port 1 to ground | a few ohm to a few hundred ohm |

2. **Calibrate the VNA** at the pads of the component (on the fixture, if there is one), over the same frequencies and with the same points
   that you will use: open, short and load, and for *Series* and *Shunt* also the thru. You can do it on the analyzer or with
   *Calibrate VNA...* in the *Measurements* tab ([how](vna.md#calibrate-before-you-measure)). The measurement does not touch the calibration.
3. **Create the measurement**: *New measurement...*, type *Component impedance (L, C, R)*.
4. **Fill in the editor**: the *VNA*, *How it is connected*, *Start frequency*, *Stop frequency* and *Points*. The rest can stay as it is.

   ![The editor of a component measurement](images/editor-component.png)

   A **logarithmic** *Spacing* shows the component over decades of frequency.
5. **Connect the component**. The tab *Connections* shows how.

   ![Series: the component between port 1 and port 2, with a calibration plane at each of its pads](../ola/modules/component/component_series.svg)
6. **Save** and press *Start measurement*. The program asks once whether the VNA is calibrated and the component connected.
7. **Read the results** in the window of the run.

## What you get

![The window of a run: the impedance of an inductor, up to its self-resonance](images/run-component.png)

The tab *Curves* has the size of the impedance; `R`, `X`, the inductance or the capacitance, `Q` and the measured S-parameter can be chosen
there. The figures are in the tab *Results*:

| Figure | What it says |
|---|---|
| **kind** | inductor, capacitor or resistor, found from the measurement if you do not say it |
| **lowest and highest impedance** | in the sweep |
| **self-resonance** | above it the component is no longer what it should be. An inductor resonates with its winding capacitance (*parallel*: the impedance peaks), a capacitor with its lead inductance (*series*: the impedance dips to the ESR) |
| **at the frequencies you ask for** | the impedance, `R`, `X`, the inductance or the capacitance and `Q` |
| **verdict** | `PASS` when the value is within the tolerance of the nominal one, with the measured value and the deviation in percent |

The value is the **effective** one at each frequency: near the self-resonance a capacitor and an inductor look larger than they are. Check the
nominal value well below it.

A component out of its tolerance is a **result**, not an error: the run ends as *finished*, with `FAIL` and a warning in the log.

## If something is not right

| What you see | What to do |
|---|---|
| *... points are outside the accurate range of the ... method: the ... method suits this component better* | connect the component in the way that the message says, and change *How it is connected* |
| `FAIL` on a component that should be good | *Check it at* is near or above the self-resonance, where an inductor is a capacitor: check at a lower frequency |
| the inductance is too large on a small component | the leads and the fixture are in the result: shorten them, and calibrate on the fixture |
| a message about the calibration | see [Measuring with a VNA](vna.md#if-something-is-not-right) |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Component name* | `device.label` | identifies the component; it is saved with every run |
| *How it is connected* | `method` | `series` (the default), `shunt` or `reflection` |
| *Component* | `kind` | `auto` (found from the reactance below the first resonance), `inductor`, `capacitor` or `resistor` |
| *Nominal value (H, F or ohm)* | `nominal.value` | the value to check, for example `100n` or `4.7p`. It needs a *Component* other than the automatic one |
| *Tolerance* | `nominal.tolerance_pct` | in percent (10 by default) |
| *Check it at* | `nominal.frequency_hz` | the frequency of the check |
| *Report the impedance at* | `frequencies_of_interest` | the figures at these frequencies, inside the sweep |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good unit of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |

The sweep, the averages, the reference impedance and the questions are the same in every measurement with a VNA:
[Measuring with a VNA](vna.md#common-parameters-of-the-vna-measurements). A frequency can be written as `868M` or `2.4 GHz`.

## Special cases

### A large capacitor and its ESR: shunt

The component goes from the line between the two ports to ground.

![Shunt: the component from the line between the ports to ground](../ola/modules/component/component_shunt.svg)

### Only one port: reflection

The component goes from port 1 to ground, and port 2 is not used.

![Reflection: the component from port 1 to ground, port 2 is not used](../ola/modules/component/component_reflection.svg)

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json component.cmp
{
  "device": {"label": "L3, 100 nH 0603"},
  "sweep": {"start_hz": 1000000, "stop_hz": 1000000000, "points": 801, "scale": "log"},
  "method": "series",
  "kind": "inductor",
  "nominal": {"value": 1e-7, "tolerance_pct": 5, "frequency_hz": 10000000},
  "frequencies_of_interest": [10000000, 100000000],
  "z0": 50,
  "averages": 1,
  "require_calibration": false,
  "confirm_setup": true
}
```

### How it is computed

The formulas are in [`ola/component.py`](../ola/component.py):

| `method` | `Z` from |
|---|---|
| `reflection` | `S11`: `Z = z0 (1 + S11) / (1 - S11)` |
| `series` (series-thru) | `S21`: `Z = 2 z0 (1 - S21) / S21` |
| `shunt` (shunt-thru) | `S21`: `Z = z0 S21 / (2 (1 - S21))` |

A point is outside the range of a method with a reflection close to total, a series transmission close to zero, or a shunt one close to one.

### The tables of a run

`points` has one row: the kind, the lowest and highest `|Z|`, `self_resonance_hz` and `self_resonance_kind`, the values at the frequencies you
asked for (`l_h_10MHz`, `c_f_1MHz`, `r_10MHz_ohm`, `q_10MHz`...), and with a nominal value `measured_value`, `deviation_pct` and `verdict`.
`sweep` has a row for each frequency (`R`, `X`, `|Z|`, phase, `Q`, the inductance or the capacitance). The curves are `z_abs_ohm`, `r_ohm`,
`x_ohm`, `l_nh` or `c_pf`, `q`, and `S11` or `S21`, which the Touchstone export uses.

### What the VNA must provide

The calls of the network analyzer category ([`vna-calls.md`](vna-calls.md)), with one S-parameter for each run (`S11` or `S21`). `ola/sim_vna.py`
has `SimComponent`, the simulated component of the tests.

### Not done yet

Not tried on a real VNA, only on the simulation. A test fixture with its own length is not taken out yet (calibrate on the fixture instead).
Components with two ports (a transformer, a common-mode choke in differential mode) are not covered.
