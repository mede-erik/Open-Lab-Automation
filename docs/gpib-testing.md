# Testing a GPIB adapter on real hardware

The GPIB tool ([`gpib-adapters.md`](gpib-adapters.md)) is tested only with stand-ins: a simulated VISA
library, a simulated Prologix and a simulated Linux system. This guide is the checklist to run with a
real adapter and a real instrument. A box of the *Software test status* list of the README is checked
only after a run of this guide, with the adapter and the instrument model written next to it.

What you need: the adapter, one GPIB instrument that answers `*IDN?` (or `ID?` for older HP ones) and a
GPIB cable. Note the adapter model, the instrument model and address, the operating system and the
versions of the driver (Keysight IO Libraries, NI-VISA or linux-gpib), `pyvisa` and `pyvisa-py`.

Each step says what to do and what you should see. If it fails, the error code of the window
(`GPIB-001`...`GPIB-009`, see [`ERROR_CODES.md`](../ERROR_CODES.md)) goes in the report together
with the log.

## Keysight 82357B on Windows

1. Install the **Keysight IO Libraries Suite**, plug the adapter in. In **Keysight Connection Expert** the
   adapter appears as an interface (`GPIB0`). *Expected*: the interface is listed and *Verify* passes.
2. Start the program, *Tools > GPIB adapters*, *Detect connected adapters*. *Expected*: `GPIB0` is added as a
   Keysight 82357B with the VISA library of Keysight (with NI-VISA also installed, check *VISA
   coexistence*, or choose the IVI library).
3. **Driver check** tab. *Expected*: pyvisa found, the VISA library sees the board, no warnings.
4. **Bus** tab, *Scan the bus*. *Expected*: the instrument is listed with its address and identification
   (`GPIB0::<address>::INSTR`).
5. **Console**: query `*IDN?` at the address. *Expected*: the identification string, in less than the
   command timeout.
6. *Interface Clear*, then *All to local* (the instrument leaves remote mode). *Expected*: no error; the
   instrument front panel works again.
7. In a project: *Pick from the GPIB bus...* in the address editor of an instrument, fill in the address,
   connect and run one call (for example `read_voltage`). *Expected*: the value of the instrument.
8. Unplug the adapter and plug it in again, scan again. *Expected*: the same result without restarting the
   program; with the adapter unplugged the window says `GPIB-001` (not found), not a crash.

## Keysight 82357B on Linux

1. Plug the adapter in. Before the firmware is loaded it shows the USB id `0957:0518` (`lsusb`).
2. *Tools > GPIB adapters*, tab **Linux set-up**, *Check the steps*. *Expected*: a list of what is missing
   on this system (packages, linux-gpib, firmware, udev rule, `/etc/gpib.conf`, group).
3. *Show script* and read it. *Run set-up (administrator)* (or `sudo bash ola-gpib-setup.sh`). *Expected*:
   every step ends well; a second run changes nothing (the script can be run again).
4. **Unplug the adapter and plug it in again** and log out and in (new group). *Expected*: `lsusb` shows
   `0957:0718` (firmware loaded), `/dev/gpib0` exists and belongs to the group `gpib`.
5. *Install Python bindings* (`gpib-ctypes`) and choose the VISA library **pyvisa-py**. *Expected*:
   *pyvisa-py sees GPIB0::INTFC* in the driver check.
6. Run the steps 4 to 8 of the Windows list above (scan, `*IDN?`, Interface Clear, project, reconnect).
7. After a **kernel update**: *Check the steps* shows what has to be built again (a module built from
   source); *Run set-up* rebuilds it. Test it once when a new kernel comes.

### The firmware

The script downloads the firmware (`measat_releaseX1.8.hex` for the 82357B, `82357a_fw.hex` for the
82357A) from the linux-gpib archive on `linux-gpib.sourceforge.io`. Check that the download works from a
normal connection. If the site cannot be reached (offline machine, a proxy), put the file in a folder
and choose it with *Firmware folder...*: the script then copies it to
`/usr/local/share/usb/agilent_82357a` (or `/usr/share/usb/agilent_82357a`). Test both ways once.

Things the set-up cannot fix, shown as warnings (test that the message is clear, if you meet them):
Secure Boot on (`GPIB-009`) and a kernel 6.13 or newer without the staging gpib drivers.

## Prologix and AR488 (serial or Ethernet)

1. USB: no driver beyond the USB-serial one; on Linux the user is in the group `dialout`. Add the adapter
   (*Detect connected adapters* finds the serial port) or choose the port by hand. *Driver check*:
   the answer to `++ver`.
2. Scan the bus and query `*IDN?` as above. With **two instruments** behind the same adapter, query both in turn:
   each connection sends `++addr` again when the adapter was talking to the other.
3. Ethernet (GPIB-ETHERNET): the IP address (Prologix NetFinder) and port 1234.

## NI GPIB-USB-HS

NI-VISA + NI-488.2 on Windows (the interface number is in NI MAX); on Linux linux-gpib with
`board_type = "ni_usb_b"`. Run the steps 2 to 8 of the Windows list.

## The report

Write down, for each list, which steps passed, the exact text of what failed and the version of the
driver. The result goes in the issue of the hardware test (the GPIB one) and, for each step that passed on
the real adapter, in the *Software test status* of the README (the box is checked with the adapter and
the instrument model written next to it).
