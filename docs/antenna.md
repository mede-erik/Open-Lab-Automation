# Antenna impedance (`.ant`)

Tells the impedance of an antenna against the frequency, where it resonates and how to match it, with the **Smith chart** in front.
It is the companion of the [return loss](return-loss.md): the same reflection, read as an impedance. It works for anything with one port.

![How the instruments are connected](../ola/modules/antenna/antenna.svg)

## What you need

- A **network analyzer (VNA)** in the project. One port is enough.
- A **test lead**, and a calibration kit with an **open, a short and a load**.
- The antenna, **away from metal and people**: an antenna in a room is measured with the room.

## How to measure

1. **Calibrate the VNA** with a one-port calibration at the point where the antenna connects, over the same frequencies and with the
   same points that you will use. You can do it on the analyzer or with *Calibrate VNA...* in the *Measurements* tab
   ([how](vna.md#calibrate-before-you-measure)). The measurement does not touch the calibration.
2. **Create the measurement**: *New measurement...*, type *Antenna impedance*.
3. **Fill in the editor**: the *VNA*, *Start frequency*, *Stop frequency* and *Points*. It is the same editor as for the return loss.

   ![The editor of an antenna measurement, the same as for the return loss](images/editor-return-loss.png)
4. **Connect the antenna** to port 1. The tab *Connections* shows how.
5. **Save** and press *Start measurement*. The program asks once whether the VNA is calibrated and the antenna connected.
6. **Read the results** in the window of the run.

## What you get

![The window of a run: the impedance of an antenna on the Smith chart](images/run-antenna.png)

The tab *Curves* opens on the Smith chart: the point under the mouse gives the reflection coefficient, the impedance and the VSWR.
The resistance, the reactance, the return loss (with its limit) and the VSWR can be chosen there. `S11` is exported as a Touchstone
file (`.s1p`).

The figures are in the tab *Results*:

| Figure | What it says |
|---|---|
| **best match** | the lowest VSWR, its frequency and the impedance there |
| **series resonance** | where the reactance crosses zero going up: an antenna is matched there. The resistance at that point is its radiation resistance plus its losses. With more than one, the main one has the lowest VSWR |
| **anti-resonances** | where the reactance crosses zero going down: the resistance is high |
| **usable band** | where the VSWR stays at or under the limit (2 by default), also in percent of the centre frequency |
| **at the frequencies you ask for** | `R`, `X`, `\|Z\|`, the VSWR, the return loss, and the **component in series that cancels the reactance** |
| **verdict** | `PASS` or `FAIL` on the return loss, if you give a limit |

The component in series is a starting point, not a design: it cancels the reactance, but not a resistance different from 50 ohm.
For that use a [matching network](#matching-the-antenna-l-networks).

An antenna that fails its limit is a **result**, not an error: the run ends as *finished*, with `FAIL` and a warning in the log.

## If something is not right

| What you see | What to do |
|---|---|
| *no series resonance in the sweep* | the antenna does not resonate in this range: widen the sweep |
| *the VSWR is above 2 everywhere in the sweep* | there is no usable band in this range: widen the sweep, or match the antenna |
| the impedance turns round the Smith chart | there is a cable that was not in the calibration: the impedance is the one at the end of the VNA. Calibrate at the antenna, or [take the cable out](#through-a-cable-the-vswr-of-the-antenna-alone) |
| *cable correction: the impedance needs the phase of the cable* | the cable is known only by its loss: measure it again, in transmission or in reflection |
| a message about the calibration | see [Measuring with a VNA](vna.md#if-something-is-not-right) |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Device name* | `device.label` | identifies the antenna; it is saved with every run |
| *Device under test (DUT archive)*, *Version of the DUT*, *Variant of this run* | `device.dut_id`, `device.version`, `device.variant` | the antenna as a [DUT](duts.md) of the archive, its version and what you changed for this run |
| *Usable where the VSWR is at most* | `vswr_max` | the limit of the usable band (2 by default, above 1) |
| *Report the return loss at* | `frequencies_of_interest` | the impedance, the VSWR, the return loss and the component in series at these frequencies, inside the sweep |
| *Matching network at* | `match_frequencies_hz` | the two-component networks that match the antenna at these frequencies ([below](#matching-the-antenna-l-networks)) |
| *Limit on the return loss (dB)* | `limits` | the limit of the verdict, normally a minimum: `min: 10` |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good antenna of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |

The sweep, the averages, the reference impedance and the questions are the same in every measurement with a VNA:
[Measuring with a VNA](vna.md#common-parameters-of-the-vna-measurements). A frequency can be written as `868M` or `2.4 GHz`.

## Special cases

### Matching the antenna: L networks

Give the frequencies in *Matching network at*. For each one the program computes the **L networks** of two components (an inductor
or a capacitor each) that make the measured impedance look like the reference impedance, in one of two shapes:

- a component **to ground next to the antenna**, then one in series towards the source: possible when the antenna is outside the
  circle `R^2 + X^2 >= z0 R` (for example a resistance above 50 ohm);
- a component **in series next to the antenna**, then one to ground towards the source: possible when `R` is at most 50 ohm.

The summary gives how many exist, up to four (`match_868MHz_count`), and the two with the lowest Q, written from the source to the
antenna (`match_868MHz_1`, `match_868MHz_2`): *series 2.99 pF, then shunt (to ground) 31.6 nH next to the load*. `match_868MHz_q` is
the loaded Q of the first: a lower Q is a wider match. The log lists every network.

The values are of **ideal** components. A real inductor has losses and its own resonance (measure it as a
[component](component.md), or look in its datasheet), and the pads of the board add their own reactance.

### Through a cable: the VSWR of the antenna alone

An antenna measured at the end of a cable looks **better matched than it is**, because the loss of the cable weakens the reflection
twice, and its impedance is rotated on the Smith chart. If you have [measured the cable](cable.md) the program can take it out: do as
for the [return loss](return-loss.md#through-a-cable-the-vswr-of-the-antenna-alone).

![The measured cable goes between the calibration plane and the antenna](../ola/modules/antenna/antenna_with_cable.svg)

Here the cable must be known **with its phase**: measured in transmission, or in reflection with an open or a short. A cable known
only by its loss is refused, because the impedance needs the phase. Then everything is of the antenna alone, the impedance and the
Smith chart included.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json antenna.ant
{
  "sweep": {"start_hz": 800000000, "stop_hz": 950000000, "points": 601, "scale": "linear"},
  "device": {"label": "868 MHz whip #2"},
  "z0": 50,
  "vswr_max": 2.0,
  "frequencies_of_interest": [840000000, 868000000, 900000000],
  "limits": {"bands": [{"from": 860000000, "to": 876000000, "min": 10}]},
  "averages": 1,
  "confirm_setup": true
}
```

The fields are those of the [return loss](return-loss.md#the-file). `correction.cable` names the cable to take out with one of
`asset_id`, `run` or `touchstone` ([De-embedding](deembedding.md)).

### How it is computed

The component that cancels the reactance `X` is a capacitor if `X` is positive (`C = 1 / (2 pi f X)`), an inductor if it is
negative (`L = -X / (2 pi f)`). The L networks are in [`ola/matching.py`](../ola/matching.py).

### The tables of a run

`points` has one row: the name, the best match, the resonances and the anti-resonances, the usable bands, the impedance and the
component at each frequency you asked for, and the verdict. `sweep` has a row for each frequency, with `R`, `X`, the VSWR and the
return loss. With a cable taken out there are also the raw curves (`return_loss_raw_db`, `vswr_raw`, `S11_raw`) and `raw_min_vswr`.

### What the VNA must provide

The calls of the network analyzer category: `set_frequency_sweep`, `run_sweep` and `read_sparameters` (`S11` here), in
[`vna-calls.md`](vna-calls.md). `SimVna(termination="antenna")` is a simulated VNA with a resonant antenna on port 1, used by the tests.

### Not done yet

Tried only with the simulated VNA. Not done: the port extension (moving the reference plane by an electrical length), and a full
design of a matching network from the measured impedance (stubs, real components).
