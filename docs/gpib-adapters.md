# GPIB adapters (*Tools > GPIB adapters*)

A tool to set up the adapters that connect GPIB (IEEE 488) instruments to the computer, check that
their driver works, find the instruments on the bus and use them in a project. It is not tied to one
model: several adapters can be configured together (for example a Keysight 82357B on `GPIB0` and a
Prologix on a serial port), each with its own name.

| Model | Family | Instrument address in the project |
|---|---|---|
| Keysight 82357B, Agilent/Keysight 82357A | VISA board | `GPIB<board>::<address>::INSTR` |
| NI GPIB-USB-HS / GPIB-USB-HS+ | VISA board | `GPIB<board>::<address>::INSTR` |
| Measurement Computing USB-488, any other board the VISA library shows as `GPIBn` | VISA board | `GPIB<board>::<address>::INSTR` |
| Prologix GPIB-USB, AR488 (Arduino) | Prologix-compatible, serial port | `PROLOGIX::<port>::<address>::INSTR` |
| Prologix GPIB-ETHERNET | Prologix-compatible, TCP port 1234 | `PROLOGIX::<ip>::<address>::INSTR` |
| Kofen PoE Ethernet GPIB Adapter, Prologix firmware | Prologix-compatible, TCP port 1234 | `PROLOGIX::<ip>::<address>::INSTR` |
| AR488 on an ESP32 (USB or WiFi) | Prologix-compatible, serial port or TCP port 23 | `PROLOGIX::<port>::<address>::INSTR`, `PROLOGIX::<ip>:23::<address>::INSTR` |

The engine is `ola/gpib_adapter.py` (no Qt, tested without hardware); `ola/prologix.py` is the transport
for the Prologix-compatible adapters; the window is `frontend/ui/GpibAdapterDialog.py`. Adding a model is
one entry in `PROFILES` of `ola/gpib_adapter.py`.

## Installing the driver

**Keysight 82357B / 82357A**

* *Windows*: install the **Keysight IO Libraries Suite**, plug the adapter in and look in **Keysight
  Connection Expert** for its interface (`GPIB0`, `GPIB1`...). With NI-VISA installed as well, enable
  *VISA coexistence* or choose the IVI library in the tool.
* *Linux*: install **linux-gpib**, set `board_type = "agilent_82357a"` in `/etc/gpib.conf` (the same
  driver covers the 82357B), load the firmware (`gpib_config`, or `fxload` with the linux-gpib firmware
  package; until then the adapter shows the USB id `0957:0518` instead of `0957:0718`), then
  `pip install gpib-ctypes` and choose the library **pyvisa-py**.

### A new Keysight 82357B on Linux: the *Linux set-up* tab

On Linux the window has a **Linux set-up** tab (for the adapters driven by linux-gpib). *Check the
steps* shows, one by one, what a new 82357B still needs; *Run set-up (administrator)* does the missing
ones as root through `pkexec` (the system asks for the password), after showing the list of what will
be changed. *Show script* / *Save script...* give the same bash script to read first or to run by hand
with `sudo bash ola-gpib-setup.sh`. The script (`ola/gpib_linux.py`) does only what is missing and can
be run again:

1. **Packages**: compiler, kernel headers, autotools, bison, flex, curl and **fxload**
   (apt, dnf, pacman or zypper; other distributions: by hand).
2. **linux-gpib**: the distribution's `linux-gpib` package if there is one, otherwise the release
   tarball (linux-gpib 4.3.7 from SourceForge): `linux-gpib-kernel` (`make`, `make install`,
   `depmod`; only for kernels older than 6.13, newer kernels have the drivers in
   `drivers/staging/gpib`) and `linux-gpib-user` (`./configure --sysconfdir=/etc`, `make`,
   `make install`, `ldconfig`). The user part installs the udev rules `98-gpib-generic.rules` and
   `99-agilent_82357a.rules` and the firmware loader.
