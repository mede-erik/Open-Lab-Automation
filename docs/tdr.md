# Time domain (`.tdr`): where along a cable a fault is

Tells **where** along a cable something is wrong, how long the cable is and what its velocity factor is, without cutting it. Every change
of impedance (a damaged spot, a bad connector, a piece of another cable, the far end) is a **peak at a distance**.

![How the instruments are connected](../ola/modules/tdr/tdr.svg)

## What you need

- A **network analyzer (VNA)** in the project. One port is enough.
- A calibration kit with an **open, a short and a load**.
- The **velocity factor** of the cable: 0.66 for a solid polyethylene coax, 0.82 for a foam one, 0.95 for air. If you know the length
  instead, the program finds it ([below](#you-know-the-length-find-the-velocity-factor)).

## How to measure

1. **Calibrate the VNA** with a one-port calibration at the connector where the cable goes, over the same frequencies and with the same
   points that you will use. The distances start **from that plane**. You can do it on the analyzer or with *Calibrate VNA...* in the
   *Measurements* tab ([how](vna.md#calibrate-before-you-measure)). The measurement does not touch the calibration.
2. **Create the measurement**: *New measurement...*, type *Time domain (TDR)*.
3. **Fill in the editor**: the *VNA*, the *Velocity factor*, the *Known length* if you know it, *Start frequency*, *Stop frequency* and
   *Points*. The rest can stay as it is.

   ![The editor of a time domain measurement](images/editor-tdr.png)

   Sweep **wide** to tell two near faults apart, and use **many points** for a long cable ([how much](#what-the-sweep-decides)).
4. **Connect the cable** to port 1. Leave its far end **open**, or put a **short** on it, or leave the device it feeds: the last peak is
   that end. The tab *Connections* shows how.
5. **Save** and press *Start measurement*. The program asks once whether the VNA is calibrated and the cable connected.
6. **Read the results** in the window of the run.

## What you get

![The window of a run: a small peak where the cable is damaged, a large one at its end](images/run-tdr.png)

The tab *Curves* opens with the size of the reflection against the **distance in metres**. The tab *Results* has the table *Reflections*,
with a row for every peak:

| Figure | What it says |
|---|---|
| **distance** | from the plane of the calibration, in metres |
| **reflection** | how large it is, from 0 to 1, and its phase |
| **kind** | *higher impedance*: an open, a thinner or damaged spot; *lower impedance*: a short, a crushed spot, a thicker section |
| **impedance** | the impedance at that point |

![A damaged spot and the open end of a cable are two peaks, each at its distance](images/tdr.svg)

The other table has one row: how many reflections there are, the first, the last (the end of the line) and the strongest, the resolution and
the range of the sweep, and the verdict.

A line that fails its limit is a **result**, not an error: the run ends as *finished*, with `FAIL` and a warning in the log.

## If something is not right

| What you see | What to do |
|---|---|
| all the distances are wrong by the same ratio | the *Velocity factor* is not the one of this cable |
| no reflection is found | the line is matched, or its end is too far or too weak: lower *Smallest reflection counted* |
| two faults show as one peak | they are closer than the resolution: widen the sweep |
| a far fault looks small | the loss of the cable weakens the far reflections (twice, there and back): the same fault reads smaller the farther it is |
| there is no verdict | the last reflection can be the end or a fault: give the *Known length* ([why](#the-verdict)) |
| *the step response needs a sweep that starts at a multiple of its step* | start at the frequency that the message says |
| a message about the calibration | see [Measuring with a VNA](vna.md#if-something-is-not-right) |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Cable from the registry*, *Cable name* | `device.asset_id`, `device.label` | the cable: its code in the registry ([Cables and devices](assets.md)) and its name |
| *Velocity factor* | `velocity_factor` | above 0 and at most 1. It scales **all** the distances |
| *Reference impedance* | `z0` | for the impedance at each reflection (50 ohm by default) |
| *Known length* | `expected_length_m` | gives the error of the length and the velocity factor that fits, and tells the end of the line from a fault |
| *Start frequency*, *Stop frequency*, *Points* | `sweep.start_hz`, `sweep.stop_hz`, `sweep.points` | the sweep is always **linear**, with at least 16 points |
| *Window* | `window` | `hann` (the default), `hamming`, `blackman` or `rect`: keeps the ripples around a strong reflection from looking like faults, or from hiding a weak one. `rect` has the finest resolution and the most ripples |
| *Zero padding* | `pad` | the curve has this many times more points, 1 to 64 (8 by default): smoother peaks, exact distances |
| *Smallest reflection counted* | `min_reflection` | smaller peaks are not counted (0.05 by default) |
| *Look only up to* | `max_distance_m` | show and look only up to this distance |
| *Also the step response and the impedance profile* | `step_response` | [below](#a-cable-made-of-pieces-the-impedance-profile) |
| *Limits* | `limits` | `max_fault_reflection`: the largest reflection allowed before the end of the line ([below](#the-verdict)) |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good cable of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |

The averages and the questions are the same in every measurement with a VNA:
[Measuring with a VNA](vna.md#common-parameters-of-the-vna-measurements). A frequency can be written as `868M` or `2.4 GHz`.

## Special cases

### What the sweep decides

| | Formula | Example |
|---|---|---|
| **Resolution**: the smallest distance between two faults that show as two | `c vf / (2 B)`, `B` the width of the sweep | 1 GHz wide, vf 0.66: **10 cm** |
| **Range**: the distance after which the reflections wrap round | `c vf / (2 df)`, `df` the step between points | 501 points over 1 GHz (2 MHz step): **50 m** |

The result gives both numbers.

### You know the length: find the velocity factor

Give the *Known length* and leave the far end open or shorted. The result has the error of the length and the velocity factor that would make
the cable as long as you know it is (`vf * length / distance of the last reflection`).

### The verdict

`max_fault_reflection` is for the reflections **before the end** of the line: the end is the open, the short or the device, not a fault.

- **With the *Known length***, the end is the reflection at that length (within 10 %, or the resolution if it is larger). If there is none
  there, **every reflection is checked**: the far end is matched, the cable is cut before its end, or the velocity factor is wrong.
- **Without it**, the last reflection can be the end or a fault. If it is above the limit there is **no verdict** and the log asks for the
  length; a reflection above the limit before the last one is a `FAIL` anyway.

### A cable made of pieces: the impedance profile

Tick *Also the step response and the impedance profile*. The same data is shown as the reflection of a **step** of voltage: `impedance_ohm` is
the impedance along the line (50 ohm, then the value of each section). It shows a 75 ohm piece in a 50 ohm line better than the peaks, and is
worse than the peaks for small faults.

It needs a sweep that **starts at a multiple of its own step**: for example 2 MHz to 1 GHz in 500 points. The editor says so if the sweep does
not fit.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json tdr.tdr
{
  "device": {"label": "antenna feed"},
  "sweep": {"start_hz": 1000000, "stop_hz": 1000000000, "points": 501},
  "velocity_factor": 0.66,
  "z0": 50,
  "window": "hann",
  "pad": 8,
  "min_reflection": 0.05,
  "expected_length_m": 5.0,
  "step_response": false,
  "averages": 1,
  "limits": {"max_fault_reflection": 0.5},
  "confirm_setup": false
}
```

### How it is computed

A reflection of coefficient `rho` at the delay `tau` appears in S11 as `rho * exp(-j 2 pi f tau)`: a ripple of period `1 / tau`. The inverse
Fourier transform of S11 (with a window) turns each ripple back into a peak at its delay, and the distance is `d = c * vf * t / 2` (`vf` the
velocity factor, the 2 for the way there and back). For each peak the program sums the data at its exact delay, so the size, the **sign** and
the impedance are measured, not read off the coarse curve. The maths is in [`ola/tdr.py`](../ola/tdr.py); a test shows that the ripples of no
window are above the default threshold.

For the step response the start of the sweep must be a multiple of `(stop - start) / (points - 1)`. The data below the start is the first
point with its phase continued backwards, and DC is the real part.

### The tables of a run

`faults` has a row for every peak: `distance_m`, `delay_ns`, `reflection`, `phase_deg`, `kind` and `impedance_ohm`. `points` has one row, with
`length_error_m` and `velocity_factor_estimate` when the length is known. The curves are `impulse` and `S11`, and `step` and `impedance_ohm`
with the step response.

### What the VNA must provide

The calls of the network analyzer category, as for the other VNA measurements ([`vna-calls.md`](vna-calls.md)): a linear sweep and S11
(`set_frequency_sweep`, `run_sweep`, `read_sparameters`). `ola/sim_vna.py`
(`SimVna(length_m=5, termination="open", fault_at_m=2, fault_gamma=0.3)`) is a simulated VNA with a cable that has a fault, used by the tests:
the distances it gives are checked against the cable, with the same result on both sets of calls.

### Not done yet

Tried only with the simulated VNA. Not done: the loss of the cable taken out of the size of the far reflections, multiple reflections (echoes
of echoes are not separated from faults), and a gating of the response to look at one reflection only (to find the return loss of one connector
in a chain).
