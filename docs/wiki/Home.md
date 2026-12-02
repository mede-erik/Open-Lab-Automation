# Open Lab Automation — Wiki

**Open Lab Automation (OLA)** is an open-source suite for automated electrical measurements, made for hobbyists, makers and lab enthusiasts. A PyQt6 window configures the instruments and the projects; the instruments are driven with **logical calls** (`set_voltage`, `read_scan`, ...) that the [instrument library](https://github.com/mede-erik/Instruments_LIB) translates into the commands of each model, so the software does not depend on one brand.

> **Status: under active development, heading for the First Alpha.** Most instrument models are marked *experimental*: they were written from the manuals and have not been tried on a real instrument. The measurements have been tried with simulated instruments; what still has to be run on real hardware is in [Software test status](Software-Test-Status).

> **Got an error?** Every message carries a code such as `[TRN-003]`. Look it up in **[Error codes](Error-Codes)**: the table at the top takes you to the section of its prefix.

## Start here

| If you want to... | Read |
|---|---|
| install it | [Installation](Installation) |
| make your first project | [Quick start](Quick-Start) |
| know which measurement to use | [Measurements](Measurements) |
| measure a converter or a supply | [Power measurements](Power-Measurements) |
| measure with a network analyzer | [RF measurements](RF-Measurements), [VNA guide](VNA-Guide) |
| use the tools (cables and labels, DUTs, golden samples...) | [Tools](Tools) |
| set up a GPIB adapter or a datalogger | [Instrument setup](Instrument-Setup) |
| fix a connection problem | [Troubleshooting](Troubleshooting), [Error codes](Error-Codes) |
| add an instrument or a measurement | [Developer guide](Developer-Guide), [Writing a measurement module](Writing-a-Measurement-Module) |
| run the tests | [Testing and CI](Testing-and-CI) |

The sidebar lists every page. The pages that join several guides start with an *On this page* list, and each section says which file of the repository it comes from: the repository (`README.md`, `docs/`, `ERROR_CODES.md`) stays the reference: when the two disagree, the repository is right.

## Disclaimer

OLA is for hobbyist and non-professional use only. It is provided "as is", without warranty. It is not intended for professional, industrial or safety-critical use.

License: GPL v3.
