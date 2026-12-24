# Datalogger channels: range, integration time, zero, input impedance

A channel of a datalogger (an entry of the `.inst` file, edited in the datalogger configuration
dialog) can carry four settings besides its function. Each is left out of the file when it is the
default, so a file that does not use them is unchanged.

| Setting | `.inst` key | Values | What it does |
|---|---|---|---|
| Range | `range` | `"AUTO"` (default) or a number in the units of the function | Fixed range per channel, or auto range. For a temperature channel the cell holds the probe and the sensor instead (below). |
| Integration time | `nplc` | power line cycles, e.g. `20`, `100` | More cycles: less noise, slower reading. Left out: the instrument default. |
| Zero | `zero` | `true` | Offset zero with the inputs shorted (see below). Not for temperature. |
| Input impedance | `impedance` | `"auto"` or `"10M"` | Automatic (above 10 GOhm on the low DC ranges) or fixed 10 MOhm. DC voltage only. |

The editor offers only what the model of the instrument lists in the library: a model without the
calls has that cell disabled. A model that lacks the calls a saved setting needs is **refused with a
sentence when the measurement starts**; it is never read silently without the setting.

## Reading

`ola/channel_setup.py` turns the settings into the logical calls (`configure_*`, `set_*_nplc`,
`input_impedance_auto`) and wraps the datalogger handle. The wrapped handle reads a configured
channel from the scan list (`select_channels` + `read_scan`) instead of `measure_*`: on the Keysight
34970A/34972A `CONFigure` and `MEASure?` put the integration time, the impedance and the offset
back to their defaults, so a measurement module that calls `measure_dc_voltage` would lose the
settings. Modules do not need to know.

A channel **without settings** is read in the same way, on every datalogger with a scan list
(34970A, 34972A, DAQ970A, DAQ973A): the first `measure_*` of a channel sends the `configure_*` with
the same arguments, the next ones only read. `MEASure?` configures the channel at every reading: on a
34970A over RS-232 a DC voltage took 160 ms with it and 83 ms from a channel already configured, with
the same integration time of 1 cycle. The integration time stays the instrument's default.

* It applies to DC and AC voltage and current, resistance (2 and 4 wires), frequency, period and
  temperature. The totalizer, the digital inputs and a reading of several channels in one call keep
  `measure_*`.
* The channel is configured again when the arguments change, after any call that is not a query, after
  a failed reading, and when another measurement has used the same datalogger in the meantime. The scan
  list and the reading are sent with the instrument held, so two measurements in parallel cannot take
  each other's channel.
* Two channels read in turn need the scan list each time (one more command). To read many channels, one
  scan (the *time log* measurement) is faster.

## Zero with shorted inputs

Before the measurement starts (`Runner`, before `setup`), for every channel with `zero` set, one by
one:

1. the program asks to connect the two terminals of the channel together (choices *continue*,
   *skip the zero*, *abort*);
2. it stores the reading as the offset (`null_offset`), waits for it to settle and enables the
   scaling (`set_scale_state`);
3. it asks to connect the terminals back in place.

This is useful for a shunt of a few milliohms, where the offset of the wiring and the thermal
voltages are a large part of the reading. The zero is not available in the *Remote control* tab,
only in measurements.

## Limits

* Only dataloggers whose library entry has the calls (Keysight 34970A / 34972A, DAQ970A / DAQ973A).
* Multimeters (no scan list) and the old datalogger dialog are not covered.
* Tested on a simulated 34970A (`ola/sim_datalogger.py`). On a real one (RS-232) only the integration
  time and the fixed range of a DC voltage channel, from the latency script
  ([`latency-test.md`](latency-test.md)) and not from a project.

## Temperature

A channel with `meas_type` `TEMP` needs two more keys, both with the values the library lists for the
model (`configure_temperature`):

| Key | Values | Note |
|---|---|---|
| `probe_type` | `TCouple` (thermocouple), `RTD` (2-wire), `FRTD` (4-wire), `THERmistor` | `FTHermistor` on the DAQ970A/973A |
| `sensor_type` | a thermocouple letter (`B`, `E`, `J`, `K`, `N`, `R`, `S`, `T`); an RTD alpha (`85` = 0.00385, `91` = 0.00391; the nominal resistance, 100 or 1000 Ω, is set by a separate command, see below); a thermistor resistance at 25 °C (`2252`, `5000`, `10000`) | the list depends on the probe; the library may restrict it |

The integration time of a temperature channel is `set_temperature_nplc`, so it can match the voltage
channels or make the reading faster. Range, input impedance and zero do not apply to temperature.
The DAQ970A/973A library entries list no temperature integration time yet, so none is offered there.

### PT100 and PT1000

On the 34970A/34972A and DAQ970A/973A the RTD type is the platinum alpha (`85` = 0.00385, `91` =
0.00391); the nominal resistance is a separate setting (`set_rtd_resistance`, `set_frtd_resistance`;
the instrument's default is 100 Ω). The editor offers an RTD as **PT100** and **PT1000** (the alpha
0.00391 is spelled out next to them) and writes the choice as `rtd_ohms` (`100` or `1000`) in the
channel. The call is sent right after `configure_temperature`. A file without `rtd_ohms` leaves the
instrument's own value; a model without the call is offered the alpha only, and a file that asks for
`rtd_ohms` on such a model is refused with a sentence when the measurement starts.
