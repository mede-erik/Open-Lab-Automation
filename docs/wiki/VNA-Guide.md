What the RF measurements ask of a network analyzer, the parameters they share, the kinds of calibration, and how a cable, an adapter or a pad is taken out of a result (de-embedding).

**On this page:**

- [The network analyzer category: what the measurements ask of a VNA](#the-network-analyzer-category-what-the-measurements-ask-of-a-vna)
- [Taking a cable, an adapter or a pad out of a measurement (de-embedding)](#taking-a-cable-an-adapter-or-a-pad-out-of-a-measurement-de-embedding)

---

## The network analyzer category: what the measurements ask of a VNA

*Source in the repository: [`docs/vna-calls.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/vna-calls.md).*

The RF measurements ([cable](RF-Measurements#cable-characterization-cbl), [return loss](RF-Measurements#return-loss--vswr-rtl), [filter](RF-Measurements#filter-flt), [antenna](RF-Measurements#antenna-impedance-ant),
[amplifier](RF-Measurements#rf-amplifier-amp) and [attenuator](RF-Measurements#attenuator-att)) never talk to a VNA directly. They ask for **logical calls**, the
same for every brand, and the instrument library translates them for the model, as it does for power supplies and
oscilloscopes ([Instrument calls, steps and transports](Engine#instrument-calls-steps-and-transports)). The calls of the category are defined in the library:
`Instruments_LIB/schema/vna.json`, category `network_analyzers_series` (the LiteVNA62, 64 and 67 so far).

The measurements speak **two sets of calls**, and use the first one whenever the instrument has it
(`ola/vna_common.py`, `uses_library_calls`):

| | Calls | Used for |
|---|---|---|
| **The library's category** | `set_frequency_sweep`, `run_sweep`, `read_sparameters`, and the optional `set_if_bandwidth`, `set_source_power`, `set_sweep_type` | every real instrument of the library |
| **The simple calls** | `set_sweep`, `read_sparameter` | the simulated VNA (the default of `SimVna`) and any instrument that has them |

Which one is used does not change what a measurement gives: the same measurement on `SimVna()` and on
`SimVna(library_calls=True)` gives the same numbers (a test checks it for the six measurements).

### Common parameters of the VNA measurements

The VNA measurements (S-parameters, return loss, filter, amplifier, attenuator, antenna, cable, time domain) read and check the
same fields the same way (`ola/vna_common.py`):

| Field | Meaning |
|---|---|
| `sweep` | `start_hz`, `stop_hz`, `points`, `scale` (`linear` or `log`), and, for a model that has them, `if_bandwidth_hz` and `power_dbm` |
| `averages` | sweeps averaged (1 by default) |
| `z0` | the **reference impedance of the VNA**: the impedance its calibration refers to, 50 ohm by default (75 ohm with a 75 ohm calibration). It is used where an impedance is computed from a reflection and it is written in the Touchstone export of the run. It does not convert the measurement to another impedance |
| `require_calibration` | `true` stops the measurement at the first sweep when the VNA says its data are not calibrated or that one of the S-parameters read is not corrected by its calibration; `false` (the default) only warns in the log. A VNA with the simple calls says nothing about its calibration: nothing is checked then |
| `confirm_setup` | ask, before anything is sent, whether the VNA is calibrated and how to connect the device (`true` by default) |
| `group_delay_aperture` | where a group delay is computed (filter, cable): the slope of the phase over this many points on each side, 1 by default |

**Old names.** A few fields had different names in different measurements; the old ones are still read (the new one wins when a
file has both) and the editor writes the new one when it saves a file:

| Old name | New name | Measurement |
|---|---|---|
| `also_return_loss` | `also_s11` | attenuator |
| `gain_edge_db` | `edge_db` | amplifier |
| `start_hz`, `stop_hz`, `points`, `if_bandwidth_hz`, `power_dbm` at the top | the same keys in `sweep` | S-parameters |

### Calibration kinds

The guided calibration (`ola/vna_calibration_flow.py`, the *Calibrate VNA...* window and `scripts/instrument_shell.py`)
speaks the calibration vocabulary of the library, thirteen kinds: one-port (OSL), the reflection normalisations with an
OPEN or a SHORT, the transmission response (one direction or both), the enhanced response (OSL on the source port and a
THRU), two ports (SOLT or TOSM), two ports with an unknown thru (UOSM), TOM, TSM, TRM, TRL and TNA. Each kind is a list of
standards (`KIND_PLAN`): `plan_steps(kind, port, port2)` gives the order in which the operator connects and measures them.
A model offers only the kinds in its `calibration_kinds`; an instrument with a calibration unit also lists `ecal_kinds`,
and then `CalibrationSession(..., ecal=True)` does the whole calibration with one `calibration_ecal` call.

What an analyzer can do depends on its hardware: a forward-only VNA (the LiteVNA, S11 and S21) can never do the two-port
kinds. The kinds, the series that have them and the commands are in `Instruments_LIB/docs/vna-calibration-types.md`.
They were written from the manuals and have not been tried on an instrument.

### A VNA that measures in one direction: manual reversal

A VNA with a source on port 1 only (the LiteVNA) measures `S11` and `S21`; `S22` and `S12` are the same measurements with
the device turned round. With `manual_reversal: true` (amplifier, attenuator, filter) the measurement reads `S11` and `S21`,
then asks the operator to **turn the device round** (its input on port 2, its output on port 1, with the same cables) and
reads `S11` and `S21` again, which are the `S22` and the `S12` of the device (`ola.vna_common.acquire_reversed`). The question
is translated by the window (`run_q_reverse_device`); the device is left turned round, and the amplifier asks to put it back
(`run_q_forward_device`) before its compression test, which is read in the forward direction.

**Not together with fixtures.** The device is turned round, its cables, adapters and pads (`correction`, see
[Taking a cable, an adapter or a pad out of a measurement (de-embedding)](#taking-a-cable-an-adapter-or-a-pad-out-of-a-measurement-de-embedding)) are not: the readings that become `S22` and `S12` go through them the other way round,
and taking them out as they are would use the wrong fixture whenever the two sides differ. The editor refuses the
combination; calibrate with the fixtures in place instead.

Accuracy: with a one-port calibration on port 1 and a thru, the reverse parameters are as good as the forward ones, but the
match of port 2 (the load match) is corrected in **neither** direction, and the cables must stay as they were. A two-port
VNA with a full two-port calibration is better; for a forward-only VNA this is the only way to the stability of an amplifier.

### What the program does *not* do

* **No calibration in the measurements.** The user calibrates the VNA beforehand (at the ends of the test leads, or at the
  port, or with the guided calibration of the library) and the measurement asks, once, whether it is done. If the instrument
  says its data are **not calibrated** (`calibrated: false`), the log warns. When the calibration applied covers only
  some of the parameters that were read (the LiteVNA: a one-port calibration corrects S11 only, S21 needs a thru
  calibration), the answer names the others in `uncorrected` and the log warns.
* **No display, markers or math on the instrument.** The measurement reads the complex data and does the calculations
  itself ([`ola/rf.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/rf.py)).

### The library's calls

| Call | Arguments | What the measurement does |
|---|---|---|
| `set_frequency_sweep` | `start_frequency` (Hz), `stop_frequency` (Hz), `points` | sets the sweep (linear unless `set_sweep_type` says otherwise) |
| `run_sweep` | | starts a sweep, once for every sweep averaged |
| `read_sparameters` | `sparameters`: the list of what is needed, such as `["S11", "S21"]` (the amplifier asks for all four) | gives the frequencies and those S-parameters of that sweep |
| `set_if_bandwidth` (optional) | `value` (Hz) | sent when the file gives `if_bandwidth_hz` |
| `set_source_power` (optional) | `value` (dBm) | sent when the file gives `power_dbm`; the **compression test** of the amplifier steps it |
| `set_sweep_type` (optional) | `sweep_type`: `LINEAR` or `LOG` | sent **after** `set_frequency_sweep` (which always sets a linear sweep) when the instrument has it |

All the parameters come from **one** sweep (faster than one sweep for each). The answer of `read_sparameters`:

```json
{"frequency": [1000000.0, 8000000.0],
 "parameters": {"S11": {"real": [0.012, 0.034], "imaginary": [-0.994, -0.971]}},
 "calibrated": true,
 "uncorrected": []}
```

`uncorrected` is optional (an instrument that does not say is taken as fully corrected): the asked parameters that the
calibration applied to the instrument did not correct.

The measurements work on what comes back: the frequencies actually used are the ones that are plotted. If they are not as many
as the `points` asked, the log warns with the two numbers: an analyzer that does not take the number (its maximum depends on
the model and its options) keeps the one it had. If they do not go from the start to the stop frequency asked, for the same
reason, the measurement **stops** and says the two bands: a limit would be judged on a part of its band only (the panel of the
*Remote control* tab draws the curve and says it). A parameter that was asked and is missing from the answer is an error that
names what the instrument gave. The first draft of the category had a `select_sparameters` call: it **no longer exists**, the
list goes with `read_sparameters`, and an instrument that has only the draft calls is not recognised as speaking the library's
category.

#### What an instrument may not have, and what the measurements do about it

The three optional calls are not on every instrument (the Siglent SNA / SHN and the R&S ZNx / ZVx have the first two; the
LiteVNA has none of them and sweeps linearly). When a measurement file asks for something the instrument cannot do, the
measurement **warns in the log and goes on**, nothing is sent for it:

* `scale: log` without `set_sweep_type`, or with an instrument that has the call but answers that `LOG` is not handled (the LiteVNA): the sweep is linear (the frequencies of the answer are the ones used);
* `if_bandwidth_hz` without `set_if_bandwidth`, `power_dbm` without `set_source_power`: the instrument keeps its own setting.

The one measurement that depends on it is the **compression test of the amplifier**, which steps the source power: with an
instrument that has no `set_source_power` the run is refused **before** the question and before anything is sent ("the compression
test steps the source power of the VNA, and this VNA has no call to set it"). The rest of the amplifier measurement works. At the
end of the test the power is put back to the one of the sweep or, if the file gives none, to the lowest one of the test.

### The simple calls

| Call | Arguments | Gives |
|---|---|---|
| `set_sweep` | `start_frequency`, `stop_frequency`, `points`, optional `sweep_type` (`linear` or `log`), `if_bandwidth`, `power` | |
| `read_sparameter` | `parameter` (`S11`, `S21`, `S12`, `S22`) | `{"frequency": [...], "values": [[re, im], ...]}` (a plain list of complex numbers is accepted too) |

`read_sparameter` returns only when the sweep has finished. The optional arguments of `set_sweep` are only sent when the user
gave them. `ola/sim_vna.py` (`SimVna`) implements these on a simulated cable, filter, attenuator, antenna or amplifier, and the
tests use it: **a measurement that works on `SimVna` must work the same on a real instrument**, whichever calls it has.
`SimVna(library_calls=True)` answers the library's calls instead (and refuses the simple ones, as a real instrument would); `library_extras=False` leaves out the two optional ones, as the LiteVNA does.

### What a library entry for a VNA needs

* A **parser** or a driver for the answer: `read_sparameters` gives a mapping (`frequency`, `parameters`, `calibrated` and, optionally, `uncorrected`) built
  from what the instrument sends. The LiteVNA has a driver ([`ola/drivers/litevna.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/drivers/litevna.py)) with a software
  calibration; for an SCPI analyzer the parser is `vna_sparameters` in [`ola/parsers.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/parsers.py).
* The access of the instrument in the `.inst` file of the project is of type `network_analyzer`.

### Not done yet

Measurements with a real VNA have not been made yet: all the RF measurements were tried on the simulation, and the calls they
send were planned for the LiteVNA62, 64 and 67 of the library (a test does it with the library's real schema). `set_sweep_type`
is in the library's PR Instruments_LIB#5 and not in `main` yet: the measurement already uses it, after `set_frequency_sweep`.

---

## Taking a cable, an adapter or a pad out of a measurement (de-embedding)

*Source in the repository: [`docs/deembedding.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/deembedding.md).*

The VNA is calibrated at the end of its test leads. What is between that plane and the device you measure (a longer
cable, an adapter, a pad) is **in the result**: it adds its loss and delay, and it makes a mismatched device look better
matched. If the cable or the pad has already been measured, the program takes it out, so that the result is of the **device
alone** and its loss is not charged to the device.

Every VNA measurement that can be behind a fixture uses the **same de-embedding** ([`ola/fixtures.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/fixtures.py)),
with the same parameters and the same two models. There are two situations:

| The device is... | Measurement | The fixture is named in | See |
|---|---|---|---|
| behind a cable, an adapter or a pad on **one port** (a reflection: an antenna, an input; a cable measured in reflection) | return loss, antenna, cable in reflection | `correction.port1` (or `correction.cable`, the name used before, still read) | [one port](#one-port) |
| between **two ports**, with a cable / adapter / pad on **port 1, port 2 or both** | filter, attenuator, amplifier, cable in transmission | `correction.port1`, `correction.port2` | [two ports](#the-two-models-and-the-two-modes-two-ports) |

The maths is in [`ola/fixtures.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/fixtures.py) (`deembed_one_port`, `deembed_two_port`); reading a cable
measurement (in transmission, in reflection or by its loss) is in [`ola/deembed.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/deembed.py).

The time domain (TDR) takes nothing out: the distance it gives starts at the plane of the calibration, so a cable in front
of the line is part of the distance.

### How to name a fixture

Each fixture (`cable`, `port1`, `port2`) is named in **one** way:

| Field | The fixture is... |
|---|---|
| `asset_id` | its code in the registry ([Cables and devices: codes, cards and labels](Cables-Devices-and-DUTs#cables-and-devices-codes-cards-and-labels)): the **newest finished measurement** of that code in the runs folder of the project (a cable measurement, or for a two-port measurement an attenuator measurement too). The file used is saved in the header of the run. If there is none, the run does not start and says to measure it first |
| `run` | a run file (`.jsonl`) of a cable or attenuator measurement |
| `touchstone` | a `.s2p` file written **as seen from the VNA**: port 1 at the VNA end, port 2 at the device end, **for both port 1 and port 2** (the one on port 2 is turned round by the program). `reversed: true` for a file written the other way round. (A `.s1p` is for the one-port cable: the far end open or short, `termination`) |

### The two models and the two modes (two ports)

```json
"correction": {"port1": {"asset_id": "CBL-0042"}, "port2": {"asset_id": "ATT-0003"},
               "mode": "complex", "model": "matched"}
```

* **`model: matched`** (the default): what is taken out is assumed **well matched**, so it only attenuates and delays:
  `S21 = S21 measured / (T1 * T2)`, and the reflections are divided by the round trip of their own fixture
  (`S11 / T1^2`, `S22 / T2^2`). It needs only the transmission `T` of each fixture. Right for a cable, and for a pad with a good
  return loss.
* **`model: full`**: the fixtures have **reflections of their own** (an adapter, a pad, a bad connector). The measurement is
  cut in the **transfer matrices**: `T measured = T1 * T device * T2`, so `T device = inv(T1) * T measured * inv(T2)`. It is
  exact for any fixture. It needs **all four S-parameters** measured (the program reads them: `S11 S21 S12 S22`), and fixtures
  **with their reflections**: a `.s2p` file, or the run of an **attenuator measurement** (which has `S11` and `S22`). A cable
  measured only in transmission has no reflections and is refused here (use `matched` for it).
* **`mode: complex`** (the default when the fixtures have a phase): the phase is used too, so the corrected S-parameters
  are complete (the group delay of the device alone, the Smith chart). **`mode: magnitude`**: only the size of the
  transmission is taken out and the measured phase is kept: enough when only the **loss** of the fixture is known (a cable
  measured in reflection, or a run that kept only the loss curve). It can only be used with the `matched` model.

A cable measured in **reflection** (open or short at the far end) has only the size of its transmission (the sign of its
phase is ambiguous), so as a two-port fixture it works in `magnitude` mode.

### One port

```json
"correction": {"port1": {"asset_id": "ATT-0003"}, "mode": "complex", "model": "full"}
```

The reflection of the device behind the fixture is computed from the reflection that is measured (`m`):

* **`model: matched`** (the default): `S11 = m / RT`, with `RT = S21 * S12` of the fixture, the **round trip** through it. A
  cable measured in **reflection** (open or short at the far end) gives `RT` directly, **with its phase** (`S11` of an open,
  `-S11` of a short): it is the best one-port fixture of all, even though its transmission alone has a sign that is not known.
  This is the cable correction the return loss and the antenna measurements had before; it gives the same numbers.
* **`model: full`**: the fixture's own reflections are taken out too: `S11 = (m - e00) / (RT + e11 (m - e00))`, with `e00` its
  `S11` (seen from the VNA) and `e11` its `S22` (seen from the device). Exact for any fixture, but it needs one with its
  reflections: a `.s2p` file or the run of an attenuator measurement; and the phase (`mode: complex`).
* **`mode: magnitude`** divides by the size of `RT` only: enough for the VSWR and the return loss when only the loss of the
  fixture is known; the antenna measurement, which needs the impedance, refuses it.

The fixture may be a cable run (in transmission, in reflection or by its loss), an attenuator run, a `.s1p` (a cable with
its far end `open` or `short`, `termination`) or a `.s2p` (`reversed` for a file written from the device side). An
`asset_id` finds the newest finished **cable or attenuator** measurement of that code.

### Not with the manual reversal

With `manual_reversal` (a VNA that drives port 1 only, [The network analyzer category: what the measurements ask of a VNA](#a-vna-that-measures-in-one-direction-manual-reversal))
the device is turned round but its fixtures stay on the ports, so `S22` and `S12` would be corrected with the wrong
fixture. The editor refuses a `correction` together with `manual_reversal`.

### What you get

* The curves are of the **device alone**: the filter's `S21`, the attenuator's `attenuation_db`, the return losses. The
  measurement as it came stays as `S21_raw` (and `attenuation_raw_db`), drawn together with the corrected one.
* The summary says `corrected`, `correction_model`, `correction_mode`, the loss of the fixture on each port
  (`fixture_loss_port1_db`, `fixture_loss_port2_db`) and what it was before (`raw_insertion_loss_db`,
  `raw_mean_attenuation_db`).
* The window of the connections ([Connection diagrams (wiring.json)](Wiring-Diagrams#connection-diagrams-wiringjson)) draws the fixtures in the diagram and tells how to connect them.

### How to calibrate and measure

* Calibrate at the end of the **test leads, without the fixtures**: they are not part of the calibration, their loss is
  what the correction takes out.
* Use the **same cable / pad that was measured**, in the **same position** (a cable bent differently has a different phase,
  and a pad has a slightly different match).
* Measure the fixture with enough points for its length (the phase must not turn by more than 140 degrees between two
  points: the program warns) and over **at least the frequency range of the measurement**: the fixture data is
  interpolated and must cover the sweep.

### When it does not fit

* Where the corrected **reflection** would exceed 1 it is limited just under 1 and the log says how many points (a warning):
  the fixture does not match this measurement (another cable, a calibration plane that is not where it was).
* Where the corrected **S21 is above 0 dB** the log says so: right for an amplifier, otherwise the fixture data does not
  fit (a filter or a pad cannot have gain).
* The matched model leaves the fixture's own reflection behind: the error is small for a cable and for a good pad; use `full`
  when it is not. The tests check both against exact synthetic networks: the full model recovers the device to
  10^-6 through mismatched fixtures on both ports, the matched one is exact for matched ones.

### In the amplifier and the cable measurements

* **Amplifier**: the fixtures (an attenuator in front of the input, the cables) are taken out of the four S-parameters like
  in the filter; the measurement as it came stays as `S21_raw`. The **compression test**, at one frequency, takes them out as
  **losses**: the one on port 1 lowers the power that reaches the amplifier (the input power reported is at the amplifier),
  both lower the gain that is read (the gain reported is the amplifier's). Putting the attenuator inside the calibration, as
  before, is still a good way and needs no correction.
* **Cable**: in transmission, adapters or short cables between the test leads and the cable under test are taken out of
  `S21` (and of `S11`); in reflection, the adapter on port 1 is taken out of `S11` as a one-port fixture.

### Not done yet

Fixtures measured with their own S-parameters in several steps (a chain of adapters) can
be combined by measuring the chain as one fixture. A fixture's effect on **noise** is not part of this (it is only about
S-parameters).
