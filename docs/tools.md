# Tools

The *Tools* menu of the main window, the windows of the project, and the command-line tools of the repository.

## The *Tools* menu

| Tool | What it is for | Guide |
|---|---|---|
| **Instrument library manager** | Browse the library and add instruments. | [Instrument library](instrument-library.md) |
| **Hex / Dec / Bin converter** | Number base conversion. | — |
| **Compare results** | Overlay saved runs, or show the difference from a reference run. | [Comparing results](compare.md) |
| **Cables and devices** | The registry of components: a code (`CBL-0042`) and a card for each cable, adapter and attenuator, and printable **labels** with a QR code. | [Cables and devices](assets.md) |
| **Devices under test** | The archive of what is tested (antennas, filters, converters), with versions. | [DUT archive](duts.md) |
| **Resistor kits** | The power resistors of a bench, kept once and used by the efficiency measurement with a resistive load. | [Kits of resistors](resistor-kits.md) |
| **GPIB adapters** | Set up adapters, check their driver, scan the bus, IFC / REN, a console. | [GPIB adapters](gpib-adapters.md) |

The former *Pulse Generator* tool is now a measurement: [Pulse on an electronic load](pulse-load.md) (`.pls`).

## In the project window

- **Trend** (in the history of a cable): the loss against the date, with a verdict before the cable is out of use. [Guide](trend.md).
- **Calibrate VNA...**: a guided calibration of a network analyzer, with a calibration kit. [Guide](vna.md#calibrate-before-you-measure).
- **Connections...**: the wiring diagram of the selected measurement. [Guide](wiring.md).

Checking a run against a known-good unit (**golden sample**) is a tab of *Compare results* and a step of every measurement but the time log and the pulse on a load: [guide](golden.md).

## From the terminal

| Command | Purpose |
|---|---|
| `python scripts/instrument_shell.py [--sim]` | Interactive shell: run any logical call, read back values, transfer waveforms, check the RS-232 settings. |
| `python scripts/dry_run_call.py --model MODEL --call NAME --arg k=v` | Print the commands a call would send. Works without hardware. |
| `python scripts/dry_run_call.py --model MODEL --was project.was` | Print the commands of an oscilloscope settings file. |
| `python scripts/golden_check.py` | Check a run against a golden sample; the exit code gives the verdict. |
| `python scripts/cable_trend.py` | Cable ageing from the saved runs. |
| `python scripts/make_demo_project.py DIR` | Make a demo project with a finished simulated run. |
| `python benchmarks/bench_hardware.py` | Hardware benchmark on a lab instrument ([benchmark mode](benchmark.md)). |
| `python scripts/check_translations.py` | Check that all five languages have the same keys. |
| `python scripts/add_copyright_headers.py [--check] [FILE...]` | Add (or check) the copyright header of source files. |
| `python -m frontend.ui.CompareDialog run1.jsonl run2.jsonl` | Compare two runs in the window. |
| `python -m frontend.ui.AssetsDialog [runs folder]` | Open the registry of cables and devices. |
