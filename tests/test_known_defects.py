# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""A guard for every defect found with the simulated bench (issues #180 to #203).

The defects of the measurements are scenarios of ``scripts/simulated_campaign.py`` (``KNOWN`` and
``SOLVED``). The tests of this file are for the others: windows, forms, limits of the instruments.

A test says what the program **should** do. While its issue is open it has ``@open_defect("#NNN")``:
it is expected to fail, and only with an ``AssertionError`` (a test that breaks for another reason
is a failure). When the defect is solved the test passes, which is also a failure
(``XPASS(strict)``): take the decorator away with the change that solves it, put ``@solved("#NNN")``
in its place, and from then on the test stops the defect from coming back.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

from .conftest import LIBRARY_PATH, REPO, needs_library

sys.path.insert(0, f"{REPO}/scripts")
import simulated_campaign as campaign  # noqa: E402
import simulated_screenshots as tour  # noqa: E402

FOUND = {f"#{n}" for n in range(180, 204)}  # the issues opened after the first campaign
GUARDED = {
    "#203": "test_measurement_core.py: test_stop_interrupts_a_wait_inside_an_instrument_call"
}
LANGUAGES = ("en", "it", "fr", "es", "de")
MODULES = Path(REPO) / "ola" / "modules"
READABLE = 4.5  # contrast of a text on its background (WCAG AA)


def solved(issue):
    """The test of a defect that was solved."""

    def mark(test):
        GUARDED[issue] = test.__name__
        return test

    return mark


def open_defect(issue):
    """The test of a defect that is still there (see the text at the top of this file)."""
    expected = pytest.mark.xfail(
        strict=True, raises=AssertionError, reason=f"{issue} is open; solved? see {__name__}"
    )
    return lambda test: expected(solved(issue)(test))


def test_every_defect_found_has_a_guard():
    guarded = set(GUARDED) | set(campaign.SOLVED.values())
    for listed in (campaign.KNOWN, tour.KNOWN):
        guarded |= {issue for issue, *_texts in listed.values()}
    assert FOUND - guarded == set()


# ---- what the tests need ------------------------------------------------------------------------
@pytest.fixture(scope="module")
def app():
    widgets = pytest.importorskip("PyQt6.QtWidgets")
    return widgets.QApplication.instance() or widgets.QApplication([])


@pytest.fixture(scope="module")
def run_file(tmp_path_factory):
    """``run_file(scenario)``: the file of a run of the campaign (made once)."""
    if LIBRARY_PATH is None:
        pytest.skip("instrument library not available")
    made = {}

    def make(name):
        if name not in made:
            folder = tmp_path_factory.mktemp("run")
            result = campaign.run_scenario(name, folder)
            files = sorted(folder.rglob("runs/**/*.jsonl"))
            if result["problems"] or not files:
                raise RuntimeError(f"{name}: {result['problems'] or 'no run file'}")
            made[name] = files[-1]
        return made[name]

    return make


@pytest.fixture
def saved_run(app, run_file):
    """``saved_run(scenario)``: the run window on a finished run, as opened from the list."""
    from frontend.ui.RunWindow import RunWindow
    from ola.run_replay import ReplayRunner

    opened = []

    def make(name):
        path = run_file(name)
        window = RunWindow(ReplayRunner(path), run_file=str(path))
        opened.append(window)
        window.show()
        window._tick()
        window._tick()  # the second one finds nothing new: the timer stops
        if window.model.state != "finished" or window._timer.isActive():
            raise RuntimeError(f"the run is not over: {window.model.state}")
        return window

    yield make
    for window in opened:
        window._timer.stop()
        window.close()


@pytest.fixture
def user(monkeypatch, tmp_path):
    """Settings and archives of a user that has nothing yet."""
    from PyQt6.QtCore import QSettings

    for name in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    for fmt in (QSettings.Format.NativeFormat, QSettings.Format.IniFormat):
        QSettings.setPath(fmt, QSettings.Scope.UserScope, str(tmp_path / "home" / "settings"))
    QSettings("LabAutomation", "App").clear()
    return tmp_path


