# Simulated bench

Every measurement can be tried without hardware, on instruments that answer the **commands of the real models**. The run goes
through everything a run on the bench does: the project, the instrument file, the library entry of each model, the call planner,
the parsers, the runner and the run file. Only the link to the instrument is replaced.

A simulated run is **not** a hardware test: it does not tick a box of the test status in the [README](../README.md).

## The campaign

```bash
python scripts/simulated_campaign.py                      # every scenario, 4 at a time (about 15 s)
python scripts/simulated_campaign.py --only bode,ripple   # some measurements
python scripts/simulated_campaign.py --match overload     # the scenarios with a text in their name
python scripts/simulated_campaign.py --list
python scripts/simulated_campaign.py --keep runs --report campaign.md   # keep the projects, write a report
```

A scenario is a measurement on some instruments and a simulated circuit. It knows what the circuit really is and compares it with
what the measurement says. It also looks at the outputs left on at the end, at the commands an instrument did not understand and at
how a fault (an instrument that stops answering, a Stop, an overload) is told.

| Mark | Meaning |
|---|---|
| `ok` | nothing to say |
| `known` | the scenario shows a defect that has an issue; the list is `KNOWN` in the script |
| `LOOK` | something new: the exit code is 1 |
| `FIXED` | a known defect is gone: move the scenario from `KNOWN` to `SOLVED` (the exit code is 1 until then) |

`tests/test_simulated_instruments.py` runs two scenarios of every measurement, all the known ones and all the
ones that found a defect that is now solved (`SOLVED`).

## The pictures of the program

```bash
python scripts/simulated_screenshots.py pictures                          # English, dark theme
python scripts/simulated_screenshots.py pictures --language it --theme light
python scripts/simulated_screenshots.py pictures --parts runs,results     # some parts only
```

It opens the real main window on a simulated project, with no screen, and saves a picture of the windows: remote control, editors,
wiring, runs with their questions and tabs, tools. The texts that do not fit in their widget are listed in `cut_texts.txt` (the
headers of the tables are not checked). The settings and the archives are those of a temporary user, not yours.

## Adding an instrument or a scenario

* A model whose commands are those of a device of `ola/sim_scpi.py` needs a line in `MODELS` of `ola/sim_rack.py`. A different set of
  commands needs a device: a subclass of `ScpiDevice` that says which headers it understands.
* A scenario is a function with the `scenario` decorator in `scripts/simulated_campaign.py`: it adds instruments to the rack,
  connects them, runs the measurement and says what it expects (`lab.expect`, `lab.near`, `lab.told`, `lab.all_off`).
