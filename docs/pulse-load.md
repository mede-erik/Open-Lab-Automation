# Pulse on an electronic load (`.pls`)

Makes a **current pulse** on an electronic load, to see how a supply reacts to a load that jumps up and down, while it records the voltage and
the current. The load makes the pulse by itself, in its dynamic mode; the program checks before that the load can stand it.

![How the instruments are connected](../ola/modules/pulse_load/pulse_load.svg)

## What you need

- An **electronic load** with a dynamic mode, in the project.
- The supply or the circuit to test.
- An **oscilloscope** on the output, if you want to see the edges: the load reads its voltage and current only a few times a second.

## How to measure

1. **Create the measurement**: *New measurement...*, type *Electronic load pulse*.
2. **Fill in the editor**: the *Load*, *Amplitude (high level)* and *Base level (low level)*, the *Pulse width* and the *Frequency*, and the
   *Working voltage* that will be across the load.

   ![The editor of a pulse, with its preview](images/editor-pulse-load.png)

   The preview is redrawn at every change. With the load chosen, the editor keeps the pulse inside its limits: a current above the maximum is
   brought back to it, and when the power is too high the parameter that you changed last is corrected. A message says what was changed.
3. **Connect the load** to the output. The tab *Connections* shows how.
4. **Save** and press *Start measurement*. With no *Duration* the pulse runs until you press *Stop*.
5. **Read the results** in the window of the run. The load is off again.

![The shape of the pulse, with the names of its parameters](images/pulse.svg)

## What you get

The tab *Results* has a row for every reading: the time, the voltage, the current and the power. The tab *Curves* draws them, and `profile`,
**the shape of the pulse** that you asked for.

## If something is not right

The pulse is refused, and **nothing is switched on**, when the program is not sure that the load can stand it:

| What you see | What to do |
|---|---|
| *the pulse needs ... W: the load is limited to ... W* | lower the current, the width or the frequency |
| *the voltage across the load is not known: enter the working voltage* | write the *Working voltage*: the load cannot read it |
| *the voltage across the load is in overload* | the voltage is beyond the range of the load: check the circuit |
| *the load does not have the calls the pulse needs* | this model has no dynamic mode in the library |
| *Rise time* or *Fall time* is marked | the library does not know how fast this load is: write the time of the edges |
| *the load cannot be read: the pulse runs without readings* | the pulse runs, but there is nothing in the results: look at it with an oscilloscope |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Amplitude (high level)*, *Base level (low level)* | `amplitude_a`, `base_level_a` | the high and the low current, 0 A or more |
| *Pulse width* | `width_us` | the time at the high level in every period, in microseconds (1 or more). It must fit in the period |
| *Frequency* | `frequency_hz` | how often the pulse repeats |
| *Rise time*, *Fall time* | `rise_time_us`, `fall_time_us` | the edges of the **drawing** only: the load makes its own. Left empty, they are the fastest the load can make |
| *Working voltage* | `voltage_v` | the voltage across the load, which the circuit decides. Needed when the load has a power limit and cannot read the voltage |
| *Duration* | `duration_s` | how long the pulse runs; left empty, until *Stop* |
| *Reading interval* | `read_interval_s` | the time between two readings, 0.05 s or more (0.5 s by default) |

## Special cases

### What is checked before the load is switched on

The peak and the average power of the pulse (current × voltage) are compared with the maximum power that the library gives for the load. The voltage is
the larger of the *Working voltage* and the one that the load reads at that moment. The current is compared with the maximum current. Nothing is
checked when the library gives no limit for that model.

### What happens at the end

The load is switched off, **also after an error or a stop**: its input first, then the dynamic mode. In the other order it would draw, for a moment, the
static current that was set before the measurement. If a call fails the others are still sent, the one that switches the load off a second time, and the
failure is written in the log.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json pulse.pls
{
  "amplitude_a": 1.0,
  "base_level_a": 0.0,
  "width_us": 100,
  "frequency_hz": 1000,
  "rise_time_us": 10,
  "fall_time_us": 10,
  "voltage_v": 12.0,
  "duration_s": 10,
  "read_interval_s": 0.5
}
```

The duty cycle sent to the load is `width × frequency / 10000` %. An edge that is not in the file is the difference between the two levels divided by
the slew rate that the library gives for the model (`current_slew_rate_a_per_ms`).

### What the load must provide

Logical calls only: `set_dynamic_level_high`, `set_dynamic_level_low`, `set_dynamic_timing` (frequency and duty cycle), `enable_dynamic_mode`,
`disable_dynamic_mode`, `load_on` and `load_off`. A model that lacks one of them is refused, naming the calls. The readings are `read_voltage` and
`read_current`, in the table `points`.

### Not done yet

* The rise and fall times are not sent to the load: the library has calls for the slew rate (`set_current_slew_rate_rise` / `_fall`), but they were not
  tried on a real load.
* The pulse is always a constant-current one (no CV or CP).
* Not tried on a real electronic load, only with a simulated one.
