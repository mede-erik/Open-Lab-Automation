# Supported instruments

The instruments are described in the [instrument library](instrument-library.md). The table lists its series (December 2026); the README of the library has the list of the models and says which ones have been tested.

| Category | Series |
|---|---|
| Power supplies | OWON ODP, Keysight E36300, TDK-Lambda GEN, Rohde & Schwarz HMP, HP E3631A, HP 6030 (6034A) |
| Electronic loads | Chroma 6330A, Keysight EL4900, Siglent SDL1000X-E |
| Oscilloscopes | Tektronix 5 Series MSO, Rigol DS1000Z / MSO1000Z, DHO800 / DHO900 and MSO5000, Siglent SDS HD, GW Instek GDS-1000B, Digilent Analog Discovery 2 (driver) |
| Dataloggers | Agilent 34970A, Keysight 34972A, Keysight DAQ970A / DAQ973A |
| Switch units | Agilent 3499A |
| Function generators | Rigol DG1022 / DG1022A and DG1000Z, Agilent 33120A, Digilent Analog Discovery 2 (driver) |
| Multimeters | HP 3478A, Agilent 34401A |
| Network analyzers | Zenko LiteVNA (driver), Siglent SNA, Rohde & Schwarz ZNB / ZNL / ZNLE, ZVA / ZVB / ZVT / ZVL |
| Logic analyzers | WeAct Logic Analyzer V2 (driver), Digilent Analog Discovery 2 digital inputs (driver) |
| RF signal generators | Keysight EXG and MXG |
| Spectrum analyzers | Rigol DSA800 and RSA3000, Siglent SSA3000X Plus |

No measurement uses the last three categories yet. The RF signal generators have a panel in the *Remote control of instruments* tab.

## What "tested" means

A model is **experimental** until its commands have been run on a real instrument. The library's README says exactly which models are not experimental and how each was tested; the rule for changing the flag is in its `TESTING.md`. The README of the application says which instruments the software itself was tried with: the Agilent 34970A over RS-232 and the Siglent SDS824X HD over LAN (readings, settings, 8- and 16-bit waveforms, whole-memory transfers, `.was` files).

On the WeAct Logic Analyzer V2 an input threshold below 1.2 V is not reliable: on the real instrument the input still switches at 1.1 to 1.2 V.

The Analog Discovery 2 needs the Digilent WaveForms runtime. Reports of tests on other instruments are welcome: see [Contributing](contributing.md).

## Adapters

- GPIB: Keysight 82357A / 82357B, NI GPIB-USB-HS, Measurement Computing USB-488, any VISA `GPIB<n>` board, Prologix GPIB-USB / GPIB-ETHERNET, AR488. See [GPIB adapters](gpib-adapters.md). Only the Keysight 82357B has been tried, on Windows (bus scan and console).
- LiteVNA: a serial-port VNA with its own binary protocol (driver in `ola/drivers/litevna.py`).
