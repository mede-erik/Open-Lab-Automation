# Attenuator (`.att`)

Tells how much an attenuator attenuates at every frequency, how flat it is and how far it is from the value written on it, with a
`PASS` / `FAIL` verdict. For a fixed attenuator, a pad, or one setting of a step attenuator.

![How the instruments are connected](../ola/modules/attenuator/attenuator.svg)

## What you need

- A **network analyzer (VNA)** in the project, with two ports.
- Two **test leads**, and a calibration kit with a **thru** for their connectors.
- The attenuator. An attenuator is not harmed by the power of a VNA.

## How to measure

1. **Calibrate the VNA** at the ends of the two test leads, over the same frequencies and with the same points that you will use.
   You can do it on the analyzer or with *Calibrate VNA...* in the *Measurements* tab ([how](vna.md#calibrate-before-you-measure)).
   The measurement does not touch the calibration.
2. **Create the measurement**: *New measurement...*, type *Attenuator*.
3. **Fill in the editor**: the *VNA*, the *Nominal attenuation* and the *Tolerance (plus / minus)*, *Start frequency*,
   *Stop frequency* and *Points*. The rest can stay as it is.

   ![The editor of an attenuator measurement](images/editor-attenuator.png)

   Without a tolerance there is **no verdict**: the difference from the nominal value is only reported, however large it is.
4. **Connect the attenuator** between port 1 and port 2. The tab *Connections* shows how.
5. **Save** and press *Start measurement*. The program asks once whether the VNA is calibrated and the attenuator connected.
6. **Read the results** in the window of the run.

## What you get

![The window of a run: the attenuation, between the two limits in red](images/run-attenuator.png)

The figures are in the tab *Results*. The attenuation is a **positive** number: a 10 dB attenuator reads 10 (unlike the gain of a
filter, which is negative).

| Figure | What it says |
|---|---|
| **attenuation** | the mean, the lowest and the highest value and where they are, and the value at the frequencies you ask for |
| **flatness** | the highest minus the lowest |
| **slope** | how much it changes with the frequency, in dB per GHz (a straight line through the points) |
| **deviation from the nominal value** | on average, and at the worst point |
| **return loss of both ports** | the worst value of each: a good attenuator is also a good match |
| **verdict** | `PASS` when the whole sweep is inside the tolerance, or inside the mask you give; with the margin in dB |

The tab *Curves* has the attenuation, with the tolerance or the mask **dashed in red**; `S21` (with its phase), `S11` and `S22` can be
chosen there. The curves are exported as CSV or as a Touchstone file (`.s2p`).

An attenuator outside its tolerance is a **result**, not an error: the run ends as *finished*, with `FAIL` and a warning in the log.

> [!TIP]
> An attenuator that keeps its value is a handy check of the VNA. Measure the same one now and then and
> [compare the runs](compare.md): a change means that the calibration is lost, not the attenuator.

## If something is not right

| What you see | What to do |
|---|---|
| *no tolerance given, so no PASS or FAIL* | give the *Tolerance (plus / minus)* or a mask, if you want a verdict |
| the attenuation is higher than it should be, more at high frequency | the calibration was made without the leads, or something was added after it: calibrate again at the attenuator, or [take the cable out](#the-attenuator-is-behind-a-cable-or-an-adapter) |
| *the device shows more than 0 dB of gain ... after the correction* | the cable or the pad that you take out is not the one that is connected |
| a message about the calibration | see [Measuring with a VNA](vna.md#if-something-is-not-right) |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Attenuator from the registry* | `attenuator.asset_id` | its code in the registry (`ATT-0007`, see [Cables and devices](assets.md)); the name is filled in from the card |
| *Attenuator name* | `attenuator.label` | identifies the attenuator; it is saved with every run |
| *Nominal attenuation* | `attenuator.nominal_db` | the value written on it; the deviation is measured from it |
| *Tolerance (plus / minus)* | `attenuator.tolerance_db` | the verdict: the whole sweep must be inside. `0` is a tolerance; left empty, there is no verdict |
| *Setting* | `attenuator.setting` | which step is set on a step attenuator: free text, written in the result |
| *Also measure the return loss of both ports (S11, S22)* | `also_s11` | the match of both ports (on by default) |
| *Report the attenuation at* | `frequencies_of_interest` | the attenuation at these frequencies, inside the sweep |
| *Mask on the attenuation (dB)* | `limits` | a mask instead of the tolerance. Constants, lines and bands can be mixed |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good unit of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |

The sweep, the averages, the reference impedance and the questions are the same in every measurement with a VNA:
[Measuring with a VNA](vna.md#common-parameters-of-the-vna-measurements). A frequency can be written as `868M` or `2.4 GHz`.

## Special cases

### A step attenuator

Measure each setting you care about as its own run, with the same code of the registry, and write the step in *Setting*: the card is the
same, and the results are told apart by their setting.

### The attenuator is behind a cable or an adapter

What is between the plane of the calibration and the attenuator is in the result: a cable adds its loss to the attenuation. If you have
measured it, give it in the section *Take a cable or a pad out* of the editor (`correction` in the file): the result is of the
attenuator alone, and the raw measurement stays as `attenuation_raw_db` and `S21_raw`. See [De-embedding](deembedding.md).

![A measured cable or pad on each port, between the calibration plane and the attenuator](../ola/modules/attenuator/attenuator_with_fixtures.svg)

### A VNA that drives port 1 only

With such an analyzer (the LiteVNA) tick *VNA in one direction only: turn the device round for S12 and S22* (`manual_reversal`): the
program asks you to turn the attenuator round once, and reads `S22` and `S12` too. See
[Measuring with a VNA](vna.md#a-vna-that-measures-in-one-direction-manual-reversal).

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json attenuator.att
{
  "attenuator": {"label": "10 dB SMA #3", "nominal_db": 10, "tolerance_db": 0.5, "setting": ""},
  "sweep": {"start_hz": 1000000, "stop_hz": 3000000000, "points": 301, "scale": "linear"},
  "frequencies_of_interest": [433000000, 2400000000],
  "also_s11": true,
  "averages": 1,
  "confirm_setup": true
}
```

A mask replaces the check on `nominal_db` and `tolerance_db`: `{"bands": [{"from": 0, "to": 6e9, "min": 9, "max": 11}]}`
([`ola/limits.py`](../ola/limits.py)). The old name `also_return_loss` of `also_s11` is still read.

### The tables of a run

`points` has one row with the figures above; `sweep` has a row for each frequency, with the attenuation (`-20 log10 |S21|`), the phase
and the two return losses.

### What the VNA must provide

The calls of the network analyzer category: `set_frequency_sweep`, `run_sweep` and `read_sparameters` ([`vna-calls.md`](vna-calls.md)).
`ola/sim_vna.py` (`SimVna(attenuator_db=10, attenuator_slope_db_per_ghz=0.2)`) is a simulated VNA with an attenuator between the ports,
used by the tests.

### Not done yet

Tried only with the simulated VNA.
