# Measuring with a VNA

What every measurement with a vector network analyzer (VNA) has in common: the calibration, the sweep, the messages about them, and
what to do with an analyzer that measures in one direction only.

## Calibrate before you measure

The measurements never touch the calibration: you make it before, and the program asks once whether it is done.

1. **Decide the sweep** of the measurement: start, stop and points. A calibration is valid for **that sweep only**.
2. **Choose the kind**. For a measurement on one port (return loss, antenna, time domain, a cable in reflection): *One port*, with
   the open, the short and the load. For a device between two ports: *Two ports*; if your analyzer measures in one direction only
   (the LiteVNA), *One port* and then *Transmission response*, with a thru.
3. **Connect the standards where the device will be**: at the end of the test leads, not at the connectors of the analyzer. What
   you add after the calibration (an adapter, a longer cable) is measured with the device.
4. Do it on the analyzer, or with *Calibrate VNA...* in the *Measurements* tab, which says which standard to connect and measures it.
5. **Keep the analyzer on**. Many analyzers lose the calibration when they are switched off.

![The window that calibrates a network analyzer](images/calibration.png)

To check a calibration, measure the thru alone: it must read about 0 dB of loss over the whole band.

## If something is not right

| What you see | What to do |
|---|---|
| *was not calibrated in this session of the program*, *was switched off since it was calibrated* | the calibration is lost: make it again. The run goes on, with a warning: its data are not calibrated |
| *The VNA is calibrated for ... but the measurement sweeps ...* | the run stops: the sweep has changed after the calibration. Calibrate again, or put the calibrated sweep in the measurement |
| *S21 not corrected: the calibration applied to the VNA does not cover it* | a one-port calibration corrects S11 only: make a thru calibration too |
| *this VNA sweeps linearly: the logarithmic spacing is not used* | nothing: the points are evenly spaced |

With *Stop if the data are not calibrated* ticked, the measurement stops at the first sweep when the data are not calibrated, instead
of warning.

## Calibration kinds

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

## Common parameters of the VNA measurements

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


## A VNA that measures in one direction: manual reversal

A VNA with a source on port 1 only (the LiteVNA) measures `S11` and `S21`; `S22` and `S12` are the same measurements with
the device turned round. With `manual_reversal: true` (amplifier, attenuator, filter) the measurement reads `S11` and `S21`,
then asks the operator to **turn the device round** (its input on port 2, its output on port 1, with the same cables) and
reads `S11` and `S21` again, which are the `S22` and the `S12` of the device (`ola.vna_common.acquire_reversed`). The question
is translated by the window (`run_q_reverse_device`); the device is left turned round, and the amplifier asks to put it back
(`run_q_forward_device`) before its compression test, which is read in the forward direction.

**Not together with fixtures.** The device is turned round, its cables, adapters and pads (`correction`, see
[`deembedding.md`](deembedding.md)) are not: the readings that become `S22` and `S12` go through them the other way round,
and taking them out as they are would use the wrong fixture whenever the two sides differ. The editor refuses the
combination; calibrate with the fixtures in place instead.

Accuracy: with a one-port calibration on port 1 and a thru, the reverse parameters are as good as the forward ones, but the
match of port 2 (the load match) is corrected in **neither** direction, and the cables must stay as they were. A two-port
VNA with a full two-port calibration is better; for a forward-only VNA this is the only way to the stability of an amplifier.


## What the program does *not* do

* **No calibration in the measurements.** The user calibrates the VNA beforehand (at the ends of the test leads, or at the
  port, or with the guided calibration of the library) and the measurement asks, once, whether it is done. If the instrument
  says its data are **not calibrated** (`calibrated: false`), the log warns. When the calibration applied covers only
  some of the parameters that were read (the LiteVNA: a one-port calibration corrects S11 only, S21 needs a thru
  calibration), the answer names the others in `uncorrected` and the log warns.
* **No display, markers or math on the instrument.** The measurement reads the complex data and does the calculations
  itself ([`ola/rf.py`](../ola/rf.py)).

