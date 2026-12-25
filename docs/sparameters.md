# S-parameters (`.spm`)

One or more sweeps of a vector network analyzer (VNA), recorded as **complex curves**: the raw S-parameters of a device, to be
looked at, compared or saved as a Touchstone file. It is the simplest of the VNA measurements and the one to use when none of the
others (return loss, filter, amplifier, antenna, cable, time domain) is the question you are asking.

![The four S-parameters of a device with two ports: what comes back to each port and what goes through](images/s-parameters.svg)

## What it measures

For every sweep, each requested S-parameter (`S11`, `S21`, `S12`, `S22`) is a complex trace over frequency, and one row of the
table `points` gives:

* the sweep number, its time `t_s` from the start of the run, and whether the data were `calibrated`;
* for each parameter: the **minimum** magnitude in dB and the **frequency of the minimum** (`S11_min_db`, `S11_min_hz`; for a
  reflection the best match, for a transmission a notch or a resonance of a trap) and the **maximum** magnitude (`S21_max_db`: the
  passband of a filter, the gain of an amplifier).

It makes no judgement: there is no limit and no verdict. For a verdict use the measurement that asks the question
([`return-loss.md`](return-loss.md), [`filter.md`](filter.md), [`amplifier.md`](amplifier.md), ...).

## The file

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

| Field | Meaning |
|---|---|
| `sweep` | the sweep, as in every VNA measurement: `start_hz`, `stop_hz` (above the start), `points` (at least 2), `scale` (`linear` or `log`), and, only for a model that has them, `if_bandwidth_hz` (lower is less noise and a slower sweep) and `power_dbm` |
| `sparameters` | what to read, from `S11`, `S21`, `S12`, `S22`; `["S11"]` by default; no repeated name |
| `sweeps` | how many recorded sweeps (1 by default) |
| `interval_s` | the time between the **starts** of two recorded sweeps (0 by default). It is scheduled from the start of the run, so a slow sweep shortens the next wait and the log does not drift; if the sweep is slower than the interval the sweeps follow one another |
| `averages` | sweeps averaged into each recorded one (1 by default) |
| `z0` | the reference impedance of the VNA, written in the Touchstone export (50 by default) |
| `require_calibration` | `true` stops the run if the data are not calibrated or a parameter is not corrected by the calibration; `false` (the default) records them and writes **one** warning in the log |
| `confirm_setup` | ask once, before the first sweep, whether the VNA is calibrated and the device connected (`true` by default) |

**A file written before** had `start_hz`, `stop_hz`, `points`, `if_bandwidth_hz` and `power_dbm` at the top instead of in
`sweep`: it is read the same way, and the editor writes the new form when it saves it. Such a file has no `confirm_setup`, so
the question is asked now, as in the other VNA measurements; set it to `false` for an unattended log.

The fields that every VNA measurement has (`z0`, `require_calibration`, `averages`, `confirm_setup`, and the old names that are still read) are described once in [`vna-calls.md`](vna-calls.md), section *Common parameters of the VNA measurements*.

## The editor

*Edit* in the project window opens the window of the module (its `form.json`): the analyzer, the sweep, the S-parameters as
tick boxes, the IF bandwidth and the power, the number of sweeps, their interval and the sweeps averaged, the reference
impedance, whether uncalibrated data stop the run, the question before the run, and the golden sample. Each problem is shown at its field (a stop frequency below the start, no S-parameter ticked...); an
interval with a single sweep is only a warning. A new file starts from 1 MHz to 1 GHz, 201 points, `S11`, one sweep.

## How to measure

1. **Calibrate** the VNA for the sweep you will use, at the plane of the connectors where the device goes. A change of the start,
   the stop, the points or the IF bandwidth afterwards can make the calibration invalid: the data then say `calibrated: false`.
2. Connect the device, with the ports that match the parameters you ask for (`S21` needs both ports).

   ![The device between the two ports; port 2 is needed only for S21, S12 and S22](../ola/modules/sparameters/sparameters.svg)

3. Start the run. The sweeps are shown as they arrive; a repeated measurement gives one curve for every sweep (to watch a
   filter drift with temperature, for example).

The results can be exported as CSV, and as **Touchstone** (`.s1p` or `.s2p`) for the RF programs.

![The window of a run: the four S-parameters of a filter](images/run-sparameters.png)

## What the VNA must provide

The calls of the network analyzer category ([`vna-calls.md`](vna-calls.md)): `set_frequency_sweep`, `run_sweep` and
`read_sparameters`, and, only if you ask for them, `set_if_bandwidth` and `set_source_power`. Every VNA of the library works the
same way; each recorded sweep goes through the same reading as the other VNA measurements (`ola.vna_common.acquire`), so the
simple calls of the simulation work too. `ola/sim_vna.py` is a simulated one used by the tests.

## Not done yet

Not tried on a real VNA, only on the simulation.