@pytest.fixture
def dark_window(app, user):
    """The main window with the dark theme; the look of the application is put back after."""
    from frontend.ui.main_window import MainWindow
    from frontend.ui.theme_utils import changing_the_look

    look, declared = app.styleSheet(), app.property("ola_dark_theme")
    window = MainWindow()
    window.apply_theme("dark")
    yield window
    timer = getattr(getattr(window, "remote_tab", None), "measurement_timer", None)
    if timer is not None:
        timer.stop()
    window.close()
    with changing_the_look():
        app.setStyleSheet(look)
    app.setProperty("ola_dark_theme", declared)


def style(theme="dark"):
    """The style sheet of a theme, as the main window applies it."""
    assets = Path(REPO) / "frontend" / "assets"
    text = (assets / "styles" / f"{theme}_theme.qss").read_text(encoding="utf-8")
    return text.replace("@ICONS@", (assets / "icons").as_posix())


def tab(window, key):
    """Bring the tab with this title (its key) to the front and let the window work."""
    from PyQt6.QtWidgets import QApplication

    titles = [window.tabs.tabText(i) for i in range(window.tabs.count())]
    window.tabs.setCurrentIndex(titles.index(window._t(key)))
    for _ in range(3):
        QApplication.processEvents()


def pixels(widget):
    """The colours of the rows of a widget: ``[[#rrggbb, ...], ...]``."""
    image = widget.grab().toImage()
    return [[image.pixelColor(x, y).name() for x in range(image.width())]
            for y in range(image.height())]  # fmt: skip


def background(rows):
    """The most common colour."""
    return Counter(colour for row in rows for colour in row).most_common(1)[0][0]


def form_fields():
    """``(module, field)`` for every field of the forms of the measurements."""

    def walk(node):
        if isinstance(node, dict):
            if "kind" in node and "path" in node:
                yield node
            for value in node.values():
                yield from walk(value)
        elif isinstance(node, list):
            for value in node:
                yield from walk(value)

    for path in sorted(MODULES.glob("*/form.json")):
        for field in walk(json.loads(path.read_text(encoding="utf-8"))):
            yield path.parent.name, field


# ---- the editor of the efficiency with a resistive load -----------------------------------------
@solved("#181")
def test_the_summary_of_a_valid_resistive_efficiency():
    from ola.efficiency_editor import EfficiencyEditor

    editor = EfficiencyEditor(
        campaign.resistive_params(), ["PSU1", "DAQ1"], type="resistive_efficiency"
    )
    if [p for p in editor.problems() if p.severity == "error"]:
        raise RuntimeError("the parameters of the campaign are not valid any more")
    summary = editor.summary()
    assert summary["valid"] and summary["points"] == editor.step_count() > 1


# ---- the golden sample --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def finished_run(run_file):
    """``finished_run(module)``: the file of the first scenario of a measurement that finishes
    (with a load, and with a loop, where the examples of the tolerances are about them)."""
    chosen = {"ripple": "ripple: at three load currents",
              "bode": "bode: loop gain with its margins"}  # fmt: skip

    def find(module):
        for name in campaign.SCENARIOS:
            if name.split(":")[0] != module or name != chosen.get(module, name):
                continue
            try:
                path = run_file(name)
            except RuntimeError:  # a scenario that never starts has no file
                continue
            if (campaign.read_run(path)["end"] or {}).get("state") == "finished":
                return path
        raise RuntimeError(f"no scenario of {module} finishes")

    return find


@needs_library
@pytest.mark.parametrize(
    "module", sorted(m for m, field in form_fields() if field["path"] == "golden.tolerances")
)
def test_the_example_of_the_tolerances_can_be_used(finished_run, module):
    """A run checked against itself with the example of the form passes: the columns, the figures
    and the curves that it names are those of the measurement."""
    from ola.compare import load_run
    from ola.golden import check_against_golden

    example = next(field["placeholder"] for m, field in form_fields()
                   if m == module and field["path"] == "golden.tolerances")  # fmt: skip
    run = load_run(finished_run(module))
    result = check_against_golden(run, run, json.loads(example))
    assert result.checks and result.reasons == []


# ---- the names of a run --------------------------------------------------------------------------
# Symbols, the same in every language, and the names that the scenarios give (vin, iout, temp...)
SYMBOLS = set("vin iin iout vout pin pout rload temp v i k mu prime q r x z l c fs fp rm lm cm vswr"
              " dbv rms h a".split())  # fmt: skip
