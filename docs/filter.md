# Filter (`.flt`)

Tells how a filter passes and rejects the frequencies: its loss, its cut-off or its band edges, the bandwidth, the ripple, and a
`PASS` / `FAIL` verdict against a mask. For low-pass, high-pass, band-pass and band-stop filters.

![How the instruments are connected](../ola/modules/filter/filter.svg)

## What you need

- A **network analyzer (VNA)** in the project, with two ports.
- Two **test leads**, and a calibration kit with a **thru** for their connectors.
- The filter, with connectors that fit the leads. If you need an adapter, see [below](#the-filter-is-behind-a-cable-an-adapter-or-a-pad).

## How to measure

1. **Calibrate the VNA** at the ends of the two test leads, over the same frequencies and with the same points that you will use.
   You can do it on the analyzer or with *Calibrate VNA...* in the *Measurements* tab ([how](vna.md#calibrate-before-you-measure)). The
   measurement does not touch the calibration.
2. **Create the measurement**: *New measurement...*, type *Filter*.
3. **Fill in the editor**: the *VNA*, the *Type* of the filter, *Start frequency*, *Stop frequency* and *Points*. The rest can stay
   as it is.

   ![The editor of a filter measurement](images/editor-filter.png)

   The sweep decides what can be found: it must include the edges and some of the band that the filter rejects. For a narrow
   filter use enough points: the step must be much smaller than the bandwidth.
4. **Connect the filter** between port 1 and port 2. The tab *Connections* shows how.
5. **Save** and press *Start measurement*. The program asks once whether the VNA is calibrated and the filter connected.
6. **Read the results** in the window of the run.

## What you get

![The window of a run: the response of a band-pass filter](images/run-filter.png)

The figures are in the tab *Results*. The reference is the **peak** of the response, or the highest point of the passband if you give one:

| Filter | What is found |
|---|---|
| low-pass | the **cut-off**: the first frequency above the peak where the gain falls 3 dB below it |
| high-pass | the **cut-off**: the last frequency below the peak where the gain rises to that level |
| band-pass | the **lower and upper edge**, the **bandwidth**, the **centre** (geometric mean of the edges) and the **Q** (centre / bandwidth) |
| band-stop (notch) | the **depth** and the frequency of the notch, its edges, the bandwidth and the Q |
| all | the **insertion loss** at the peak; if you ask for them, the **gain** at some frequencies, the **ripple** in the passband, the **return loss** and the **verdict** |

![The response of a band-pass filter: insertion loss, edges, bandwidth and centre](images/filter.svg)

The tab *Curves* has the gain in dB, with the **mask dashed in red**; the phase, the Smith chart and the group delay can be
chosen there. The curves are exported as CSV or as a Touchstone file (`.s2p`).

A filter that fails its mask is a **result**, not an error: the run ends as *finished*, with `FAIL` and a warning in the log.

## If something is not right

| What you see | What to do |
|---|---|
| *could not find the cut-off: widen the sweep* | the response does not fall 3 dB inside the sweep: widen it. The figure is left out, it is not made up |
| the insertion loss is too high | the calibration was made without the leads, or an adapter was added after it: calibrate again at the filter, or take the adapter out (below) |
| a message about the calibration | see [Measuring with a VNA](vna.md#if-something-is-not-right) |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Type* | `filter.type` | `lowpass`, `highpass`, `bandpass` or `bandstop` |
| *Filter name* | `filter.label` | identifies the filter; it is saved with every run |
| *Device under test (DUT archive)*, *Version of the DUT* | `filter.dut_id`, `filter.version` | the filter as a [DUT](duts.md) of the archive and its version |
| *Edges at* | `edge_db` | how far below the peak the edges are (3 dB by default) |
| *Passband from*, *Passband to* | `passband.from_hz`, `passband.to_hz` | where the ripple is measured and the reference level is taken |
| *Also measure the return loss of the filter (S11)* | `also_s11` | the return loss in the passband too |
| *Report the gain at* | `frequencies_of_interest` | the gain at these frequencies, inside the sweep |
| *Mask on the gain (dB)* | `limits` | the mask of the verdict. The gain is negative: `min: -4` means *at least -4 dB* (the filter must pass), `max: -20` *at most -20 dB* (it must reject). Constants, lines and bands can be mixed |
| *Group delay: points on each side* | `group_delay_aperture` | more points smooth the noise of a low-cost VNA and hide narrow details (1 by default) |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good unit of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |

The sweep, the averages, the reference impedance and the questions are the same in every measurement with a VNA:
[Measuring with a VNA](vna.md#common-parameters-of-the-vna-measurements). A frequency can be written as `868M` or `2.4 GHz`.

## Special cases

### The filter is behind a cable, an adapter or a pad

What is between the plane of the calibration and the filter is in the result: a cable adds its loss to the insertion loss. If you
have measured it, give it in the section *Take a cable or a pad out* of the editor (`correction` in the file): the result is of
the filter alone, and the raw measurement stays as `S21_raw`. See [De-embedding](deembedding.md).

![A measured cable or pad on each port, between the calibration plane and the filter](../ola/modules/filter/filter_with_fixtures.svg)

### A VNA that drives port 1 only

With such an analyzer (the LiteVNA) tick *VNA in one direction only* (`manual_reversal`): the program asks you to turn the filter
round once, and reads `S22` and `S12` too. See [Measuring with a VNA](vna.md#a-vna-that-measures-in-one-direction-manual-reversal).

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json filter.flt
{
  "filter": {"type": "bandpass", "label": "868 MHz SAW #4"},
  "sweep": {"start_hz": 800000000, "stop_hz": 940000000, "points": 561, "scale": "linear"},
  "edge_db": 3,
  "passband": {"from_hz": 863000000, "to_hz": 870000000},
  "frequencies_of_interest": [868000000, 915000000],
  "limits": {"bands": [{"from": 863000000, "to": 870000000, "min": -4},
                       {"from": 900000000, "to": 940000000, "max": -20}]},
  "also_s11": true,
  "averages": 1,
  "confirm_setup": true
}
```

### The tables of a run

`points` has one row with the figures above and the verdict with its margin in dB; `sweep` has a row for each frequency, with
the gain in dB and the phase. The format of the mask is in [`ola/limits.py`](../ola/limits.py).

### What the VNA must provide

The calls of the network analyzer category: `set_frequency_sweep`, `run_sweep` and `read_sparameters` ([`vna-calls.md`](vna-calls.md)). `ola/sim_vna.py`
(`SimVna(filter_type="bandpass", ...)`) is a simulated VNA with a Butterworth filter between the ports, used by the
tests; the figures the module finds are checked against the formulas of that filter.

### Not done yet

Tried only with the simulated VNA. Not measured yet: the roll-off (dB per octave or decade), the shape factor
(60 dB / 3 dB bandwidth) and the group-delay variation as figures of their own (the delay is available as a curve).
