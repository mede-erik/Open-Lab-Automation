# Time log (`.tlg`)

Records one or more values against time: the temperatures of a heat run, the output voltage of a supply over a night, the current of a battery. It
is the measurement for anything that has no sweep, only a value that changes.

![Three sources, each reading its instrument at its own interval](images/time-log.svg)

## What you need

- Any **instrument of the project that gives a value**: a multimeter, a datalogger, a supply, an electronic load. As many as you need.
- For a datalogger, its **channels** already defined in the instruments of the project ([how](datalogger-channels.md)).

## How to measure

1. **Create the measurement**: *New measurement...*, type *Time log*.
2. **Add a source** for each instrument (*Add source*): its *Instrument* and its *Interval (s)*. Each source reads at its own pace: a multimeter
   every hour, a datalogger every ten minutes, a supply every five.

   ![The editor of a time log: the sources on the left, the readings of the selected one on the right](images/editor-time-log.png)
3. **Choose what it reads**: for a datalogger tick its channels; for the others use *Add reading*, which offers the readings of that model, with their
   unit.
4. **Say when it ends**: a *Duration (s)* for the whole log, or the *Samples* of each source. Without either the log would never end, and the
   editor says so.
5. **Connect** the instruments. The tab *Connections* lists the sources in order.
6. **Save** and press *Start measurement*. You can stop at any moment: what was read stays in the run.

Choose an interval that the instrument can follow: a datalogger with many channels, or a slow multimeter, can take seconds for one sample.

## What you get

Every source has its own **table**, with its name: a row for each sample, with the time from the start (`t_s`) and a column for each reading. Choose it in the
tab *Results*, or in the tab *Plot*, which draws any reading against the time. *Export CSV* writes the table that you chose.

The samples are scheduled **from the start**: a slow reading shortens the next wait and does not move the following samples, so the log does not drift.

## If something is not right

| What you see | What to do |
|---|---|
| *... sample(s) skipped: the reading took longer than its interval* | the instrument is slower than its interval: use a longer one |
| an **empty cell**, and *overload* in the log | the instrument answered `9.9E+37`: the input is beyond the range, or a thermocouple is open. The log goes on, and says when the overload ends |
| the run stops with an error | a reading failed (a cable, an instrument switched off). What was recorded is kept |
| *instrument ... is not bound* | the source names an instrument that is not in the project any more: choose it again |
| *... has no channels (remove the channel of the reading)* | empty the *Channel* of that reading |
| a channel is marked *(not in the instrument file any more)* | untick it, or define it again in the instruments of the project |

## All the settings

| In the editor | In the file | What it does |
|---|---|---|
| *Duration (s):* | `duration_s` | the whole log: no sample is taken after it |
| *Name (its table)* | `sources[].name` | the name of the source and of its table: unique, not `points` nor `t_s` |
| *Instrument* | `sources[].instrument` | one of the instruments of the project |
| *Interval (s)* | `sources[].interval_s` | the time between two samples, at least 0.001 s |
| *Samples* | `sources[].samples` | how many samples the source takes; it can be empty when there is a duration |
| *Name*, *Call*, *Channel*, *Arguments (JSON)* | `sources[].readings[]` | a reading: the name of its column, the logical call that gives the value ([which](instrument-calls.md)), the output of a supply or the channel of a load, and the other arguments |
| the list of the channels, *All*, *None* | `sources[].channels[]` | the channels of a datalogger that are logged |

## Special cases

### A datalogger: one scan for all its channels

A datalogger is configured once at the start, and every sample is one scan of all the channels that you ticked. The editor lists the channels defined for it in
the instruments of the project, with *All* and *None*.

Their settings (range, probe, sensor, attenuation...) are **copied** when the log is saved: open it and save it again after changing them. A channel with an
attenuation has its value divided by it, as in the remote control tab. A channel that the datalogger cannot configure is refused before the run starts.

### A supply with several outputs, a load with several channels

The *Channel* of a reading says which one. A supply takes it as the argument of the call; a multichannel load has the channel selected first. The editor writes
channel 1 when the call takes one. An instrument without channels refuses a reading that names one, and the run does not start.

## Technical details

You do not need this to measure: it is for who writes the file by hand, or adds an instrument.

### The file

```json temperatures.tlg
{
  "duration_s": 86400,
  "sources": [
    {"name": "dmm", "instrument": "dmm1", "interval_s": 3600,
     "readings": [{"name": "vout", "call": "read_voltage"}]},
    {"name": "daq", "instrument": "daq", "interval_s": 600, "samples": 500,
     "readings": [{"name": "temp1", "call": "measure_temperature", "args": {"channels": "101"}}]},
    {"name": "psu", "instrument": "psu1", "interval_s": 300,
     "readings": [{"name": "v", "call": "read_voltage", "channel": 1}, {"name": "i", "call": "read_current", "channel": 1}]}
  ]
}
```

The `name` of a reading is unique in its source, and is not `t_s`. A source with `"scan": true` has `channels` instead of `readings`: the fields of a channel are
those of the instrument file (`channel_id`, `meas_type`, optional `range` and `resolution` (`AUTO` or a number, also written as text: `"10"`), `probe_type`,
`sensor_type`, `attenuation`).

```json datalogger.tlg
{
  "sources": [
    {"name": "daq", "instrument": "daq", "interval_s": 600, "samples": 500, "scan": true,
     "channels": [
       {"name": "temp1", "channel_id": "101", "meas_type": "TEMP", "probe_type": "TCouple", "sensor_type": "K"},
       {"name": "vout", "channel_id": "103", "meas_type": "VOLT:DC", "range": "10"}]}
  ]
}
```

Reading a datalogger channel by channel with `measure_...` calls is possible too, but it needs the arguments of the call (`channels`, `range`...) in `args`, and
one call for each channel.

### The earlier format

A file with `channels` and a single `interval_s` is still read: all the channels are sampled together at that interval and written to the main table of the results
(`points`). Each channel names its own `instrument`. It cannot be mixed with `sources` in the same file.

```json old-temperatures.tlg
{
  "interval_s": 1.0,
  "duration_s": 3600,
  "channels": [
    {"name": "vout", "instrument": "dmm1", "call": "read_voltage"},
    {"name": "temp1", "instrument": "daq", "call": "measure_temperature", "args": {"channels": "101"}}
  ]
}
```

### How the time is counted

`t_s` is the time at which the reading of the sample **started**, from the start of the run. Samples that fell due while a reading was still going are **skipped**. A
source ends after its `samples`, or when its next sample would fall after `duration_s`. The total of the progress is the sum of the samples of the sources; a source
without `samples` counts those that fit in the duration.

### Which readings the editor offers

The `read_...` and `measure_...` calls of the model that give a number, with their unit, not every command: the status and calibration queries are left out.

### Not done yet

A limit or an alarm on a value, and a log that continues across a stop, are not there. The readings of a source are not checked against the limits of the instrument
before the run.
