# Measurements

Every measurement is a **module** in `ola/modules/`, saved as a file whose extension gives its type. Each can be run with simulated instruments to try it without hardware. None has been run on real hardware yet unless [Software test status](../README.md#software-test-status) says so.

*New measurement* in the project window lists them, with what each one does:

![The window that creates a measurement: its type, what it does, its name](images/new-measurement.png)

The pictures say **how to connect** each one: a click opens its guide, with the variants. The program shows them too, in the tab *Connections* of the window where the measurement is edited and before it starts ([Wiring diagrams](wiring.md)).

## Power

| Measurement | File | What it does | How to connect it |
|---|---|---|---|
| [Efficiency](efficiency.md) | `.eff` | Sweeps parameters of a converter, reads input and output power, computes the efficiency with safe formulas (never `eval`). Can capture oscilloscope waveforms at some steps. | [![Efficiency](../ola/modules/efficiency/efficiency.svg)](efficiency.md) |
| [Efficiency, resistive load](resistive-efficiency.md) | `.rfe` | The same with real power resistors as the load, picked from a [kit](resistor-kits.md). | [![Efficiency, resistive load](../ola/modules/resistive_efficiency/resistive_efficiency.svg)](resistive-efficiency.md) |
| [Line and load regulation](regulation.md) | `.reg` | Output against input voltage and against load current; output resistance in mΩ. | [![Line and load regulation](../ola/modules/regulation/regulation.svg)](regulation.md) |
| [Ripple and noise](ripple.md) | `.rpl` | Peak-to-peak, rms, ripple frequency and harmonics with an oscilloscope; optionally against load current. | [![Ripple and noise](../ola/modules/ripple/ripple.svg)](ripple.md) |
| [Pulse on an electronic load](pulse-load.md) | `.pls` | Current pulses on an electronic load, with the power limits checked before anything is switched on. | [![Pulse on an electronic load](../ola/modules/pulse_load/pulse_load.svg)](pulse-load.md) |
| [Time log](time-log.md) | `.tlg` | One or more values at a fixed interval (temperature, voltage over a night). | The numbered list: it depends on the file |

## RF, with a vector network analyzer

First read [what the measurements ask of a VNA](vna-calls.md) (calibration, and the parameters every VNA measurement shares) and [de-embedding](deembedding.md).

| Measurement | File | What it does | How to connect it |
|---|---|---|---|
| [S-parameters](sparameters.md) | `.spm` | Raw S-parameters as complex curves, Touchstone export. | [![S-parameters](../ola/modules/sparameters/sparameters.svg)](sparameters.md) |
| [Return loss / VSWR](return-loss.md) | `.rtl` | S11: return loss, VSWR, impedance, bandwidth of a match. | [![Return loss / VSWR](../ola/modules/return_loss/return_loss.svg)](return-loss.md) |
| [Filter](filter.md) | `.flt` | Insertion loss, edges, Q, ripple, group delay, pass/fail mask. | [![Filter](../ola/modules/filter/filter.svg)](filter.md) |
| [RF amplifier](amplifier.md) | `.amp` | Gain, match, isolation, stability (K, μ), 1 dB compression point. | [![RF amplifier](../ola/modules/amplifier/amplifier.svg)](amplifier.md) |
| [Attenuator](attenuator.md) | `.att` | Attenuation against frequency, flatness, pass/fail. | [![Attenuator](../ola/modules/attenuator/attenuator.svg)](attenuator.md) |
| [Antenna impedance](antenna.md) | `.ant` | R + jX, Smith chart, resonances, matching network. | [![Antenna impedance](../ola/modules/antenna/antenna.svg)](antenna.md) |
| [Component impedance](component.md) | `.cmp` | Inductors, capacitors and resistors: value, Q, self-resonance. | [![Component impedance](../ola/modules/component/component_series.svg)](component.md) |
| [Quartz crystal](crystal.md) | `.xtl` | The equivalent circuit of a crystal and its resonances. | [![Quartz crystal](../ola/modules/crystal/crystal.svg)](crystal.md) |
| [Cable characterization](cable.md) | `.cbl` | Loss per metre, group delay, velocity factor, pass/fail. | [![Cable characterization](../ola/modules/cable/cable_transmission.svg)](cable.md) |
| [Time domain (TDR)](tdr.md) | `.tdr` | Where along a cable a fault is, length and velocity factor. | [![Time domain (TDR)](../ola/modules/tdr/tdr.svg)](tdr.md) |

## Frequency response, with a generator and an oscilloscope

| Measurement | File | What it does | How to connect it |
|---|---|---|---|
| [Bode plot](bode.md) | `.bod` | Gain and phase against frequency; bandwidth, phase margin, gain margin. | [![Bode plot](../ola/modules/bode/bode.svg)](bode.md) |

## Shared by the measurements

- [Wiring diagrams](wiring.md): how to connect the instruments, shown before every run.
- [Waveforms](waveform-files.md): the oscilloscope captures of a converter measurement.
- [Comparing results](compare.md): runs side by side, and the golden sample check.
- [Cables and devices](assets.md), [devices under test](duts.md): the codes saved with every run.
- [Benchmark mode](benchmark.md): where the time goes during a run.

## Writing your own

Measurements can be added without changing the GUI: see [Writing a measurement module](measurement-modules.md).
