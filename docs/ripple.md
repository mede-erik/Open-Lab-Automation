# Ripple and noise (`.rpl`)

Tells how much ripple and noise there is on the output of a supply (a converter, a linear regulator, a battery charger), peak-to-peak and
rms, at which frequency, and how it grows with the load, with a `PASS` / `FAIL` verdict.

![How the instruments are connected](../ola/modules/ripple/ripple.svg)

## What you need

- An **oscilloscope** in the project, of a model that gives its whole memory ([which ones](#what-the-oscilloscope-must-provide)).
- A **probe with its ground spring**, or a coax connection.
- An **electronic load**, only if you want the ripple [at several load currents](#ripple-against-the-load-current).

## How to measure

1. **Create the measurement**: *New measurement...*, type *Ripple and noise*.
2. **Fill in the editor**: the *Oscilloscope*, the *Channel* and the *Probe attenuation* (1 for a coax or a 1:1 probe, 10 for a 10:1 probe:
   set the same on the probe). The rest can stay as it is: **AC** coupling and a limit of **20 MHz** are the usual way to quote ripple and noise.

   ![The editor of a ripple measurement](images/editor-ripple.png)

   For a ripple of some tens of millivolts choose a small *Vertical scale* (10 mV per division). Choose *Time per division* so that at least
   5 periods of the ripple fit in the record.
3. **Connect the probe across the output capacitor, with the ground spring and not a long ground lead**. A long lead picks up the switching
   spikes and shows them as ripple: it is the most common mistake. The tab *Connections* shows how.
4. **Switch the supply on**, with its load.
5. **Save** and press *Start measurement*. The program asks once whether the probe is connected.
6. **Read the results** in the window of the run.

## What you get

![The window of a run: the waveform of the ripple](images/run-ripple.png)

The tab *Curves* has the waveform; the **spectrum** can be chosen there. The figures are in the tab *Results*:

| Figure | What it says |
|---|---|
| **peak-to-peak** | the ripple with its spikes, and the positive and negative peaks from the mean; in percent too, if you give the nominal voltage |
| **rms** | of the AC part |
| **frequency of the ripple** | from the spectrum, with its highest peaks (the fundamental and its harmonics) |
| **noise** | the rms of what is left once those peaks are taken away |
| **DC level** | the mean: meaningful with DC coupling, about 0 with AC |
| **worst and mean peak-to-peak** | with more than one capture |
| **verdict** | `PASS` or `FAIL` against your limits |

![The ripple of an output: its peak-to-peak value, its period and the spikes of the switching](images/ripple.svg)

Too much ripple is a **result**, not an error: the run ends as *finished*, with `FAIL` and a warning in the log.

## If something is not right

The log says when the figures cannot be trusted:

| What you see | What to do |
|---|---|
| *the signal touches the edge of the screen: the peaks are cut* | use a larger *Vertical scale*, or move the *Vertical offset* |
| *only ... different levels in the record* | the ripple is too small for the scale: use a smaller *Vertical scale* |
| *fewer than 5 periods of the ripple in the record* | use a longer *Time per division*, or a larger *Memory depth* |
| *the sample rate is below 5 times the ripple frequency* | use a shorter *Time per division* |
| *the record is short, ... of the screen: raise capture_wait_s* | raise *Wait before reading* |
| *the oscilloscope does not tell its V/div ...* | give the *Vertical scale*: without it the program cannot check whether the peaks are cut |
| spikes much larger than the ripple | first look at the ground of the probe. If they are real, remember that the 20 MHz limit makes them smaller: 0 is the full bandwidth |
| the *Memory depth* is refused | most oscilloscopes accept only some values (`10000`, `100000`, `1000000`...): the message says so |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Supply or rail name* | `device.label` | what is measured; it is saved with every run |
| *Device under test (DUT archive)*, *Version of the DUT*, *Variant of this run* | `device.dut_id`, `device.version`, `device.variant` | the device as a [DUT](duts.md) of the archive, its version and what you changed for this run |
| *Nominal output voltage* | `device.nominal_v` | gives the ripple in percent |
| *Channel* | `scope.channel` | the channel of the oscilloscope |
| *Probe attenuation* | `scope.probe_attenuation` | 1 for a coax or a 1:1 probe, 10 for a 10:1 probe |
| *Coupling* | `scope.coupling` | `AC` (the ripple only) or `DC` |
| *Bandwidth limit* | `scope.bandwidth_limit_hz` | 20 MHz is usual; 0 is the full bandwidth |
| *Vertical scale*, *Vertical offset* | `scope.volts_per_div`, `scope.offset_v` | without them the oscilloscope keeps its settings |
| *Time per division*, *Memory depth* | `scope.time_per_div`, `scope.memory_depth` | the length of the record and its points |
| *Trigger level*, *Trigger slope*, *Trigger mode* | `trigger` | with AC coupling 0 V is the middle of the ripple |
| *Captures* | `captures` | how many times it is measured (1 to 100) |
| *Wait before reading* | `capture_wait_s` | after starting an acquisition (0.5 s by default). It is never less than one screen and a half: 1.5 s at 100 ms per division |
| *Load currents* | `conditions` | [below](#ripple-against-the-load-current) |
| *Compute the spectrum (ripple frequency, noise)*, *Peaks to report* | `spectrum`, `peaks` | the frequency of the ripple and the noise need it; how many peaks are given (5 by default) |
| *Limits* | `limits` | `max_pp_v` and `max_rms_v`, in volts |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good unit of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |
| *Ask to connect the probe before measuring* | `confirm_setup` | untick it for a script |

## Special cases

### Ripple against the load current

Choose the *Electronic load* and give the *Load currents* (at most 50), and how long to wait after each change (`settle_s`). The load goes on the terminals of the output, while the probe stays on
the capacitor. There is one row and one curve for each current.

![The probe on the output capacitor and the electronic load on the terminals of the output](../ola/modules/ripple/ripple_with_load.svg)

The load is set to constant current, switched on at the first current and **switched off at the end, also after an error or a stop**.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json ripple.rpl
{
  "device": {"label": "5 V rail", "nominal_v": 5.0},
  "scope": {"channel": 1, "probe_attenuation": 1, "coupling": "AC", "bandwidth_limit_hz": 20000000,
            "volts_per_div": 0.01, "time_per_div": 0.000002, "memory_depth": 100000},
  "trigger": {"level_v": 0, "slope": "RISE", "mode": "AUTO"},
  "captures": 3,
  "capture_wait_s": 0,
  "conditions": {"currents_a": [0.0, 1.0, 2.0], "settle_s": 0},
  "limits": {"max_pp_v": 0.05, "max_rms_v": 0.01},
  "confirm_setup": false
}
```

Two fields are only in the file: `scope.acquisition` (`NORMAL`, `AVERAGE` or `HIRES`) and `scope.bits`, the resolution of the transfer (8, the default,
to 16). The `slope` of the trigger is `RISE`, `FALL` or `EITHER`, its `mode` `AUTO` or `NORMAL`.

### How it is computed

The whole acquisition memory is read. The spectrum has a Hann window ([`ola/spectrum.py`](../ola/spectrum.py)); the amplitude of a peak is good to
about 3 %. The edge of the screen is found with the scale and the offset that the oscilloscope says it uses, so the check works also without a scale
in the file.

### The tables of a run

`points` has one row (one for each load current) with the figures above, the number of samples and the sample rate, the coupling and the bandwidth limit
used. The curves are `waveform`, thinned to at most 4000 points but keeping every peak, and `spectrum_dbv` (dBV rms against frequency on a logarithmic
axis); with load currents, one pair for each: `waveform @ 1 A`.

### What the oscilloscope must provide

The logical calls of the oscilloscope category ([`Instruments_LIB/COMMAND_NAMES.md`](../Instruments_LIB/COMMAND_NAMES.md)): `set_channel_state`,
`set_probe_attenuation`, `set_channel_coupling`, `set_channel_bandwidth_limit`, `set_channel_scale`, `set_channel_offset`, `set_timebase_scale`,
`set_acquisition_type`, `set_acquisition_depth`, the trigger calls, `run_acquisition`, and the transfer of the whole memory
(`handle.read_waveform_full`, which stops the acquisition and reads it in blocks). A test plans every one of them for the Siglent SDS824X HD, the Rigol
DS1054Z and the Tektronix MSO54.

All of them, and those of the load, are **checked before the question** for the model that is bound: a call it does not have, or a value it does not take,
refuses the run and names the field. The Rigol and the Tektronix models are refused for now: their entry in the library has no `read_waveform` yet.

`ola/sim_scope.py` (`SimScope`, `SimLoad`) is a simulated oscilloscope on a switching supply, used by the tests; the figures the module finds are checked
against what the simulation contains.

### Not done yet

Tried only with the simulated oscilloscope. Not measured yet: the ripple against the input voltage (a power supply on the input could be swept as the load
is), the spikes at the switching edges as figures of their own (the waveform at full bandwidth shows them), and the check of the bandwidth of the
oscilloscope itself.
