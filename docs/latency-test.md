# Latency test of an instrument

How to measure, on your own instrument, how long it takes to answer and how much of that time is the
software. The script is `benchmarks/bench_hardware.py`; it needs no project and no window. What the
report contains in detail is in [`benchmark.md`](benchmark.md).

It runs only **queries**: nothing is set, switched on or calibrated. Two exceptions to know about:
some queries (`read_waveform`, `measure_...`) change the settings they read with, see
[*Queries that change something*](#queries-that-change-something), and a serial instrument is put in
remote mode during the test.

## In four steps

Run everything from the main folder of the repository, with the
[dependencies installed](../README.md) and the instrument library present
(`git submodule update --init`). On Windows the commands are the same; they are on one line so that
they can be pasted in any shell.

1. **Find the model** (its id in the library) and the connections it has:

   ```bash
   python benchmarks/bench_hardware.py --list
   ```

2. **See which queries it has** and the arguments they take (`[optional]`):

   ```bash
   python benchmarks/bench_hardware.py --model OSC_Siglent_SDS824X_HD --list
   ```

3. **Close the other programs** that use the instrument (vendor software, this application), then run
   the test with the address of your connection. Without `--calls` a small set is used: identification,
   error queue, voltage, current and output state, those the model has.

   ```bash
   python benchmarks/bench_hardware.py --model OSC_Siglent_SDS824X_HD --address TCPIP0::192.168.1.222::inst0::INSTR --json before.json
   ```

4. **Change something** (cable, address, transport, software version) and compare:

   ```bash
   python benchmarks/bench_hardware.py --model OSC_Siglent_SDS824X_HD --address TCPIP0::192.168.1.222::inst0::INSTR --json after.json --compare before.json
   ```

## The address

| Connection | Address | Notes |
|---|---|---|
| LAN, VXI-11 | `TCPIP0::192.168.1.222::inst0::INSTR` | The usual one for LXI instruments |
| LAN, raw socket | `TCPIP0::192.168.1.222::5025::SOCKET` | The port is in the manual: often 5025, 5555 on many Rigol |
| USB (USB-TMC) | `USB0::0x1AB1::0x04CE::DS1ZA000000001::INSTR` | Copy yours from the list of resources, below |
| GPIB, VISA adapter | `GPIB0::22::INSTR` | `GPIB0` is the adapter, `22` the address set on the instrument |
| GPIB, Prologix or AR488 on USB | `PROLOGIX::/dev/ttyUSB0::22::INSTR` | On Windows `PROLOGIX::COM5::22::INSTR` |
| GPIB, Prologix on LAN | `PROLOGIX::192.168.1.20::22::INSTR` | |
| Serial, Linux | `ASRL/dev/ttyUSB0::INSTR` | |
| Serial, Windows | `ASRL3::INSTR` | `3` is COM3 |
| Digilent Analog Discovery | `DWF` | `DWF::<serial number>` with more than one |

The resources VISA can see:

```bash
python -c "import pyvisa; print(pyvisa.ResourceManager().list_resources())"
```

LAN instruments often are not in that list and work all the same: use the IP address shown by the
instrument.

## Examples

The models are in the library; replace the address with yours. **Tried** means that the command was
run on the real instrument, the others follow the library and have not been run yet.

### LAN

Siglent SDS824X HD, settings and an 8-bit waveform of 10 000 points of channel 1 (**tried**):

```bash
python benchmarks/bench_hardware.py --model OSC_Siglent_SDS824X_HD --address TCPIP0::192.168.1.222::inst0::INSTR --calls identification_query,query_timebase_scale,query_channel_scale,query_channel_offset,query_trigger_status,query_sample_rate,read_waveform --arg channel_number=1 --arg bits=8 --arg start=0 --arg points=10000 --json sds824.json
```

The same instrument through the raw socket, compared with VXI-11:

```bash
python benchmarks/bench_hardware.py --model OSC_Siglent_SDS824X_HD --address TCPIP0::192.168.1.222::5025::SOCKET --calls identification_query,query_timebase_scale,query_channel_scale --arg channel_number=1 --json sds824_socket.json --compare sds824.json
```

Owon ODP3033 power supply, voltage and current of output 1:

```bash
python benchmarks/bench_hardware.py --model PSU_OWON_ODP3033 --address TCPIP0::192.168.1.50::inst0::INSTR --arg channel_number=1 --json odp3033.json
```

### USB

Rigol DS1104Z Plus oscilloscope (USB-TMC):

```bash
python benchmarks/bench_hardware.py --model OSC_Rigol_DS1104Z_Plus --address USB0::0x1AB1::0x04CE::DS1ZA000000001::INSTR --calls identification_query,query_timebase_scale,query_channel_scale --arg channel_number=1 --json ds1104z.json
```

Analog Discovery 2, through the WaveForms runtime (**tried**). It has no text commands, so there is no
question to send straight to the link (`--raw ""`):

```bash
python benchmarks/bench_hardware.py --model OSC_Digilent_AnalogDiscovery2 --address DWF --calls identification_query,query_channel_scale,query_channel_offset,query_sample_rate,query_trigger_status --arg channel_number=1 --raw "" --json ad2.json
```

### GPIB

The adapter must already work: see [`gpib-adapters.md`](gpib-adapters.md).

Agilent 34401A multimeter. `read_measurement` triggers a reading with the present settings, so it lasts
as long as the conversion; the timeout is longer for that:

```bash
python benchmarks/bench_hardware.py --model MTR_Agilent_34401A --address GPIB0::22::INSTR --calls identification_query,read_measurement --repeat 20 --timeout-ms 15000 --json dmm34401a.json
```

The same through a Prologix adapter:

```bash
python benchmarks/bench_hardware.py --model MTR_Agilent_34401A --address PROLOGIX::/dev/ttyUSB0::22::INSTR --calls identification_query,read_measurement --repeat 20 --timeout-ms 15000 --json dmm34401a_prologix.json --compare dmm34401a.json
```

HP 3478A, older than SCPI: it does not know `*IDN?`, so `--raw ""`:

```bash
python benchmarks/bench_hardware.py --model MTR_HP_3478A --address GPIB0::23::INSTR --calls read_measurement --repeat 20 --timeout-ms 15000 --raw "" --json hp3478a.json
```

### Serial (RS-232)

Before starting: the right cable (many instruments want a **null-modem** one), RS-232 selected on the
instrument, and the same baud rate, parity and flow control on both sides. The script uses the settings
of the library; `--serial NAME=VALUE` changes one (`baud`, `data_bits`, `parity`, `stop_bits`,
`flow_control`). The instrument is put in remote mode first and back in local mode at the end, if the
library has those calls.

Agilent 34970A at the factory settings (57600 baud, 8N, XON/XOFF), channel 1 of slot 100 (**tried**):

```bash
python benchmarks/bench_hardware.py --model DL_Agilent_34970A --address ASRL/dev/ttyUSB0::INSTR --calls identification_query,error_query,query_scpi_version,query_scan_size,query_data_points,query_configuration --arg channels=101 --json dl34970a.json
```

HP E3631A power supply on COM3 of Windows, set to 4800 baud instead of 9600:

```bash
python benchmarks/bench_hardware.py --model PSU_HP_E3631A --address ASRL3::INSTR --serial baud=4800 --arg channel_number=1 --json e3631a.json
```

LiteVNA 67, S11 and S21 over 201 points (**tried**, with 101, 255 and 401 points). It is a virtual serial port over USB (often `/dev/ttyACM0`)
with a binary protocol: the baud rate does not count and no text is sent to it. `--sweep` sets the
sweep; then, as in a measurement, each reading is a new sweep (`run_sweep`, then `read_sparameters`).
The source is on during the test: connect nothing that its power could damage.

```bash
python benchmarks/bench_hardware.py --model VNA_Zenko_LiteVNA67 --address ASRL/dev/ttyACM0::INSTR --calls identification_query,read_sparameters --arg sparameters=S11,S21 --sweep 1e6,6e9,201 --repeat 10 --json litevna_201.json
```

On a real serial port the line itself takes most of the time: about `10 / baud` seconds per character, both
ways. At 57600 baud that is 0.17 ms, so 40 characters of question and answer take 7 ms; at 9600 baud
they take 42 ms. No software can go below that.

## Queries that change something

* `read_waveform` of an oscilloscope sets the channel, the resolution and the points of the *transfer*;
  scales, timebase and trigger stay as they are.
* `measure_...` of a multimeter or datalogger configures the function and the range it measures (a
  datalogger only at the first reading, as in a measurement: the rows are then `read_scan`). On a
  datalogger it also **replaces the scan list and clears the stored readings**.
* `error_query` takes the oldest error out of the queue of the instrument.

A real measurement of the 34970A, if its scan list and its memory are not needed (**tried**):

```bash
python benchmarks/bench_hardware.py --model DL_Agilent_34970A --address ASRL/dev/ttyUSB0::INSTR --calls measure_dc_voltage --arg channels=101 --arg range=10 --arg resolution=DEF --repeat 20 --timeout-ms 15000 --raw "" --json dl34970a_measure.json
```

### Choosing the integration time

`measure_...` puts the integration time of the channel back to the default of the instrument (1 power
line cycle on the 34970A). `--nplc` sets the one you want: the channel is configured once and then read
from the scan list, which is what the program does with a channel that has an integration time in the
project ([`datalogger-channels.md`](datalogger-channels.md)). The row to read is `dut.read_scan`:

```bash
python benchmarks/bench_hardware.py --model DL_Agilent_34970A --address ASRL/dev/ttyUSB0::INSTR --calls measure_dc_voltage --arg channels=101 --arg range=10 --nplc 10 --repeat 20 --timeout-ms 15000 --raw "" --json dl34970a_nplc10.json
```

Measured on a 34970A over RS-232 (10 V range, one channel, 20 readings, 50 Hz mains):

| Reading | Mean time |
|---|---|
| `measure_dc_voltage` with `MEASure?` (configures every time, 1 cycle; how it was before) | 160 ms |
| `measure_dc_voltage` now (configured at the first reading, 1 cycle) | 83 ms |
| `--nplc 0.2` | 45 ms |
| `--nplc 1` | 83 ms |
| `--nplc 10` | 438 ms |

About 43 ms do not depend on the integration time; the rest is about twice the integration time from 1
cycle up, which fits the automatic zero of the instrument (a second conversion at every reading).

The 34970A takes 0.02, 0.2, 1, 2, 10, 20, 100 and 200 cycles. With 100 or 200 cycles use fewer repetitions
(`--repeat 5`) and a longer timeout (`--timeout-ms 30000`). Like `measure_...`, it replaces the scan
list and clears the stored readings, and the channel keeps the configuration afterwards.

`self_test`, `reset`, calibration and clear calls, and those that empty the memory of the readings
(`read_scan`, `remove_readings`), are always refused.

## Reading the result

The first table is the answer. On the Siglent SDS824X HD over LAN:

```text
call                                   n     total  instrument  software    %sw
dut.read_waveform                     50    25.624      25.275     0.349   1.4%
dut.query_channel_scale               50     1.202       1.166     0.036   3.0%
dut.identification_query              50     0.394       0.364     0.029   7.4%

Straight to the link (*IDN?): mean 0.404 ms, median 0.393, p95 0.478, max 0.492
```

* **total**: mean time of the call in ms, as a measurement sees it. **instrument**: the part spent
  sending the command and waiting for the answer, link included. **software**: the rest.
* A high **instrument** is the instrument or the link: try another connection, a shorter integration
  time, fewer points. A high **software** is ours: open an issue with the `.json` file.
* A high **%sw** alone is not a problem when the total is tiny, as with a query the driver answers from
  memory.
* **Straight to the link** is the same question without the program around it: the best the link can do.
* In a comparison look at the **median**: one slow answer moves the mean. Differences of some percent in
  the instrument part are normal from one run to the next.

What was measured so far (medians, 50 repetitions, Python transport; the files are in
`benchmarks/results/`, `_dopo` is after the planner stopped copying the commands at every call):

| Instrument | Short query | Notes |
|---|---|---|
| Siglent SDS824X HD, LAN (VXI-11) | 1.2 ms (`*IDN?` 0.4 ms) | waveform of 10 000 points: 25.5 ms |
| Analog Discovery 2, USB | 0.10 ms (trigger status) | 0.013 ms for what does not touch the device |
| Agilent 34970A, RS-232 at 57600 baud | 8.4 to 25.5 ms (`*IDN?` 16 ms) | DC voltage measurement, 10 V range: 160 ms. Software: 0.06 to 0.14 ms |
| LiteVNA 67, USB | 0.5 ms (identification) | a sweep of 101, 255, 401 points: 0.29, 0.72, 1.13 s, about 2.8 ms per point (0.73, 1.44, 2.15 s before the driver asked only for the records it needs) |

## When it does not work

| What you see | What to check |
|---|---|
| Every call is `skipped` with a timeout | Address, cable, interface selected on the instrument. On serial: null-modem cable, baud rate, flow control |
| `skipped ...: needs --arg NAME=...` | The query has a required argument: add it |
| A call is `skipped` for a missing argument | Some models need `channel_number` although it is optional in general: add `--arg channel_number=1` |
| `skipped ...: the model does not define it` | See the queries of the model with `--list` |
| The raw query is not answered | The instrument does not know `*IDN?`: use `--raw ""` |
| Resource busy, permission denied | Another program has it open. On Linux the user must be in the group of the serial ports (`dialout` or `uucp`) |
| No device found with `DWF` | The WaveForms runtime must be installed and the WaveForms application closed |
| Only the slow calls time out | `--timeout-ms 15000` |

To share a result, send the `--json` file with the model and the kind of connection. It has the times,
the command names, the Python version and the operating system; not the address nor the serial number.
