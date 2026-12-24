# Simulated bench

Every measurement can be tried without hardware, on instruments that answer the **commands of the real models**. The run goes
through everything a run on the bench does: the project, the instrument file, the library entry of each model, the call planner,
the parsers, the runner and the run file. Only the link to the instrument is replaced.

A simulated run is **not** a hardware test: it does not tick a box of the test status in the [README](../README.md).

## Which simulator for what

| Simulator | It answers | Use it for |
|---|---|---|
| `ola/sim_scpi.py`, `ola/sim_rack.py` (this page) | the **commands** of the real models, behind the addresses of an instrument file | a whole run, as on the bench: library, call planner, parsers. The campaign and the pictures use it |
| `ola/demo_lab.py` (`DemoLab`) | the **logical calls** (`set_voltage`, `read_ch`...) of an ideal converter, without library and files | the run window alone: `python -m frontend.ui.RunWindow`, and its tests |
| `ola/sim_bench.py`, `ola/sim_scope.py`, `ola/sim_bode.py`, `ola/sim_vna.py` | the **logical calls** of the instruments of one measurement, around a circuit whose figures are known | the tests of the figures a measurement module works out |

The last two are quick and do not depend on the library, but they do not see a wrong command. A new measurement gets the
tests of its figures on a simulator of the logical calls, and at least a scenario of the campaign.

## The campaign

```bash
python scripts/simulated_campaign.py                      # every scenario, 4 at a time (about 15 s)
python scripts/simulated_campaign.py --only bode,ripple   # some measurements
python scripts/simulated_campaign.py --match overload     # the scenarios with a text in their name
python scripts/simulated_campaign.py --list
python scripts/simulated_campaign.py --keep runs --report campaign.md   # keep the projects, write a report
```

A scenario is a measurement on some instruments and a simulated circuit. It knows what the circuit really is and compares it with
what the measurement says. It also looks at the outputs left on at the end, at the commands an instrument did not understand, at the
progress bar (100 % at the end of a finished run) and at how a fault (an instrument that stops answering, a Stop, an overload) is told.

| Mark | Meaning |
|---|---|
| `ok` | nothing to say |
| `known` | the scenario shows a defect that has an issue; the list, with the issue and a text of what is found, is `KNOWN` in the script |
| `LOOK` | something new, also in a scenario with a known defect: the exit code is 1 |
| `FIXED` | a known defect is gone: move the scenario from `KNOWN` to `SOLVED` (the exit code is 1 until then) |

The report of `--report` starts with what is to be looked at.

## The pictures of the program

```bash
python scripts/simulated_screenshots.py pictures                          # English, dark theme
python scripts/simulated_screenshots.py pictures --language it --theme light
python scripts/simulated_screenshots.py pictures --parts runs,results     # some parts only
```

It opens the real main window on a simulated project, with no screen, and saves a picture of the windows: remote control, editors,
wiring, runs with their questions and tabs, tools. The settings and the archives are those of a temporary user, not yours.

It is also a check. The exit code is 1, with a line `LOOK` for each reason, when a window does not open, a measurement does not
finish, a message box that is not in `EXPECTED` comes up, an instrument does not understand a command, a text (a label, a button,
a field, a cell of a table) can hardly be told from what is behind it, or a step listed in `KNOWN` works again. The texts that do not fit in their widget are listed in `cut_texts.txt` and do not count: they depend on the fonts of
the computer (the headers of the tables are not in the list).

## In pytest and in the CI

| Where | What it runs |
|---|---|
| `tests/test_simulated_instruments.py` | every scenario of the campaign and every part of the tour, with the same lists |
| `tests/test_known_defects.py` | a guard for each defect that neither of the two sees (a plot that stays empty, a curve on the wrong axis, a text that cannot be read) |
| Job *Simulated bench* of the [CI](CI.md) | the two scripts, whole; report and pictures are the artifact `simulated-bench` |

The longest tests have the marker `campaign`: `pytest` runs them, `pytest -m "not campaign"` (the other jobs of the CI) does not.

A defect that has an issue but is not solved does not stop the CI, and neither does it hide: it is in a list, and a test fails as
soon as the list is not true any more.

* **A new defect is found**: open an issue, then write a scenario and put it in `KNOWN`, or a test in `test_known_defects.py` with
  `@open_defect("#NNN")`. The test says what the program *should* do.
* **A defect is solved**: with the same change, move its scenarios from `KNOWN` to `SOLVED`, or replace `@open_defect` with
  `@solved`. From then on a change that brings the defect back makes the CI fail.

## Adding an instrument or a scenario

* A model whose commands are those of a device of `ola/sim_scpi.py` needs a line in `MODELS` of `ola/sim_rack.py`. A different set of
  commands needs a device: a subclass of `ScpiDevice` that says which headers it understands.
* A scenario is a function with the `scenario` decorator in `scripts/simulated_campaign.py`: it adds instruments to the rack,
  connects them, runs the measurement and says what it expects (`lab.expect`, `lab.near`, `lab.told`, `lab.all_off`).
