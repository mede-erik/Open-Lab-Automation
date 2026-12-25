# Cable characterization (`.cbl`)

Tells the loss of an RF cable at every frequency, per metre too, its delay and its velocity factor, with a `PASS` / `FAIL` verdict
against a limit. A cable that was measured can then be [taken out](deembedding.md) of the other measurements.

![How the instruments are connected](../ola/modules/cable/cable_transmission.svg)

## What you need

- A **network analyzer (VNA)** in the project. With two ports you measure the cable *in transmission*; with one port, or if you have
  no thru that fits, *in reflection* ([below](#only-one-port-or-no-thru-reflection)).
- The **test leads**, and a calibration kit with an **open, a short, a load** and, for the transmission, a **thru**.
- The cable, and its **length** if you want the loss per metre and the velocity factor.

## How to measure

1. **Calibrate the VNA** at the plane where the cable will be connected, over the same frequencies and with the same points that you will
   use: open, short, load **and a thru** (port 1 connected to port 2 without the cable, by a short jumper or by adapters with the
   connectors of the cable). The thru gives the 0 dB of the loss; the cable you measure cannot be its own thru. You can do it on the
   analyzer or with *Calibrate VNA...* in the *Measurements* tab ([how](vna.md#calibrate-before-you-measure)). The measurement does not
   touch the calibration.
2. **Create the measurement**: *New measurement...*, type *Cable characterization*.
3. **Fill in the editor**: the *VNA*, the *Length*, *Start frequency*, *Stop frequency* and *Points*. The rest can stay as it is.

   ![The editor of a cable measurement](images/editor-cable.png)

   If you give the cable its code in the registry (*Cable from the registry*), the other measurements find this run by themselves.
4. **Connect the cable** between port 1 and port 2. The tab *Connections* shows how.
5. **Save** and press *Start measurement*. The program asks once whether the VNA is calibrated and the cable connected.
6. **Read the results** in the window of the run.

## What you get

![The window of a run: the loss of a cable against the frequency](images/run-cable.png)

The figures are in the tab *Results*:

| Figure | What it says |
|---|---|
| **loss** | in dB, a positive number: at the frequencies you ask for (per metre too, if you give the length), and the worst value and where it is |
| **delay** and **velocity factor** | how long the signal takes, in ns, and its speed as a part of the speed of light |
| **return loss** and VSWR | how well the cable is matched, if you ask for them |
| **verdict** | `PASS` or `FAIL` against your limit, with the margin in dB |

The tab *Curves* has the loss, with the **limit dashed in red**; the loss per metre, the group delay, the return loss, `S21` and `S11` can
be chosen there. The curves are exported as CSV or as a Touchstone file (`.s1p`, `.s2p`).

A cable that fails its limit is a **result**, not an error: the run ends as *finished*, with `FAIL` and a warning in the log.

## If something is not right

| What you see | What to do |
|---|---|
| *S21 is not corrected by the calibration of the VNA: a one-port calibration (open, short, load) corrects S11 only* | the measurement does not run, because the loss would include the leads and the VNA. Make the thru calibration, or measure [in reflection](#only-one-port-or-no-thru-reflection) |
| the thru alone does not read about 0 dB, or an open does not give a return loss of about 0 dB | the calibration is not good: make it again before measuring the cable |
| *the step between points ... is too large for a cable of ... m* | the phase turns too much between two points: use at least the points that the message says. The loss is right anyway; the delay and the velocity factor are left out ([why](#the-frequency-step)) |
| another message about the calibration | see [Measuring with a VNA](vna.md#if-something-is-not-right) |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Cable from the registry* | `cable.asset_id` | its code in the registry ([Cables and devices](assets.md)): the other measurements find the run with it |
| *Cable name* | `cable.label` | identifies the cable; it is saved with every run |
| *Length* | `cable.length_m` | gives the loss in dB/m and the velocity factor |
| *Measurement* | `mode` | `transmission` or `reflection` |
| *Far end* | `termination` | in reflection: `open` (the default) or `short` |
| *Also measure the return loss of the cable (S11)* | `also_s11` | the return loss and the VSWR too, in transmission |
| *Report the loss at* | `frequencies_of_interest` | the loss at these frequencies, inside the sweep |
| *Group delay: points on each side* | `group_delay_aperture` | more points smooth the noise of the delay and of the velocity factor (1 by default) |
| *Limit on the loss (dB)* | `limits` | the limit of the verdict, normally a maximum: a constant, a line, or one for each band |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good cable of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |

The sweep, the averages, the reference impedance and the questions are the same in every measurement with a VNA:
[Measuring with a VNA](vna.md#common-parameters-of-the-vna-measurements). A frequency can be written as `868M` or `2.4 GHz`.

## Special cases

### Only one port, or no thru: reflection

Choose *Reflection* in *Measurement*. One end of the cable goes on port 1 and the other end stays **open**, or takes a **short**: the signal
goes to the end and back, and the program halves the loss. Port 2 is not used, and a **one-port** calibration (open, short, load) is enough.
The cable goes straight on the calibrated plane, with nothing in between.

![Reflection with the other end open: nothing on it, port 2 is not used](../ola/modules/cable/cable_reflection_open.svg)

![Reflection with a short on the other end: port 2 is not used](../ola/modules/cable/cable_reflection_short.svg)

It is the way when the two ends of the thru do not fit: with two male ports you need a jumper or adapters with two female ends.

### An adapter in front of the cable

What is between the calibrated plane and the cable (an adapter, a short cable) can be taken out if you have measured it: give it in the
section *Take a cable or a pad out* of the editor (`correction` in the file). In reflection only port 1 counts. See
[De-embedding](deembedding.md#in-the-amplifier-and-the-cable-measurements).

![A measured adapter or short cable on each port, between the calibration plane and the cable under test](../ola/modules/cable/cable_transmission_with_fixtures.svg)

### The frequency step

The delay is found from how fast the **phase** changes with the frequency. If it turns by more than half a turn between two points, the
delay and the velocity factor cannot be found; the loss is not affected. The largest useful step is `1 / (2 x delay)`: about **45 MHz for a
cable of 1 m, 4.5 MHz for 10 m**. The editor warns when the sweep is too coarse for the length you gave.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json cable.cbl
{
  "mode": "transmission",
  "sweep": {"start_hz": 1000000, "stop_hz": 3000000000, "points": 401, "scale": "linear",
            "if_bandwidth_hz": 1000, "power_dbm": -10},
  "cable": {"label": "RG58 #3", "length_m": 2.0},
  "frequencies_of_interest": [433000000, 868000000, 2400000000],
  "limits": {"bands": [{"from": 1000000, "to": 1000000000, "max": 1.5},
                       {"from": 1000000000, "to": 3000000000, "max": 3.0}]},
  "also_s11": true,
  "averages": 1,
  "confirm_setup": true
}
```

The format of the limit is in [`ola/limits.py`](../ola/limits.py).

### How it is computed

| Mode | Parameter | Loss of the cable |
|---|---|---|
| `transmission` | `S21` | `-20 log10 \|S21\|` |
| `reflection` | `S11` | `-20 log10 \|S11\| / 2`: the signal goes to the end and back |

### The tables of a run

`points` has one row with the figures above; `sweep` has a row for each frequency
(`ola.runs.export_points_csv(run, csv, table="sweep")`). The curves are `loss_db`, `loss_db_per_m`, `group_delay_ns`, `return_loss_db`,
`S21` and `S11`.

### What the VNA must provide

The measurement asks for *logical calls*, the same for every VNA; the instrument library translates them for the model. They are the ones of
the network analyzer category (`network_analyzers_series`), written in full in [`vna-calls.md`](vna-calls.md):

| Call | Arguments | Gives |
|---|---|---|
| `set_frequency_sweep` | `start_frequency`, `stop_frequency`, `points` | nothing: the sweep is linear; `set_sweep_type`, for a model that has it, makes it logarithmic |
| `run_sweep` | none | nothing: it starts a new sweep |
| `read_sparameters` | `sparameters` (`["S11", "S21"]`) | the frequencies, the complex values of each parameter, and whether they are calibrated |

`ola/sim_vna.py` (`SimVna`) is a simulated VNA with a cable of a given length, loss and velocity factor, used by the tests and to try the
measurement without hardware.

### Not done yet

Tried only with the simulated VNA: no real instrument has been used yet, not even a LiteVNA.