3. **Firmware**: `measat_releaseX1.8.hex` (82357B; 82357A: `82357a_fw.hex`) copied to
   `/usr/local/share/usb/agilent_82357a` (source build) or `/usr/share/usb/agilent_82357a`. It comes
   from the linux-gpib firmware archive; if that cannot be downloaded, put the file in a folder and
   choose it with *Firmware folder...*. At every plug-in udev runs
   `fxload -t fx2 -I measat_releaseX1.8.hex` and the adapter changes from USB `0957:0518` to
   `0957:0718`; then `gpib_config` configures the board.
4. **udev rule**: when linux-gpib's own rules are not there (some packages), the script writes
   `/etc/udev/rules.d/99-ola-agilent-82357.rules` (fxload on `0518`, `gpib_config --minor N` on
   `0718`, `/dev/gpib*` to the `gpib` group).
5. **/etc/gpib.conf**: the `interface` with `minor = <board>` gets `board_type = "agilent_82357a"`;
   the other interfaces and devices are kept and a backup copy (`gpib.conf.ola-backup-<date>`) is
   made first.
6. **Group**: `groupadd -f gpib` and `usermod -aG gpib <you>`.
7. `udevadm control --reload-rules`, `modprobe agilent_82357a`, `gpib_config --minor N`.

Then: **unplug the adapter and plug it in again**, and **log out and back in** (for the new group).
*Install Python bindings* runs `pip install gpib-ctypes` as you (no password), so that the pyvisa-py
library can use the board. The last check, *pyvisa-py sees GPIB0::INTFC*, says that everything works.

Things the script cannot fix, shown as warnings: **Secure Boot** on (`[GPIB-009]`: a module built on the
machine is not signed; sign it with `mokutil` or turn Secure Boot off) and a kernel 6.13 or newer whose
distribution does not build the staging gpib drivers (`CONFIG_GPIB`). After a kernel update a module
built from source must be built again: *Check the steps* shows it and *Run set-up* rebuilds it.

**NI GPIB-USB-HS**: NI-VISA + NI-488.2 on Windows (interface number in NI MAX); on Linux linux-gpib
with `board_type = "ni_usb_b"`.

**Prologix / AR488**: no driver beyond the USB-serial one; on Linux add your user to the `dialout`
group. The GPIB-ETHERNET needs its IP address (Prologix NetFinder).