GIVEN = {"device", "cable", "filter", "attenuator"}  # the name that the user gives to the object
GIVEN |= {"coupling", "peaks"}  # AC, numbers: the same in every language
MEASUREMENTS = sorted({name.split(":")[0] for name in campaign.SCENARIOS})


@needs_library
@pytest.mark.parametrize("module", MEASUREMENTS)
def test_every_name_of_a_run_has_a_title_in_the_catalog(finished_run, module):
    """The columns, the curves and the axes of a run have a text in the languages: a word that is
    not in the catalog would be shown in English."""
    from frontend.ui import run_titles

    folder = Path(REPO) / "frontend" / "lang" / "modules" / "run"
    texts = json.loads((folder / "en.json").read_text(encoding="utf-8"))
    asked = {}

    def text(key):
        asked[key] = key in texts
        return texts.get(key, key)

    run, missing = campaign.read_run(finished_run(module)), []
    columns = {c for rows in run["tables"].values() for point in rows for c in point["values"]}
    metas = [trace.get("meta") or {} for trace in run["traces"]]
    labels = {meta.get(which) for meta in metas for which in ("xlabel", "ylabel")} - {None}
    for title, names in ((run_titles.column_title, {c for c in columns if "@" not in c}),
                         (run_titles.trace_title, {trace["name"] for trace in run["traces"]}),
                         (run_titles.axis_title, labels)):  # fmt: skip
        for name in names:
            asked.clear()
            title(name, text)
            words = {k[len("run_word_"):] for k, known in asked.items()
                     if k.startswith("run_word_") and not known}  # fmt: skip
            if any(known for k, known in asked.items() if not k.startswith("run_word_")):
                continue  # it has its own text
            missing += [f"{name}: {w}" for w in words
                        if w.lower() not in SYMBOLS and not any(map(str.isdigit, w))]
    for rows in run["tables"].values():  # and the words in the cells
        for name, value in ((n, v) for point in rows for n, v in point["values"].items()):
            if not isinstance(value, (str, bool)) or name in GIVEN | set(run_titles.WORDS_IN):
                continue
            asked.clear()
            run_titles.value_text(name, value, text)
            missing += [f"{name} = {value}"] if not all(asked.values()) else []
    assert not missing


@needs_library
@pytest.mark.parametrize("module", MEASUREMENTS)
def test_the_progress_of_a_run_is_told_in_five_languages(finished_run, module):
    """What a measurement says while it runs (point 1 of 5) comes with its translation."""
    lines = Path(finished_run(module)).read_text(encoding="utf-8").splitlines()
    said = [e for e in map(json.loads, lines) if e.get("kind") == "progress"]
    for language in LANGUAGES:
        path = Path(REPO) / "frontend" / "lang" / "modules" / "run" / f"{language}.json"
        texts = json.loads(path.read_text(encoding="utf-8"))
        for data in said:
            if data["message"]:
                text = texts[data["text_key"]].format(**data["text_args"])
                figures = re.findall(r"\d+", data["message"])
                assert set(figures) <= set(re.findall(r"\d+", text)), (data, text)


# ---- the run window -----------------------------------------------------------------------------
EFFICIENCY = "efficiency: TDK_GEN80_19 + Siglent_SDL1030X_E"
TIME_LOG = "time_log: scan of Agilent_34970A, supply and load"


@solved("#197")
@pytest.mark.gui
def test_the_plot_tab_opened_after_the_end_shows_the_points(saved_run):
    window = saved_run(EFFICIENCY)
    if not window.model.points:
        raise RuntimeError("the run has no points")
    tab(window, "run_tab_plot")
    assert window.x_box.count() and window.y_box.count()
    assert window.plot.ranges() is not None


@solved("#198")
@pytest.mark.gui
def test_the_samples_of_a_time_log_are_in_the_results(saved_run):
    window = saved_run(TIME_LOG)
    if not any(window.model.tables.values()):
        raise RuntimeError("the run has no samples")
    tab(window, "run_tab_results")
    assert window.table.rowCount() > 0


@solved("#198")
@pytest.mark.gui
def test_the_samples_of_a_time_log_can_be_exported(saved_run):
    window = saved_run(TIME_LOG)
    if not window.file_kept():
        raise RuntimeError("the run file is not there")
    assert window.export_btn.isEnabled()


