Design documents of features that are partly or not yet implemented. They record the decisions taken.

**On this page:**

- [Instrument identity, saved measurements and compatibility (proposal)](#instrument-identity-saved-measurements-and-compatibility-proposal)
- [Shared archive of projects and measurements (proposal)](#shared-archive-of-projects-and-measurements-proposal)

---

## Instrument identity, saved measurements and compatibility (proposal)

*Source in the repository: [`docs/proposals/instrument-identity.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/proposals/instrument-identity.md).*

Status: the proposal has been largely implemented (`ola/identity.py`, `ola/compat.py`, `ola/role_mapping.py`,
`ola/project_rename.py`, `ola/vna_calibration_flow.py`; see the README). This file is kept as the design record:
the decisions taken in the discussion with the project owner are marked **Decided**.

### Goal

A project must be portable **between people**: the owner sends the project file to a friend who
runs the same measurements with *their own* instruments. At the same time every measurement that
was already made must stay linked to the apparatus that made it, and a calibration must never be
used with an instrument it was not made for.

Today a measurement names an instrument by its `instance_name`, and a run file keeps only that
name (`bindings`). A name is a label that can be changed or reused; it says nothing about which
apparatus was used, with which calibration.

### Model

| What | Refers to | Changes when the name changes or the project is passed on? |
|---|---|---|
| Measurement to do (measurement file) | a **role** (`vna`, `psu`...) and what it needs | no |
| Who fills a role (`.inst`) | an instrument of the project, by name | yes: it is what the friend replaces |
| Calibration (`.cal.json`) | **one apparatus**, by its serial number | no: with another serial it is not used |
| Measurement already made (run file) | a **snapshot** of the apparatus used | never: it is history |

#### Serial number

**Decided.** The serial number is **always read from the instrument** (the 4th field of `*IDN?`,
or what a driver reads from the device), never typed by hand. If an instrument cannot give one,
the run says "not available". **Manual instruments have no serial** (they can be anything) and
nothing is asked for them.

The key `serial` of an `.inst` entry already means the RS-232 settings; the identity is *not*
stored in the `.inst`, it is read at connection and kept in the handle (`handle.identity`).

#### Snapshot in the run file

The header of a run gets, next to `bindings`:

```json
"instruments": {
  "vna": [{
    "name": "VNA",
    "model_id": "VNA_Zenko_LiteVNA62",
    "serial_number": "1234567",
    "calibration": {"file": "calibrations/VNA_20261106.cal.json", "kind": "ONE_PORT",
                    "date": "2026-11-06T12:00:00", "sweep": {"start": 5e4, "stop": 6e9, "points": 201}}
  }]
}
```

Manual instruments appear with their name and type only. Runs written before this change have no
snapshot and are shown as they are. The snapshot is never rewritten, not by a rename, not when the
project is opened on another computer.

#### Calibration per apparatus

A calibration record gets `serial_number`. When a VNA is connected, the calibrations of the project
for **that serial** are the only candidates: a software calibration is restored automatically if
the sweep is the same; otherwise the user is asked to calibrate. A calibration made for another
serial (the owner's, in a project received from the owner) is kept in the folder and shown in the
list, but never applied.

### Compatibility when another instrument fills a role

Separate **what the instrument can do** (characteristics, from the library) from **what the
measurement needs** (application). A multimeter that reads 100 V at most is fine for a measurement
of 40 V even if the previous one read 200 V.

#### The need is learned, modules declare nothing

**Decided.** A measurement module does not declare requirements (that would add complexity to every
module). The need of a role is learned from the use:

- **Before the first run** the need is the characteristic of the instrument that was defined for the
  role: a multimeter of 200 V gives a need of 200 V. Any instrument with less than that is reported
  as lower than the previous one.
- **After a run** the need becomes **the largest value read by the instrument during the run, plus
  20 %** (the margin is one constant, `NEED_MARGIN = 1.2`). The need is the largest over the runs of
  the measurement, so it never shrinks. The 200 V multimeter that only read 33 V gives a need of
  39.6 V, and a 100 V multimeter is accepted without a word.
- A new measurement has no runs, so it starts from the first rule.

What is read is recorded by the instrument handle itself (no help from the modules): for every
numeric result of a query call it keeps the largest absolute value per logical call
(`read_voltage`, `read_current`, `read_power`, readings of a datalogger or multimeter, the voltages
of an oscilloscope waveform...). At the end of the run this goes into the `end` record of the run
file (`"observed"`), and each logical call is tied to one characteristic (`read_voltage` ->
maximum voltage, `read_current` -> maximum current, `read_power` -> maximum power...).

#### Two levels of answer

1. **Blocking** (the measurement cannot be made): the sweep of a VNA outside the frequency range of
   the model, fewer ports than needed, an S-parameter the model cannot measure, more points than
   it allows. The pop-up says *"Adjust the sweep to stay inside the frequency range of the
   instrument"* and shows both ranges: the previous instrument's and the new one's. The run does
   not start until the sweep is changed.
2. **Warning** (a pop-up, the user decides *Continue* / *Cancel*): a characteristic of the new
   instrument is lower than the **need** of the role. The pop-up shows the three values: the limit
   of the new instrument, that of the previous one and the need. *"The maximum voltage the
   multimeter can read (100 V) is lower than that of the previous instrument (200 V); the
   measurements made so far needed up to 39.6 V."* When the new instrument is not lower than the
   need, nothing is shown.

**Decided:** this applies to **all** categories. When the user continues, the accepted differences
are written in the run header (`"accepted_differences": [...]`).

#### Characteristics compared, by category (from the library `capabilities`)

| Category | Compared |
|---|---|
| Power supply | max voltage, max current, max power, number of channels |
| Electronic load | max voltage, current, power, operating modes |
| Oscilloscope | bandwidth, sample rate, memory depth, number of channels, vertical resolution |
| VNA | frequency range, ports, measurable S-parameters, max points, calibration kinds (**blocking**: range, ports, S-parameters, points) |
| Multimeter | functions, voltage / current / resistance ranges, integration time |
| Datalogger | number of channels, modules |
| Switch unit | slots, modules |

A manual instrument has its own limits in the `.inst` (`max_voltage`, `max_current`,
`max_power`), which are compared in the same way.

### Renaming an instrument

Renaming updates the measurement files of the project that name it, after a preview ("N
measurements will be updated"); run files are not touched (they have their snapshot).

### Opening a project from someone else

Roles without a usable instrument are listed when the project is opened or a measurement is
started; for each the application proposes the user's instruments of the right category, runs the
compatibility check above, and remembers the choice in the user's own `.inst`. Calibrations of
another apparatus are not applied (see above).

### Steps (one pull request each)

1. **Identity and snapshot:** read the serial at connection, `handle.identity`, the snapshot in the
   run header, `serial_number` in the calibration record. No change of behaviour.
2. **Rename with update of the measurements**, with preview.
3. **Observed values and need:** the handle records the largest value read per call, the `end` record
   of the run keeps it, and the need of a role is computed (largest over the runs + 20 %).
4. **Compatibility at start, power supplies, loads, oscilloscopes, multimeters, dataloggers**
   (everything the efficiency measurement and the other multi-instrument measurements use):
   warning pop-up (five languages), `accepted_differences` in the run.
5. **Compatibility at start, VNA:** blocking on the sweep, with both frequency ranges shown;
   `sparameters`.
6. **Calibration per serial:** automatic restore of a software calibration when serial and sweep
   match.
7. **Roles of a received project:** the choice of the instruments of the user.

Points 1, 3 and 4 touch `ola/runs.py`, `ola/runner.py`, `ola/instrument_handle.py` and
`ola/project_session.py`, which are shared with the measurement work.

---

## Shared archive of projects and measurements (proposal)

*Source in the repository: [`docs/proposals/shared-archive.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/docs/proposals/shared-archive.md).*

Status: proposal, **not to be implemented yet**. Decisions taken in the discussion with the project
owner are marked **Decided**. Section 6 lists the few small changes done *before* the archive, because they are cheap now and
expensive later (done).

### Goal

A team that works on the same projects needs to see and reuse each other's work: setups, measurements
already made, and the registry of cables and devices. The software has two modes:

- **Local**: everything lives on this computer (today's behaviour, stays the default).
- **Archive**: one shared place that holds the projects of the team. The user can *publish* a local
  project to it and open a project from it.

### Decisions

- **Decided.** One archive for a whole team, holding **all its projects and the registry of cables and
  devices** (one archive = one team, as one repository per team in a company).
- **Decided.** Everything the user publishes is readable by everyone who can reach the archive.
- **Decided.** Same network or VPN: no need to solve geographic distribution. The first backend is a
  **shared folder** (NAS, SMB/NFS); a server or git backend can come later behind the same interface.
- **Decided.** Nobody edits the same thing at the same moment. Conflicts are rare and must be
  *detected and shown*, not prevented by complex machinery.
- **Decided.** Publishing from a local project is the main flow. How versions are compared is in §3.
- Users and permissions: left for later (§7).

### 1. What already helps

| Existing piece | Why it matters |
|---|---|
| A project is a self-contained folder; file names are plain names (`check_plain_filename`) | The archive can hold the same folders; no absolute paths to fix. |
| Runs are append-only JSON Lines with a unique `run_id` | Runs never conflict: publishing them is a copy of the files that are not there yet. |
| Run headers keep a snapshot of the instruments and of the cards of that day (`ola/identity.py`, `snapshot`) | A run read by a colleague is still meaningful. |
| `ola/role_mapping.py`, `ola/compat.py` | A colleague runs *my* measurement with *their* instruments, and is warned if theirs is weaker. |
| Calibrations belong to one serial number | A shared calibration is never applied to the wrong apparatus. |
| `OLA_ASSETS_FILE` | The registry can already be moved to a shared folder. |

The old PostgreSQL storage of the **efficiency** flow (`ProjectDatabaseManager.py` and the
*Database configuration* dialog) was removed in November 2026: the new engine never used it.

### 2. What is missing

1. A place and a notion of "archive" (settings, list of projects).
2. A **stable project identity**: today a project is its folder and its name, and both can change.
3. **Who and where** in every run: no author, host or software version in the header.
4. **Unique run file names**: `<stem>_<date>_<time>[_n].jsonl` can collide between two people.
5. **Safe writes**: `Project.save()` writes in place (not atomic) and nothing notices that the file
   changed under us; the registry has no lock, and two people can be given the same code.
6. A **version model** for the files that change (§3).
7. A searchable **index** of the runs (the folder scan of `index_runs` does not scale on a network).

### 3. Versions: what "publish" does

Two kinds of content:

- **Append-only** (runs, calibration records): no versions. Publish copies what is missing; the
  `run_id` decides. Nothing to resolve.
- **Editable** (project file, instrument file, measurement files, golden samples, registry cards): they
  have *revisions*.

**Revision** = content hash + author + date + optional note. The archive keeps every revision of
an editable file (`history/`), so **nothing is ever lost or deleted by publishing**; "current" is only
a pointer.

A local project remembers where it came from in a small file in its folder (`.ola-origin.json`:
archive id, project id, and for each editable file the revision it was based on). Publishing compares:

| Archive head vs. my base | Meaning | Action |
|---|---|---|
| head = my base, I changed the file | I am the only one who changed it | publish: new revision |
| head = my base, I did not change it | nothing to do | skip |
| head != my base, I did not change it | someone else updated it | *update* the local copy |
| head != my base, I changed it | **conflict** | show who/when, what differs, and ask |

For a conflict the user chooses: **keep the archive's** (mine stays as a local copy), **replace with
mine** (becomes the new revision; the other stays in the history), or **publish mine as a new
measurement** (a copy under another name). The dialog shows a readable difference of the parameters
(not raw JSON). Publishing a project that is not yet in the archive just creates it.

Open: whether a revision can be marked **released / validated** so that the team measures with a
known-good setup (§7).

### 4. Layout of the archive (shared folder)

```
<archive>/
  archive.json                   format_version, name, created
  projects/<project_id>/         the project folder as it is locally
      project.json, *.inst, *.eff ...   current revision
      runs/<stem>_<date>_<time>_<run_id>.jsonl
      calibrations/, golden/
      .history/<file>/<revision>   old revisions
  assets/
      CBL-0042.json ...          one file per card
      history/
  index.sqlite                   optional, rebuildable cache (never the source of truth)
```

- **The files stay the source of truth**; any index can be rebuilt from them. A plain folder can be
  copied, backed up and read without the program.
- **One file per card** in `assets/`: a new code is allocated by creating the file in exclusive mode
  (`O_EXCL`), which fails if the file exists. Two people cannot get the same code and no lock is needed.
- The few places that need exclusion (publishing an editable file) use a lock marker created
  atomically (`mkdir`), with owner and expiry, so a crashed program does not block the team forever.
- All writes: temporary file + `os.replace` (atomic on the same share).

### 5. Phases

1. **Foundations** (§6) in local mode. Done.
2. `ola/archive.py` (no Qt): the `Archive` interface (`list_projects`, `open_project`,
   `publish`, `status`, history) and the shared-folder backend; the revision logic of §3; tests with
   two simulated users on one temporary folder (including crash during publish and a stale lock).
3. **Registry in the archive**: cards as files, allocation of codes, import of a local registry (§7).
4. **User interface**: archive settings, *Open from archive*, *Publish*, status of each file (new /
   changed / up to date / conflict), conflict dialog, author column in the run list.
5. **Index** (SQLite) for searching runs by measurement, author, date, DUT, state.
6. Later and only if needed: server or git backend, permissions, release marks.

### 6. Foundations (done, in local mode)

Implemented in the first step, tested in `tests/test_archive_preparation.py`:

1. **`project_id`** in the project file (a random UUID; given to a project that has none and saved;
   the name stays a label, renaming keeps the id).
2. **Who and where in the run header**: `author` (`$OLA_AUTHOR`, else the operating-system user),
   `host`, `software_version` (`ola/provenance.py`). A value that cannot be found is `"unknown"`.
   Still to do: a field in the settings window to declare the author.
3. **Unique run file names**: `<measurement>_<date>_<time>_<run id>.jsonl`. The `run_id` identifies
   one execution of a measurement (the measurement itself has its `id` `m1`, `m2`... in the project).
4. **Atomic writes** (`ola/fileio.py`) for project, measurement, instrument and calibration files and
   for the references rewritten by a rename; the registry uses it too (and keeps its `.bak`).
   The older editors in `frontend/ui` (`.eff`/`.was`/`.inst` dialogs) still write in place.
5. **`uid` and `former_codes` on every registry card**, copied in the snapshot a run saves.
   `ola.assets.runs_of` / `history(code, dirs, registry)` follow the object by `uid`, then by code
   and former codes for runs without a `uid`; two objects with the same code are never mixed.
6. **No absolute path in a project**: `attach_to_project` refuses a calibration outside the project
   folder (it used to store the absolute path), and a test checks the names a project lists.

Not done on purpose: archive settings, locks, history, index, user interface.

Note for the correction of a measurement (`resolve_correction`): it uses the **newest finished**
measurement of a cable by code. With two series of different frequency range the newest may not
cover the sweep; the choice should then take the range into account. To do together with the
registry in the archive.

### 7. Open points

- **Registry merge: "Upload my cables" (deferred: built with the archive, not before).** The
  foundations that it needs are already in local mode (`uid`, `former_codes`, the history found by
  `uid`), so nothing has to change when it is built. The procedure, as decided:
  - the program lists my cards and the archive's and proposes matches (same `uid`, else same code and
    kind and a similar description); for each of mine I answer **same object** or **different, import
    as new**;
  - *same*: the archive's card is kept (the first to arrive sets it); fields that differ are shown and
    I choose. My runs need no change: the history is found through the card, so the measurements of
    both people appear on the same cable; which one is used is a rule of the views (the newest, per
    kind of measurement and frequency range), not a merge;
  - *different*, code free in the archive: it keeps its code; code taken: it gets the next free code,
    the old one goes to `former_codes`, the measurement files of my projects are rewritten (as
    `project_rename` does for instruments), run files are never touched, and a sheet of labels to
    reprint is prepared. The QR code keeps holding the code, so only the cables that changed code are
    reprinted;
  - codes in the archive are allocated by creating the card file exclusively, so two people loading at
    the same time never get the same code.
- **Released revisions** (a validated setup for the team).
- **Users and permissions**: the declared author is enough on a shared folder (the file system gives
  read/write); a server would need real accounts. Roles (read only, editor, administrator) later.
- **Large waveforms**: traces are stored inline in the JSON. On a network share very large runs are
  slow; the binary sidecar mentioned in `ola/runs.py` becomes useful before the archive.
- **Offline**: a project opened from the archive is copied locally; publishing when the share is not
  reachable must fail with a clear sentence and lose nothing.
- **Archive version**: `archive.json` carries `format_version` so an old program refuses a newer archive
  instead of damaging it.
- **Legacy PostgreSQL code**: removed (November 2026); a server backend, if one comes, starts anew.
