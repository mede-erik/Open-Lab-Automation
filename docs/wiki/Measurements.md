# Measurements

Every measurement is a **module** in `ola/modules/`, saved as a file whose extension gives its type. Each can be run with simulated instruments to try it without hardware. None has been run on real hardware yet unless [Software test status](Software-Test-Status) says so.

## Power

| Measurement | File | What it does |
|---|---|---|
| [Efficiency](Power-Measurements#efficiency-measurement-eff) | `.eff` | Sweeps parameters of a converter, reads input and output power, computes the efficiency with safe formulas (never `eval`). Can capture oscilloscope waveforms at some steps. |
| [Efficiency, resistive load](Power-Measurements#efficiency-with-a-resistive-load-rfe) | `.rfe` | The same with real power resistors as the load, picked from a [kit](Power-Measurements#kits-of-resistors). |
| [Line and load regulation](Power-Measurements#line-and-load-regulation-reg) | `.reg` | Output against input voltage and against load current; output resistance in mΩ. |
| [Ripple and noise](Power-Measurements#ripple-and-noise-rpl) | `.rpl` | Peak-to-peak, rms, ripple frequency and harmonics with an oscilloscope; optionally against load current. |
| [Pulse on an electronic load](Power-Measurements#pulse-on-an-electronic-load-pls) | `.pls` | Current pulses on an electronic load, with the power limits checked before anything is switched on. |
| [Time log](Power-Measurements#time-log-tlg) | `.tlg` | One or more values at a fixed interval (temperature, voltage over a night). |

## RF, with a vector network analyzer

First read the [VNA guide](VNA-Guide): calibration, the parameters every VNA measurement shares, and de-embedding.

| Measurement | File | What it does |
|---|---|---|
| [S-parameters](RF-Measurements#s-parameters-spm) | `.spm` | Raw S-parameters as complex curves, Touchstone export. |
| [Return loss / VSWR](RF-Measurements#return-loss--vswr-rtl) | `.rtl` | S11: return loss, VSWR, impedance, bandwidth of a match. |
| [Filter](RF-Measurements#filter-flt) | `.flt` | Insertion loss, edges, Q, ripple, group delay, pass/fail mask. |
| [RF amplifier](RF-Measurements#rf-amplifier-amp) | `.amp` | Gain, match, isolation, stability (K, μ), 1 dB compression point. |
| [Attenuator](RF-Measurements#attenuator-att) | `.att` | Attenuation against frequency, flatness, pass/fail. |
| [Antenna impedance](RF-Measurements#antenna-impedance-ant) | `.ant` | R + jX, Smith chart, resonances, matching network. |
| [Component impedance](RF-Measurements#component-impedance-inductors-capacitors-resistors-cmp) | `.cmp` | Inductors, capacitors and resistors: value, Q, self-resonance. |
| [Quartz crystal](RF-Measurements#quartz-crystal-xtl) | `.xtl` | The equivalent circuit of a crystal and its resonances. |
| [Cable characterization](RF-Measurements#cable-characterization-cbl) | `.cbl` | Loss per metre, group delay, velocity factor, pass/fail. |
| [Time domain (TDR)](RF-Measurements#time-domain-tdr-where-along-a-cable-a-fault-is) | `.tdr` | Where along a cable a fault is, length and velocity factor. |

## Frequency response, with a generator and an oscilloscope

| Measurement | File | What it does |
|---|---|---|
| [Bode plot](Bode-Plot) | `.bod` | Gain and phase against frequency; bandwidth, phase margin, gain margin. |

## Shared by the measurements

- [Wiring diagrams](Wiring-Diagrams): how to connect the instruments, shown before every run.
- [Waveforms](Waveforms): the oscilloscope captures of a converter measurement.
- [Comparing results](Comparing-Results): runs side by side, and the golden sample check.
- [Cables, devices and DUTs](Cables-Devices-and-DUTs): the codes saved with every run.
- [Benchmark mode](Testing-and-CI#benchmark-mode): where the time goes during a run.

## Writing your own

Measurements can be added without changing the GUI: see [Writing a measurement module](Writing-a-Measurement-Module).
