# Bode plot (`.bod`)

Draws the **gain and the phase of a circuit against frequency**, with a function generator and an oscilloscope: the response of a filter or an amplifier at
audio and low radio frequencies, or the **loop gain** of a converter with its **phase margin** and **gain margin**. For radio frequencies the
[filter](filter.md) measurement with a VNA does the same much faster.

![How the instruments are connected](../ola/modules/bode/bode.svg)

## What you need

- A **function generator** and an **oscilloscope** with two channels, in the project. The oscilloscope must be of a model that gives its whole memory
  ([which ones](#what-the-instruments-must-provide)).
- Two **probes of the same kind**, with the same ground lead: a difference in delay shows as phase at high frequency.
- For a loop gain, also an **injection transformer** and a small resistor ([below](#the-loop-gain-of-a-converter)).

## How to measure

1. **Create the measurement**: *New measurement...*, type *Bode plot*.
2. **Fill in the editor**: the *Function generator* and the *Oscilloscope*, *Start frequency*, *Stop frequency* and *Points*, the *Amplitude*, and which channel is
   on the input and which on the output. The rest can stay as it is.

   ![The editor of a Bode plot](images/editor-bode.png)

   10 to 20 points per decade are enough for a smooth circuit; use more near a resonance. The amplitude must be small enough not to saturate the circuit, and
   large enough to be read. In *Safety: largest amplitude* write the most the circuit can take.
3. **Connect** the generator to the input of the circuit, one probe to the input and one to the output. The tab *Connections* shows how.
4. **Save** and press *Start measurement*. The program asks once whether everything is connected; the generator is switched on only after your answer.
5. **Read the results** in the window of the run: the curves grow with every frequency.

The vertical scales adjust themselves at every frequency, as the output of a circuit changes by decades.

## What you get

![The window of a run: the gain of a circuit against the frequency](images/run-bode.png)

The tab *Curves* opens on the **Bode plot**, the gain in dB and the phase; the two can be chosen alone too. The figures are in the tab *Results*:

| Figure | What it says |
|---|---|
| **gain at the lowest frequency** | in dB |
| **peak** and **peaking** | the highest gain, its frequency, and how far it is above the gain at the lowest frequency |
| **-3 dB bandwidth** | where the gain first falls 3 dB below the gain at the lowest frequency |
| **crossover** and **phase margin** | for a loop gain: where the gain falls through 0 dB, and how far the phase there is from -180 degrees |
| **gain margin** | for a loop gain: how far the gain is below 0 dB where the phase reaches -180 degrees |
| **verdict** | `PASS` or `FAIL` against your limits |

![Where the phase margin and the gain margin are read on a Bode plot](images/bode-margins.svg)

A figure that is not found is left out, it is not made up. A limit that is not met is a **result**, not an error: the run ends as *finished*, with `FAIL` and a
warning in the log.

## If something is not right

| What you see | What to do |
|---|---|
| *the gain never falls through 0 dB in the sweep: no crossover, no phase margin* | widen the sweep. A limit on the margin **fails** with this reason |
| *... % of the output is not a sine (noise or distortion)* | the gain and the phase are less certain: raise the *Amplitude* if it is noise, lower it if the circuit saturates |
| *the trace on channel ... still clips the screen* | use a smaller *Amplitude*, or a larger *Input scale at the start* or *Output scale at the start* |
| *fewer than 8 samples a cycle: the result is not reliable* | raise the *Memory depth* |
| *AC coupling adds phase lead below about 20 Hz* | choose *DC* in *Coupling* for a sweep that starts so low |
| the run stops, *this oscilloscope does not have AC coupling* | choose *DC* (the Analog Discovery has no AC) |
| the sweep is slow at low frequency | every capture lasts at least one screen and a half: at 2 Hz, with 5 periods, 3.75 s |
| *this generator has no output switch* | [below](#a-generator-with-no-output-switch) |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Circuit name* | `device.label` | identifies the circuit; it is saved with every run |
| *Device under test (DUT archive)*, *Version of the DUT*, *Variant of this run* | `device.dut_id`, `device.version`, `device.variant` | the circuit as a [DUT](duts.md) of the archive, its version and what you changed for this run |
| *It is a loop gain: find the crossover and the margins* | `loop` | [below](#the-loop-gain-of-a-converter) |
| *Start frequency*, *Stop frequency*, *Points*, *Spacing* | `sweep` | the frequencies; logarithmic or linear spacing |
| *Generator output*, *Amplitude*, *Offset* | `source.channel`, `source.amplitude_vpp`, `source.offset_v` | the output of the generator, the peak-to-peak amplitude (the same at every frequency) and a DC offset |
| *Safety: largest amplitude* | `safety.max_amplitude_vpp` | a larger amplitude is refused before anything is switched on |
| *Input channel*, *Output channel* | `scope.input_channel`, `scope.output_channel` | the two channels of the oscilloscope |
| *Probe attenuation* | `scope.probe_attenuation` | the same on both channels (10 for 10:1) |
| *Coupling* | `scope.coupling` | `DC` (the default) or `AC` |
| *Periods shown* | `scope.cycles` | the periods on the screen at every frequency (5 by default) |
| *Memory depth* | `scope.memory_depth` | in points; most oscilloscopes accept only some values (`10000`, `100000`, `1000000`...) |
| *Bandwidth limit* | `scope.bandwidth_limit_hz` | lowers the noise, but also changes the phase near it |
| *Input scale at the start*, *Output scale at the start* | `scope.input_volts_per_div`, `scope.output_volts_per_div` | where the scales start; then they follow the signal |
| *Wait after a change of frequency* | `settle_s` | 0.5 s by default; a slow loop needs more |
| *Wait before reading* | `capture_wait_s` | after starting an acquisition (0.3 s by default), never less than one screen and a half |
| *Captures averaged* | `averages` | at every frequency |
| *Phase offset* | `phase_offset_deg` | added to the whole phase: 180 for a loop measured with an inverting injection |
| *Phase of the first point near* | `phase_start_deg` | the first point is taken between -180 and 180 degrees, or near this value |
| *Limits* | `limits` | `min_phase_margin_deg`, `min_gain_margin_db`, `min_bandwidth_hz`, `max_peaking_db`. The margins need a loop gain |
| *Golden sample*, *Tolerances against the golden sample* | `golden` | check the result against a good unit of the same kind ([golden samples](golden.md#as-a-step-of-a-measurement)) |
| *Ask to connect before measuring* | `confirm_setup` | untick it for a script |

## Special cases

### The loop gain of a converter

For the loop gain of a converter or a regulator the signal goes **in series with the loop**. Tick *It is a loop gain*, then:

1. Open the loop where a low impedance drives a high one: between the output of the circuit and the top of the feedback divider.
   Close it again with a **small resistor** (10 to 50 ohm): it changes nothing in the circuit.
2. Connect the generator across the resistor **through an injection transformer** (an isolation transformer for the
   frequencies of the sweep). Not directly: the shield of the generator is at ground, as the one of the oscilloscope, and it would
   short that point of the loop.
3. Channel 1 goes to the end of the resistor on the side of the feedback divider, where the signal goes into the loop; channel 2
   to the end on the side of the output, where it comes back. The grounds of both probes go to the ground of the circuit.
4. Switch the circuit on with its supply and its load: it must be working in its normal state.

![The loop opened by a small resistor R, the generator across it through a transformer, a probe on each end of R](../ola/modules/bode/bode_loop.svg)

### A generator with no output switch

The output of the generator is **off** while the circuit is set up, is switched on at the first frequency, and is **switched off at the end, also after an error or a
stop**. Some models, such as the Agilent 33120A, have no command for it. The measurement then **always asks first**, and says that the output is on as soon as the
amplitude is set and stays on at the end: answer *continue*, or *abort* (nothing has been set yet). At the end the log reminds you to switch the generator off by hand.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json bode.bod
{
  "device": {"label": "buck converter loop"},
  "sweep": {"start_hz": 100, "stop_hz": 1000000, "points": 41, "scale": "log"},
  "source": {"channel": 1, "amplitude_vpp": 0.1, "offset_v": 0},
  "scope": {"input_channel": 1, "output_channel": 2, "probe_attenuation": 1, "coupling": "DC",
            "cycles": 5, "memory_depth": 100000, "bandwidth_limit_hz": 0},
  "settle_s": 0,
  "capture_wait_s": 0,
  "averages": 1,
  "loop": true,
  "phase_offset_deg": 0,
  "limits": {"min_phase_margin_deg": 45, "max_peaking_db": 3},
  "safety": {"max_amplitude_vpp": 1},
  "confirm_setup": false
}
```

### How it is computed

At every frequency the generator is set, the circuit settles, the timebase shows the periods asked for, and **both channels are read from the same capture**. A **sine
of the known frequency is fitted** to each channel (least squares, [`ola/spectrum.py`](../ola/spectrum.py) `fit_sine`): the **gain** is the ratio of the two
amplitudes, the **phase** the difference of the two phases.

The fit uses the whole record, so it is good even when the signal is **under the noise** (a few percent of error at five times more noise than signal). What the sine
does not explain is reported at every frequency (`residual_in_pct`, `residual_out_pct`), with a warning above 10 %.

A trace that clips the screen, or fills less than 15 % of it, is captured again with a better scale (up to six times), and the next frequency starts from the scale the
last one needed. The scale also has room for the noise.

The phase is made continuous along the frequency: `phase_deg` has no jumps of 360 degrees, and a delay shows as a phase that keeps falling. The crossings are found by
interpolating in the **logarithm** of the frequency; the phase margin is 180 degrees plus the phase at the crossover, the gain margin is minus the gain where the phase is
-180 degrees.

### The tables of a run

`sweep` has a row for each frequency: `frequency_hz`, `gain_db`, `phase_deg`, the peak input and output (`vin_peak_v`, `vout_peak_v`), the share of each that is not a
sine, the scales and the number of samples. `points` has one row: `dc_gain_db`, the peak, `peaking_db`, `bandwidth_3db_hz`, and for a loop gain `crossover_hz`,
`phase_margin_deg`, `phase_crossover_hz`, `gain_margin_db`; and `verdict`. The curves are `H`, the complex transfer function, `gain_db` and `phase_deg`.

### What the instruments must provide

**The oscilloscope**: the calls of the oscilloscope category that the [ripple](ripple.md) measurement uses
(`set_channel_state`, `set_probe_attenuation`, `set_channel_coupling`, `set_channel_bandwidth_limit`, `set_channel_scale`,
`set_timebase_scale`, `set_acquisition_depth`, `run_acquisition`) and the transfer of the whole memory of a channel
(`read_waveform_full`). The second channel is read with `stop=False`, from the same acquisition. A test plans these calls for the
Siglent SDS824X HD, the Rigol DS1054Z and the Tektronix MSO54.

**The function generator** (the category `function_generators_series` of the library):

| Call | Arguments | Notes |
|---|---|---|
| `set_frequency` | `channel_number`, `value` (Hz) | **mandatory** |
| `set_amplitude` | `channel_number`, `value` (Vpp) | **mandatory** |
| `set_output_state` | `channel_number`, `state` (bool) | switched off first and last; [without it](#a-generator-with-no-output-switch) the measurement asks first |
| `set_waveform_shape` | `channel_number`, `shape` (`SINE`) | optional (sent if the instrument has it) |
| `set_offset` | `channel_number`, `value` (V) | optional |

The calls of both instruments are **checked before the question** and before the generator is set, at every frequency of the
sweep: a call the model does not have or a value it does not take refuses the run, naming the field. The Rigol and the Tektronix
oscilloscopes are refused for now: their entry in the library has no `read_waveform` yet.

`ola/sim_bode.py` (`SimBodeLab`: a generator, a scope that shows the same capture on two channels, and a circuit given as a
function of the frequency: `second_order`, `integrator_with_pole`, `delay`) is the simulated bench used by the tests. The scope
clips and quantises like a real one, so the scale adjustment is tested against it. The figures are checked against the exact
transfer functions (a first-order low-pass, a resonance, a loop with a pole, a loop with a delay: crossover, phase margin, gain
margin).

### Not done yet

Tried only with the simulated bench. Not done: a different amplitude at different frequencies (a large one where the circuit attenuates, a small one near a resonance),
measuring the **impedance** of a circuit (an output impedance needs a current injection), and a built-in generator of the oscilloscope as the source.