@solved("#199")
@pytest.mark.gui
def test_the_run_window_follows_the_dark_theme(app, dark_window, run_file):
    from frontend.ui.LogPanel import contrast_ratio

    panel = dark_window.project_tab
    if not panel.open_run(run_file(EFFICIENCY)):
        raise RuntimeError("the run was not opened")
    window = panel.run_windows[-1]
    app.processEvents()
    colour = re.search(r"color:\s*(#[0-9a-fA-F]{6})", window.state_label.text()).group(1)
    behind = background(pixels(window.state_label))
    window._timer.stop()
    window.close()
    assert contrast_ratio(colour, behind) >= READABLE, f"{colour} on {behind}"


@solved("#200")
@pytest.mark.gui
def test_the_curves_of_a_regulation_that_start_shown_have_the_same_x(saved_run):
    window = saved_run("regulation: TDK + SDL1030X-E + 34970A")
    if len(window.model.traces) < 2:
        raise RuntimeError("the line test and the load test are not both there")
    units = {t["meta"].get("x_unit") or t["meta"].get("xlabel") for t in window._shown_traces()}
    assert len(units) == 1, units


# ---- the limits of a supply with different outputs ----------------------------------------------
def catalogue():
    from frontend.core.LoadInstruments import LoadInstruments

    loaded = LoadInstruments()
    if not loaded.load_instruments(LIBRARY_PATH):
        raise RuntimeError("the library was not loaded")
    return loaded


def supply_entry(library, model_id):
    """What the instrument window starts from, and the limits of its outputs in the library."""
    data = json.loads(Path(LIBRARY_PATH).read_text(encoding="utf-8"))
    for series in data["instrument_library"]["power_supplies_series"]:
        for model in series["models"]:
            if model["id"] == model_id:
                channels = model["capabilities"]["channels"]
                truth = [(c["voltage_output"]["max"], c["current_output"]["max"])
                         for c in channels]  # fmt: skip
                return {"instrument_type": "power_supply", "instance_name": "PSU1",
                        "series": series["series_id"], "model": model["name"],
                        "model_id": model_id, "visa_address": "TCPIP0::127.0.0.1::INSTR",
                        }, truth  # fmt: skip
    raise RuntimeError(f"{model_id} is not in the library")


def limits(entry):
    return [(c["max_voltage"], c["max_current"]) for c in entry["channels"]]


DIFFERENT = ["PSU_Keysight_E36312A", "PSU_OWON_ODP3033"]


@needs_library
@solved("#201")
@pytest.mark.parametrize("model_id", DIFFERENT)
def test_a_completed_supply_has_the_limits_of_each_output(model_id):
    from ola.inst_complete import complete_entry

    library = catalogue()
    entry, truth = supply_entry(library, model_id)
    assert limits(complete_entry(library, entry)) == truth


@needs_library
@solved("#201")
@pytest.mark.gui
@pytest.mark.parametrize("model_id", DIFFERENT)
def test_the_instrument_window_gives_the_limits_of_each_output(app, tmp_path, model_id):
    from frontend.ui.InstrumentConfigDialog import InstrumentConfigDialog

    library = catalogue()
    entry, truth = supply_entry(library, model_id)
    path = tmp_path / "bench.inst"
    path.write_text(json.dumps({"instruments": [entry]}), encoding="utf-8")
    dialog = InstrumentConfigDialog(str(path), library)
    try:
        dialog.list_widget.setCurrentRow(0)
        found = limits(dialog.instruments[0])
    finally:
        dialog.close()
    assert found == truth


# ---- the small visual defects -------------------------------------------------------------------
@solved("#202")
def test_the_wiring_with_resistors_has_no_electronic_load():
    text = (MODULES / "resistive_efficiency" / "wiring.json").read_text(encoding="utf-8")
    assert "electronic load" not in text.lower()


@solved("#202")
def test_the_time_of_the_oscilloscope_is_not_on_the_y_axis():
    wrong = {}
    for language in LANGUAGES:
        path = Path(REPO) / "frontend" / "lang" / f"{language}.json"
        label = json.loads(path.read_text(encoding="utf-8"))["time_div_label"]
        if re.search(r"\bY\b", label):
            wrong[language] = label
    assert wrong == {}


