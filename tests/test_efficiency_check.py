# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""An efficiency above 100 % is an error of its point (``ola.efficiency_check``): which formulas are
an efficiency, what their limit is, and what a run does with a point that is above it."""

import pytest

from ola.efficiency_check import POINT_ERROR, evaluate, is_efficiency, limits
from ola.efficiency_editor import EfficiencyEditor
from ola.efficiency_spec import parse_params
from ola.formula import Formula
from ola.registry import default_registry
from ola.run_view import RunModel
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


@pytest.mark.parametrize("iin,wrong", [(1.0, False), (0.9, False), (0.898, True), (0.5, True)])
def test_above_100_is_an_error_and_exactly_100_is_not(iin, wrong):
    out, impossible = evaluate(DERIVED, {**POINT, "iin@daq": iin})
    assert bool(impossible) is wrong and (out["efficiency"] is None) is wrong
    assert (out["loss_pct"] is None) is wrong  # computed from it
    assert out["pout"] == 9.0 and out["pin"] == 10 * iin  # what was measured is kept


def test_the_rounding_of_the_arithmetic_is_not_an_error():
    values = {"a": 0.1 + 0.2, "b": 0.3}  # 0.30000000000000004 / 0.3
    out, impossible = evaluate(formulas(efficiency="100 * a / b"), values)
    assert out["efficiency"] > 100 and impossible == []


def test_the_error_says_the_value_and_where_it_comes_from():
    _, (wrong,) = evaluate(DERIVED, {**POINT, "iin@daq": 0.8})
    assert wrong.text == "efficiency 112.5 % > 100 %"
    assert wrong.terms == {"pin": 8.0, "pout": 9.0}
    assert wrong.sources == {**POINT, "iin@daq": 0.8}
    _, (ratio,) = evaluate(formulas(eta="a / b"), {"a": 1.00001, "b": 1.0})
    assert ratio.text == "eta 1.00001 > 1"  # enough digits to see it


def test_an_efficiency_that_cannot_be_computed_is_not_an_error():
    for missing in ({"iin@daq": None}, {"iin@daq": 0.0}):
        out, impossible = evaluate(DERIVED, {**POINT, **missing})
        assert out["efficiency"] is None and impossible == []


# ----- a run --------------------------------------------------------------------------------------
def run(path, offset=0.0, **timing):
    """The sweep of ``efficiency_lab`` (90 %) with an ``offset`` of the input ammeter, in A."""
    p = efficiency_lab.params(**timing)
    p["variables"][3]["reads"]["daq"]["offset"] = offset
    runner, lab = efficiency_lab.build(p)
    runner.add_listener(RunWriter(path, RunWriter.header_for(runner)))
    runner.start()
    assert runner.join(30)
    return runner, lab


def saved(path):
    """The points written in a run file."""
    return [p["values"] for p in read_run(path)["points"]]


def test_only_the_points_above_100_are_in_error_and_the_sweep_goes_on(tmp_path):
    runner, _ = run(tmp_path / "run.jsonl", offset=-0.05)
    assert runner.state is RunState.FINISHED, runner.error
    points = saved(tmp_path / "run.jsonl")
    assert len(points) == 9
    wrong = [r for r in points if r.get(POINT_ERROR)]
    good = [r for r in points if not r.get(POINT_ERROR)]
    assert wrong and good
    for row in points:
        measured = 100 * row["vout@daq"] * row["iout@load"] / (row["vin@daq"] * row["iin@daq"])
        assert (measured > 100) == (row in wrong)
        assert row["efficiency"] == (None if row in wrong else pytest.approx(measured))
        assert row["pin"] > 0 and row["pout"] > 0
    model = RunModel()
    for event in runner.drain():
        model.apply(event)
    assert model.points_in_error == len(wrong)
    errors = [message for _t, level, message in model.logs if level == "error"]
    assert len(errors) == len(wrong)
    first = wrong[0]
    assert errors[0].startswith("[MEAS-011] point 1 (iout = 0.5, vin = 9): efficiency ")
    assert "daq1, iin@daq (channel 102) = " in errors[0] and "load1, iout@load = 0.5" in errors[0]
    assert f"pin = {first['pin']:.4g}" in errors[0]
    export_points_csv(tmp_path / "run.jsonl", tmp_path / "run.csv")
    text = (tmp_path / "run.csv").read_text(encoding="utf-8")
    assert text.count("> 100 %") == len(wrong)


def test_a_good_run_has_no_such_column_and_no_error(tmp_path):
    runner, _ = run(tmp_path / "run.jsonl")
    points = saved(tmp_path / "run.jsonl")
    assert len(points) == 9 and not any(POINT_ERROR in r for r in points)
    assert all(r["efficiency"] == pytest.approx(90) for r in points)
    assert not [e for e in runner.drain() if e.kind == "log" and e.data["level"] == "error"]


def test_a_resistor_that_is_not_the_one_of_the_file():
    lab = test_resistive_efficiency
    bench = SimResistiveBench(channel_ohms={k: 3 * v for k, v in lab.OHMS.items()})
    module = default_registry(user_dir="/nonexistent").create("resistive_efficiency", lab.params())
    handles = {"instruments": [bench.supply, bench.meter, bench.switch]}
    runner = Runner(module, handles)
    runner.start()
    assert runner.join(30) and runner.state is RunState.FINISHED, runner.error
    points = [e.data["values"] for e in runner.drain()
              if e.kind == "point" and e.data["table"] == "points"]  # fmt: skip
    assert points and all(r["efficiency"] is None and r[POINT_ERROR] for r in points)


def test_a_point_in_error_is_out_of_tolerance_for_the_golden_sample():
    from ola.golden import check_rows, run_from_result

    p = efficiency_lab.params()
    module = default_registry(user_dir="/nonexistent").create("efficiency", p)
    module._spec = parse_params(p)
    row = {"vin": 10.0, **POINT}
    tables = []
    for iin in (1.0, 0.8):
        values = {**row, "iin@daq": iin}
        points = [{**values, **module.derived(values)}]
        tables.append(run_from_result("efficiency", {}, {}, "x", p, points=points))
    golden, wrong = tables
    spec = {"match": ["vin"], "columns": {"efficiency": 50}}
    assert check_rows(golden, golden, spec)[0].passed
    assert not check_rows(wrong, golden, spec)[0].passed
