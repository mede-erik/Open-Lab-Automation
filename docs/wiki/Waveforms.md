The oscilloscope waveforms a converter measurement captures during a run: where they are saved, their format, and a checklist for a first run with a real oscilloscope.

**On this page:**

- [The waveform files of a run](#the-waveform-files-of-a-run)
- [Trying the waveforms](#trying-the-waveforms)

---

## The waveform files of a run

*Source in the repository: [`docs/waveform-files.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/waveform-files.md).*

A converter measurement can acquire the waveform of the oscilloscope channels at some of its steps (issues #108 and #113). A whole
acquisition memory is megabytes, so it does **not** go in the run file (JSON Lines): every capture is a **binary file of its own**,
in a folder of the run, and the run file keeps only an index. The measurement file and the run file stay light, and the folder can
be deleted at will: the results stay and still open.

This page is about the **format and the folder** ([`ola/wavefiles.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/wavefiles.py), no Qt). The captures are taken by
the efficiency measurements ([Efficiency measurement (.eff)](Power-Measurements#efficiency-measurement-eff), *Waveforms during the measurement*,
[`ola/scope_capture.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/scope_capture.py)); `export_csv(file, csv)` writes a capture as a CSV file.

### Where

Next to the run file, in a folder named like it: for `runs/eff_20261123_101500_ab12.jsonl` the files are in
`runs/eff_20261123_101500_ab12_waves/`. In the index of the run file the path of each file is **relative** to the folder of the run
file, so a project can be moved.

### One file per capture

A *capture* is the channels of **one oscilloscope** acquired **together**, for **one step** and **one acquisition** (a settings file:
a long view, a rising edge, a falling edge...). The channels of a capture share one trigger and one time base, so they can be drawn
together and compared. The name is `s<step>_<acquisition>_<oscilloscope>.npz`, for example `s00012_rise_scope1.npz`; characters that
a file name does not like become `-`.

With two oscilloscopes, or several acquisitions at one step, there is one file for each.

### The format

A NumPy `.npz` file (readable by any program with NumPy, no pickle), not compressed:

| Array | What |
|---|---|
| `voltage_<channel>` | the samples of a channel, **float32**, in volts at the probe tip as the instrument gave them |
| `time` | the time of each sample (float64, s), **only if the sampling is not regular** (a segmented memory). Otherwise it is `t0 + dt * k`: no array is stored |
| `meta` | a JSON text, below |

`meta` has: `format_version` (1), `step`, `acquisition`, `scope`, `t0` (time of the first sample relative to the trigger, s), `dt`
(sample interval, s), `points`, `forced` (the trigger did not arrive and was forced), `captured_at` (seconds since 1970),
`setpoints` (what the converter was set to at that step), `settings` (what the settings file said) and `channels` (for each channel
the acquisition values of the instrument: vertical gain and offset, trigger delay, timebase...).

Read one with `ola.wavefiles.load_capture(path)`; `Capture.times()` gives the time of every sample. A file made by a newer version of
the program is refused with a message.

### The index in the run file

`index_entry(capture, path, run_path)` is the row that goes in the run file: `file`, `step`, `acquisition`, `scope`, `channels`,
`points`, `dt`, `forced`, `bytes`, and the setpoints of the step. `missing_files(index, run_path)` lists the files that are no
longer there, and `delete_waves(run_path)` deletes the folder.

### How big

`estimate_bytes(points, channels, captures)` is `points x channels x captures x 4`: one million points, two channels, 30 captures
(5 steps, 3 acquisitions, 2 oscilloscopes) are 240 MB. It is meant to be shown **before** a run starts.

### Looking at the waveforms

The run window gets a **Waveforms** tab at the first capture and fills it while the run goes; for a finished run select it in the list of the runs of the project and press **Waveforms...**.

* Left: the *steps* that have captures (select several to draw the same acquisition at each step together), the *acquisition* (long, rise, fall...) and the *channels* of each oscilloscope (the signal name written in the file is shown next to the channel).
* The plot shows the whole record, not an envelope: with many samples it is drawn as the minimum and maximum of each pixel column, so no pulse is lost. Wheel: zoom the time (with Ctrl, the voltage); drag: move; click: place the cursors A and B (the readout gives dt, 1/dt and dV); double click: show everything again; the values under the pointer are written on the plot.
* Under the plot: the row of the results table for the step (what the converter was doing) and a note if the trigger was forced.
* *Common time axis* uses the shifts computed by **Align now** (needs two oscilloscopes with a channel of the same name); *Export CSV* writes the capture shown, both oscilloscopes on one time axis if they are aligned.

### Aligning two oscilloscopes

Two oscilloscopes only share a time origin if they share a trigger. If both measure the **same signal**, a channel with the same
name on the two (`VGS_Q1` on oscilloscope 1 and on oscilloscope 2; the name is kept in `channels` of `meta` as `signal`) is the
synchroniser: `ola.wave_align.align(a, b)` takes the cross-correlation of that signal (on the finer of the two sample intervals,
refined to a fraction of a sample) and gives `shift_s`, what is **added to the time of the second capture** to put it on the time
axis of the first, with the `quality` of the match (1 = identical) and the `resolution_s`. A poor match (below 0.5) is refused with a
message, not guessed. `align_run(run_file)` does it for every step and acquisition of a run that has two or more oscilloscopes with
a signal in common and writes `alignment.json` in the folder (the waveform files are not changed); a pair it cannot align is listed
with the reason. `export_aligned_csv(file_a, file_b, shift_s, csv)` writes both captures on the time axis of the first.

### Not done yet

---

## Trying the waveforms

*Source in the repository: [`docs/waveform-test.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/waveform-test.md).*

A checklist for a first run with a real oscilloscope. Without hardware, make a project with a finished
simulated run and look at it:

```bash
python3 scripts/make_demo_project.py /tmp/demo
python frontend/launcher.py      # Project > Open > /tmp/demo/demo.json
```

In the *Measurements* tab select the run and press **Waveforms...**: steps, acquisitions and channels
on the left, the whole record in the plot (see [The waveform files of a run](#the-waveform-files-of-a-run)).

### Before the start

1. The project has at least one `.was` file (they are all on by default; switch off the ones you do not
   want from the right-click menu of the file) and the efficiency file has `scope_capture` with the
   oscilloscope in the role `scope` (Timing tab, *Waveforms*).
2. The summary under the Waveforms group shows the number of captures and the size. Above about 1 GB
   the window asks before the start.
3. Remote control > the scope settings button: the menu lists the files that are on; applying one only
   sets the oscilloscope, it does not start a measurement.

### During and after the run

* The **Waveforms** tab appears at the first capture. Check that the steps and the acquisitions in the
  list match the table (every *N* steps, or the steps where the condition was true, up to `max`).
* A capture whose trigger did not arrive is marked *forced trigger* under the plot: it is a picture of
  the screen at that moment, not of an event.
* Zoom with the wheel (Ctrl for the voltage), drag, click twice for the cursors A and B: dt and dV are
  written under the plot. Compare with the cursors of the oscilloscope itself on one capture.
* *Export CSV...*: open the file and check the time column and the channels.
* Two oscilloscopes with a channel of the same name: **Align now**, then *Common time axis*; a poor
  match is refused with the reason.

### Record on the Software test status list

When a run works on the real instrument, tick the box in the *Software test status* section of the
README and write the oscilloscope model next to it. A simulated run does not count.

### Old projects

Opening a project of the first format asks first: answering Yes writes `<name>.json.bkp` (a copy of
the original, never overwritten: `.bkp.1`, `.bkp.2`...) and then updates the file; No leaves it as it is.
