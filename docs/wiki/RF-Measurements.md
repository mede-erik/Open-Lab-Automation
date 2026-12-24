The measurements made with a vector network analyzer (VNA). What every VNA measurement shares (calibration, common parameters, de-embedding) is in the [VNA guide](VNA-Guide).

**On this page:**

- [S-parameters (.spm)](#s-parameters-spm)
- [Return loss / VSWR (.rtl)](#return-loss--vswr-rtl)
- [Filter (.flt)](#filter-flt)
- [RF amplifier (.amp)](#rf-amplifier-amp)
- [Attenuator (.att)](#attenuator-att)
- [Antenna impedance (.ant)](#antenna-impedance-ant)
- [Component impedance: inductors, capacitors, resistors (.cmp)](#component-impedance-inductors-capacitors-resistors-cmp)
- [Quartz crystal (.xtl)](#quartz-crystal-xtl)
- [Cable characterization (.cbl)](#cable-characterization-cbl)
- [Time domain (.tdr): where along a cable a fault is](#time-domain-tdr-where-along-a-cable-a-fault-is)

---

## S-parameters (`.spm`)

*Source in the repository: [`docs/sparameters.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/sparameters.md).*

One or more sweeps of a vector network analyzer (VNA), recorded as **complex curves**: the raw S-parameters of a device, to be
looked at, compared or saved as a Touchstone file. It is the simplest of the VNA measurements and the one to use when none of the
others (return loss, filter, amplifier, antenna, cable, time domain) is the question you are asking.

### What it measures

For every sweep, each requested S-parameter (`S11`, `S21`, `S12`, `S22`) is a complex trace over frequency, and one row of the
table `points` gives:

* the sweep number, its time `t_s` from the start of the run, and whether the data were `calibrated`;
* for each parameter: the **minimum** magnitude in dB and the **frequency of the minimum** (`S11_min_db`, `S11_min_hz`; for a
  reflection the best match, for a transmission a notch or a resonance of a trap) and the **maximum** magnitude (`S21_max_db`: the
  passband of a filter, the gain of an amplifier).

It makes no judgement: there is no limit and no verdict. For a verdict use the measurement that asks the question
([Return loss / VSWR (.rtl)](#return-loss--vswr-rtl), [Filter (.flt)](#filter-flt), [RF amplifier (.amp)](#rf-amplifier-amp), ...).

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

The fields that every VNA measurement has (`z0`, `require_calibration`, `averages`, `confirm_setup`, and the old names that are still read) are described once in [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna), section *Common parameters of the VNA measurements*.

### The editor

*Edit* in the project window opens the window of the module (its `form.json`): the analyzer, the sweep, the S-parameters as
tick boxes, the IF bandwidth and the power, the number of sweeps, their interval and the sweeps averaged, the reference
impedance, whether uncalibrated data stop the run, the question before the run, and the golden sample. Each problem is shown at its field (a stop frequency below the start, no S-parameter ticked...); an
interval with a single sweep is only a warning. A new file starts from 1 MHz to 1 GHz, 201 points, `S11`, one sweep.

### How to measure

1. **Calibrate** the VNA for the sweep you will use, at the plane of the connectors where the device goes. A change of the start,
   the stop, the points or the IF bandwidth afterwards can make the calibration invalid: the data then say `calibrated: false`.
2. Connect the device, with the ports that match the parameters you ask for (`S21` needs both ports).
3. Start the run. The sweeps are shown as they arrive; a repeated measurement gives one curve for every sweep (to watch a
   filter drift with temperature, for example).

The results can be exported as CSV, and as **Touchstone** (`.s1p` or `.s2p`) for the RF programs.

### What the VNA must provide

The calls of the network analyzer category ([The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna)): `set_frequency_sweep`, `run_sweep` and
`read_sparameters`, and, only if you ask for them, `set_if_bandwidth` and `set_source_power`. Every VNA of the library works the
same way; each recorded sweep goes through the same reading as the other VNA measurements (`ola.vna_common.acquire`), so the
simple calls of the simulation work too. `ola/sim_vna.py` is a simulated one used by the tests.

### Not done yet

Not tried on a real VNA, only on the simulation.

---

## Return loss / VSWR (`.rtl`)

*Source in the repository: [`docs/return-loss.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/return-loss.md).*

How well a device is matched to the line, measured with a vector network analyzer (VNA): an antenna, an adapter, an
attenuator, the input of an amplifier. The VNA is calibrated by the user **at the port** the device connects to (a
one-port calibration: open, short, load) before measuring; the program does not touch the calibration, it asks once
whether it is done and to connect the device to port 1.

### What it measures

S11, from which:

* the **return loss** in dB: `-20 log10 |S11|`; bigger is a better match (a perfect match is infinite, 10 dB is a
  common minimum, a total reflection is 0 dB);
* the **VSWR**: `(1 + |S11|) / (1 - |S11|)`, from 1 (perfect) upwards; a total reflection is shown as 100;
* the **impedance** `R + jX` at every frequency, and at the best match;
* the **usable bands**: where the VSWR stays at or under a limit (2 by default). For an antenna this is its
  bandwidth.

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

| Field | Meaning |
|---|---|
| `sweep` | `start_hz`, `stop_hz`, `points`, `scale` (`linear` or `log`); optional `if_bandwidth_hz`, `power_dbm` |
| `device.label` | identifies the device; it is saved in the run |
| `device.dut_id`, `device.version` | optional: the device as a [DUT](Cables-Devices-and-DUTs#devices-under-test-dut-the-archive) of the archive (`DUT-0001`) and its version (free text); the card of that day is saved in the header of the run |
| `z0` | reference impedance of the VNA, 50 ohm by default |
| `vswr_max` | the bands where the VSWR is at most this are reported (2 by default, must be above 1) |
| `frequencies_of_interest` | return loss and VSWR are reported at these frequencies (inside the sweep) |
| `limits` | pass / fail on the **return loss in dB**, normally a minimum: `{"min": 10}`, or per band as above ([`ola/limits.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/limits.py)) |
| `averages` | number of sweeps averaged |
| `confirm_setup` | `false` skips the question (for scripts) |
| `golden` | optional: check the result against a **golden sample** of the project (a good unit of the same kind): `name` and `tolerances` ([Checking against a golden sample](Comparing-Results#as-a-step-of-a-measurement)) |

The editor (*Edit* in the project window) comes from the module's `form.json`: every problem is shown at its field and
numbers can be typed as `868M` or `2.4 GHz`.

The fields that every VNA measurement has (`z0`, `require_calibration`, `averages`, `confirm_setup`, and the old names that are still read) are described once in [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna), section *Common parameters of the VNA measurements*.

**Matching network.** `match_frequencies_hz` reports, at each of those frequencies, the two-component L networks that
match the measured impedance to `z0`, as in the antenna measurement:
[Antenna impedance (.ant)](#matching-the-antenna-l-networks).

### Results

* **Curves** (*Curves* tab): `return_loss_db` (with the limit drawn dashed in red) and, hidden at first and selectable
  in the list, `vswr` and the raw `S11` (what the **Smith chart** and the Touchstone `.s1p` export use).
* **Table `points`** (one row): the device label, the best match (return loss, VSWR, frequency), the impedance
  there, the worst match, the return loss and VSWR at each frequency of interest, the number of usable bands, the
  widest band (from, to, width), all the bands as text, and the **verdict** `PASS` / `FAIL` with its margin in dB.
* **Table `sweep`**: a row per frequency (return loss, VSWR, R, X), for the CSV export.

A device that fails its limit is a **result**: the run still ends as *finished*, with `FAIL` and a warning in the log.
If the VSWR is above the limit everywhere, the log says so (and there are no usable bands).

### Through a cable: the VSWR of the antenna alone

An antenna measured at the end of a cable looks **better matched than it is**: the reflection goes down the cable and
back and the loss of the cable weakens it twice (a cable of 3 dB loses 6 dB on the way, so a return loss of 6 dB looks
like 12 dB, and a VSWR of 3 like 1.6). The correction takes the cable out, using the measurements you already made of it
([Cable characterization (.cbl)](#cable-characterization-cbl)):

```json
"correction": {"cable": {"asset_id": "CBL-0042"}}
```

The cable is named with **one** of:

| Field | The cable is... |
|---|---|
| `asset_id` | its code in the registry ([Cables and devices: codes, cards and labels](Cables-Devices-and-DUTs#cables-and-devices-codes-cards-and-labels)). The program takes the **newest finished measurement of that cable** in the runs folder of the project and keeps the file it used in the header of the run. If there is none the run does not start and says to measure the cable first |
| `run` | a run file (`.jsonl`) of a cable measurement |
| `touchstone` | a `.s2p` file (the cable in transmission) or a `.s1p` (the cable with an open or a short at the far end: say which with `termination`) |

`mode` is `complex` (with the phase of the cable) or `magnitude` (the loss alone); without it, `complex` if the cable
has a phase. The maths is in [`ola/deembed.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/deembed.py): the reflection of the antenna is
`S11 measured / T^2`, where `T^2` is what the cable does to a signal that goes to the far end and comes back (the
`S21` of the cable squared, or the `S11` of an open, or minus the `S11` of a short).

* **How to calibrate**: at the end of the **test lead, without the cable**. The cable is not part of the calibration: its
  loss is what the correction takes out. Use the **same cable** that was measured, in the same position (bend it as it was).
* **What you get**: the curves `return_loss_db` and `vswr` are of the device alone, and the measurement as it came stays as
  `return_loss_raw_db` (drawn together with the corrected one), `vswr_raw` and `S11_raw`, so the two can be compared; the
  sweep table has the `*_raw` columns; the summary says `corrected`, `correction_source`, `correction_mode`,
  `cable_loss_one_way_db` and `raw_min_vswr`, `raw_max_vswr`, `raw_best_return_loss_db`.
* **The cable must cover the sweep** (it can be measured wider, not narrower), and be measured with enough points for its
  length (the phase must not turn by more than 140 degrees between two points: the cable data is flagged otherwise).
* **Assumption** (`model: matched`, the default): the cable is **well matched**: its own reflections are not part of the
  correction. For a good cable this is fine; with a poor connector, an adapter or a pad use `model: full` with a `.s2p` or an
  attenuator run of it, which takes its reflections out too. The correction is the same de-embedding as the transmission
  measurements: [Taking a cable, an adapter or a pad out of a measurement (de-embedding)](VNA-Guide#one-port).
* **When it does not fit**: where the corrected reflection would exceed 1 (more than a device can reflect: another cable, a
  calibration at a different place) it is limited just under 1 and the log says how many points, as a warning.

The same idea for a device between **two** ports, with a fixture on port 1, port 2 or both (filter, attenuator), is in [Taking a cable, an adapter or a pad out of a measurement (de-embedding)](VNA-Guide#taking-a-cable-an-adapter-or-a-pad-out-of-a-measurement-de-embedding), with the full model for fixtures that are not matched.

### What the VNA must provide

The two logical calls `set_sweep` and `read_sparameter` (S11 here), described in [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna).
`ola/sim_vna.py` (`SimVna(termination="antenna")`) is a simulated VNA with a resonant antenna on port 1, used by the
tests (`termination="antenna_via_cable"` puts the same antenna at the end of the cable: a test checks that the correction
recovers the VSWR of the antenna alone).

### Not done yet

Tried only with the simulated VNA; no real instrument has been used yet (the measurement speaks the calls of the library's
network analyzer category, [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna), but has not been tried on a LiteVNA). The impedance and the Smith
chart are in the [antenna](#antenna-impedance-ant) measurement.

---

## Filter (`.flt`)

*Source in the repository: [`docs/filter.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/filter.md).*

The frequency response of a filter, measured with a vector network analyzer (VNA): low-pass, high-pass, band-pass or
band-stop. The VNA is calibrated by the user beforehand (at the ends of the test leads); the program does not touch
the calibration, it asks once whether it is done and to connect the filter between port 1 and port 2.

### What it measures

S21, from which, relative to the **peak** of the response (or the highest point of the passband you give) and the
level `edge_db` below it (3 dB by default):

| Filter | What is found |
|---|---|
| low-pass | the **cut-off**: the first frequency above the peak where the gain falls to that level |
| high-pass | the **cut-off**: the last frequency below the peak where the gain rises to it |
| band-pass | the **lower and upper edge** around the peak, the **bandwidth**, the **centre** (geometric mean of the edges) and the **Q** (centre / bandwidth) |
| band-stop (notch) | the **depth** and the frequency of the notch, its edges, the bandwidth and the Q |

For all of them: the **insertion loss** at the peak, the **gain** at chosen frequencies, the **ripple** in the passband
(if you give one), the **group delay**, the **return loss** in the passband (with `also_s11`), and a **verdict** against a
mask. If an edge is not inside the sweep (the response never falls that far) the log says *"could not find the
cut-off: widen the sweep"* and that figure is left out; it is not made up.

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

| Field | Meaning |
|---|---|
| `filter.type` | `lowpass`, `highpass`, `bandpass` or `bandstop` |
| `filter.label` | identifies the filter; it is saved in the run |
| `filter.dut_id`, `filter.version` | optional: the filter as a [DUT](Cables-Devices-and-DUTs#devices-under-test-dut-the-archive) of the archive (`DUT-0001`) and its version (free text); the card of that day is saved in the header of the run |
| `sweep` | `start_hz`, `stop_hz`, `points`, `scale` (`linear` or `log`); optional `if_bandwidth_hz`, `power_dbm` |
| `edge_db` | how far below the peak the edges are (3 by default) |
| `passband` | optional `from_hz` / `to_hz`: where the ripple is measured and the reference level is taken |
| `frequencies_of_interest` | the gain is reported at these frequencies (inside the sweep) |
| `limits` | a **mask on the gain in dB** ([`ola/limits.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/limits.py)). The gain is negative: `min: -4` means *at least -4 dB* (the filter must pass), `max: -20` means *at most -20 dB* (the filter must reject). Constants, lines and bands can be mixed |
| `also_s11` | also read S11 (return loss in the passband) |
| `group_delay_aperture` | the group delay is the slope of the phase over this many points on each side (1 by default); more points smooth the noise of a low-cost VNA and hide narrow details |
| `averages`, `confirm_setup` | sweeps averaged; `false` skips the question |
| `golden` | optional: check the result against a **golden sample** of the project (a good unit of the same kind): `name` and `tolerances` ([Checking against a golden sample](Comparing-Results#as-a-step-of-a-measurement)) |

The sweep decides what can be found: it must include the edges and some of the stop band. For a narrow filter use
enough points (a step much smaller than the bandwidth). The editor (*Edit* in the project window, from the module's
`form.json`) shows every problem at its field and accepts numbers such as `868M` or `2.4 GHz`.

The fields that every VNA measurement has (`z0`, `require_calibration`, `averages`, `confirm_setup`, and the old names that are still read) are described once in [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna), section *Common parameters of the VNA measurements*.

**A VNA that drives port 1 only** (the LiteVNA): `manual_reversal: true` reads `S22` and `S12` by asking you to turn the
device round once; see [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#a-vna-that-measures-in-one-direction-manual-reversal).

### Results

* **Curves** (*Curves* tab): `S21`, shown in dB with the **mask drawn dashed in red**, or as phase or on the Smith
  chart; hidden at first and selectable: `group_delay_ns` and `S11`.
* **Table `points`** (one row): the type and name of the filter, the insertion loss and where the peak is, the
  cut-off or edges, bandwidth, centre, Q, notch depth, ripple, the gain at each frequency of interest, the
  return loss, and the verdict `PASS` / `FAIL` with its margin in dB.
* **Table `sweep`**: a row per frequency with the gain in dB and the phase, for the CSV export; the S-parameters go to
  a Touchstone file from the *Curves* tab.

A filter that fails its mask is a **result**: the run still ends as *finished*, with `FAIL` and a warning in the log.

### Through a cable, an adapter or a pad

What is between the plane of the calibration and the filter is in the result: a cable adds its loss to the insertion loss. With
`correction` the fixtures that were measured are taken out (`port1`, `port2`, each a registry code `asset_id`, a `run` file
or a `touchstone` file; `mode` `complex` or `magnitude`; `model` `matched` or `full`), so the result is of the filter alone and
the raw measurement stays as `S21_raw`. How, and the two models, in [Taking a cable, an adapter or a pad out of a measurement (de-embedding)](VNA-Guide#taking-a-cable-an-adapter-or-a-pad-out-of-a-measurement-de-embedding).

### What the VNA must provide

The two logical calls `set_sweep` and `read_sparameter` ([The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna)). `ola/sim_vna.py`
(`SimVna(filter_type="bandpass", ...)`) is a simulated VNA with a Butterworth filter between the ports, used by the
tests; the figures the module finds are checked against the formulas of that filter.

### Not done yet

Tried only with the simulated VNA. Not measured yet: the roll-off (dB per octave or decade), the shape factor
(60 dB / 3 dB bandwidth) and the group-delay variation as figures of their own (the delay is available as a curve).

---

## RF amplifier (`.amp`)

*Source in the repository: [`docs/amplifier.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/amplifier.md).*

An RF amplifier measured with a vector network analyzer (VNA) with two ports: **gain**, **match**, **isolation**,
**stability** and, optionally, the **compression point**. The VNA is calibrated by the user beforehand, **with the
attenuators that will be in the test**; the program does not touch the calibration, it asks once whether it is done,
how to connect the amplifier, and reminds of the two power limits (below).

### Protect the amplifier and the VNA

A VNA source can overdrive an amplifier, and an amplifier can overdrive a VNA port. The measurement helps:

* `sweep.power_dbm` is the VNA **source power**: keep it low (for example -30 dBm). Without it the VNA keeps whatever
  it had and the editor warns.
* `input_attenuation_db`: an attenuator between the source and the amplifier (as in the calibration). The power that
  reaches the amplifier is lower by that much.
* `max_input_dbm`: the largest power the amplifier input can take. A sweep or a compression test that would go above
  it (**after** the attenuator) is an **error, and nothing is sent to the instrument**.
* **Output**: the amplifier output power is not known in advance; the set-up question reminds the user to check that
  it cannot exceed the maximum input of the VNA (put an attenuator at the output, calibrated in).
* After a compression test the source power is **put back** to `sweep.power_dbm`, also if the test is stopped or
  fails, so the amplifier is not left at a high drive. Without `sweep.power_dbm` there is nothing to go back to (no
  VNA of the library tells the power it had before): the source is left at `compression.start_dbm`, the **lowest power of
  the test**, and the log says so.

### What it gives

From the four S-parameters, read in one sweep (the amplifier is not reciprocal, so `S12` and `S22` are needed):

| Quantity | From | Notes |
|---|---|---|
| **gain** | `S21` in dB | peak gain and where, gain at chosen frequencies, **flatness** (max - min) in the band |
| **band** | the gain curve | the **edges** where the gain is `edge_db` (3) below its peak, and the bandwidth; if an edge is outside the sweep the log says so |
| **input / output return loss** | `S11` / `S22` | the worst value in the band |
| **reverse isolation** | `-S12` in dB | the smallest (worst) value in the band |
| **stability** | all four | the Rollett factor **K**, `|delta|` and the factor **mu** (see below), at every frequency |
| **compression point** | a power sweep | optional, see below |
| **verdict** | `limits` | a mask on the gain in dB |

#### Stability

`mu` is a number per frequency. If it is **above 1 at every frequency**, the amplifier is *unconditionally stable*
(it cannot oscillate with any passive source and load); this is the same as `K > 1` and `|delta| < 1`. The summary says
`unconditionally_stable` yes or no, the smallest `K` and `mu`, and, if not stable, the **frequency bands** where it can
oscillate (also a warning in the log). **It is only checked inside the sweep**: an amplifier can oscillate where you did not
measure; sweep wider than the band you use, down to a few MHz and up to well above it.

#### Compression point

With `compression` the source power is stepped at one frequency and the gain read at every step:

```json
"compression": {"frequency_hz": 868000000, "start_dbm": -40, "stop_dbm": -5, "step_db": 1, "compression_db": 1}
```

The powers are VNA source powers; the **small-signal gain** is the one at the lowest power, and the compression point is where
the gain has fallen `compression_db` (1 by default) below it. Reported: the input and output power there. The input
power is at the amplifier input (the source power minus `input_attenuation_db`). If the gain never falls that far the log
says *"compression not reached: raise stop_dbm"*. Start low enough to be in the linear range: if the gain already
falls at the lowest powers the log says so.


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

`device.label` identifies the amplifier; `passband` (optional) is where the flatness, the worst return loss and the
isolation are taken (the whole sweep by default); `limits` is a mask on the **gain in dB** ([`ola/limits.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/limits.py)),
for example `{"min": 18}`. The editor (*Edit* in the project window, from the module's `form.json`) shows every
problem at its field, including the protection errors.
`golden` (optional) checks the result against a **golden sample** of the project, a good amplifier of the same kind, for
example the gain `S21` in `magnitude_db` within 1 dB ([Checking against a golden sample](Comparing-Results#as-a-step-of-a-measurement)).

The fields that every VNA measurement has (`z0`, `require_calibration`, `averages`, `confirm_setup`, and the old names that are still read) are described once in [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna), section *Common parameters of the VNA measurements*.

**Cables and pads in front of the amplifier.** An attenuator or a cable that was measured (a cable or attenuator run, or a
`.s2p`) can be taken out with `correction.port1` / `correction.port2`, as in the filter; the compression test takes them out
as losses at its frequency. See [Taking a cable, an adapter or a pad out of a measurement (de-embedding)](VNA-Guide#in-the-amplifier-and-the-cable-measurements).

### A VNA that measures in one direction

The stability, the output return loss and the isolation need `S12` and `S22`. A VNA with a source on port 1 only (the
LiteVNA measures `S11` and `S21`) cannot read them directly. Two ways:

* **Leave them out**: set `also_reverse` to `false` (in the editor: untick *Also measure in reverse*). Only `S21` and `S11`
  are then read, and the gain, the band, the flatness and the input return loss are measured as usual; the curves, the table
  and the summary have no stability, output return loss or isolation, and the log says so.
* **Turn the amplifier round**: set `manual_reversal` to `true`. `S11` and `S21` are read, the program asks you to turn the
  amplifier round once (its input on port 2, its output on port 1) and reads `S22` and `S12`; the stability, output match
  and isolation are then measured too. The program asks to put it back before a compression test. See
  [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#a-vna-that-measures-in-one-direction-manual-reversal). It needs `also_reverse` on: with
  `also_reverse` off there is nothing to turn round for, and the editor says so.

With neither, such a VNA cannot run the measurement (the check of the instrument says which parameters it lacks).

### Results

* **Curves** (*Curves* tab): `S21` in dB with the mask drawn dashed in red; hidden at first and selectable: `S11`, `S22`,
  `S12` (their Smith chart and the Touchstone `.s2p` export use them), `stability_mu`, `stability_k`, and, with a
  compression test, `gain_vs_power_db` and `pout_dbm` against the **input power**. Those two share no axis with
  the frequency curves: select them alone.
* **Table `points`** (one row): everything above; **`sweep`**: a row per frequency (gain, return losses, isolation,
  K, mu); **`compression`**: a row per power (input power, gain, output power).

A gain below the mask, or an amplifier that can oscillate, is a **result**: the run ends as *finished*, with
`FAIL` / `unconditionally_stable: no` and a warning in the log.

### What the VNA must provide

The two logical calls `set_sweep` and `read_sparameter`, for all four parameters `S11`, `S21`, `S12`, `S22`
([The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna)). The compression test calls `set_sweep` again for **every power** (a 3-point sweep
around the frequency with that source power) and reads `S21`, so a library entry should make `set_sweep` with `power`
quick. `ola/sim_vna.py` (`SimAmplifier`) is a simulated VNA with an amplifier that compresses (its 1 dB point is known),
used by the tests.

### Not done yet

Tried only with the simulated VNA. Not measured: noise figure (needs a different method), the intermodulation
(IP3, two tones), the harmonics, and the gain at several temperatures; and the compression point is found at one
frequency per run.

---

## Attenuator (`.att`)

*Source in the repository: [`docs/attenuator.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/attenuator.md).*

How much an attenuator attenuates **as a function of frequency**, measured with a vector network analyzer (VNA). The VNA
is calibrated by the user beforehand (thru, at the ends of the test leads); the program does not touch the calibration, it
asks once whether it is done and to connect the attenuator between port 1 and port 2.

The attenuation is `-20 log10 |S21|` and is a **positive** number: a 10 dB attenuator reads 10 (unlike the gain of a
filter, which is negative). It is the measurement for a fixed attenuator, a pad or one setting of a step attenuator.

### What it measures

* the **attenuation** over the sweep: the mean, the lowest and the highest value and where they are, the **flatness**
  (highest minus lowest) and the **slope** (dB per GHz, a straight-line fit);
* the **deviation from the nominal value**: on average and the worst point;
* the attenuation at chosen frequencies;
* the **return loss of both ports** (S11 and S22), the worst value of each: a good attenuator is also a good match;
* a **verdict**: the whole sweep must stay inside `nominal_db` plus or minus `tolerance_db`, or inside the mask you give.

A value outside the tolerance is a **result**: the run still ends as *finished*, with `FAIL` and a warning in the log.

An attenuator that keeps its value is also a handy check of the VNA itself: measure the same one now and then
(*Tools > Compare*) and a change means the calibration has been lost, not the attenuator.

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

| Field | Meaning |
|---|---|
| `attenuator.label` | identifies the attenuator; saved in the run |
| `attenuator.asset_id` | its code in the registry (`ATT-0007`), see [Cables and devices: codes, cards and labels](Cables-Devices-and-DUTs#cables-and-devices-codes-cards-and-labels); the name is filled from the card |
| `attenuator.nominal_db` | the value written on it; the deviation is measured from it |
| `attenuator.tolerance_db` | plus / minus around the nominal value; with it the verdict is made (whole sweep inside). Without it there is **no verdict**: the difference from the nominal value is only reported, however large it is. `0` is a tolerance |
| `attenuator.setting` | which step is set on a step attenuator; free text, written in the result. One setting per measurement |
| `sweep` | `start_hz`, `stop_hz`, `points`, `scale` (`linear` or `log`); optional `if_bandwidth_hz`, `power_dbm` |
| `frequencies_of_interest` | the attenuation is reported at these frequencies (inside the sweep) |
| `limits` | a **mask on the attenuation in dB** ([`ola/limits.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/limits.py)); replaces the check on `nominal_db` and `tolerance_db`: `{"bands": [{"from": 0, "to": 6e9, "min": 9, "max": 11}]}` |
| `also_s11` | also read S11 and S22 (true by default; the old name `also_return_loss` is still read) |
| `averages`, `confirm_setup` | sweeps averaged; `false` skips the question |
| `golden` | optional: check the result against a **golden sample** of the project (a good unit of the same kind): `name` and `tolerances` ([Checking against a golden sample](Comparing-Results#as-a-step-of-a-measurement)) |

For a step attenuator measure each setting you care about as its own run, with the same code: the card of the attenuator
is the same and the results are told apart by `setting`.

The measurement does not limit the source power: an attenuator is not harmed by the power of a VNA. Do not use it at the
power of an amplifier: the maximum power of the attenuator is on its card (`ATT` details) for you to check.

The fields that every VNA measurement has (`z0`, `require_calibration`, `averages`, `confirm_setup`, and the old names that are still read) are described once in [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna), section *Common parameters of the VNA measurements*.

**A VNA that drives port 1 only** (the LiteVNA): `manual_reversal: true` reads `S22` and `S12` by asking you to turn the
device round once; see [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#a-vna-that-measures-in-one-direction-manual-reversal).

### Results

* **Curves**: `attenuation_db`, with the tolerance band or the mask drawn dashed in red; hidden at first: `S21`
  (phase, Smith chart and the Touchstone export use it), `S11` and `S22`.
* **Table `points`** (one row): the name, the nominal value, the mean / lowest / highest attenuation and where, the
  flatness, the slope, the deviations, the attenuation at each frequency of interest, the worst return loss of each
  port, the setting, and the verdict `PASS` / `FAIL` with its margin in dB.
* **Table `sweep`**: a row per frequency with the attenuation, the phase and the two return losses, for the CSV export.

### Through a cable, an adapter or a pad

What is between the plane of the calibration and the attenuator is in the result: a cable adds its loss to the attenuation. With
`correction` the fixtures that were measured are taken out (`port1`, `port2`, each a registry code `asset_id`, a `run` file
or a `touchstone` file; `mode` `complex` or `magnitude`; `model` `matched` or `full`), so the result is of the attenuator alone and
the raw measurement stays as `attenuation_raw_db` and `S21_raw`. How, and the two models, in [Taking a cable, an adapter or a pad out of a measurement (de-embedding)](VNA-Guide#taking-a-cable-an-adapter-or-a-pad-out-of-a-measurement-de-embedding).

### What the VNA must provide

The logical calls `set_sweep` and `read_sparameter` ([The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna)). `ola/sim_vna.py`
(`SimVna(attenuator_db=10, attenuator_slope_db_per_ghz=0.2)`) is a simulated VNA with an attenuator between the ports, used
by the tests.

### Not done yet

Tried only with the simulated VNA. A measurement that **removes** a cable or an attenuator already measured from the
result (de-embedding) is planned and discussed, not built: see `PLAN.md`.

---

## Antenna impedance (`.ant`)

*Source in the repository: [`docs/antenna.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/antenna.md).*

The impedance of an antenna (or of any one-port) against frequency, measured with a vector network analyzer
(VNA), with the **Smith chart** in front. The VNA is calibrated by the user **at the port** the antenna connects to
(a one-port calibration: open, short, load); the program does not touch the calibration, it asks once whether it is
done and to connect the antenna to port 1. It is the companion of [Return loss / VSWR (.rtl)](#return-loss--vswr-rtl): the same S11,
read as an impedance.

### What it gives

* the **impedance** `R + jX` at every frequency (also as the curves `resistance_ohm` and `reactance_ohm`), and the
  S11 on the **Smith chart**, which is the view the window opens with (a point under the mouse reads the
  reflection coefficient, the impedance and the VSWR);
* the **resonances**: a *series resonance* is where the reactance crosses zero going from negative to positive,
  and is where an antenna is matched (the resistance there is its radiation resistance plus losses); a crossing the
  other way is an *anti-resonance*, with a high resistance. The one with the lowest VSWR is reported as the main
  one;
* the **best match** (lowest VSWR) and the impedance there;
* the **usable band**, where the VSWR stays at or under `vswr_max` (2 by default), and its **fractional bandwidth**
  in percent of the centre frequency;
* at each **frequency of interest**: `R`, `X`, `|Z|`, the VSWR, the return loss, and the **series component that
  would cancel the reactance** there: a capacitor if `X` is positive (`C = 1 / (2 pi f X)`), an inductor if it is
  negative (`L = -X / (2 pi f)`). It is a starting point for a matching network, not a design: it cancels the
  reactance but not a resistance different from 50 ohm;
* a **verdict** `PASS` / `FAIL` on the return loss against a limit, if you give one.

### The file

```json antenna.ant
{
  "sweep": {"start_hz": 800000000, "stop_hz": 950000000, "points": 601, "scale": "linear"},
  "device": {"label": "868 MHz whip #2"},
  "z0": 50,
  "vswr_max": 2.0,
  "frequencies_of_interest": [840000000, 868000000, 900000000],
  "limits": {"bands": [{"from": 860000000, "to": 876000000, "min": 10}]},
  "averages": 1,
  "confirm_setup": true
}
```

The fields are those of the return-loss measurement ([Return loss / VSWR (.rtl)](#the-file-1)): `sweep`, `device.label`, `device.dut_id`
and `device.version` (the antenna as a [DUT](Cables-Devices-and-DUTs#devices-under-test-dut-the-archive)),
`z0`, `vswr_max`, `frequencies_of_interest`, `limits` (on the **return loss** in dB, normally a minimum), `averages`,
`confirm_setup`. The editor (*Edit* in the project window) is built from the module's `form.json`.

The fields that every VNA measurement has (`z0`, `require_calibration`, `averages`, `confirm_setup`, and the old names that are still read) are described once in [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna), section *Common parameters of the VNA measurements*.

### Results

* **Curves** (*Curves* tab): `S11` on the Smith chart or in any other view; hidden at first and selectable:
  `resistance_ohm`, `reactance_ohm`, `return_loss_db` (with the limit) and `vswr`. The S11 goes to a Touchstone
  `.s1p` file from the same tab.
* **Table `points`** (one row): the antenna name, the best match, the series resonance (frequency, resistance,
  VSWR), the list of resonances and anti-resonances, the usable bands and the fractional bandwidth, the impedance
  and the cancelling component at each frequency of interest, and the verdict.
* **Table `sweep`**: a row per frequency (`R`, `X`, VSWR, return loss), for the CSV export.

If the antenna does not resonate inside the sweep, the log says so; if the VSWR is above the limit everywhere, it
says that too.

### Matching the antenna: L networks

With `match_frequencies_hz` (for example `[868000000]`) the measurement computes, at each of those frequencies, the
**two-component L networks** that make the measured impedance look like `z0` ([`ola/matching.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/matching.py)):
a series and a shunt element, an inductor or a capacitor each, in one of two shapes:

* *shunt next to the load, series towards the source*: possible when the load is outside the circle `R^2 + X^2 >= z0 R`
  (for example a resistance above `z0`);
* *series next to the load, shunt towards the source*: possible when `R <= z0`.

The summary gives `match_868MHz_count` (how many networks exist, up to four), `match_868MHz_1` and `match_868MHz_2` (the
two of lowest Q, as text from the source to the load: *series 2.99 pF, then shunt (to ground) 31.6 nH next to the load*) and
`match_868MHz_q` (the loaded Q of the first: a lower Q is a wider match); the log lists every network. The values are
**ideal** components to three digits: a real inductor has losses and its own resonance (measure it, or take it
from its datasheet), and the pads of the board add
their own reactance. The return loss measurement offers the same ([Return loss / VSWR (.rtl)](#return-loss--vswr-rtl)).

### Through a cable: the VSWR of the antenna alone

An antenna measured at the end of a cable looks **better matched than it is**: the reflection goes down the cable and
back and the loss of the cable weakens it twice (a cable of 3 dB loses 6 dB on the way, so a return loss of 6 dB looks
like 12 dB, and a VSWR of 3 like 1.6). The correction takes the cable out, using the measurements you already made of it
([Cable characterization (.cbl)](#cable-characterization-cbl)):

```json
"correction": {"cable": {"asset_id": "CBL-0042"}}
```

The antenna can be corrected too: the cable must then be known **with its phase** (measured in transmission, or in reflection with an open or short): a cable known only by its loss is refused, because the impedance needs the phase. Then everything the antenna measurement gives is of the antenna alone, the impedance and the Smith chart included.

The cable is named with **one** of:

| Field | The cable is... |
|---|---|
| `asset_id` | its code in the registry ([Cables and devices: codes, cards and labels](Cables-Devices-and-DUTs#cables-and-devices-codes-cards-and-labels)). The program takes the **newest finished measurement of that cable** in the runs folder of the project and keeps the file it used in the header of the run. If there is none the run does not start and says to measure the cable first |
| `run` | a run file (`.jsonl`) of a cable measurement |
| `touchstone` | a `.s2p` file (the cable in transmission) or a `.s1p` (the cable with an open or a short at the far end: say which with `termination`) |

`mode` is `complex` (with the phase of the cable) or `magnitude` (the loss alone); without it, `complex` if the cable
has a phase. The maths is in [`ola/deembed.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/deembed.py): the reflection of the antenna is
`S11 measured / T^2`, where `T^2` is what the cable does to a signal that goes to the far end and comes back (the
`S21` of the cable squared, or the `S11` of an open, or minus the `S11` of a short).

* **How to calibrate**: at the end of the **test lead, without the cable**. The cable is not part of the calibration: its
  loss is what the correction takes out. Use the **same cable** that was measured, in the same position (bend it as it was).
* **What you get**: the curves `return_loss_db` and `vswr` are of the device alone, and the measurement as it came stays as
  `return_loss_raw_db` (drawn together with the corrected one), `vswr_raw` and `S11_raw`, so the two can be compared; the
  sweep table has the `*_raw` columns; the summary says `corrected`, `correction_source`, `correction_mode`,
  `cable_loss_one_way_db` and `raw_min_vswr`, `raw_max_vswr`, `raw_best_return_loss_db`.
* **The cable must cover the sweep** (it can be measured wider, not narrower), and be measured with enough points for its
  length (the phase must not turn by more than 140 degrees between two points: the cable data is flagged otherwise).
* **Assumption** (`model: matched`, the default): the cable is **well matched**: its own reflections are not part of the
  correction. For a good cable this is fine; with a poor connector, an adapter or a pad use `model: full` with a `.s2p` or an
  attenuator run of it, which takes its reflections out too. The correction is the same de-embedding as the transmission
  measurements: [Taking a cable, an adapter or a pad out of a measurement (de-embedding)](VNA-Guide#one-port).
* **When it does not fit**: where the corrected reflection would exceed 1 (more than a device can reflect: another cable, a
  calibration at a different place) it is limited just under 1 and the log says how many points, as a warning.

### What the VNA must provide

The two logical calls `set_sweep` and `read_sparameter` (S11 here), in [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna).
`SimVna(termination="antenna")` is a simulated VNA with a resonant antenna on port 1, used by the tests.

### Things to know

* The reference plane is where the VNA was calibrated: an antenna measured through a cable that was not part of the
  calibration shows the impedance **at the VNA end** of that cable, rotated on the Smith chart by its length.
* An antenna in a room is measured with the room: keep it away from metal and people while sweeping.

### Not done yet

Tried only with the simulated VNA. Not done: port extension (moving the reference plane by an electrical length),
and a full matching-network design (L-network, stub) from the measured impedance.

---

## Component impedance: inductors, capacitors, resistors (`.cmp`)

*Source in the repository: [`docs/component.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/component.md).*

The impedance of a two-terminal component against frequency, measured with a vector network analyzer (VNA): an inductor
and its winding capacitance, a capacitor with its ESR and lead inductance, a resistor, a ferrite bead or a common-mode
choke. The measurement gives `|Z|`, `R`, `X`, the inductance or the capacitance, the quality factor `Q`, the
**self-resonance**, and checks a nominal value.

### How the component is connected

The VNA measures a reflection or a transmission; how the component sits between its ports decides which impedances are
measured well (`ola/component.py`):

| `method` | Connection | `Z` from | Good for |
|---|---|---|---|
| `reflection` | from the centre of port 1 to ground | `S11`: `Z = z0 (1 + S11) / (1 - S11)` | a few ohm to a few hundred ohm (near 50 ohm) |
| `series` | in series between port 1 and port 2 (series-thru) | `S21`: `Z = 2 z0 (1 - S21) / S21` | **high** impedances: inductors, small capacitors, ferrites and chokes (tens of ohm to tens of kilohm) |
| `shunt` | from a thru line between the ports to ground (shunt-thru) | `S21`: `Z = z0 S21 / (2 (1 - S21))` | **low** impedances: large capacitors and their ESR, milliohm to a few ohm |

The two transmission methods need only `S11` and `S21`: they work with a VNA that measures in one direction (the
LiteVNA). If many points fall outside the range of the chosen method (a reflection close to total, a series transmission
close to zero, a shunt one close to one) the log names the method that suits the component better.

### The file

```json component.cmp
{
  "device": {"label": "L3, 100 nH 0603"},
  "sweep": {"start_hz": 1000000, "stop_hz": 1000000000, "points": 801, "scale": "log"},
  "method": "series",
  "kind": "inductor",
  "nominal": {"value": 1e-7, "tolerance_pct": 5, "frequency_hz": 10000000},
  "frequencies_of_interest": [10000000, 100000000],
  "z0": 50,
  "averages": 1,
  "require_calibration": false,
  "confirm_setup": true
}
```

| Field | Meaning |
|---|---|
| `device.label` | identifies the component (saved with every run) |
| `sweep` | as in every VNA measurement; a **logarithmic** sweep shows a component over decades of frequency |
| `method` | `reflection`, `series` (the default) or `shunt` |
| `kind` | `auto` (found from the reactance below the first resonance), `inductor`, `capacitor` or `resistor` |
| `nominal` | optional: `value` (H, F or ohm; the editor takes `100n`, `4.7p`), `tolerance_pct` (10 by default) and `frequency_hz` where it is checked. It needs a `kind` other than `auto` |
| `frequencies_of_interest` | `|Z|`, `R`, `X`, the value and `Q` are reported there |
| `z0` | the reference impedance of the VNA (50 ohm by default) |
| `golden`, `averages`, `require_calibration`, `confirm_setup` | as in the other VNA measurements ([The network analyzer category: what the measurements ask of a VNA](VNA-Guide#common-parameters-of-the-vna-measurements)) |

### Results

* **Curves**: `z_abs_ohm` (shown first); hidden and selectable: `r_ohm`, `x_ohm`, `l_nh` for an inductor or `c_pf` for a
  capacitor, `q`, and the measured `S11` or `S21` (the Touchstone export uses it).
* **Table `sweep`**: a row per frequency (`R`, `X`, `|Z|`, phase, `Q`, the inductance or the capacitance).
* **Table `points`**: the kind, the lowest and highest `|Z|`, the **self-resonances** (`self_resonance_hz` and
  `self_resonance_kind`: `parallel` for an inductor, where `|Z|` peaks; `series` for a capacitor, where it dips to the ESR),
  the values at the frequencies of interest (`l_h_10MHz`, `c_f_1MHz`, `r_10MHz_ohm`, `q_10MHz`...), and with `nominal`:
  `measured_value`, `deviation_pct` and the `verdict` (`PASS` within the tolerance). A component that is the other kind at
  the frequency of the check (an inductor above its resonance) is `FAIL`.

The value is the **effective** one at each frequency: a capacitor's lead inductance makes it look larger as the frequency
rises, an inductor's winding capacitance does the same to it. Check the nominal value well below the self-resonance.

### How to measure

1. **Calibrate** at the plane where the component connects: open, short and load on port 1 for `reflection`; for `series`
   and `shunt`, also a thru between the two ports (on the test fixture, if there is one).
2. Solder or clamp the component as the method says, with leads as short as possible: every millimetre is inductance in
   series with it.
3. Start the run.

### What the VNA must provide

The calls of the network analyzer category ([The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna)): one S-parameter per run (`S11` or `S21`).
`ola/sim_vna.py` has `SimComponent`, the simulated component of the tests.

### Not done yet

Not tried on a real VNA, only on the simulation. A test fixture with its own length is not taken out yet (calibrate on the
fixture instead). Two-port components (a transformer, a common-mode choke in differential mode) are not covered.

---

## Quartz crystal (`.xtl`)

*Source in the repository: [`docs/crystal.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/crystal.md).*

The **equivalent circuit** of a quartz crystal (or a ceramic resonator) measured with a vector network analyzer (VNA):
its series and parallel resonances, the motional resistance, inductance and capacitance, the capacitance of its electrodes,
its quality factor, the frequency it runs at with the load capacitance of its datasheet, and a check of that frequency in
ppm.

### The model

A crystal is modelled by the **Butterworth-Van Dyke** circuit: a *motional* arm `Rm`, `Lm`, `Cm` in series, with the
capacitance of the electrodes `C0` in parallel. The crystal is put **in series between port 1 and port 2** (series-thru),
and its impedance is `Z = 2 z0 (1 - S21) / S21` ([`ola/crystal.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/crystal.py)):

* `fs`, the **series resonance**: where the reactance crosses zero going up, at the peak of `S21`; `Rm` is the resistance
  there;
* `Lm` from the slope of the reactance at `fs` (`dX / dw = 2 Lm`), `Cm = 1 / (ws^2 Lm)`, `Q = ws Lm / Rm`;
* `fp`, the **parallel resonance**: the reactance falls back through zero, at the dip of `S21`; `C0 = Cm fs / (2 (fp - fs))`;
* with the **load capacitance** `CL` of the datasheet: `fL = fs (1 + Cm / (2 (C0 + CL)))`, the frequency in a
  parallel-resonant oscillator, and the **pulling** `dfL / dCL` in ppm per pF.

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

| Field | Meaning |
|---|---|
| `sweep` | **narrow and linear** around the resonance: a crystal of Q 30000 at 10 MHz is only a few hundred hertz wide. It should cover `fs` and, a few tens of kilohertz above it, `fp`; at least 10 points across the resonance (the editor warns) |
| `nominal_frequency_hz` | optional: the offset in ppm is reported, of `fL` when a load is given, else of `fs` |
| `tolerance_ppm` | optional, with the nominal frequency: the verdict on the offset |
| `load_capacitance_pf` | optional: the load the crystal is specified for |
| `z0`, `golden`, `averages`, `require_calibration`, `confirm_setup` | as in the other VNA measurements ([The network analyzer category: what the measurements ask of a VNA](VNA-Guide#common-parameters-of-the-vna-measurements)) |

### Results

* **Curves**: `s21_db` (the peak is `fs`, the dip `fp`); hidden: `x_ohm`, `r_ohm` and the measured `S21`.
* **Table `points`**: `fs_hz`, `rm_ohm`, `lm_h`, `cm_f`, `q`, and when the parallel resonance is in the sweep `fp_hz` and
  `c0_f`; with a load `fl_hz` and `pulling_ppm_per_pf`; with a nominal frequency `offset_ppm` and the `verdict`. A crystal
  off its frequency is a **result**: the run ends as *finished*, with `FAIL`.

The series resonance found is where the reactance of the whole crystal is zero: `C0` moves it above the resonance of the
motional arm alone by a fraction of a ppm (the tests check this on a simulated crystal of known values).

### How to measure

1. **Calibrate** for the narrow sweep: open, short and load on port 1 and a thru, at the plane where the crystal goes
   (on the test fixture). A low **IF bandwidth** (`if_bandwidth_hz`, 100 Hz or less) keeps the noise down.
2. Keep the source power low (`power_dbm`, -10 dBm or less): a crystal driven too hard changes its frequency.
3. Put the crystal in series between the two ports with short leads, and start the run.

### What the VNA must provide

Only `S21` ([The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna)): it works with a forward-only VNA such as the LiteVNA. `ola/sim_vna.py` has
`SimCrystal`, the simulated crystal of the tests.

### Not done yet

Not tried on a real VNA, only on the simulation. The fixture is not taken out (calibrate on it); the IEC 60444 pi-network
method and the spurious modes of a crystal are not covered.

---

## Cable characterization (`.cbl`)

*Source in the repository: [`docs/cable.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/cable.md).*

The loss of an RF cable against frequency, measured with a vector network analyzer (VNA). The VNA is
calibrated by the user beforehand, at the ends of the test leads, as for any VNA measurement; the program does not
touch the calibration. It asks once, before measuring, whether the VNA is calibrated and how to connect the cable.

### What it measures

| Mode | Connection | Parameter | Loss of the cable |
|---|---|---|---|
| `transmission` (default) | cable between port 1 and port 2 | S21 | `-20 log10 |S21|` |
| `reflection` | one end on port 1, an **open** or **short** on the other end | S11 | `-20 log10 |S11| / 2` (the signal goes to the end and back) |

With `"also_s11": true` in transmission mode the return loss and the VSWR of the cable are reported too.

### Calibration

The VNA is calibrated before the measurement, with the same sweep (same range and points) and at the plane where the cable will be connected.

| Mode | Calibration needed |
|---|---|
| `reflection` | **One port** on port 1: open, short, load. The cable is connected straight to the VNA connector, with no other cable in between; this moves the reference plane to the connector. |
| `transmission` | One port (open, short, load) **and** a **thru**: port 1 connected to port 2 without the cable (a short jumper or adapters with the connectors of the cable under test). The thru gives the 0 dB of S21. |

A one-port calibration corrects S11 only. If the VNA says that S21 is not corrected, the *transmission* measurement does not run and the error explains why: the loss would include the cables, the connectors and the band changes of the VNA and the numbers would be wrong. Make the thru calibration or use the *reflection* mode.

A thru needs two ends that fit the ports: with two male ports, a jumper or a chain of adapters with two female ends. The cable under test cannot be its own thru. Without that accessory use the *reflection* mode, which needs no thru.

Check the calibration before measuring a cable: the thru alone must read about 0 dB loss over the whole band; an open or a short on port 1 must give about 0 dB return loss.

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

| Field | Meaning |
|---|---|
| `mode`, `termination` | `transmission` or `reflection`; for reflection `open` (default) or `short` |
| `sweep` | `start_hz`, `stop_hz`, `points`, `scale` (`linear` or `log`); optional `if_bandwidth_hz`, `power_dbm` |
| `cable.label` | identifies the cable; it is saved in the run, so a result can be tied to its cable |
| `cable.length_m` | gives the loss in dB/m and the velocity factor |
| `frequencies_of_interest` | the loss is reported at these frequencies (read from the curve; they must be inside the sweep) |
| `limits` | pass / fail limit on the loss in dB: a constant, a line, or one limit per band ([`ola/limits.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/limits.py)) |
| `group_delay_aperture` | the delay (and the velocity factor) is the slope of the phase over this many points on each side (1 by default); more points smooth the noise |
| `averages` | number of sweeps averaged (reduces noise) |
| `golden` | optional: check the result against a **golden sample** of the project, a good cable of the same kind: `name` and `tolerances` ([Checking against a golden sample](Comparing-Results#as-a-step-of-a-measurement)) |
| `confirm_setup` | `false` skips the question (for scripts) |

The editor (*Edit* in the project window, built from the module's `form.json`) checks the file while it is filled in: every problem is shown at its field, a number can be typed as `433M` or `2.4 GHz`, and the VNA is chosen from the instruments of the project.

The fields that every VNA measurement has (`z0`, `require_calibration`, `averages`, `confirm_setup`, and the old names that are still read) are described once in [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna), section *Common parameters of the VNA measurements*.

**Adapters in front of the cable.** What is between the calibrated plane and the cable under test (an adapter, a short
cable that was measured) can be taken out with `correction.port1` / `correction.port2` in transmission, `correction.port1`
in reflection. See [Taking a cable, an adapter or a pad out of a measurement (de-embedding)](VNA-Guide#in-the-amplifier-and-the-cable-measurements).

### Results

* **Curves** (*Curves* tab): `loss_db` (positive = loss, with the limit drawn dashed in red), and, hidden at first
  and selectable in the list: `loss_db_per_m`, `group_delay_ns`, `return_loss_db` and the raw `S21` / `S11`
  (what the Smith chart, the phase and the Touchstone export use).
* **Table `points`** (one row, *Results* tab): the cable label, the loss at each frequency of interest (and per
  metre), the worst loss and where it is, the mean delay in ns, the velocity factor, the return loss, and the
  **verdict** `PASS` / `FAIL` with its margin in dB.
* **Table `sweep`**: a row per frequency, for the CSV export (`ola.runs.export_points_csv(run, csv, table="sweep")`).
* The S-parameters go to a Touchstone file (`.s1p` / `.s2p`) from the *Curves* tab.

A cable that fails its limit is a **result**: the run still ends as *finished*, with `FAIL` and a warning in the log.

### What the VNA must provide

The measurement asks for two *logical calls*, the same for every VNA; the instrument library translates them for
the model (this is the contract of the network analyzer category (`network_analyzers_series`), written in full in [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna)):

| Call | Arguments | Gives |
|---|---|---|
| `set_sweep` | `start_frequency`, `stop_frequency`, `points`, `sweep_type` (`linear`/`log`), optional `if_bandwidth`, `power` | nothing |
| `read_sparameter` | `parameter` (`"S11"` or `"S21"`) | `{"frequency": [...], "values": [[re, im], ...]}`, or a plain list of complex numbers (then the frequencies are those of the sweep) |

`ola/sim_vna.py` (`SimVna`) is a simulated VNA with a cable of a given length, loss and velocity factor, used by
the tests and to try the measurement without hardware.

### A limit of every VNA: the frequency step

The delay of the cable is found from how fast the **phase** changes with frequency. If two neighbouring points
are so far apart that the phase turns by more than half a turn between them, the phase wraps and the delay (and
so the velocity factor) cannot be found. The loss is not affected. The largest useful step is `1 / (2 x delay)`:
about **45 MHz for a 1 m cable, 4.5 MHz for 10 m**. The editor shows a warning (*"the step between points is too
large ... use at least N points"*) when the sweep is too coarse for the length of the cable, and if the
measurement is run anyway the delay and velocity factor are left out, with a warning in the log, instead of
showing a wrong number.

### Not done yet

Tried only with the simulated VNA: no real instrument has been used yet. The library now has the network analyzer
category and the LiteVNA, and the measurement speaks its calls ([The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna)), but it has not been
tried on one.

---

## Time domain (`.tdr`): where along a cable a fault is

*Source in the repository: [`docs/tdr.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/tdr.md).*

The reflection of a cable measured with a vector network analyzer (VNA), turned into the **time domain**: every change of
impedance along the line (a damaged spot, a bad connector, a section of another cable, the open or the short at the far end) is a
**peak at a distance** from the plane of the calibration. It is the measurement for finding where a coax is damaged, how long a cable
is, and what its velocity factor is, without cutting it.

### How it works

A reflection of coefficient `rho` at the delay `tau` appears in S11 as `rho * exp(-j 2 pi f tau)`: a ripple of period `1 / tau`. The
inverse Fourier transform of S11 (with a window) turns each ripple back into a peak at its delay, and the distance is

`d = c * vf * t / 2`

(`vf` the velocity factor, the 2 for the way there and back). The maths is in [`ola/tdr.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/tdr.py). For each peak the program
sums the data at its exact delay, so the size, the **sign** and the impedance are measured, not read off the coarse curve:

* a **positive** reflection is a **higher impedance**: an open, a thinner or damaged spot;
* a **negative** one is a **lower impedance**: a short, a crushed spot, a thicker section.

### What the sweep decides

| | Formula | Example |
|---|---|---|
| **Resolution**: the smallest distance between two faults that show as two | `c vf / (2 B)`, `B` the width of the sweep | 1 GHz wide, vf 0.66: **10 cm** |
| **Range**: the distance after which the reflections wrap round | `c vf / (2 df)`, `df` the step between points | 501 points over 1 GHz (2 MHz step): **50 m** |

So: sweep **wide** for a fine resolution and use **enough points** for a long cable (the result gives both numbers). Two faults closer
than the resolution are one peak. A **window** (Hann by default) keeps the sidelobes of a strong reflection from looking like faults and from
hiding a weak one next to it; `rect` has the finest resolution and the most sidelobes (a test shows the sidelobes of no window above
the default threshold).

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

| Field | Meaning |
|---|---|
| `device.label`, `device.asset_id` | the cable, and its code in the registry ([Cables and devices: codes, cards and labels](Cables-Devices-and-DUTs#cables-and-devices-codes-cards-and-labels)) |
| `sweep` | `start_hz`, `stop_hz`, `points`: **linear** (a logarithmic sweep is refused) and at least 16 points |
| `velocity_factor` | above 0 and at most 1: 0.66 for a solid polyethylene coax, 0.82 for a foam one, 0.95 for air. It scales **all** the distances: if it is wrong they are all wrong by the same ratio |
| `z0` | the reference impedance (50 ohm) for the impedance at each reflection |
| `window` | `hann` (the default), `hamming`, `blackman` or `rect` |
| `pad` | zero padding, 1 to 64 (8 by default): the curve is computed at that many times more points; it makes the peaks smooth and the distances exact |
| `min_reflection` | a peak below this coefficient is not counted (0.05 by default) |
| `max_distance_m` | show and look only up to this distance |
| `expected_length_m` | the length, if known: with an open or short far end the **length error** and the **velocity factor that fits** are given. It also tells the **end of the line from a fault** for the verdict |
| `step_response` | also give the step response and the impedance profile (below) |
| `limits` | `max_fault_reflection`: the largest reflection allowed **before the end of the line**. Give `expected_length_m` too (see *The verdict*) |
| `golden` | optional: check the result against a **golden sample** of the project: `name` and `tolerances` ([Checking against a golden sample](Comparing-Results#as-a-step-of-a-measurement)) |

The fields that every VNA measurement has (`z0`, `require_calibration`, `averages`, `confirm_setup`, and the old names that are still read) are described once in [The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna), section *Common parameters of the VNA measurements*.

### How to measure

1. Calibrate the VNA (open / short / load, **one port**) at the plane of the connector the line goes on, over the sweep you will use.
   The distances are measured from that plane.
2. Connect the line. Leave the far end **open**, or put a **short** on it, or connect the device it feeds: the last reflection is that end.
3. The window of the connections ([Connection diagrams (wiring.json)](Wiring-Diagrams#connection-diagrams-wiringjson)) says this before the run.

### What you get

* **Curves**: `impulse`, the reflection `|rho|` against **distance in metres** (the curve opens with it); `S11` (hidden). With
  `step_response`: `step` and `impedance_ohm`, hidden.
* **Table `faults`**: a row for every peak: `distance_m`, `delay_ns`, `reflection`, `phase_deg`, `kind` (higher or lower impedance) and
  `impedance_ohm`.
* **Table `points`** (one row): the number of reflections, the resolution and the range, the first, the last (the end of the line) and the
  strongest reflection with their distances, and with `expected_length_m` the `length_error_m` and the `velocity_factor_estimate`
  (`vf * length / distance of the last reflection`: the velocity factor that would make the line as long as you know it is), and the verdict.

The loss of the cable **weakens the far reflections** (the round trip is twice its loss): a reflection of 1 at the end of a long, lossy
cable reads much less, and the same fault reads smaller the farther it is. If nothing is above `min_reflection` the log says the line is
matched, or the end is too far or too weak (lower the threshold).

### The verdict

`max_fault_reflection` is for the reflections **before the end** of the line: the end is the open, the short or the device, not a fault.

* **With `expected_length_m`** the end is the reflection at that length (within 10 %, or the resolution if it is larger). If there is none
  there, **every reflection is checked**: the far end is matched, the cable is cut before its end, or the `velocity_factor` is wrong.
* **Without it** the last reflection can be the end or a fault. If it is above the limit there is **no verdict** and the log asks for the
  length; a reflection above the limit before the last one is a `FAIL` anyway.

#### Step response and impedance profile

With `step_response` the same data is also shown as the reflection of a **step** of voltage: its level is the reflection coefficient of what
the step has reached, and `impedance_ohm` is the impedance along the line (50 ohm, then the value of each section). It shows a cable **made of
sections** (a 75 ohm piece in a 50 ohm line) better than the peaks, and is worse than the peaks for small faults. It needs a sweep that **starts at
its own step** (`start_hz` a multiple of `(stop - start) / (points - 1)`: for example 2 MHz to 1 GHz in 500 points); the data below the start is the
first point with its phase continued backwards, and DC is the real part. The check says so at the field if the sweep does not fit.

### What the VNA must provide

The calls of the network analyzer category, as for the other VNA measurements ([The network analyzer category: what the measurements ask of a VNA](VNA-Guide#the-network-analyzer-category-what-the-measurements-ask-of-a-vna)): a linear sweep and S11
(`set_frequency_sweep`, `run_sweep`, `read_sparameters`). The sweep is the widest the VNA does for the best resolution. `ola/sim_vna.py`
(`SimVna(length_m=5, termination="open", fault_at_m=2, fault_gamma=0.3)`) is a simulated VNA with a cable that has a fault, used by the
tests: the distances it gives are checked against the cable, with the same result on both sets of calls.

### Not done yet

Tried only with the simulated VNA. Not done: the loss of the cable taken out of the amplitude of the far reflections (the reflection of a fault
far away reads smaller than it is), multiple reflections (echoes of echoes are not separated from faults), and a gating of the response to look
at one reflection only (to find the return loss of one connector in a chain).
