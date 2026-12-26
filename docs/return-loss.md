# Return loss / VSWR (`.rtl`)

Tells how well a device is matched to the line: its return loss, its VSWR, its impedance and the band where it can be used. For
anything with one port: an antenna, a load, the input of an amplifier or of an attenuator.

![How the instruments are connected](../ola/modules/return_loss/return_loss.svg)

## What you need

- A **network analyzer (VNA)** in the project. One port is enough.
- A **test lead**, and a calibration kit with an **open, a short and a load**.
- The device. If it can only be reached through a cable, see
  [below](#through-a-cable-the-vswr-of-the-antenna-alone).

## How to measure

1. **Calibrate the VNA** with a one-port calibration at the end of the test lead, over the same frequencies and with the same
   points that you will use. You can do it on the analyzer or with *Calibrate VNA...* in the *Measurements* tab
   ([how](vna.md#calibrate-before-you-measure)). The measurement does not touch the calibration.
2. **Create the measurement**: *New measurement...*, type *Return loss / VSWR*.
3. **Fill in the editor**: the *VNA*, *Start frequency*, *Stop frequency* and *Points*. The rest can stay as it is.

   ![The editor of a return loss measurement](images/editor-return-loss.png)
4. **Connect the device** to port 1. The tab *Connections* shows how.
5. **Save** and press *Start measurement*. The program asks once whether the VNA is calibrated and the device connected.
6. **Read the results** in the window of the run.

## What you get

![The window of a run: the return loss of an antenna against the frequency](images/run-return-loss.png)

The figures are in the tab *Results*:

| Figure | What it says |
|---|---|
| **return loss**, in dB | how much smaller the reflection is than the signal sent. Bigger is better: 10 dB is a common minimum, 0 dB is a total reflection |
| **VSWR** | the same thing as a ratio, from 1 (perfect) upwards. A total reflection is shown as 100 |
| **best and worst match** | the return loss and the VSWR there, and the frequency; at the best match, also the **impedance** `R + jX` |
| **usable bands** | where the VSWR stays at or under the limit (2 by default): how many, the widest, and all of them as text. For an antenna this is its bandwidth |
| **at the frequencies you ask for** | the return loss and the VSWR |
| **verdict** | `PASS` or `FAIL` against your limit, with the margin in dB |

![The power that goes to the antenna and the part that comes back; the return loss and the VSWR of four cases](images/return-loss.svg)

The tab *Curves* has the return loss, with the **limit dashed in red**; the VSWR and the reflection `S11`, on the **Smith chart**
too, can be chosen there. The curves are exported as CSV or as a Touchstone file (`.s1p`).

A device that fails its limit is a **result**, not an error: the run ends as *finished*, with `FAIL` and a warning in the log.

## If something is not right

| What you see | What to do |
|---|---|
| *the VSWR is above 2 everywhere in the sweep* | the device is not matched in this range: there are no usable bands. Look at the best match, and widen the sweep if it is at one end |
| an antenna looks better than you expect | it is measured through a cable: the loss of the cable hides the reflection ([below](#through-a-cable-the-vswr-of-the-antenna-alone)) |
| the return loss of the open connector is not about 0 dB | the calibration is not good, or it was made at another place: make it again |
| a message about the calibration | see [Measuring with a VNA](vna.md#if-something-is-not-right) |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Device name* | `device.label` | identifies the device; it is saved with every run |
| *Device under test (DUT archive)*, *Version of the DUT*, *Variant of this run* | `device.dut_id`, `device.version`, `device.variant` | the device as a [DUT](duts.md) of the archive, its version and what you changed for this run |
| *Usable where the VSWR is at most* | `vswr_max` | the limit of the usable bands (2 by default, above 1) |
| *Report the return loss at* | `frequencies_of_interest` | the return loss and the VSWR at these frequencies, inside the sweep |
| *Matching network at* | `match_frequencies_hz` | the two-component networks that match the device at these frequencies ([how](antenna.md#matching-the-antenna-l-networks)) |
| *Limit on the return loss (dB)* | `limits` | the limit of the verdict, normally a minimum: `min: 10`. Constants, lines and bands can be mixed |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good unit of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |

The sweep, the averages, the reference impedance and the questions are the same in every measurement with a VNA:
[Measuring with a VNA](vna.md#common-parameters-of-the-vna-measurements). A frequency can be written as `868M` or `2.4 GHz`.

## Special cases

### Through a cable: the VSWR of the antenna alone

An antenna measured at the end of a cable looks **better matched than it is**: the reflection goes down the cable and back, and the
loss of the cable weakens it twice. Behind a cable of 3 dB, a return loss of 6 dB looks like 12 dB, and a VSWR of 3 like 1.6.

If you have [measured the cable](cable.md), the program can take it out:

1. Calibrate at the end of the **test lead, without the cable**.
2. In the section *Correct for a cable* of the editor, give the code of the cable in the registry (*Cable from the registry*), or a
   run file or a Touchstone file of it. With a code, the program takes the newest finished measurement of that cable.
3. Connect the **same cable** that was measured, bent in the same way, and the device at its end.

![The measured cable goes between the calibration plane and the device](../ola/modules/return_loss/return_loss_with_cable.svg)

The return loss and the VSWR are then of the device alone. The measurement as it came stays as `return_loss_raw_db`, `vswr_raw`
and `S11_raw`, and the summary gives the loss of the cable and the figures before the correction (`raw_min_vswr`). What the cable
must be like, the two models and the messages are in [De-embedding](deembedding.md#one-port).

### A device with two ports

With a cable or a pad on both sides of the device use the measurement of the [filter](filter.md), of the
[attenuator](attenuator.md) or of the [amplifier](amplifier.md): they take out a fixture on each port ([De-embedding](deembedding.md)).

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json return_loss.rtl
{
  "sweep": {"start_hz": 800000000, "stop_hz": 950000000, "points": 301, "scale": "linear"},
  "device": {"label": "868 MHz antenna #2"},
  "z0": 50,
  "vswr_max": 2.0,
  "frequencies_of_interest": [868000000, 900000000],
  "limits": {"bands": [{"from": 860000000, "to": 876000000, "min": 10}]},
  "averages": 1,
  "confirm_setup": true
}
```

The correction for a cable names it with **one** of `asset_id`, `run` (a `.jsonl` file of a cable measurement) or `touchstone` (a
`.s1p` or `.s2p` file):

```json
"correction": {"cable": {"asset_id": "CBL-0042"}}
```

### How it is computed

The return loss is `-20 log10 |S11|`, the VSWR `(1 + |S11|) / (1 - |S11|)`. The format of the limit is in
[`ola/limits.py`](../ola/limits.py).

### The tables of a run

`points` has one row with the figures above; `sweep` has a row for each frequency, with the return loss, the VSWR, `R` and `X`.
With a cable taken out, `sweep` has the `*_raw` columns too.

### What the VNA must provide

The calls of the network analyzer category: `set_frequency_sweep`, `run_sweep` and `read_sparameters` (`S11` here), described in
[`vna-calls.md`](vna-calls.md). `ola/sim_vna.py` (`SimVna(termination="antenna")`) is a simulated VNA with a resonant antenna on
port 1, used by the tests (`termination="antenna_via_cable"` puts the same antenna at the end of the cable: a test checks that the
correction recovers the VSWR of the antenna alone).

### Not done yet

Tried only with the simulated VNA; no real instrument has been used yet, not even a LiteVNA.