@solved("#202")
@pytest.mark.gui
@pytest.mark.parametrize("name", ["ripple: SDS824X HD, AC", "pulse_load: Siglent_SDL1030X_E"])
def test_a_finished_run_has_its_bar_full(saved_run, name):
    bar = saved_run(name).progress
    assert bar.value() == bar.maximum()


@solved("#202")
@pytest.mark.gui
def test_the_x_axis_of_the_s_parameters_has_a_name_and_a_unit(saved_run):
    window = saved_run("sparameters: SNA5004A, the four parameters, three sweeps, a mask")
    window.view_box.setCurrentIndex(window.view_box.findData("magnitude_db"))
    window._draw_traces()
    if not window.trace_plot.curves:
        raise RuntimeError("no curve is drawn")
    assert window.trace_plot.x_unit == "Hz" and window.trace_plot.xlabel


@solved("#202")
@pytest.mark.gui
@pytest.mark.parametrize("which", ["resistor kits", "GPIB bus"])
def test_the_headers_of_a_table_are_not_cut(app, user, which):
    from frontend.core.Translator import Translator

    if which == "resistor kits":
        from frontend.ui.ResistorKitsDialog import ResistorKitsDialog
        from ola.resistor_kits import KitRegistry

        dialog = ResistorKitsDialog(KitRegistry(user / "kits.json"), Translator())
        table = dialog.table
    else:
        from frontend.ui.GpibAdapterDialog import GpibAdapterDialog

        dialog = GpibAdapterDialog(translator=Translator())
        table = dialog.bus_table
    dialog.setStyleSheet(style())
    dialog.show()
    app.processEvents()
    header = table.horizontalHeader()
    cut = {
        table.horizontalHeaderItem(i).text(): (header.sectionSize(i), header.sectionSizeHint(i))
        for i in range(table.columnCount())
        if header.sectionSize(i) < header.sectionSizeHint(i)
    }
    dialog.close()
    assert cut == {}


@solved("#202")
@pytest.mark.gui
def test_the_button_of_the_arguments_has_room_for_its_text(app):
    from frontend.ui.efficiency_widgets import CallEdit

    call = CallEdit([])
    call.setStyleSheet(style())
    call.resize(700, 40)
    call.show()
    app.processEvents()
    have, need = call.args_button.width(), call.args_button.sizeHint().width()
    call.close()
    assert have >= need


@solved("#202")
@pytest.mark.gui
def test_the_link_of_the_about_box_is_readable(app, dark_window, monkeypatch):
    from PyQt6.QtWidgets import QLabel, QMessageBox

    from frontend.ui.LogPanel import contrast_ratio

    seen = []

    def show(box):
        box.show()
        app.processEvents()
        label = next(w for w in box.findChildren(QLabel) if "href" in w.text())
        seen.append(pixels(label))
        box.hide()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", show)
    dark_window.show_software_info()
    rows = seen[0]
    behind = background(rows)
    link = []  # the last line of the text: from the bottom to the first empty row
    for row in reversed(rows):
        if set(row) != {behind}:
            link += row
        elif link:
            break
    if not link:
        raise RuntimeError("the link was not found")
    best = max(contrast_ratio(colour, behind) for colour in set(link))
    assert best >= READABLE


@solved("#202")
@pytest.mark.gui
def test_the_example_of_a_field_is_one_of_that_field(app, user):
    """The grey example of a JSON field has the keys its explanation asks for."""
    from PyQt6.QtWidgets import QPlainTextEdit

    from frontend.ui.FormEditorDialog import FormEditorDialog
    from ola.registry import default_registry

    registry = default_registry(user_dir="/nonexistent")
    wanted = {}
    for module, field in form_fields():
        if field["kind"] == "json" and field["path"] in ("limits", "golden.tolerances"):
            wanted.setdefault(module, []).append(field["help"]["en"])
    if len(wanted) < 5:
        raise RuntimeError("the fields were not found")
    wrong = []
    for module, helps in wanted.items():
        dialog = FormEditorDialog(str(user / f"new.{module}"), registry, module, instruments=["A"])
        examples = [w.placeholderText() for w in dialog.findChildren(QPlainTextEdit)]
        dialog.close()
        for text in helps:
            asked = set(re.findall(r'"(\w+)":', text))
            if not any(asked >= set(re.findall(r'"(\w+)":', e)) for e in examples):
                wrong.append((module, sorted(asked), examples))
    assert wrong == []