**AR488 on an ESP32** (firmware of [douardda/AR488-ESP32](https://github.com/douardda/AR488-ESP32) and
its forks, for example the AR488 Rev5 board): choose the model *AR488 ESP32 (USB or WiFi)*.

* *USB*: a native USB serial port (`/dev/ttyACM0`, `COM7`). Never open it at 1200 baud (the adapter
  restarts in firmware-update mode: the program always uses 115200). DTR must be on (it is).
* *WiFi*: the IP address or the mDNS name (`ar488-f1b5ce.local`) of the adapter; the program connects
  to **TCP port 23** (raw TCP, no telnet negotiation) when the address has no port. The adapter takes
  **one client at a time**, and it answers on the console that sent the last line: do not use USB and
  WiFi together. Firmware older than 0.49.16 sends every byte in its own packet and is very slow over
  WiFi: the *Driver check* warns.

## Using the tool

1. **Adapters** (left): *Add*, *Remove*, or *Detect connected adapters* (adds the `GPIBn` boards seen by
   the VISA libraries and the serial ports that look like a Prologix or an AR488).
2. **Adapter** tab: model, board number (VISA) or port / network address (Prologix), VISA library,
   command timeout, scan timeout and range (addresses 0-30), identification commands tried in turn
   (`*IDN?`, and `ID?` for older HP instruments such as the 3478A). *Save* (the configuration is also
   saved when the window closes, if it is valid).
3. **Driver check**: pyvisa / pyserial, the adapter on the USB bus (and its firmware), the VISA
   libraries and whether they see the board, `/dev/gpibN` on Linux, the answer of a Prologix to `++ver`,
   and what to install on this system.
4. **Bus**: *Scan the bus* lists the addresses that answer, with their identification and the address
   to use in the project (*Copy address*). With Keysight or NI VISA the addresses the library reports
   as listeners are tried first. *Interface Clear* resets the bus; *All to local* releases REN
   (VISA adapters only).
5. **Console**: write, query or read at an address, to try a command by hand.

## In a project

In the address editor of an instrument, the connection type **GPIB** shows the configured adapters
and the button **Pick from the GPIB bus...**, which lists the instruments found by the last scan (or
scans now) and fills the address in. The address is built for the chosen adapter (`GPIB1::7::INSTR`,
`PROLOGIX::COM5::7::INSTR`). Measurements open these addresses like any other: `PROLOGIX::...`
addresses go to `ola/prologix.py`, the others to pyvisa.

**Kofen PoE Ethernet GPIB Adapter** ([Kofen/PoE_Ethernet_GPIB_Adapter](https://github.com/Kofen/PoE_Ethernet_GPIB_Adapter)),
firmware built with `-DINTERFACE_PROLOGIX`: choose the model *Kofen PoE Ethernet GPIB (Prologix mode)* and
give its IP address or host name (a serial port is refused: GPIB over USB-C is not available in the
firmware yet). The adapter takes its address by DHCP; the LED is blue while it waits, red on a network
error, slow green when idle, and a fixed address is set in the serial menu over USB. Its `++ver`
answer is the one of the AR488 core it contains (`AR488 GPIB controller, ver. 0.53.39`, firmware 2.5),
so it is handled as an AR488 (see below). Limits to know:

* **One client at a time**, one instrument addressed at a time: close the *GPIB adapters* tool's
  connection before a measurement (the tool does it after every action) and do not run two programs.
  A second connection gets no answer; the *Driver check* says so when the adapter does not answer.
* **127 characters per write**: longer commands are split like on any AR488 (chunks of 100 bytes).
* Firmware older than 2.2 (AR488 core older than 0.53.39) has problems with instruments with weak bus
  pull-ups and with long answers: the *Driver check* warns.
* Serial poll works only on the adapter itself, not on the instruments: use `*STB?`. The firmware has
  no web page in this mode.
* The other build of the same hardware, with VXI-11.2, is a different adapter model (issue #169).

### AR488 firmware

The firmware is recognised from the answer to `++ver` (`AR488 GPIB controller, ver. ...`); an answer
that is not a Prologix original is treated like an AR488. Differences from a Prologix, all handled by
`ola/prologix.py`:

* `++savecfg` is **not** sent. On AR488 it takes no argument and writes the whole configuration to the
  EEPROM / flash (about 100,000 writes of life on an Arduino), and it answers with a line.
  `++eot_enable 0` is sent, and the set-up ends with a second `++ver` to throw away anything the
  adapter answered.
* The adapter holds a line of 128 bytes. A command longer than 100 bytes once escaped is sent in
  chunks with `++eoi 0`, the last one with `++eoi 1`, so the instrument gets one message (10 ms
  between chunks). Prologix originals are not changed.
* Secondary addresses depend on the firmware (the AR488 manual supports them, the ESP32 fork says not
  yet): not checked by the program.

Several instruments behind one Prologix share the adapter link; each connection sends `++addr` again
when the adapter was talking to another instrument. The adapter is set to controller mode, no automatic
read (`++auto 0`), EOI on the last byte and nothing appended (`++eos 3`): the connection sends its own
terminator, escaped. It waits at most 3 s between two characters of an answer (`++read_tmo_ms 3000`).

## Errors

`GPIB-001`...`GPIB-009` (adapter not found, driver missing, firmware not loaded, no instrument answers,
timeout, invalid configuration, operation not supported, Linux set-up failed, Secure Boot): see [`ERROR_CODES.md`](../ERROR_CODES.md).

Tested on real hardware: a Keysight 82357B on **Windows** (bus scan and console), with a Keysight 34970A. Not verified yet: the
measurement in a project, and **Linux** (the tester hit driver problems on his own set-up). The step-by-step
test and what to send back when a test fails are in [`gpib-testing.md`](gpib-testing.md). The unit tests
use a simulated VISA library, a simulated Prologix and a simulated Linux system (the generated script is
checked with `bash -n`).
