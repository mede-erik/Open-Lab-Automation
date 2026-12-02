The registry of the components in the signal path (cables, adapters, attenuators) with their labels, the archive of the devices under test, and how the loss of a cable is followed over time.

**On this page:**

- [Cables and devices: codes, cards and labels](#cables-and-devices-codes-cards-and-labels)
- [Devices under test (DUT): the archive](#devices-under-test-dut-the-archive)
- [How a cable ages: the loss against the date](#how-a-cable-ages-the-loss-against-the-date)

---

## Cables and devices: codes, cards and labels

*Source in the repository: [`docs/assets.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/assets.md).*

Every **component** of a measurement (a cable, an amplifier, an attenuator, an adapter), the things that sit in the signal path, have an
effect on the result and can be used for a correction or de-embedding, can have a **code**
(`CBL-0042`) and a **card** that says what it is. The code is printed on a **label** stuck on the object, with a QR
code, and is saved in every measurement made on it, so a result always says **which** cable it was made on, and a
cable has a history. Open it from **Tools > Cables and devices**; from the command line:
`python -m frontend.ui.AssetsDialog [runs folder ...]`.

The logic is in [`ola/assets.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/assets.py) (the registry), [`ola/labels.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/labels.py) (layout, QR code,
SVG) and `frontend/ui/label_paint.py` (PDF and images); the windows are `AssetsDialog`, `AssetEditDialog` and
`LabelDialog` in `frontend/ui/`. All of it is tested without a screen, including every module of the QR code in a
rendered label.

### The registry

One JSON file for **all projects** (a cable is used in many): `~/.open_lab_automation/assets.json`, or the file named by
the environment variable `OLA_ASSETS_FILE` (for example in a shared folder). It holds cards only, not results.

* **Code**: a prefix for the kind and a number: `CBL` cable, `AMP` amplifier, `ATT` attenuator, `ADP` adapter. Antennas, filters and any
  other device under test are **not** components: they are in the [DUT archive](#devices-under-test-dut-the-archive) (`DUT-0001`). Numbers count up per kind and are **never used again**, not even after a deletion or a restart.
  If two people work on separate copies of the file the numbers can clash: share one file.
* **Identity (`uid`)**: every card also has a `uid`, a random identifier that never changes. The code is what you see and print, but it can change (two registries joined into a shared archive may force a new code, and the old one is kept in `former_codes`). A run saves the card of that day with its `uid`, so the history of a cable follows the `uid`, and two different cables that once had the same code are not mixed. Runs made before the `uid` existed are found by the code (and the former codes). Planned use: `docs/proposals/shared-archive.md`.
* **Card**: name (required), what it is, manufacturer, serial number, owner, notes, the date it was created, and
  *details* that depend on the kind (a cable: type, connectors, length; an amplifier: nominal gain, supply; an attenuator: nominal value, tolerance, maximum power and frequency, connectors). A detail that is a measure is stored as a
  number (`1.5 m`, `868M` become `1.5` and `868000000`), anything else as text; *Other details* takes `name = value` lines.
* **Retire** a cable that is no longer used: it stays in the list (greyed) and in its old results, and is not offered for
  new measurements. **Delete** only a card made by mistake: the results that name it keep the code but lose the card
  (the window warns, with the number of measurements).
* The file is written atomically and the previous version is kept as `assets.json.bak`; a damaged file is reported and
  **never overwritten**, so it can be repaired by hand. Keys the program does not know are kept.
* **Scan or type a code** in the box at the top: a USB barcode scanner types the code (`OLA:CBL-0042`) like a keyboard, in
  any case and with or without `OLA:`, and the card is selected. A code that is not in the registry says so.

### In the measurements

The editors of the cable, amplifier and [attenuator](RF-Measurements#attenuator-att) measurements, and the correction of the others (a cable or a pad taken out of the
result), have a field **"... from the registry"**. The device under test of the other measurements is a [DUT](#devices-under-test-dut-the-archive):
pick the code, type it or scan the label. The name field is filled from the card if it is empty (a name you typed is kept).
A code that is not in the registry is a warning, not an error; something that is not a code marks the field.

When a run starts, **the card as it is that day** is saved in the header of the run next to the code (`assets`). If the
cable is renamed or its length corrected later, the old runs still say what it was. The **Measurements** column of the
registry counts the runs found by code in the runs folder of the open project; **History...** lists them (date,
measurement, result), **Compare...** puts their curves together in the [comparison tool](Comparing-Results#comparing-results-tools--compare-results) and **Trend...** shows how a figure
of the measurements (the loss of a cable) changes with the date, with a verdict before the cable is out of use ([How a cable ages: the loss against the date](#how-a-cable-ages-the-loss-against-the-date)).

**A measurement that fails is not kept.** When a run ends as *failed* its file (and the folder of its waveforms) is deleted, so the
history of a cable or of a device holds only measurements that say something; the error stays in the log and in the run window, which
says that the measurement was not saved. A run that you **stop** is kept (it has data). To keep the failed ones too, tick *Keep the
measurements that failed* in the **Settings**.

**Delete...** in the history removes the selected measurements (one or several rows) from it: after asking, the run file and its
waveform files are **deleted for good**, and the count in the registry follows when the history is closed. Only run files are
deleted (anything else is refused). The same button is in the list of the runs of a project (*Measurements* tab). The same window is
used for the devices under test (*Tools > DUT*).

### Labels

**Label...** on one or more selected cards opens the label window. A label has:

* the **code**, big and bold, always;
* a **QR code** holding `OLA:CBL-0042`. It is a normal QR code (not a *Micro* QR code, which many readers do not read);
  its modules must print at least 0.3 mm: a QR code too small for the label is flagged and can be left out;
* up to ten more lines: name, what it is, the **key figures** (an attenuator `10 dB, 6 GHz, 2 W`, an amplifier `20 dB gain`), connectors, length, date, **latest measurement** (for example
  `0.6 dB @ 868MHz, 2026-11-03`, from the newest run of the object; it is only as current as that run, so print it again after a
  new measurement), owner, serial number, notes. Lines that do not fit are left out from the end (notes first) and
  listed under the preview, never hidden silently.

Formats: a **single label** (50 x 25, 40 x 20, 62 x 29 mm for a Brother QL tape, 70 x 37), a **flag** for a thin cable
(60 x 15 mm: the same text either side of a dashed fold line; wrap it round the cable and stick it to itself; no QR code on
a flag narrower than 8 mm, the code is written larger), or a **sheet of labels** for a normal printer (A4: 3 x 8, 3 x 7, 5 x 13,
2 x 7), with the number of places **already used** so a partly used sheet can be finished.

*Save PDF* writes every label at its **real size** (one page per label, or one A4 page per sheet); *Save image* (PNG, 300 dpi)
and *Save SVG* write the label on show. Print the PDF with the printer's own program at **100 %** (not "fit to page"). The
program does not drive printers itself.

The QR code needs the `segno` package (`pip install segno`, in `requirements.txt`); without it the window says so and
a label without the QR code still works.

### The label of each kind (Label design...)

You print on one label size (a roll, a sheet of one format), so the size is set **once** for every kind and each kind has its
own design. **Label design...** in the label window opens the tool; the first format of the label window, **By type**, draws each
card with the design of its kind at that size (QR and border can be switched off for one printing).

* **Size**: width, height, single label or flag, margin, QR code, border. The same for every kind.
* **Kinds**: cable, attenuator, amplifier, adapter and the devices under test (antenna, filter, converter, generic). Each has a
  **ready-made design** that works as it is: cable `{id}`, `{name}`, `{connectors}  {length}`, `{last_measurement}`; attenuator,
  amplifier `{id}`, `{name}`, `{specs}`, `{connectors}`, `{last_measurement}`; adapter `{id}`, `{name}`, `{connectors}`,
  `{last_measurement}`; the devices `{id}`, `{name}`, `{version}`, `{specs}`, `{last_measurement}`. A kind you do not touch keeps it.
* **Automatic**: write the lines yourself (one per row, same rules as the templates below); the program stacks them and shrinks the
  text to fit.
* **Manual**: every text and the QR code is an **element with a position in mm** (x, y of its top left corner), the **width** the
  text may take (it shrinks to fit, then is cut with an ellipsis and the window says so), the **letter height** (for the QR code, the
  side of its square), bold and alignment (left, centre, right). Click an element in the preview and drag it, or type the numbers.
  *Start from the automatic layout* turns the lines into elements exactly as they were drawn. A text outside the label, a QR code
  whose modules would print below 0.3 mm and a text that was cut are listed under the preview. A flag is always automatic.
* **Boxes and lines**: *Add box* draws a **frame** (corner x, y, width, height, line width, optionally dashed) round texts or round
  the whole label; *Add line* a **rule** from x, y to x + width, y + height (height 0: horizontal; width 0: vertical), also
  dashed, for a separator or a fold mark. Click them in the preview and drag, like the texts; thin ones are easy to pick.
* In every text you may use the places of the cards (see below) and the **attributes of each kind** with their unit:
  `{nominal_db}` (`10 dB`), `{max_frequency}` (`6 GHz`), `{length_m}`, `{connectors}`, `{topology}`, `{input_voltage}` ... plus
  `{kind}` and `{manufacturer}`. A text whose places are all empty is not printed.
* The size and the designs you changed are in the same file as the templates; a kind you did not change is not in it.
  *Back to the ready-made design* forgets your changes to a kind.

#### Small labels, and what the tool tells you

The layout works down to small labels (the size can be as small as 10 x 8 mm; a face of a cable flag as small as 5 mm). The tool
**guides** you with notes under the preview, in your language:

* **The QR code is left out when it does not fit.** By default (*Leave the QR code out when it does not fit*) a QR code whose modules
  would print under 0.3 mm, or that would leave less than 10 mm for the text, is not printed and the text gets the room; the note says
  how wide and high the design must be to have it (and, for a cable flag, how long the strip). A QR code that can fit is made as big as
  it needs to be. Untick the box to print it anyway: a small one is then flagged as a warning. A thinner cable leaves a bigger face
  and so the same strip gets its QR code back.
* **Lines that do not fit** are named (they go from the last one, the code is always kept) and the note says when only the code is left.
* **Text that would be hard to read** (under about 2.2 mm, 6 pt) is flagged, with the reason: use a bigger label or fewer lines.
* **A tall narrow label** (taller than 1.6 times its width) suggests writing the label turned by 90 degrees.

#### The layout is checked

Every label is checked after it is laid out (`ola.labels.layout_problems`) and what is wrong is listed under the preview: a **text
over another text**, a **text over the QR code**, a **text outside the label**, a **text crossed by a line** (a rule, a fold mark) or
by the **edge of a frame**. The automatic layout must never have any of these: a test lays out every kind at twelve sizes, with and
without the QR code, as a single label, a flag and a cable flag, with three cable diameters and the four rotations (also with the real
font of the system), and fails on the first overlap. In a manual design, where you place things, the list says what to move. Turned
texts are checked with their turned boxes. Texts are measured (the real font in the window, an estimate that errs on the long side
elsewhere) with a tolerance of 0.15 mm.

#### Label stocks, the printer and the orientation

* **Label stock** in *Label design...* fills the size from the labels people buy (50 x 80 and 40 x 30 mm for the CLabel at 203 dpi, 50 x 25,
  the Brother QL rolls...); any other size can be typed. The **width** is the side **across the tape** (X) and the **height**
  the side **along it** (Y): a label of 50 x 80 mm is 50 wide and 80 long.
* **Printer resolution** (203, 300 or 600 dpi) is kept with the size: the label window writes its images at it.
* **A tall label** (taller than 1.25 times its width) puts the **QR code on top, centred, and the text under it**, with the whole
  width for the text; a wide one keeps the code at the left. If the code fits neither way it is left out. A cable flag whose faces are
  tall (an 80 mm strip across a 50 mm tape) therefore gets the code above the text on each face.
* **Turn the output for the printer** (0 / 90 / 180 / 270 degrees, in the label window and in *Label design...*; it is kept with the size, like the resolution, so it is the same next time) turns the preview, the PDF, the images and the SVG: a cable
  flag is designed along its length (80 x 50 mm) and printed as 50 x 80 mm, which is how a printer that feeds the label along its
  long side takes it. Use 90 or 270 to choose which way the text reads. Sheets are printed as they are.

#### Writing in both directions (rotation)

* **Automatic design**: *Write the label turned by* 0 / 90 / 180 / 270 degrees (clockwise). The label is laid out on a label turned
  the other way and then turned, so a 12 x 40 mm strip gets text that runs along its length, with the QR code turned too.
* **Manual design**: each text has its own **rotation**: 0 (horizontal), 90 (reads from the top down), 180 (upside down), 270 (reads
  from the bottom up). The position x, y is the top left corner of the box the text takes **after** turning (a text on its side has a
  tall narrow box: its width is the length it may take, now vertical), so a rotated text is dragged and positioned like any other.
  *Start from the automatic layout* resets the rotation of the design: turn the texts you want one by one.

### Using the labels with other programs

The program does not drive printers; it writes files that other programs print:

* **PDF** at the real size, one page per label (or per sheet): print it at 100 % with the printer's own program or from the command
  line with CUPS (`lp -o fit-to-page=false labels.pdf`), which is how Linux and macOS drive most label printers.
* **SVG** in millimetres (1 unit = 1 mm, `width`/`height` in `mm`, plain `<text>`, `<rect>`, `<line>` and `<path>`): opens in
  **Inkscape**, LibreOffice Draw and any SVG editor, where a label can be touched up; rotated texts are ordinary `rotate()` transforms.
* **PNG** at the dpi of your printer (203, 300 or 600; the real size in millimetres is written in the file): the images the command-line
  printing programs take, such as `brother_ql` for the Brother QL printers and `ptouch-print` for the P-touch ones.
* **gLabels** (*Save gLabels file*): a `.glabels` document of gLabels 3 (https://github.com/jimevins/glabels). It has its own
  template (a roll label of the size of the label, part number `OLA-<width>x<height>`), so nothing has to be installed in gLabels,
  and the texts, frames and lines are objects you can still move and edit there. The QR code is made of filled squares (one per run
  of dark modules), so it is the same code the program shows. Text boxes are placed so the text lands where it does in the PDF
  (within about 0.4 mm: gLabels uses its own font, *Sans*); a turned text is turned by gLabels' own matrix. gLabels 3 has no dashed
  lines: the fold marks of a flag label are written solid and keep their place. *gLabels templates...* writes the label stocks (the
  sizes in the list of the tool and the label on show) as a `.template` file: put it in `~/.config/libglabels-3.0/templates/` and
  gLabels lists them under *Open Lab Automation* in its *New label* dialog.
* **Save every label as a file** (SVG, PNG or gLabels) writes one file per label in a folder, named with its code (`CBL-0042.png`),
  for programs that take one image per label. Sheets are written one file per page.

The gLabels files are checked in the tests against the DTD of gLabels 3.4 and printed with `glabels-3-batch` (both when installed);
the other formats are the ones those programs read and have not been tried with them yet (see the test list in the README).

### The label for a cable (flag)

For a cable choose the layout **Flag for a cable (from its diameter)** in *Label design...*: you give the **size of the label** (the
strip you print on: width is the length of the strip, height the tape width) and the **diameter of the cable**; the program splits the
strip so that you can put it on the cable as a flag.

```
|<-- round the cable -->|<--- face --->|<--- face --->|
|   (blank, adhesive)   |  the design   |  the design  |
                        ┆ dashed: base  ┆ dashed: fold
```

* **Round the cable**: the circumference, `pi x diameter`, plus the **overlap** (3 mm by default) so that the strip sticks to
  itself. This part is left blank.
* **The flag**: what is left is cut in two equal **faces** with a 1 mm fold between them; the **same design** is printed on both,
  so it can be read from either side. Two **dashed lines** are drawn full height: one where the wrap ends and the flag begins
  (the base) and one at the **fold**. Wrap the blank part round the cable, then fold the flag at the dashed line with the adhesive
  sides together.
* **End that goes round the cable**: left (default) or right of the strip.
* The window says how long each part is and the **shortest label** for that cable with faces of 12 mm. A strip too short for the
  cable (faces under 5 mm) is refused and says how long it must be; a text that does not fit its face is cut and listed.
* The design of the kind is drawn as a label of the size of **one face**: with manual positions, x and y are measured from the left
  top corner of a face. The QR code is optional (a face is narrow: with it the text has little room).

### Your own label templates

**Templates...** in the label window opens the editor of your own formats, kept in one file shared by all projects
(`~/.open_lab_automation/label_templates.json`, or the file named by `OLA_LABEL_TEMPLATES`). A template has a **name**, a
**size** in mm (width 10-300, height 8-200), the layout (**single label** or **flag**), the margin, QR code and border on or
off, and the **lines**: one text per row with the data of the card between braces.

* The places are `{id}`, `{name}`, `{version}`, `{description}`, `{specs}`, `{connectors}`, `{length}`, `{date}`,
  `{last_measurement}`, `{owner}`, `{serial}` and `{notes}`; the menu under the box inserts one. `Rev {version}`, `S/N {serial}`
  and `{owner} - {date}` are lines. `{serial}` is the bare number (the built-in line adds `S/N`).
* A line whose places are **all empty** is not printed (a card without a version has no `Rev` line); one empty place among
  others leaves no gap. A name between braces that is not in the list is an error.
* A line must show the code `{id}`: that line is the big bold one. The QR code always holds `OLA:<code>` and its content cannot be
  edited, so a scan always gives the code back (at most 12 lines of 80 characters).
* Lines that do not fit are left out **from the end** and listed under the preview, as for the built-in formats.
* *New* copies the format selected in the label window (a built-in one or one of yours) as a starting point. A template that is
  not valid is not saved and the window says why; a damaged file is reported and never overwritten. The templates are listed in
  the format box (QR and border can still be changed there); the sheets keep the lines of the built-in format.

### Not done yet

Reading a QR code with a camera (a USB scanner that types the code works). The trend of a cable's loss is in [How a cable ages: the loss against the date](#how-a-cable-ages-the-loss-against-the-date); an efficiency run
names its converter under test as a name typed by hand (see [Efficiency measurement (.eff)](Power-Measurements#efficiency-measurement-eff)); the devices under
test have their own archive, not this registry ([Devices under test (DUT): the archive](#devices-under-test-dut-the-archive)).

---

## Devices under test (DUT): the archive

*Source in the repository: [`docs/duts.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/duts.md).*

A **DUT** is what is tested in a measurement: an antenna, a filter, a converter, anything else. It is **not** part
of the set-up of the measurement, so it is kept apart from the **components** (cables, low-noise amplifiers,
attenuators and adapters, see [Cables and devices: codes, cards and labels](#cables-and-devices-codes-cards-and-labels)), which sit in the signal path, have an effect on the
measurement and can be used for a correction or de-embedding. A DUT is **optional**: a measurement can be made without
naming one, and then nothing is remembered about it.

The design and the stages are in [`PLAN.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/PLAN.md#12-devices-under-test-dut-archive). This page describes what is
built. The logic is in [`ola/duts.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/duts.py) (no Qt); the windows are `DutsDialog`, `DutEditDialog` and
`DutVersionsDialog` in `frontend/ui/`. The measurements name their DUT from the archive ([below](#in-a-measurement)); the
efficiency file takes a DUT, a version and a [variant](#the-variant-of-a-run) too.

### The window

*Tools* > **DUT...** (or `python -m frontend.ui.DutsDialog`). The list shows the code, the category, the name, the
version in use now, what it is, the date and whether the DUT is active or retired; it can be filtered by category and a
retired DUT can be hidden.

* **New... / Edit...**: the card. A new DUT asks for the category first (it suggests the details) and, if wanted, its first
  version.
* **Versions...**: the versions of the selected DUT: add one (free text and an optional note), retire one or bring it back.
* **Retire / Delete**: a retired DUT stays in the list, greyed, and in its old results; deleting asks first and the code is
  not given again.
* **History...**: the measurements made on the selected DUT, found by its code (and by the codes it had before), with
  *Compare* ([Comparing results (*Tools* > *Compare results*)](Comparing-Results#comparing-results-tools--compare-results)). The *Measurements* column counts them in the runs folder of the open project.
* **Label...**: the labels of the selected DUTs, with the window of the components ([Cables and devices: codes, cards and labels](#cables-and-devices-codes-cards-and-labels)): the code, a QR
  code, the name, the version, the key figures of its category (an antenna: frequency range and gain; a filter: type and
  frequency; a converter: topology, input to output voltage and power) and the latest measurement.
* **Scan or type a code**: a USB barcode scanner types `OLA:DUT-0001` in the box and the DUT is selected. The code a card had
  before the move from the components (`ANT-0003`) finds it too.

### The card

* **Code**: `DUT-0001`, one sequence for every category, never used again, not even after a deletion.
* **Name**: chosen by the user to recognise it (`Pippo`); **category**: `antenna`, `filter`, `converter` or `generic`; a
  description, manufacturer, serial number, owner, notes and *details* that depend on the category (an antenna: frequency
  range, connector, gain; a filter: type, frequency, connectors; a converter: topology, input and output voltage,
  maximum power).
* **Versions**: any number, in the order they were made. A version is **free text** (`rev A`, `RFB`, `V01`), written
  the way it is used in the lab. The same text twice is refused (a capital or a space around it does not make another one).
  A version can be **retired**: it stays, so that its old results still make sense, and it is no longer the current one.
* **Identity (`uid`)**: as for the components, a random identifier that never changes, so a run keeps finding the DUT
  whatever its code.

The card is the card of a component with a list of versions, so the labels of the components
([`labels`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/labels.py), QR `OLA:DUT-0001`) print a DUT without a layout of their own. The lines a DUT label shows by
default are still to be defined.

### The file

One JSON file for **all projects**: `~/.open_lab_automation/duts.json`, or the file named by the environment variable
`OLA_DUTS_FILE`. It is written like the registry of components: atomically, the previous version kept as `duts.json.bak`,
keys it does not know kept, a damaged file reported and not overwritten.

```python
from ola.duts import DutRegistry

archive = DutRegistry()
dut = archive.create("converter", "Pippo", version="rev A")      # DUT-0001
archive.add_version(dut.id, "rev B", "new inductor")
archive.current_version(dut.id)                                  # "rev B"
archive.find("OLA:dut-1")                                        # a QR or a scanner gives the code
```

### In a measurement

The measurements whose subject is a device under test (`return_loss`, `antenna`, `filter`, `bode`, `regulation`, `ripple`
and `resistive_efficiency`) take, in `device` (in `filter` for the filter measurement):

| Key | What |
|---|---|
| `dut_id` | the code of a DUT of the archive (`DUT-0001`); optional: a measurement can be made without naming one |
| `version` | the version of that DUT, free text; optional |
| `label` | the name written in the results; filled from the card when it is empty |

In the editor of each of them there are two fields: **Device under test (DUT archive)**, with the cards (the antenna form
only offers antennas, the filter form only filters), and **Version of the DUT**, which lists the versions that are not retired
and puts the one in use now when a DUT is chosen. The version can be typed too: a name the DUT does not have is a warning, not an
error. `amplifier`, `tdr`, `cable` and `attenuator` do not name a DUT: what they characterise is a component, so their
`device` stays a code of the registry of components (`asset_id`).

The header of every run keeps the **card of that day** with its versions (`"duts": {"DUT-0001": {...}}`), as it does for the
components, so a result says which device it was made on and in which version, whatever happens to the card later; the
comparison tool names the run after it. A file made before the archive names its device with an `asset_id`: it works as it
did, and the editor offers it again as a `dut_id` once the card has moved (below).

### The variant of a run

The same DUT, in the same version, is often measured more than once with a small change in between: a part changed in the
bill of materials (`R100 = 100 ohm`), a fan switched on or off. That is a **variant** of the run, not a new version of the DUT.
It is a few named values, written in the editor one `name = value` per line (the field *Variant of this run*, under the
version) and stored in the file as `device.variant` (`filter.variant` for the filter):

```json
{"device": {"dut_id": "DUT-0001", "version": "rev A", "variant": {"R100": "100 ohm", "fan": "on"}}}
```

* It is **optional**, and free: the names and the values are text (a number is kept as text too). A line that is not
  `name = value`, with no name or no value, or a name twice, marks the field and writes nothing wrong.
* The header of a run keeps the parameters of the file, so **the variant stays with its results**. The comparison tool shows
  it in the label of the run (`DUT-0001 Pippo [R100=100 ohm, fan=on] - 2026-11-03`), and the history of a DUT has a
  *Variant* column when any of its runs has one.
* In the editors the variant is a **table** (name, value) with *Add row* and *Remove*, and a list of the names used before.
* **At every start** of an efficiency (`.eff`, `.rfe`), regulation or ripple measurement that names a DUT, the program asks
  *what is different since the last run*: a table with the variant of the **last run of that DUT** already filled in (the
  file's variant if there is none), the names of the earlier runs to choose from, and *Start* / *Cancel*. The answer is the
  variant of **that run only**: it goes in the header of the run, and the measurement file is not changed. A run without a
  person (unattended) does not ask. The other measurements keep the variant of their file.
* You can also change it by editing the measurement file, or keep one measurement per variant in the project.
* The comparison does not group by variant yet.

### The efficiency file

The efficiency measurement has no form: its editor has the same fields in the box under the name of the parameters. In the
file, `device` takes, all optional: `name` (written by hand), `dut_id` (a code of the archive), `version` and `variant`:

```json
{"device": {"name": "Pippo", "dut_id": "DUT-0001", "version": "rev A", "variant": {"fan": "off"}}}
```

Choosing a DUT in the editor fills the name and the version in use if they are empty; a name or a version already typed is
kept. The header of the run keeps the card of that day, as for the other measurements.

### Moving the antennas and filters from the components

Antennas, filters and the generic `DUT` cards used to be in the registry of components. At the start of the program
`archive.migrate_from(components)` moves them (kinds `antenna`, `filter`, `other`), and a message says how many moved:

* the card keeps its data and its `uid`, so the runs it was measured in still find it;
* it gets the next `DUT` code, and the code it had goes to `former_codes`: **a label already stuck on the antenna
  (`ANT-0003`) still finds the card**. A card that already has a `DUT` code keeps it, unless the archive has that code for
  another device;
* the archive is written first and the components after, so a stop in the middle loses nothing, and doing it again moves
  only what is left. The registry of components keeps its `.bak`. The registry of components has no antenna, filter or
  generic kind any more.

---

## How a cable ages: the loss against the date

*Source in the repository: [`docs/trend.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/trend.md).*

Every run keeps the code of the cable it measured ([Cables and devices: codes, cards and labels](#cables-and-devices-codes-cards-and-labels)), so all the measurements of a cable can be found
again. Its **loss** normally stays the same for a long time and then grows, as a connector wears, the braid corrodes or the
cable is bent once too often. This follows it: a figure of the measurements against the date, a straight line through them and a
verdict that is given **before** the cable is out of use.

The logic is in [`ola/trend.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ola/trend.py) (no Qt); [`scripts/cable_trend.py`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/scripts/cable_trend.py) runs it from a
terminal.

### What it uses

* The finished runs of the **cable measurement** ([Cable characterization (.cbl)](RF-Measurements#cable-characterization-cbl)) whose header names the code (`CBL-0042`), found in the folders
  you give (the `runs/` of the project). A run that did not finish, a run of another kind of measurement and a run without the
  figure are left out.
* **One figure** of the summary row of those runs: `max_loss_db` (the worst loss, by default) or the loss at a frequency of
  interest (`loss_868MHz_db`, `loss_868MHz_db_per_m`). `--list-figures` shows which ones the runs have.
* The date of each run, from its file name.

For the trend to mean something every measurement should have the **same sweep and the same calibration** (the same frequencies of
interest): a different sweep changes `max_loss_db` by itself.

### The line

A least-squares line through the points gives the **rate** (per year, with its uncertainty) and the scatter of the points around
it. The change counts as real only if the slope is more than **twice its uncertainty**: a few measurements that differ by the noise
of the VNA are *steady*, not aging. With **fewer than three** measurements, or all within half a day, there is not enough to say
anything and the answer is `NOT ENOUGH DATA`.

### The verdict

| | When |
|---|---|
| `FAIL` | the last measurement is **past the limit**; or the real rate of change for the worse is above `max_rate_per_year` |
| `WARNING` | the line **reaches the limit** within `warn_within_days`: the date it does is given |
| `PASS` | none of the above |
| `NOT ENOUGH DATA` | too few measurements to draw a line (and nothing already past the limit) |

All three options are optional. `higher_is_worse` is true for a loss; it is false for a figure that must stay high (a return
loss): then the limit is a floor and a falling value is the one that ages.

```bash
python scripts/cable_trend.py CBL-0042 runs --figure loss_868MHz_db --limit 3 --max-rate 0.5 --warn-days 90
python scripts/cable_trend.py CBL-0042 runs --list-figures
python scripts/cable_trend.py CBL-0042 runs --csv trend.csv
```

```
loss_868MHz_db: WARNING: +0.62/year (worse), last 1.58 of 4 measurements
  +0.62 +/- 0.03 per year, scatter 0.011
  2026-01-01 10:00  1.2  cable_CBL-0042_20260101_100000.jsonl
  ...
  - at this rate it reaches the limit 3 on 2028-03-05 (in 410 days)
```

The exit code is 0 for `PASS`, 1 for anything else, 2 for a request that cannot be used.

### In the registry window

In *Tools* > *Cables and devices* ([Cables and devices: codes, cards and labels](#cables-and-devices-codes-cards-and-labels)), **History...** of a cable has **Trend...**: the same, drawn. Choose the
figure, tick the limit, the fastest change accepted and the warning window if you want them, and *A lower value is worse* for a figure
that must stay high. The plot shows the measurements against the days since the first one, the line through them (continued to the
limit when it gets there) and the limit dashed; under it the text above. **Save as CSV...** writes the series.

### Not done yet

The trend is not printed on the label of the cable (a label is printed once, the trend changes with every measurement), and a
straight line is all there is: a cable that is steady and then falls off a cliff is seen only after the cliff. It follows one figure at a time and does not compare cables
with each other (that is [Comparing results (*Tools* > *Compare results*)](Comparing-Results#comparing-results-tools--compare-results)).
