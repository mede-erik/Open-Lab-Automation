# S-parameters (`.spm`)

Records the raw S-parameters of a device, once or many times, to look at them, to compare them or to save them as a Touchstone file. It is
the simplest measurement with a VNA, for when none of the others (return loss, filter, amplifier, antenna, cable, time domain) is the
question you are asking. It makes no judgement: there is no limit and no verdict.

![The device between the two ports; port 2 is needed only for S21, S12 and S22](../ola/modules/sparameters/sparameters.svg)

## What you need

- A **network analyzer (VNA)** in the project.
- One **test lead** for `S11`, two for the others, and a calibration kit for their connectors.
- The device.

![The four S-parameters of a device with two ports: what comes back to each port and what goes through](images/s-parameters.svg)

## How to measure

1. **Calibrate the VNA** at the plane of the connectors where the device goes, over the same frequencies and with the same points that you will
   use. You can do it on the analyzer or with *Calibrate VNA...* in the *Measurements* tab ([how](vna.md#calibrate-before-you-measure)). The
   measurement does not touch the calibration.
2. **Create the measurement**: *New measurement...*, type *S-parameters (VNA)*.
3. **Fill in the editor**: the *VNA*, *Start frequency*, *Stop frequency*, *Points*, and tick the *S-parameters* that you want. A new file starts
   from 1 MHz to 1 GHz, 201 points, `S11`, one sweep.

   ![The editor of an S-parameters measurement](images/editor-sparameters.png)
4. **Connect the device**, with the ports that the parameters need: `S21` needs both. The tab *Connections* shows how.
5. **Save** and press *Start measurement*. The program asks once whether the VNA is calibrated and the device connected.
6. **Read the results** in the window of the run: the sweeps are shown as they arrive.

## What you get

![The window of a run: the four S-parameters of a filter](images/run-sparameters.png)

The tab *Curves* has one curve for every parameter and sweep, in dB, as phase or on the Smith chart. They are exported as CSV or as a
**Touchstone** file (`.s1p` or `.s2p`) for the RF programs.

The tab *Results* has one row for every sweep:

| Figure | What it says |
|---|---|
| **minimum**, and its frequency | of a reflection it is the best match, of a transmission a notch |
| **maximum** | of a transmission it is the passband of a filter or the gain of an amplifier |
| **time** | from the start of the run |
| **calibrated** | whether the VNA said that the data are calibrated |

## If something is not right

| What you see | What to do |
|---|---|
| the data are not `calibrated` | after the calibration the start, the stop, the points or the IF bandwidth have changed: calibrate again |
| the sweeps are farther apart than the *Interval* | the sweep is slower than the interval: the sweeps follow one another. Use fewer points, fewer averages or a larger *IF bandwidth* |
| you want a `PASS` or a `FAIL` | use the measurement that asks the question: [return loss](return-loss.md), [filter](filter.md), [amplifier](amplifier.md)... |
| a message about the calibration | see [Measuring with a VNA](vna.md#if-something-is-not-right) |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *S-parameters* | `sparameters` | what to read: `S11`, `S21`, `S12`, `S22` (`S11` by default) |
| *IF bandwidth* | `sweep.if_bandwidth_hz` | lower is less noise and a slower sweep; only for a model that has it |
| *Source power* | `sweep.power_dbm` | only for a model that has it |
| *Sweeps* | `sweeps` | how many sweeps are recorded (1 by default) |
| *Interval* | `interval_s` | the time between the **starts** of two recorded sweeps (0 by default) |
| *Sweeps to average* | `averages` | sweeps averaged into each recorded one (1 by default) |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good unit of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |

The sweep, the reference impedance and the questions are the same in every measurement with a VNA:
[Measuring with a VNA](vna.md#common-parameters-of-the-vna-measurements). A frequency can be written as `868M` or `2.4 GHz`.

## Special cases

### Watching a device change

Give the number of *Sweeps* and their *Interval*: there is one curve for every sweep, for example to watch a filter drift with the temperature. The
sweeps are scheduled from the start of the run: a slow sweep shortens the next wait, and the log does not drift. For a log that nobody watches, untick
*Ask to calibrate and connect before measuring*.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json sparameters.spm
{
  "sweep": {"start_hz": 1000000, "stop_hz": 1000000000, "points": 201, "scale": "linear",
            "if_bandwidth_hz": 1000, "power_dbm": -10},
  "sparameters": ["S11", "S21"],
  "sweeps": 3,
  "interval_s": 1.0,
  "averages": 1,
  "z0": 50,
  "require_calibration": false,
  "confirm_setup": true
}
```

**A file written before** had `start_hz`, `stop_hz`, `points`, `if_bandwidth_hz` and `power_dbm` at the top instead of in `sweep`: it is read the same
way, and the editor writes the new form when it saves it. Such a file has no `confirm_setup`, so the question is asked now, as in the other VNA
measurements; set it to `false` for an unattended log.

### The tables of a run

`points` has a row for every sweep: its number, `t_s`, `calibrated`, and for each parameter `S11_min_db`, `S11_min_hz` and `S11_max_db` (`S21_max_db` and so on
for the others). Every parameter is a complex trace.

### What the VNA must provide

The calls of the network analyzer category ([`vna-calls.md`](vna-calls.md)): `set_frequency_sweep`, `run_sweep` and `read_sparameters`, and, only if you
ask for them, `set_if_bandwidth` and `set_source_power`. Every VNA of the library works the same way; each recorded sweep goes through the same reading
as the other VNA measurements (`ola.vna_common.acquire`), so the simple calls of the simulation work too. `ola/sim_vna.py` is a simulated one used by
the tests.

### Not done yet

Not tried on a real VNA, only on the simulation.
