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

## Kofen PoE Ethernet adapter, VXI-11.2 mode

Not tried on real hardware (issue #169). It needs an adapter with the **VXI-11.2** firmware (the default
build; the Prologix build is another model) and a VISA library with VXI-11 (`pip install pyvisa-py` is
enough). Note the firmware release, the VISA library, the instrument models and the network.

1. *Tools > GPIB adapters* > **Add**, model *Kofen PoE Ethernet GPIB (VXI-11.2 mode)*, the IP address
   or name in *Port*, library *Default* or `@py`. **Driver check**: the adapter's `*IDN?` answer and the
   limits line must appear.
2. **Bus > Scan the bus** with two or more instruments: all must appear; the scan must not stop at the
   first empty address. Unplug the network cable and scan: a clear error `[GPIB-001]`.
3. **Console**: `*IDN?` on A, B, A. **Interface Clear**: the instruments go to local.
4. **Several at once**: a project (or a script with `ola.gpib_adapter.open_device`) that opens 2, 4, 5
   and 6 instruments behind the adapter at the same time. Note from how many the connections time out
   and whether the program logged its warning (from the fifth).
5. **Two threads**: query two instruments from two threads in a loop for a minute: no garbled answers
   (the shared lock).
6. An instrument that does not assert EOI (note which): a query must end with a timeout, not hang.
7. **In a project**: pick the instruments with **Pick from the GPIB bus...** and run a measurement
   with two of them; the address in the project is `TCPIP0::<ip>::gpib,<N>::INSTR`.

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
