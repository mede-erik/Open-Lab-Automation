# Measurements

Every measurement is a **module** in `ola/modules/`, saved as a file whose extension gives its type. Each can be run with simulated instruments to try it without hardware. None has been run on real hardware yet unless [Software test status](../README.md#software-test-status) says so.

*New measurement* in the project window lists them, with what each one does:

![The window that creates a measurement: its type, what it does, its name](images/new-measurement.png)

## Power

| Measurement | File | What it does |
|---|---|---|
| [Efficiency](efficiency.md) | `.eff` | Sweeps parameters of a converter, reads input and output power, computes the efficiency with safe formulas (never `eval`). Can capture oscilloscope waveforms at some steps. |
| [Efficiency, resistive load](resistive-efficiency.md) | `.rfe` | The same with real power resistors as the load, picked from a [kit](resistor-kits.md). |
| [Line and load regulation](regulation.md) | `.reg` | Output against input voltage and against load current; output resistance in mΩ. |
| [Ripple and noise](ripple.md) | `.rpl` | Peak-to-peak, rms, ripple frequency and harmonics with an oscilloscope; optionally against load current. |
| [Pulse on an electronic load](pulse-load.md) | `.pls` | Current pulses on an electronic load, with the power limits checked before anything is switched on. |
| [Time log](time-log.md) | `.tlg` | One or more values at a fixed interval (temperature, voltage over a night). |

## RF, with a vector network analyzer

First read [what the measurements ask of a VNA](vna-calls.md) (calibration, and the parameters every VNA measurement shares) and [de-embedding](deembedding.md).

| Measurement | File | What it does |
|---|---|---|
| [S-parameters](sparameters.md) | `.spm` | Raw S-parameters as complex curves, Touchstone export. |
| [Return loss / VSWR](return-loss.md) | `.rtl` | S11: return loss, VSWR, impedance, bandwidth of a match. |
| [Filter](filter.md) | `.flt` | Insertion loss, edges, Q, ripple, group delay, pass/fail mask. |
| [RF amplifier](amplifier.md) | `.amp` | Gain, match, isolation, stability (K, μ), 1 dB compression point. |
| [Attenuator](attenuator.md) | `.att` | Attenuation against frequency, flatness, pass/fail. |
| [Antenna impedance](antenna.md) | `.ant` | R + jX, Smith chart, resonances, matching network. |
| [Component impedance](component.md) | `.cmp` | Inductors, capacitors and resistors: value, Q, self-resonance. |
| [Quartz crystal](crystal.md) | `.xtl` | The equivalent circuit of a crystal and its resonances. |
| [Cable characterization](cable.md) | `.cbl` | Loss per metre, group delay, velocity factor, pass/fail. |
| [Time domain (TDR)](tdr.md) | `.tdr` | Where along a cable a fault is, length and velocity factor. |

## Frequency response, with a generator and an oscilloscope

| Measurement | File | What it does |
|---|---|---|
| [Bode plot](bode.md) | `.bod` | Gain and phase against frequency; bandwidth, phase margin, gain margin. |

## Shared by the measurements

- [Wiring diagrams](wiring.md): how to connect the instruments, shown before every run.
- [Waveforms](waveform-files.md): the oscilloscope captures of a converter measurement.
- [Comparing results](compare.md): runs side by side, and the golden sample check.
- [Cables and devices](assets.md), [devices under test](duts.md): the codes saved with every run.
- [Benchmark mode](benchmark.md): where the time goes during a run.

## Writing your own

Measurements can be added without changing the GUI: see [Writing a measurement module](measurement-modules.md).
