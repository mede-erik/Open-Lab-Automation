# Testing the GPIB adapters on real hardware

How to check the GPIB adapter tool (*Tools > GPIB adapters*) with a real adapter and a real
instrument, and what to send back when something does not work. The set-up and the Linux procedure
are in [`gpib-adapters.md`](gpib-adapters.md); this page is only the test.

## Status

| Platform | Adapter | Status |
|---|---|---|
| Windows | Keysight 82357B (Keysight IO Libraries) | **Works**: bus scan and console tested with a Keysight 34970A (datalogger). Measurement in a project still to be tested. |
| Linux | Keysight 82357B (linux-gpib) | **Not verified.** The tester hit driver problems on his own Linux set-up, which are not in the program. The steps below are ready for the next attempt. |

Only the results written here are known. Everything else in the tool was tested with the simulated
VISA library, the simulated Prologix and the simulated Linux system of the test suite.

## Before you start

- One GPIB instrument with a known address, powered on, and a GPIB cable.
- Note the **model** of the instrument: the test results are recorded per model.
- Write down the answer to `*IDN?` of the instrument from its front panel or manual, so you can
  check the scan.

## Windows checklist

1. Install **Keysight IO Libraries Suite** and plug the 82357B in.
2. Open **Keysight Connection Expert**. The adapter must be listed as an interface, normally `GPIB0`.
   Note its number.
3. In the program: *Tools > GPIB adapters*, tab **Adapter**. Model *Keysight 82357B USB/GPIB*, board
   number = the one from Connection Expert, library *Default*. Press **Save**.
4. Tab **Driver check** → **Check driver and adapter**. Every line must be ✔ (Keysight VISA in use,
   board found). The USB line may say that USB devices cannot be listed: that is normal without `pyusb`.
5. Tab **Bus** → **Scan the bus**. Each instrument that answers must appear with its address
   (`GPIB0::n::INSTR`) and its identification. Compare the identification with the front panel.
6. Tab **Console**: select the instrument, send `*IDN?` with **Query**. Also check **Interface Clear**
   and **All to local**: the front panel of the instrument must come back to local.
7. **In a project** (not yet tested): open the address editor of an instrument, connection type
   **GPIB**, press **Pick from the GPIB bus...**, choose the instrument, then run a measurement with
   that instrument.

Record: instrument model, which steps passed, and the step that failed (if any).

## Linux checklist (when the set-up works)

Do this only after the set-up has been completed; see the *Linux set-up* section of
[`gpib-adapters.md`](gpib-adapters.md).

1. Unplug the adapter, plug it in again, then check the firmware:
   ```bash
   lsusb | grep 0957          # 0957:0518 = no firmware, 0957:0718 = firmware loaded
   ```
2. Check the device node and the driver:
   ```bash
   ls -l /dev/gpib0           # crw-rw---- root gpib
   dmesg | grep -i -E "gpib|82357"
   cat /etc/gpib.conf         # interface with minor = 0 and board_type = "agilent_82357a"
   uname -r
   ```
3. Log out and back in (membership of the `gpib` group). Then, in the program: tab **Linux set-up** →
   **Check the steps**. Every step must be ✔, except the optional warnings.
4. Independent check, without the program (linux-gpib tools):
   ```bash
   ibtest                     # interactive test of the board, if installed
   ibterm                     # terminal to the instrument, if installed
   ```
   If the instrument answers in `ibterm` but not in the program, the problem is in the program: report it.
5. Then repeat the Windows steps 3–7 with the library **pyvisa-py (@py)**.

## AR488 (Arduino and ESP32)

Nothing here has been tried on a real AR488 yet (issue #167). Use at least **two** instruments on the
bus, and note the instrument models, the board (Uno, Nano, ESP32-S2...) and the firmware line shown
by *Driver check* (`++ver`).

1. *Tools > GPIB adapters* > **Add**, model *AR488 (Arduino...)* or *AR488 ESP32 (USB or WiFi)*, port
   (`/dev/ttyACM0`, `COM7`) or, for an ESP32 on WiFi, its IP / name (port 23 is added).
2. **Driver check**: the version line and the AR488 note must appear. On Uno/Nano/Mega the first
   connection takes about 2 s (the board resets).
3. **Bus > Scan the bus**: every instrument must appear with its identification. Scan again: the
   second scan must not be slower, and nothing must stay in the adapter's output (the next answer
   must not be `Settings saved.` or a version line).
4. **Console**: query `*IDN?` on instrument A, then B, then A again (the adapter switches address).
5. **Memory**: in a terminal on the adapter send `++savecfg` yourself once, change a setting
   (`++eoi 0`), disconnect and reconnect from the program, and check with `++eoi`: the program sets
   it back to 1 but must not have saved it (power-cycle the adapter: the saved value comes back).
6. **Long command**: from the console send a command of more than 100 characters to an instrument
   that accepts long lists (for example `LIST:DATA` or a long comment string) and check the
   instrument received all of it (and not before the last chunk: only one message).
7. **ESP32 only**: WiFi: repeat 3-4 over WiFi; a second program connecting while the first is
   connected must wait (it is not an error of this program); a 9 kB answer (trace) must take under
   a few seconds, not tens of seconds. USB: unplug and plug while the tool is open; the tool must
   report the lost adapter and work again after *Driver check*.
8. **In a project**: pick the instruments with **Pick from the GPIB bus...** and run a measurement
   that uses two of them.

## Kofen PoE Ethernet adapter, Prologix mode

Not tried on real hardware (issue #168). It needs an adapter with the **Prologix** firmware (the
VXI-11 build is another model). Note the firmware release (serial menu over USB, or the version in
*Driver check*), the instrument models and the network (DHCP / fixed address).

1. *Tools > GPIB adapters* > **Add**, model *Kofen PoE Ethernet GPIB (Prologix mode)*, IP address or
   name. **Driver check**: the version line (`AR488 ... ver. 0.53.39`) and the AR488 note appear, no
   old-firmware warning.
2. **Bus > Scan the bus** with two or more instruments: all must appear; run the scan twice (the
   adapter must accept the second connection after the first closed; note how long it needs).
3. **Console**: `*IDN?` on A, B, A.
4. **Long command**: a command of more than 127 characters to an instrument that accepts it: it must
   arrive whole.
5. **Second client**: with the tool connected (console open), connect a second program (`nc <ip> 1234`).
   Note what happens to each: the *Driver check* of the program must explain the single-client limit.
6. Instruments that were off or have weak pull-ups: power one off, scan: the others must still answer.
7. **In a project**: pick the instruments with **Pick from the GPIB bus...** and run a measurement
   with two of them.

## When a test fails: what to send

Open an issue (or send it to the maintainer) with:

- the **instrument model** and the **adapter model** (and its firmware state, `lsusb` line);
- the step that failed, and the **exact message** shown by the program (copy from the tab, including
  the `[GPIB-xxx]` code if there is one);
- on Windows: the screen of **Keysight Connection Expert**;
- on Linux: the output of the commands above (`lsusb`, `ls -l /dev/gpib0`, `dmesg`, `cat /etc/gpib.conf`,
  `uname -r`), and the log of the **Linux set-up** tab.

Timeouts are shown as `TRN-003` (see [`ERROR_CODES.md`](../ERROR_CODES.md)). Keep the instrument model next
to every result, as in the [test status of the README](../README.md#software-test-status).
