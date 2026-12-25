# Cable characterization (`.cbl`)

The loss of an RF cable against frequency, measured with a vector network analyzer (VNA). The VNA is
calibrated by the user beforehand, at the ends of the test leads, as for any VNA measurement; the program does not
touch the calibration. It asks once, before measuring, whether the VNA is calibrated and how to connect the cable.

![How the instruments are connected](../ola/modules/cable/cable_transmission.svg)

## What it measures

| Mode | Connection | Parameter | Loss of the cable |
|---|---|---|---|
| `transmission` (default) | cable between port 1 and port 2 | S21 | `-20 log10 \|S21\|` |
| `reflection` | one end on port 1, an **open** or **short** on the other end | S11 | `-20 log10 \|S11\| / 2` (the signal goes to the end and back) |

In `reflection` only port 1 is used, and the other end stays open or takes a short:

![Reflection with the other end open: nothing on it, port 2 is not used](../ola/modules/cable/cable_reflection_open.svg)

![Reflection with a short on the other end: port 2 is not used](../ola/modules/cable/cable_reflection_short.svg)

With `"also_s11": true` in transmission mode the return loss and the VSWR of the cable are reported too.

## Calibration

The VNA is calibrated before the measurement, with the same sweep (same range and points) and at the plane where the cable will be connected.

| Mode | Calibration needed |
|---|---|
| `reflection` | **One port** on port 1: open, short, load. The cable goes straight to the calibrated plane (the end of the test lead, or the connector of the VNA), with nothing in between. |
| `transmission` | One port (open, short, load) **and** a **thru**: port 1 connected to port 2 without the cable (a short jumper or adapters with the connectors of the cable under test). The thru gives the 0 dB of S21. |

A one-port calibration corrects S11 only. If the VNA says that S21 is not corrected, the *transmission* measurement does not run and the error explains why: the loss would include the cables, the connectors and the band changes of the VNA and the numbers would be wrong. Make the thru calibration or use the *reflection* mode.

A thru needs two ends that fit the ports: with two male ports, a jumper or a chain of adapters with two female ends. The cable under test cannot be its own thru. Without that accessory use the *reflection* mode, which needs no thru.

Check the calibration before measuring a cable: the thru alone must read about 0 dB loss over the whole band; an open or a short on port 1 must give about 0 dB return loss.

## The file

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

| Field | Meaning |
|---|---|
| `mode`, `termination` | `transmission` or `reflection`; for reflection `open` (default) or `short` |
| `sweep` | `start_hz`, `stop_hz`, `points`, `scale` (`linear` or `log`); optional `if_bandwidth_hz`, `power_dbm` |
| `cable.label` | identifies the cable; it is saved in the run, so a result can be tied to its cable |
| `cable.length_m` | gives the loss in dB/m and the velocity factor |
| `frequencies_of_interest` | the loss is reported at these frequencies (read from the curve; they must be inside the sweep) |
| `limits` | pass / fail limit on the loss in dB: a constant, a line, or one limit per band ([`ola/limits.py`](../ola/limits.py)) |
| `group_delay_aperture` | the delay (and the velocity factor) is the slope of the phase over this many points on each side (1 by default); more points smooth the noise |
| `averages` | number of sweeps averaged (reduces noise) |
| `golden` | optional: check the result against a **golden sample** of the project, a good cable of the same kind: `name` and `tolerances` ([`golden.md`](golden.md#as-a-step-of-a-measurement)) |
| `confirm_setup` | `false` skips the question (for scripts) |

The editor (*Edit* in the project window, built from the module's `form.json`) checks the file while it is filled in: every problem is shown at its field, a number can be typed as `433M` or `2.4 GHz`, and the VNA is chosen from the instruments of the project.

The fields that every VNA measurement has (`z0`, `require_calibration`, `averages`, `confirm_setup`, and the old names that are still read) are described once in [`vna-calls.md`](vna-calls.md), section *Common parameters of the VNA measurements*.

**Adapters in front of the cable.** What is between the calibrated plane and the cable under test (an adapter, a short
cable that was measured) can be taken out with `correction.port1` / `correction.port2` in transmission, `correction.port1`
in reflection. See [`deembedding.md`](deembedding.md#in-the-amplifier-and-the-cable-measurements).

![A measured adapter or short cable on each port, between the calibration plane and the cable under test](../ola/modules/cable/cable_transmission_with_fixtures.svg)

## Results

* **Curves** (*Curves* tab): `loss_db` (positive = loss, with the limit drawn dashed in red), and, hidden at first
  and selectable in the list: `loss_db_per_m`, `group_delay_ns`, `return_loss_db` and the raw `S21` / `S11`
  (what the Smith chart, the phase and the Touchstone export use).
* **Table `points`** (one row, *Results* tab): the cable label, the loss at each frequency of interest (and per
  metre), the worst loss and where it is, the mean delay in ns, the velocity factor, the return loss, and the
  **verdict** `PASS` / `FAIL` with its margin in dB.
* **Table `sweep`**: a row per frequency, for the CSV export (`ola.runs.export_points_csv(run, csv, table="sweep")`).
* The S-parameters go to a Touchstone file (`.s1p` / `.s2p`) from the *Curves* tab.

A cable that fails its limit is a **result**: the run still ends as *finished*, with `FAIL` and a warning in the log.

![The window of a run: the loss of a cable against the frequency](images/run-cable.png)

## What the VNA must provide

The measurement asks for *logical calls*, the same for every VNA; the instrument library translates them for the model. They are
the ones of the network analyzer category (`network_analyzers_series`), written in full in [`vna-calls.md`](vna-calls.md):

| Call | Arguments | Gives |
|---|---|---|
| `set_frequency_sweep` | `start_frequency`, `stop_frequency`, `points` | nothing: the sweep is linear; `set_sweep_type`, for a model that has it, makes it logarithmic |
| `run_sweep` | none | nothing: it starts a new sweep |
| `read_sparameters` | `sparameters` (`["S11", "S21"]`) | the frequencies, the complex values of each parameter, and whether they are calibrated |

`ola/sim_vna.py` (`SimVna`) is a simulated VNA with a cable of a given length, loss and velocity factor, used by
the tests and to try the measurement without hardware.

## A limit of every VNA: the frequency step

The delay of the cable is found from how fast the **phase** changes with frequency. If two neighbouring points
are so far apart that the phase turns by more than half a turn between them, the phase wraps and the delay (and
so the velocity factor) cannot be found. The loss is not affected. The largest useful step is `1 / (2 x delay)`:
about **45 MHz for a 1 m cable, 4.5 MHz for 10 m**. The editor shows a warning (*"the step between points is too
large ... use at least N points"*) when the sweep is too coarse for the length of the cable, and if the
measurement is run anyway the delay and velocity factor are left out, with a warning in the log, instead of
showing a wrong number.

## Not done yet

Tried only with the simulated VNA: no real instrument has been used yet. The library now has the network analyzer
category and the LiteVNA, and the measurement speaks its calls ([`vna-calls.md`](vna-calls.md)), but it has not been
tried on one.
