# Continuous integration and automatic tests

The workflow `.github/workflows/ci.yml` runs on **every push to a branch other than `main`**, on
**every pull request** and by hand (*Actions → CI → Run workflow*). On `main` and on the version
tags (`vX.Y.Z`) the workflow *Package* runs these same jobs first and builds the packages only if
they pass (see [Packages](#packages) below). It needs no instrument: the hardware is
replaced by simulated transports, fake TCP instruments on `localhost` and pseudo-terminals.

## Jobs

| Job | What it checks | Fails the build |
|---|---|---|
| **Lint and translations** | `scripts/check_translations.py`; `flake8` on `ola/ tests/ scripts/`; syntax errors and undefined names everywhere; style report of the legacy code | yes (the legacy report does not) |
| **Documentation** | builds the documentation site with Sphinx, every warning is an error (broken link, page in no menu, docstring that cannot be read); the site is uploaded as an artifact. See [Building this documentation](documentation.md) | yes |
| **Tests (Python 3.12 / 3.13)** | `pytest` with coverage on the whole suite, but the tests marked `campaign` (the long part of the simulated bench, run by its own job); JUnit and coverage XML are uploaded as artifacts | yes |
| **Simulated bench** | every measurement on simulated instruments in every configuration (`scripts/simulated_campaign.py`) and a tour of every window (`scripts/simulated_screenshots.py`); the report and the pictures are an artifact, the result is in the summary of the run. It fails for a new problem **and** when a known defect is gone | yes |
| **Native transport (Rust)** | `cargo test`; builds the `ola_native` wheel with maturin and runs `pytest tests` with the native transport (serial/pty tests included); `rustfmt`/`clippy` are reported only | yes (fmt/clippy no) |
| **Against Instruments_LIB main** | the suite with the library moved from the pinned submodule commit to `Instruments_LIB` `main`: shows what the next submodule update will break | no (informational) |

The library repository (`Instruments_LIB`) has its own workflow: library data checks,
conformance, generated docs, and this application's test suite run against the library change.

## Stale runs

Two workflows keep the queue of the self-hosted runner short:

- `.github/workflows/cancel-stale.yml` cancels the queued and running runs of a branch when its
  pull request is closed (or merged) or when the branch is deleted, unless the branch still has an
  open pull request.
- `package.yml` builds a nightly only for the newest commit of `main`: an older commit stops in the
  first job (`meta`), and its tests do not run. A newer push to `main` also cancels the queued build
  of the older one (concurrency).

## Documentation site

The job *Documentation* builds the site in every language with `python scripts/build_docs.py`; every warning is an
error. The workflow `.github/workflows/docs.yml` publishes the site on GitHub Pages at every commit on `main`; it is
skipped until Pages is turned on in the settings of the repository. See
[Building this documentation](documentation.md#publishing-it).

## Packages

The workflow `.github/workflows/package.yml` builds the installable packages (Windows: installer
and zip; Linux: `.deb`, `.rpm` and tar.gz) and publishes them as GitHub releases:

- every commit on `main` updates the pre-release **`nightly`**;
- a tag `vX.Y.Z` creates the fixed release `vX.Y.Z`;
- a manual run only leaves the packages as artifacts of the run; ticking `skip_tests` in the form of
  *Run workflow* builds them without waiting for the tests (useful to try a change of the packaging while
  the runner is busy). A push or a tag always runs the tests first.

The package for Arch Linux is a `PKGBUILD` in `packaging/arch/`, checked by the workflow in an Arch
container and built by the user. Everything about the recipes, the checks done on the packages and
how to make a release is in [`packaging/README.md`](../packaging/README.md).

The build jobs can move to self-hosted runners with the repository variables
`PACKAGE_RUNS_ON_LINUX` and `PACKAGE_RUNS_ON_WINDOWS` (JSON, like `CI_RUNS_ON`). The Linux job
tests the `.deb`/`.rpm` in Docker containers; the Windows job needs Inno Setup 6.3 or newer.

## What the test suite covers

| Area | Files |
|---|---|
| Engine (`ola/`): transport, steps, planner, parsers, measurement runner, projects, registry | `tests/test_*.py` (pre-existing) |
| **Whole instrument library against the engine**: every call of every model plans, every logical value plans or is refused with CALL-002, maps use logical values, parsers and result steps exist, serial settings are valid, example `.was` files plan on every oscilloscope | `tests/test_library_integrity.py` |
| Example projects: valid files, referenced files exist, models are in the library | `tests/test_examples.py`, `tests/test_example_project.py` |
| `frontend/core`: validator, tools (incl. network diagnostics), translator, logger, error handler, `LoadInstruments` against the engine | `tests/test_core_*.py` |
| Error codes: every code used in the source is documented in `ERROR_CODES.md` | `tests/test_core_errorhandler.py` |
| Translation keys used by the code exist in every locale | `tests/test_core_i18n_logging.py` |
| Command-line tools (`check_translations`, `dry_run_call`, `instrument_shell --sim`) run as subprocesses | `tests/test_scripts_cli.py` |
| Documentation stays true to the code: docstrings on public `ola/` items, every `ola/` module in the README engine table, TRN/CALL codes in `ERROR_CODES.md`, relative links of README and `docs/` resolve, the example of `docs/measurement-modules.md` runs | `tests/test_docs.py` |
| Documentation site: every guide is in a menu, every module of `ola/` in the API reference, the links of the guides go to a page of the site or to a file that exists | `tests/test_docs_site.py` |
| Packaging files: versions agree (`pyproject.toml`, `appinfo.json`, `PKGBUILD`), the build recipes name files that exist, the version of a release comes from the tag | `tests/test_packaging.py` |
| Simulated instruments that answer the commands on the wire; every scenario of the simulated campaign (with the list of its known problems) and every part of the tour of the windows, see [Simulated bench](simulated-bench.md) | `tests/test_simulated_instruments.py` |
| The defects found with the simulated bench that are not in the campaign (run window, theme, limits of the outputs, forms): a guard for each one | `tests/test_known_defects.py` |
| GUI smoke tests: every window/dialog is built and shown offscreen with the example project, without error boxes; the main window opens a project | `tests/test_gui_smoke.py` |

Some checks keep an explicit list of **known gaps** (for example a model used by an example
project that is not in the library yet). The test fails both when a new gap appears and when a
listed gap is fixed, so the list is kept up to date.

## Running the tests locally

```bash
git submodule update --init
pip install -r requirements.txt
QT_QPA_PLATFORM=offscreen pytest            # whole suite
pytest tests/test_library_integrity.py     # only the library checks
pytest -m "not gui"                         # without the Qt widgets
pytest -m "not campaign"                    # without the long part of the simulated bench (over a minute)
OLA_LIBRARY=/path/to/instruments_lib.json pytest tests/test_library_integrity.py  # another library file
```

On Linux the Qt tests need the system libraries `libegl1 libgl1 libxkbcommon0 libdbus-1-3
libfontconfig1 libxcb-cursor0` (installed by the CI).

## When the process dies

A crash inside Qt or the C library ends the whole run: no test fails, the log ends with
`Fatal Python error` and the Python lines that were running. The jobs run pytest with
`--capture=sys --no-qt-log`, so what the C library or Qt wrote before (`malloc(): ...`, `QThread:
Destroyed while thread is still running`) is in the log too, just above: without the two options
pytest and pytest-qt lose it. `tests/test_crash_log.py` checks it.

One cause is known and cured: the garbage collector of Python destroyed closed windows while Qt was
changing the theme of the application. Every `setStyleSheet` or `setPalette` of the **application**
goes inside `changing_the_look()` (`frontend/ui/theme_utils.py`), in the tests too;
`tests/test_theme_change.py` checks it.

## Moving the jobs to a self-hosted runner

1. Register the runner (*Settings → Actions → Runners → New self-hosted runner*), Linux x64,
   with a label of your choice.
2. Create the repository variable **`CI_RUNS_ON`** (*Settings → Secrets and variables → Actions →
   Variables*) with a JSON value: `["self-hosted", "linux", "x64"]` or `"my-label"`. Without the
   variable the jobs use `ubuntu-latest`. Do the same in `Instruments_LIB`.
3. The runner must provide:
   * `sudo` without a password **or** the packages above plus `gcc` and `make` already installed
     (the setup step installs them when it can, otherwise it prints a warning);
   * internet access for `actions/setup-python` (downloads Python 3.12/3.13), pip, crates.io and
     the Rust toolchain.
4. For a public repository GitHub recommends not running pull requests from forks on
   self-hosted runners (*Settings → Actions → General → Fork pull request workflows*).

The shared setup (Python, system packages, Python dependencies) is in
`.github/actions/setup-ola/action.yml`.
