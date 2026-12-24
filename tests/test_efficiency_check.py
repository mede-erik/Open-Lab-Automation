# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""An efficiency of 100 % or more is an error of its point (``ola.efficiency_check``): which
formulas are an efficiency and what their limit is, the question of a run (measure the point again,
skip it, stop), and what the plots, the comparison, the trend and the golden sample do with it."""

import time
from pathlib import Path

import pytest

from ola.compare import RunData, points_columns, points_crosses, points_series
from ola.efficiency_check import POINT_ERROR, evaluate, in_error, is_efficiency, limits
from ola.efficiency_editor import EfficiencyEditor
from ola.formula import Formula
from ola.golden import check_rows, derive_tolerances
from ola.registry import default_registry
from ola.run_view import RunModel, question_kind
from ola.runner import Runner, RunState
from ola.runs import RunWriter, export_points_csv, read_run
from ola.sim_bench import SimResistiveBench

from . import efficiency_lab, test_resistive_efficiency


def formulas(**texts):
    return {name: Formula(text) for name, text in texts.items()}


# ----- which formulas -----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "name,is_one",
    [
        ("efficiency", True), ("Efficiency", True), ("efficiency_out2", True), ("eff1", True),
        ("eta", True), ("rendimento", True), ("rendement", True), ("eficiencia", True),
        ("wirkungsgrad", True), ("eff_pct", True),
        ("effective_current", False), ("beta", False), ("loss", False), ("pout", False),
        # an effective (RMS) value, not an efficiency
        ("i_eff", False), ("v_eff", False), ("vout_eff", False), ("r_eff", False),
        ("eff_out2", True), ("boost_eff_pct", True), ("total_efficiency", True),
    ],
)  # fmt: skip
def test_an_efficiency_is_recognised_by_a_word_of_its_name(name, is_one):
    assert is_efficiency(name) is is_one


@pytest.mark.parametrize(
    "text,limit",
    [
        ("100 * pout / pin", 100), ("pout / pin * 100", 100), ("pout / (pin / 100)", 100),
        ("pout / pin / 0.01", 100), ("100 - 100 * loss / pin", 100),
        ("min(100 * pout / pin, 200)", 100),
        ("pout / pin", 1), ("1 - loss / pin", 1),
        ("vout * iout / (vin * vshunt * 100)", 1),  # the 100 is the shunt of the input
        ("pin - pout", None),  # not a ratio: watts
    ],
)  # fmt: skip
def test_the_limit_of_a_percentage_and_of_a_ratio(text, limit):
    assert limits(formulas(efficiency=text)).get("efficiency") == limit


def test_the_limit_of_an_efficiency_made_from_others():
    found = limits(
        formulas(
            pout="v * i", ratio="100 * pout / pin", eff="ratio", eff1="100 * a / b", eff2="c / d",
            eta_mean="(eff1 + eff) / 2", eta_total="eff2 * a / b", eta_pct="a / b",
        )
    )  # fmt: skip
    assert found == {
        "eff": 100, "eff1": 100, "eff2": 1, "eta_mean": 100, "eta_total": 1, "eta_pct": 100,
    }  # fmt: skip


@pytest.mark.parametrize("load", [False, True])
def test_the_efficiency_of_a_new_file_is_checked(load):
    params = EfficiencyEditor.template(load=load)
    assert limits({k: Formula(v) for k, v in params["derived"].items()}) == {"efficiency": 100}


# ----- one point ----------------------------------------------------------------------------------
DERIVED = formulas(
    pin="vin@daq * iin@daq", pout="vout@daq * iout@load", efficiency="100 * pout / pin",
    loss_pct="100 - efficiency",
)  # fmt: skip
POINT = {"vin@daq": 10.0, "iin@daq": 1.0, "vout@daq": 5.0, "iout@load": 1.8}


@pytest.mark.parametrize("iin,wrong", [(1.0, False), (0.901, False), (0.9, True), (0.5, True)])
def test_100_or_more_is_an_error_and_the_values_are_kept(iin, wrong):
    out, impossible = evaluate(DERIVED, {**POINT, "iin@daq": iin})
    assert bool(impossible) is wrong
    assert out["efficiency"] == pytest.approx(90 / iin) and out["pout"] == 9.0


def test_the_rounding_of_the_arithmetic_does_not_hide_a_100():
    out, impossible = evaluate(formulas(efficiency="100 * a / b"), {"a": 0.3, "b": 0.1 + 0.2})
    assert out["efficiency"] < 100 and len(impossible) == 1


def test_the_error_says_the_value_and_where_it_comes_from():
    _, (wrong,) = evaluate(DERIVED, {**POINT, "iin@daq": 0.8})
    assert wrong.text == "efficiency 112.5 % >= 100 %" and wrong.shown == "112.5 %"
    assert wrong.terms == {"pin": 8.0, "pout": 9.0}
    assert wrong.sources == {**POINT, "iin@daq": 0.8}
    _, (ratio,) = evaluate(formulas(eta="a / b"), {"a": 1.00001, "b": 1.0})
    assert ratio.text == "eta 1.00001 >= 1"  # enough digits to see it
    _, (exact,) = evaluate(DERIVED, {**POINT, "iin@daq": 0.9})
    assert exact.text == "efficiency 100 % >= 100 %"


def test_an_efficiency_that_cannot_be_computed_is_not_an_error():
    for missing in ({"iin@daq": None}, {"iin@daq": 0.0}):
        out, impossible = evaluate(DERIVED, {**POINT, **missing})
        assert out["efficiency"] is None and impossible == []


# ----- a run --------------------------------------------------------------------------------------
def run(path, answer, offset=0.0, spoil=None):
    """The sweep of ``efficiency_lab`` (90 %) with an ``offset`` of the input ammeter, in A.
    ``answer(question)`` answers the pop-ups; ``spoil(lab, value)`` changes what the ammeter reads.
    Returns the runner, the lab, the questions and the events."""
    p = efficiency_lab.params()
    p["variables"][3]["reads"]["daq"]["offset"] = offset
    lab = efficiency_lab.Lab()
    if spoil is not None:
        do = lab.do

        def spoiled(instrument, call, args):
            value = do(instrument, call, args)
            return spoil(lab, value) if args.get("channels") == "102" else value

        lab.do = spoiled
    runner, lab = efficiency_lab.build(p, lab)
    runner.add_listener(RunWriter(path, RunWriter.header_for(runner)))
    questions = []
    runner.start()
    while not runner.join(0.005):
        for question in runner.pending_questions:
            questions.append(question)
            runner.answer(question["id"], answer(question))
    return runner, lab, questions, runner.drain()


def saved(path):
    """The points written in a run file."""
    return [p["values"] for p in read_run(path)["points"]]


def messages(events, level):
    return [e.data["message"] for e in events if e.kind == "log" and e.data["level"] == level]


def test_a_skipped_point_is_saved_with_its_values_and_marked(tmp_path):
    path = tmp_path / "run.jsonl"
    runner, _, questions, events = run(path, lambda q: "skip_point", offset=-0.05)
    assert runner.state is RunState.FINISHED, runner.error
    points = saved(path)
    wrong = [r for r in points if r.get(POINT_ERROR)]
    assert len(points) == 9 and wrong and len(wrong) < 9 and len(questions) == len(wrong)
    for row in points:
        measured = 100 * row["vout@daq"] * row["iout@load"] / (row["vin@daq"] * row["iin@daq"])
        assert row["efficiency"] == pytest.approx(measured)
        assert (measured >= 100) == in_error(row)
    errors = messages(events, "error")
    assert len(errors) == len(wrong)
    assert errors[0].startswith("[MEAS-011] point 1 (iout = 0.5, vin = 9): efficiency ")
    assert "daq1, iin@daq (channel 102) = " in errors[0] and "load1, iout@load = 0.5" in errors[0]
    assert len([m for m in messages(events, "warning") if "skipped" in m]) == len(wrong)
    export_points_csv(path, tmp_path / "run.csv")
    text = (tmp_path / "run.csv").read_text(encoding="utf-8")
    assert text.count(">= 100 %") == len(wrong)


def test_the_question_has_the_point_the_value_and_the_readings(tmp_path):
    _, _, questions, _ = run(tmp_path / "run.jsonl", lambda q: "abort", offset=-0.05)
    question = questions[0]
    assert question["choices"] == ["remeasure", "skip_point", "abort"]
    assert question["default"] == "skip_point"
    data = question["data"]
    assert question_kind(question) == "efficiency" and data["point"] == 1
    assert data["text_args"]["where"] == "iout = 0.5, vin = 9"
    assert data["found"] == [data["text_args"]["value"]] and data["found"][0].endswith(" %")
    assert set(data["readings"]) == {
        "daq1, vin@daq (channel 101)", "daq1, iin@daq (channel 102)",
        "daq1, vout@daq (channel 103)", "load1, iout@load",
    }  # fmt: skip


def test_a_disturbance_goes_away_when_the_point_is_measured_again(tmp_path):
    state = {"left": 5}  # wrong for the two samples of the first try, and those of the second

    def spoil(_lab, value):
        state["left"] -= 1
        return value * (0.5 + 0.02 * state["left"]) if state["left"] > 0 else value

    path = tmp_path / "run.jsonl"
    runner, lab, questions, events = run(path, lambda q: "remeasure", spoil=spoil)
    assert runner.state is RunState.FINISHED, runner.error
    points = saved(path)
    assert len(points) == 9 and not any(POINT_ERROR in r for r in points)
    assert [r["efficiency"] for r in points][1:] == pytest.approx([90] * 8)
    found = [q["data"]["found"] for q in questions]
    assert [len(f) for f in found] == [1, 2] and found[1][0] == found[0][0] != found[1][1]
    samples = [e.data["values"] for e in events
               if e.kind == "point" and e.data["table"] == "samples"]  # fmt: skip
    assert [s["attempt"] for s in samples if s["point"] == 0] == [1, 1, 2, 2, 3, 3]
    # everything is set again before it is measured again
    assert len(efficiency_lab.calls(lab, "psu1", "set_voltage")) == 3 + 2
    assert any("measured again, now the efficiency is possible" in m
               for m in messages(events, "info"))  # fmt: skip


def test_abort_saves_the_point_and_switches_the_outputs_off(tmp_path):
    path = tmp_path / "run.jsonl"
    runner, lab, questions, _ = run(path, lambda q: "abort", offset=-0.05)
    assert runner.state is RunState.STOPPED and len(questions) == 1
    points = saved(path)
    assert len(points) == 1 and in_error(points[0])
    assert efficiency_lab.calls(lab, "psu1", "output_off")


def test_stop_during_the_question_saves_the_point_too(tmp_path):
    path = tmp_path / "run.jsonl"
    p = efficiency_lab.params()
    p["variables"][3]["reads"]["daq"]["offset"] = -0.05
    runner, lab = efficiency_lab.build(p)
    runner.add_listener(RunWriter(path, RunWriter.header_for(runner)))
    runner.start()
    end = time.monotonic() + 20
    while not runner.pending_questions and time.monotonic() < end:
        time.sleep(0.005)
    assert runner.pending_questions
    runner.stop()  # the button Stop, with the pop-up open
    assert runner.join(20) and runner.state is RunState.STOPPED
    points = saved(path)
    assert len(points) == 1 and in_error(points[0])
    assert efficiency_lab.calls(lab, "psu1", "output_off")


def test_a_script_with_nobody_to_answer_goes_on_and_does_not_wait():
    p = efficiency_lab.params()
    p["variables"][3]["reads"]["daq"]["scale"] = 5  # always wrong: a retry would never end
    runner, _ = efficiency_lab.build(p, unattended="continue")
    runner.start()
    assert runner.join(30) and runner.state is RunState.FINISHED
    assert all(in_error(r["values"]) for r in efficiency_lab.rows(runner))


def test_a_good_run_asks_nothing(tmp_path):
    runner, _, questions, events = run(tmp_path / "run.jsonl", lambda q: "abort")
    points = saved(tmp_path / "run.jsonl")
    assert len(points) == 9 and not any(POINT_ERROR in r for r in points) and questions == []
    assert all(r["efficiency"] == pytest.approx(90) for r in points)
    assert messages(events, "error") == []


def test_a_resistor_that_is_not_the_one_of_the_file():
    lab = test_resistive_efficiency
    bench = SimResistiveBench(channel_ohms={k: 3 * v for k, v in lab.OHMS.items()})
    module = default_registry(user_dir="/nonexistent").create("resistive_efficiency", lab.params())
    handles = {"instruments": [bench.supply, bench.meter, bench.switch]}
    runner = Runner(module, handles, unattended="skip_point")
    runner.start()
    assert runner.join(30) and runner.state is RunState.FINISHED, runner.error
    points = [e.data["values"] for e in runner.drain()
              if e.kind == "point" and e.data["table"] == "points"]  # fmt: skip
    assert points and all(r["efficiency"] >= 100 and in_error(r) for r in points)


# ----- what is done with a point in error ---------------------------------------------------------
def rows(*efficiencies, **more):
    """Points at 1, 2, 3... A with these efficiencies; 100 or more is marked."""
    out = []
    for n, value in enumerate(efficiencies, 1):
        row = {"iout": float(n), "vin": 12.0, "efficiency": value, **more}
        if value is not None and value >= 100:
            row[POINT_ERROR] = f"efficiency {value:g} % >= 100 %"
        out.append(row)
    return out


def data(points, state="finished"):
    return RunData(Path("x.jsonl"), "x", "efficiency", "x", "", "", state, {}, points)


def test_the_line_goes_on_without_the_point_and_the_cross_has_its_coordinates():
    model = RunModel()
    model.points = rows(90.0, 120.5, 88.0)
    assert model.series("iout", "efficiency") == [("efficiency", [1.0, 3.0], [90.0, 88.0])]
    assert model.crosses("iout", "efficiency", ["vin"]) == [
        (2.0, 120.5, ["#2: efficiency 120.5 % >= 100 %",
                      "iout = 2, efficiency = 120.5, vin = 12"])
    ]  # fmt: skip
    assert model.crosses("iout", "nothing") == [] and model.points_in_error == 1


def test_the_comparison_has_the_efficiency_also_with_points_missing_or_in_error():
    good, holes = data(rows(90.0, 91.0, 92.0)), data(rows(90.0, None, 130.0))
    assert "efficiency" in points_columns([good, holes])
    assert POINT_ERROR not in points_columns([holes])
    assert points_columns([data(rows(None, None))]) == ["iout", "vin"]  # nothing to draw
    assert points_series(holes, "iout", "efficiency") == [("efficiency", [1.0], [90.0])]
    assert [c[:2] for c in points_crosses(holes, "iout", "efficiency")] == [(3.0, 130.0)]


def test_a_point_in_error_does_not_pass_the_golden_sample_and_is_not_one():
    spec = {"match": ["iout"], "columns": {"efficiency": 50}}
    golden, wrong = data(rows(90.0, 91.0)), data(rows(90.0, 101.0))
    assert check_rows(golden, golden, spec)[0].passed
    (check,) = check_rows(wrong, golden, spec)  # 10 away with a tolerance of 50, but in error
    assert not check.passed and "1 row(s) of the run are in error" in check.detail
    strict = {"match": ["iout"], "columns": {"efficiency": 5}}  # 10 away from the wrong row
    assert check_rows(golden, wrong, strict)[0].passed  # only the good row is a reference
    learnt = derive_tolerances(golden, [wrong], rows=spec | {"columns": ["efficiency"]})
    assert learnt["rows"]["columns"]["efficiency"] < 1  # the 10 of the wrong point is not in it


def test_the_trend_does_not_follow_a_point_in_error(monkeypatch):
    from ola import trend

    refs = [type("Ref", (), {"path": n, "measurement": "efficiency"}) for n in range(2)]
    runs = [data(rows(90.0)), data(rows(120.0))]
    for run_data in runs:
        run_data.when = "2026-12-01 10:00:00"
    monkeypatch.setattr(trend, "history", lambda *_args: refs)
    monkeypatch.setattr(trend, "load_run", lambda n: runs[n])
    monkeypatch.setattr(trend, "parse_when", lambda _when: 0.0)
    assert [p.value for p in trend.series("X", [], "efficiency", "efficiency")] == [90.0]
