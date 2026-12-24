# Open Lab Automation

**Open Lab Automation (OLA)** is an open-source suite for automated electrical measurements, made for
hobbyists, makers and lab enthusiasts. A PyQt6 window configures the instruments and the projects; the
instruments are driven with **logical calls** (`set_voltage`, `read_scan`, ...) that the
[instrument library](wiki/Instrument-Library.md) translates into the commands of each model, so the software
does not depend on one brand.

> [!NOTE]
> The software is under active development. Most instrument models are *experimental*: they were written
> from the manuals and have not been tried on a real instrument. What still has to be run on real hardware
> is in [Software test status](test-status.md).

## Start here

| If you want to... | Read |
|---|---|
| install it | [Installation](wiki/Installation.md) |
| make your first project | [Quick start](wiki/Quick-Start.md) |
| know which measurement to use | [Measurements](wiki/Measurements.md) |
| measure a converter or a supply | [Efficiency](efficiency.md), [regulation](regulation.md), [ripple](ripple.md) |
| measure with a network analyzer | [What the measurements ask of a VNA](vna-calls.md), [S-parameters](sparameters.md) |
| use the tools (labels, DUTs, golden samples...) | [Tools](wiki/Tools.md) |
| set up a GPIB adapter or a datalogger | [GPIB adapters](gpib-adapters.md), [datalogger channels](datalogger-channels.md) |
| understand an error code | [Error codes](error-codes.md) |
| fix a connection problem | [Troubleshooting](wiki/Troubleshooting.md) |
| add a measurement of your own | [Writing a measurement module](measurement-modules.md) |
| use the engine from a script | [Engine](engine.md), [API reference](api/index.rst) |

## Disclaimer

> [!WARNING]
> This software is provided for hobbyist and non-professional use only, "as is", without any warranty. It
> is not intended for professional, industrial or safety-critical use. Use it at your own risk.

The licence is the GNU General Public License v3.

```{toctree}
:caption: Getting started
:hidden:

wiki/Installation
wiki/Quick-Start
wiki/Projects-and-Instruments
wiki/Supported-Instruments
GPIB adapters <gpib-adapters>
Datalogger channels <datalogger-channels>
wiki/Troubleshooting
```

```{toctree}
:caption: Measurements
:hidden:

Overview <wiki/Measurements>
Connection diagrams <wiring>
Waveform files <waveform-files>
```

```{toctree}
:caption: Power measurements
:hidden:

efficiency
resistive-efficiency
resistor-kits
regulation
ripple
pulse-load
time-log
bode
```

```{toctree}
:caption: RF measurements
:hidden:

What is asked of a VNA <vna-calls>
De-embedding <deembedding>
sparameters
return-loss
filter
amplifier
attenuator
antenna
Component impedance (.cmp) <component>
crystal
cable
Time domain (.tdr) <tdr>
```

```{toctree}
:caption: Tools
:hidden:

Overview <wiki/Tools>
Cables and devices <assets>
Devices under test (DUT) <duts>
Comparing results <compare>
Golden samples <golden>
How a cable ages <trend>
benchmark
```

```{toctree}
:caption: Reference
:hidden:

Error codes <error-codes>
wiki/Glossary
api/index
```

```{toctree}
:caption: Developers
:hidden:

wiki/Developer-Guide
The engine <engine>
instrument-calls
measurement-modules
Wiring diagram images <wiring-images>
wiki/Instrument-Library
Continuous integration <CI>
simulated-bench
Testing the GPIB adapters <gpib-testing>
Latency test <latency-test>
Trying the waveforms <waveform-test>
documentation
wiki/Contributing
```

```{toctree}
:caption: Project
:hidden:

test-status
project-status
wiki/Roadmap
Design plan <plan>
Proposal: instrument identity <proposals/instrument-identity>
Proposal: shared archive <proposals/shared-archive>
```
