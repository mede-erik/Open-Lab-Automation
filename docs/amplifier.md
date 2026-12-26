# RF amplifier (`.amp`)

Tells the gain of an RF amplifier, its band, its match, its isolation and whether it is **stable**, and, if you want, its
**compression point**. It protects the amplifier from too much power.

![How the instruments are connected](../ola/modules/amplifier/amplifier.svg)

## What you need

- A **network analyzer (VNA)** in the project, with two ports. The stability needs a VNA that measures in both directions, or that you
  [turn the amplifier round](#a-vna-that-drives-port-1-only) once.
- Two **test leads**, and a calibration kit with a **thru** for their connectors.
- The power supply of the amplifier.
- **Attenuators**, if the source of the VNA is too strong for the amplifier or the amplifier for the VNA.

## Protect the amplifier and the VNA

A VNA can overdrive an amplifier, and an amplifier can damage a port of the VNA. Before you connect:

1. **Input**: write in *Maximum input power of the amplifier* the most it can take, and keep the *Power* of the sweep low (for example
   -30 dBm). A sweep or a compression test that would go above the maximum is an **error, and nothing is sent to the instrument**.
2. **Attenuator at the input**: if you need one, put it before the calibration and write its value in *Attenuator at the input*. The
   power that reaches the amplifier is lower by that much.
3. **Output**: the program does not know the output power in advance. Check that it cannot exceed the maximum input of the VNA; if it can,
   put an attenuator at the output, before the calibration. The question at the start reminds you.

![An attenuator before the input of the amplifier, inside the calibration](../ola/modules/amplifier/amplifier_with_attenuator.svg)

## How to measure

1. **Calibrate the VNA** at the ends of the two test leads, **with the attenuators that will be in the test**, over the same frequencies
   and with the same points that you will use. You can do it on the analyzer or with *Calibrate VNA...* in the *Measurements* tab
   ([how](vna.md#calibrate-before-you-measure)). The measurement does not touch the calibration.
2. **Create the measurement**: *New measurement...*, type *RF amplifier*.
3. **Fill in the editor**: the *VNA*, *Maximum input power of the amplifier*, *Start frequency*, *Stop frequency*, *Points* and *Power*.
   The rest can stay as it is.

   ![The editor of an amplifier measurement](images/editor-amplifier.png)

   Without *Power* the VNA keeps whatever it had, and the editor warns.
4. **Connect the amplifier**: its input on port 1, its output on port 2, then switch its supply on. The tab *Connections* shows how.
5. **Save** and press *Start measurement*. The program asks once whether the VNA is calibrated and the amplifier connected, and reminds
   you of the two limits of power.
6. **Read the results** in the window of the run.

## What you get

![The window of a run: the gain of an amplifier against the frequency](images/run-amplifier.png)

The figures are in the tab *Results*. The band is the whole sweep, or the one you give in *Band from* and *Band to*:

| Figure | What it says |
|---|---|
| **gain** | the peak and where it is, the gain at the frequencies you ask for, the **flatness** (highest minus lowest) in the band |
| **edges and bandwidth** | where the gain is 3 dB below its peak |
| **input and output return loss** | the worst value in the band |
| **reverse isolation** | the worst (smallest) value in the band |
| **stability** | yes or no, the smallest `K` and `mu`, and the **frequencies where it can oscillate** ([below](#stability)) |
| **compression point** | the input and the output power there, if you ask for it ([below](#the-compression-point)) |
| **verdict** | `PASS` or `FAIL` against your mask on the gain, with the margin in dB |

The tab *Curves* has the gain, with the **mask dashed in red**; the other S-parameters (also on the Smith chart), `stability_mu`,
`stability_k` and the curves of the compression can be chosen there. Those of the compression are against the input power: select them
alone. The S-parameters are exported as a Touchstone file (`.s2p`).

A gain below the mask, or an amplifier that can oscillate, is a **result**, not an error: the run ends as *finished*, with `FAIL` or
`unconditionally_stable: no` and a warning in the log.

## If something is not right

| What you see | What to do |
|---|---|
| *the amplifier is not unconditionally stable ...: it could oscillate* | with some sources and loads, at those frequencies, it can oscillate. It is a figure of the amplifier, not a problem of the measurement |
| *could not find ... of the band: widen the sweep* | an edge of the band is outside the sweep |
| *the gain did not fall ... dB: raise stop_dbm (compression not reached)* | raise *Source power to*, within the maximum input of the amplifier |
| *the gain already falls at the lowest powers: start lower* | lower *Source power from*: the first point must be in the linear range |
| *the compression test steps the source power of the VNA, and this VNA has no call to set it* | leave the compression out, or use another VNA |
| a message about the calibration | see [Measuring with a VNA](vna.md#if-something-is-not-right) |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Amplifier from the registry* | `device.asset_id` | its code in the registry ([Cables and devices](assets.md)) |
| *Amplifier name* | `device.label` | identifies the amplifier; it is saved with every run |
| *Attenuator at the input* | `input_attenuation_db` | the attenuator between the source and the amplifier, as in the calibration |
| *Maximum input power of the amplifier* | `max_input_dbm` | the most the input can take, after the attenuator. Above it nothing is sent |
| *Also measure in reverse (S12, S22): isolation, output match, stability* | `also_reverse` | untick it for a VNA that measures in one direction only |
| *Power* | `sweep.power_dbm` | the power of the source of the VNA |
| *Band from*, *Band to* | `passband.from_hz`, `passband.to_hz` | where the flatness, the worst return loss and the isolation are taken (the whole sweep by default) |
| *Band edges at* | `edge_db` | how far below the peak the edges are (3 dB by default) |
| *Report the gain at* | `frequencies_of_interest` | the gain at these frequencies, inside the sweep |
| *Frequency*, *Source power from*, *Source power to*, *Step*, *Compression* | `compression` | the test of the compression point ([below](#the-compression-point)) |
| *Mask on the gain (dB)* | `limits` | the mask of the verdict, for example a minimum: `min: 18`. Constants, lines and bands can be mixed |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good amplifier of the same kind, for example the gain `S21` within 1 dB ([golden samples](golden.md#as-a-step-of-a-measurement)) |

The sweep, the averages, the reference impedance and the questions are the same in every measurement with a VNA:
[Measuring with a VNA](vna.md#common-parameters-of-the-vna-measurements). A frequency can be written as `868M` or `2.4 GHz`.

## Special cases

### Stability

`mu` is a number for each frequency. If it is **above 1 at every frequency** the amplifier is *unconditionally stable*: it cannot
oscillate with any passive source and load. It is the same as `K > 1` and `|delta| < 1`.

It is **only checked inside the sweep**: an amplifier can oscillate where you did not measure. For the stability sweep wider than the band
you use, down to a few MHz and up to well above it.

### The compression point

Fill in the section *Compression point (optional)*. The program steps the power of the source at one frequency and reads the gain at every
step. The gain at the lowest power is the **small-signal gain**; the compression point is where the gain has fallen 1 dB (*Compression*)
below it.

![The 1 dB compression point: the output power is 1 dB below the line of a constant gain](images/compression.svg)

The powers you write are those of the source; the input power of the result is at the amplifier, after the attenuator. At the end the
power goes **back** to the *Power* of the sweep, also if you stop the test or it fails. If you gave no *Power* there is nothing to go back
to: the source stays at the lowest power of the test, and the log says so.

### A cable or a pad that is not in the calibration

If you have measured it, give it in the section *Take a cable or a pad out* of the editor (`correction` in the file): the result is of the
amplifier alone, and the compression test takes it out as a loss at its frequency. See
[De-embedding](deembedding.md#in-the-amplifier-and-the-cable-measurements).

![A measured cable or pad on each port of the amplifier, after the calibration plane](../ola/modules/amplifier/amplifier_with_fixtures.svg)

### A VNA that drives port 1 only

The stability, the output return loss and the isolation need `S12` and `S22`, which such an analyzer (the LiteVNA) cannot read. Two ways:

- **Turn the amplifier round**: tick *VNA in one direction only: turn the device round for S12 and S22* (`manual_reversal`) and leave
  *Also measure in reverse* ticked. The program asks you to turn the amplifier round once, and to put it back before a compression test.
  See [Measuring with a VNA](vna.md#a-vna-that-measures-in-one-direction-manual-reversal).
- **Leave them out**: untick *Also measure in reverse*. The gain, the band, the flatness and the input return loss are measured as usual.

With neither, such a VNA cannot run the measurement: the check of the instrument says which parameters it lacks.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json amplifier.amp
{
  "device": {"label": "LNA #1"},
  "sweep": {"start_hz": 700000000, "stop_hz": 1050000000, "points": 351, "scale": "linear", "power_dbm": -30},
  "input_attenuation_db": 0,
  "max_input_dbm": 0,
  "passband": {"from_hz": 820000000, "to_hz": 920000000},
  "edge_db": 3,
  "also_reverse": true,
  "frequencies_of_interest": [868000000],
  "compression": {"frequency_hz": 868000000, "start_dbm": -40, "stop_dbm": -5, "step_db": 1},
  "limits": {"bands": [{"from": 820000000, "to": 920000000, "min": 15}]},
  "averages": 1,
  "confirm_setup": true
}
```

`compression` also takes `compression_db` (1 by default). The format of the mask is in [`ola/limits.py`](../ola/limits.py).

### The tables of a run

`points` has one row with the figures above; `sweep` has a row for each frequency, with the gain, the return losses, the isolation, `K` and
`mu`; `compression` has a row for each power, with the input power, the gain and the output power.

### What the VNA must provide

The calls of the network analyzer category, `set_frequency_sweep`, `run_sweep` and `read_sparameters`, for all four parameters `S11`,
`S21`, `S12`, `S22`, read in one sweep ([`vna-calls.md`](vna-calls.md)). The compression test needs `set_source_power` too: it sets **every
power** in turn, with a sweep of 3 points around the frequency, and reads `S21`. `ola/sim_vna.py` (`SimAmplifier`) is a simulated VNA with
an amplifier that compresses (its 1 dB point is known), used by the tests.

### Not done yet

Tried only with the simulated VNA. Not measured: the noise figure (it needs a different method), the intermodulation (IP3, two tones), the
harmonics, and the gain at several temperatures. The compression point is found at one frequency for each run.
