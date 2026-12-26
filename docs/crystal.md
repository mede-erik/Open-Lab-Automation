# Quartz crystal (`.xtl`)

Tells the frequency of a quartz crystal (or of a ceramic resonator), also with the load capacitance of its datasheet, how far it is from
the nominal one in **ppm**, and its **equivalent circuit**: resistance, inductance, capacitances and quality factor.

![The crystal in series between port 1 and port 2](../ola/modules/crystal/crystal.svg)

## What you need

- A **network analyzer (VNA)** in the project, with two ports. A VNA that measures in one direction only (the LiteVNA) is enough.
- A **test fixture**, or a small board, that holds the crystal between the two ports with short leads.
- A calibration kit with an **open, a short, a load and a thru**.
- The **datasheet** of the crystal, for its nominal frequency, tolerance and load capacitance.

## How to measure

1. **Calibrate the VNA** at the plane where the crystal goes (on the fixture), over the same **narrow** sweep and with the same points that you
   will use: open, short and load on port 1, and a thru. You can do it on the analyzer or with *Calibrate VNA...* in the *Measurements* tab
   ([how](vna.md#calibrate-before-you-measure)). The measurement does not touch the calibration.
2. **Create the measurement**: *New measurement...*, type *Quartz crystal*.
3. **Fill in the editor**: the *VNA*, the *Nominal frequency*, *Tolerance* and *Load capacitance* of the datasheet, *Start frequency*,
   *Stop frequency* and *Points*.

   ![The editor of a crystal measurement](images/editor-crystal.png)

   Three settings matter here:
   - **the sweep is narrow**: a crystal of Q 30000 at 10 MHz is only a few hundred hertz wide. Cover the resonance and a few tens of kilohertz
     above it, with at least 10 points across the resonance (the editor warns);
   - ***IF bandwidth***: low, 100 Hz or less, keeps the noise down;
   - ***Power***: low, -10 dBm or less. A crystal driven too hard changes its frequency.
4. **Connect the crystal** in series between port 1 and port 2, with short leads. The tab *Connections* shows how.
5. **Save** and press *Start measurement*. The program asks once whether the VNA is calibrated and the crystal connected.
6. **Read the results** in the window of the run.

## What you get

![The window of a run: the series resonance of a crystal is the peak, the parallel one the dip](images/run-crystal.png)

The tab *Curves* has `S21` in dB: the peak is the series resonance, the dip the parallel one. The reactance, the resistance and the complex
`S21` can be chosen there. The figures are in the tab *Results*:

| Figure | What it says |
|---|---|
| **series resonance** `fs` | the frequency where the reactance is zero, and the resistance there (`Rm`) |
| **parallel resonance** `fp` | the one just above it, and the capacitance of the electrodes (`C0`) |
| **frequency with the load** `fL` | the one of a parallel-resonant oscillator, with the load capacitance you gave, and the **pulling**: how much it moves, in ppm per pF |
| **equivalent circuit** | `Rm`, `Lm`, `Cm`, `C0` and the quality factor `Q` |
| **offset** and **verdict** | the distance from the nominal frequency in ppm (of `fL` if you gave a load, else of `fs`), and `PASS` or `FAIL` against the tolerance |

![The equivalent circuit of a crystal: Rm, Lm and Cm in series, with C0 across them](images/crystal.svg)

A crystal off its frequency is a **result**, not an error: the run ends as *finished*, with `FAIL`.

## If something is not right

| What you see | What to do |
|---|---|
| *no series resonance in the sweep ...: centre the sweep on the crystal* | the sweep does not contain the resonance: move it |
| *the parallel resonance is not in the sweep* | `C0` and the frequency with the load are not found: widen the sweep above the series resonance |
| *the step of the sweep is ... and a crystal of Q ... is only ... wide* | narrow the sweep or add points |
| a message about the calibration | see [Measuring with a VNA](vna.md#if-something-is-not-right) |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Crystal name* | `device.label` | identifies the crystal; it is saved with every run |
| *Nominal frequency* | `nominal_frequency_hz` | the offset in ppm is reported |
| *Tolerance* | `tolerance_ppm` | with the nominal frequency: the verdict on the offset |
| *Load capacitance* | `load_capacitance_pf` | the load the crystal is specified for |
| *IF bandwidth* | `sweep.if_bandwidth_hz` | lower is less noise and a slower sweep |
| *Power* | `sweep.power_dbm` | the power of the source of the VNA |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good crystal of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |

The sweep (here always **linear**), the averages, the reference impedance and the questions are the same in every measurement with a VNA:
[Measuring with a VNA](vna.md#common-parameters-of-the-vna-measurements). A frequency can be written as `9.99M` or `10 MHz`.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json crystal.xtl
{
  "device": {"label": "Y1, 10 MHz HC-49"},
  "sweep": {"start_hz": 9990000, "stop_hz": 10040000, "points": 2001},
  "nominal_frequency_hz": 10000000,
  "tolerance_ppm": 30,
  "load_capacitance_pf": 18,
  "z0": 50,
  "averages": 1,
  "require_calibration": false,
  "confirm_setup": true
}
```

### How it is computed

A crystal is modelled by the **Butterworth-Van Dyke** circuit: a *motional* arm `Rm`, `Lm`, `Cm` in series, with the capacitance of the
electrodes `C0` in parallel. It is measured in series between the ports (series-thru), so its impedance is `Z = 2 z0 (1 - S21) / S21`
([`ola/crystal.py`](../ola/crystal.py)):

* `fs` is where the reactance crosses zero going up, at the peak of `S21`; `Rm` is the resistance there;
* `Lm` comes from the slope of the reactance at `fs` (`dX / dw = 2 Lm`), `Cm = 1 / (ws^2 Lm)`, `Q = ws Lm / Rm`;
* `fp` is where the reactance falls back through zero, at the dip of `S21`; `C0 = Cm fs / (2 (fp - fs))`;
* with the load capacitance `CL`: `fL = fs (1 + Cm / (2 (C0 + CL)))`, and the pulling is `dfL / dCL`.

`fs` is where the reactance of the whole crystal is zero: `C0` moves it above the resonance of the motional arm alone by a fraction of a ppm
(the tests check this on a simulated crystal of known values).

### The tables of a run

`points` has one row: `fs_hz`, `rm_ohm`, `lm_h`, `cm_f`, `q`, and when the parallel resonance is in the sweep `fp_hz` and `c0_f`; with a load
`fl_hz` and `pulling_ppm_per_pf`; with a nominal frequency `offset_ppm` and `verdict`. The curves are `s21_db`, `x_ohm`, `r_ohm` and `S21`.

### What the VNA must provide

Only `S21` ([`vna-calls.md`](vna-calls.md)). `ola/sim_vna.py` has `SimCrystal`, the simulated crystal of the tests.

### Not done yet

Not tried on a real VNA, only on the simulation. The fixture is not taken out (calibrate on it); the IEC 60444 pi-network method and the
spurious modes of a crystal are not covered.
