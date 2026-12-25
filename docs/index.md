# Open Lab Automation

**Open Lab Automation (OLA)** is an open-source suite for automated electrical measurements, made for
hobbyists, makers and lab enthusiasts. A PyQt6 window configures the instruments and the projects; the
instruments are driven with **logical calls** (`set_voltage`, `read_scan`, ...) that the
[instrument library](instrument-library.md) translates into the commands of each model, so the software
does not depend on one brand.

> [!NOTE]
> The software is under active development. Most instrument models are *experimental*: they were written
> from the manuals and have not been tried on a real instrument. What still has to be run on real hardware
> is in [Software test status](test-status.md).

## How it works

![The measurement asks for a logical call, the instrument library gives the commands of the model, the connection sends them to the instruments; the readings go to the results file, the tables and the plots](images/how-it-works.svg)

You choose a measurement and press *Start*. The measurement decides what to set and what to read; the library knows how each model says it. The results are written while the run is going, so nothing is lost if it stops.

![The main window, with the measurements of a project and the runs of the selected one](images/main-window.png)

![The window of a run: the efficiency of a converter against the load current](images/run-efficiency.png)

## Start here

| If you want to... | Read |
|---|---|
| install it | [Installation](installation.md) |
| make your first project | [Quick start](quick-start.md) |
| know which measurement to use | [Measurements](measurements.md) |
| measure a converter or a supply | [Efficiency](efficiency.md), [regulation](regulation.md), [ripple](ripple.md) |
| measure with a network analyzer | [What the measurements ask of a VNA](vna-calls.md), [S-parameters](sparameters.md) |
| use the tools (labels, DUTs, golden samples...) | [Tools](tools.md) |
| set up a GPIB adapter or a datalogger | [GPIB adapters](gpib-adapters.md), [datalogger channels](datalogger-channels.md) |
| understand an error code | [Error codes](error-codes.md) |
| fix a connection problem | [Troubleshooting](troubleshooting.md) |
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

installation
quick-start
projects-and-instruments
supported-instruments
GPIB adapters <gpib-adapters>
Datalogger channels <datalogger-channels>
troubleshooting
```

```{toctree}
:caption: Measurements
:hidden:

Overview <measurements>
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

Overview <tools>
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
glossary
api/index
```

```{toctree}
:caption: Developers
:hidden:

developer-guide
The engine <engine>
instrument-calls
measurement-modules
Wiring diagram images <wiring-images>
instrument-library
Continuous integration <CI>
simulated-bench
Testing the GPIB adapters <gpib-testing>
Latency test <latency-test>
Trying the waveforms <waveform-test>
documentation
contributing
```

```{toctree}
:caption: Project
:hidden:

test-status
project-status
roadmap
Design plan <plan>
Proposal: instrument identity <proposals/instrument-identity>
Proposal: shared archive <proposals/shared-archive>
```
