# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""A question of the efficiency that nobody answers: after ``timing.answer_timeout_min`` the outputs
are switched off (the load first), the question stays open, and with the answer the measurement goes
on from that point with the outputs on again."""

import time

import pytest

from ola.efficiency_check import in_error
from ola.efficiency_spec import parse_params, validate_params
from ola.measurement import Measurement, MeasurementContext, MeasurementError
from ola.registry import default_registry
from ola.runner import Runner, RunState
from ola.runs import RunWriter, read_run
from ola.sim_bench import SimResistiveBench
from tests import test_resistive_efficiency as resistive
from tests.efficiency_lab import Lab, build, calls
from tests.efficiency_params import IIN, VIN, good
from tests.measurement_helpers import wait_for
from tests.test_efficiency_outputs import aux_off, switching, with_outputs

SOON = 0.002  # minutes: 0.12 s

OFF = ["load1.load_off", "psu1.output_off"]  # the load first, then the supply
ON = ["psu1.output_on", "load1.load_on"]
START = ["psu2.output_on", *ON]


def lab_params(minutes=SOON, wrong=True, verify=False, **outputs):
    """Two currents and two voltages (4 points), the supply before the load, an auxiliary supply
    always on. ``wrong``: the input current is read too low, so every point is above 100 %."""
    p = with_outputs(**{"cooldown_s": 0, "modes": ("keep_on", "keep_on", "always_on"), **outputs})
    p["power_order"] = ["vin", "iout"]
    if minutes is not None:
        p["timing"]["answer_timeout_min"] = minutes
    if wrong:
        p["variables"][IIN]["reads"]["daq"]["scale"] = 5
    if verify:
        p["variables"][VIN]["verify"] = {"read": "daq", "tol_rel": 0.01, "tol_abs": 0.02}
    return p


def run(p, answers, lab=None, path=None, wait_idle=True):
    """Run ``p``; each question gets the next of ``answers`` (the last one is repeated), when the
    outputs have been switched off (``wait_idle``) or at once. Returns the runner, the lab, the
    questions as they were when they were answered, and the events."""
    runner, lab = build(p, lab)
    if path is not None:
        runner.add_listener(RunWriter(path, RunWriter.header_for(runner)))
    questions = []
    runner.start()
    while not runner.join(0.005):
        for question in runner.pending_questions:
            if wait_idle and "idle" not in question:
                continue
            question["on"] = dict(lab.on)
            questions.append(question)
            runner.answer(question["id"], answers[min(len(questions), len(answers)) - 1])
    return runner, lab, questions, runner.drain()


def points(events, table="points"):
    return [e.data["values"] for e in events if e.kind == "point" and e.data["table"] == table]


def warnings(events):
    return [e.data["message"] for e in events if e.kind == "log" and e.data["level"] == "warning"]


# ----- the question of an impossible efficiency ---------------------------------------------------
def test_the_outputs_go_off_and_the_answer_switches_them_on_again():
    p = lab_params()
    lab = Lab()
    do = lab.do

    def repaired(instrument, call, args):  # good after the first switch-off
        value = do(instrument, call, args)
        wrong = not calls(lab, "load1", "load_off")
        return value if wrong or args.get("channels") != "102" else 2 * value

    lab.do = repaired
    runner, lab, questions, events = run(p, ["remeasure"], lab)
    assert runner.state is RunState.FINISHED, runner.error
    assert switching(lab) == [*START, *OFF, *ON, *OFF]
    (question,) = questions
    assert question["on"] == {"psu1": False, "load1": False, "psu2": True}
    assert question["idle"] == {
        "text_key": "run_q_idle", "text_args": {"minutes": "0.002", "names": "vin, iout"},
    }  # fmt: skip
    assert aux_off(lab) == []
    assert any("nobody answered for 0.002 min: outputs switched off (vin, iout)" in m
               for m in warnings(events))  # fmt: skip
    # everything is set again before it is switched on again, and the four points are good
    log = [f"{i}.{c}" for i, c, _ in lab.log]
    again = log.index("psu1.output_on", log.index("psu1.output_off"))
    assert {"load1.set_current_level", "psu1.set_voltage"} <= set(log[again - 3 : again])
    assert len(points(events)) == 4 and not any(in_error(r) for r in points(events))


def test_a_skipped_point_is_saved_and_the_next_one_has_the_outputs_on():
    runner, lab, questions, events = run(lab_params(), ["skip_point"])
    assert runner.state is RunState.FINISHED, runner.error
    # off at every point, on again for the next one; after the last one they stay off
    assert switching(lab) == [*START, *OFF, *ON, *OFF, *ON, *OFF, *ON, *OFF, *OFF]
    assert len(questions) == 4 and len(points(events)) == 4
    assert [round(r["efficiency"]) for r in points(events)] == [180] * 4  # none read with 0 V


def test_abort_and_stop_leave_them_off_and_the_point_is_saved(tmp_path):
    runner, lab, _, _ = run(lab_params(), ["abort"], path=tmp_path / "a.jsonl")
    assert runner.state is RunState.STOPPED
    assert switching(lab) == [*START, *OFF, *OFF]  # (the end switches them off in any case)
    assert len(read_run(tmp_path / "a.jsonl")["points"]) == 1

    runner, lab = build(lab_params())
    runner.start()
    assert wait_for(lambda: any("idle" in q for q in runner.pending_questions), timeout=10)
    assert runner.state is RunState.WAITING and not lab.on["psu1"] and not lab.on["load1"]
    time.sleep(0.2)  # once only, however long it waits
    assert switching(lab) == [*START, *OFF]
    runner.stop()
    assert runner.join(10) and runner.state is RunState.STOPPED
    assert switching(lab) == [*START, *OFF, *OFF] and aux_off(lab) == []


def test_an_answer_in_time_switches_nothing_off():
    runner, lab, questions, events = run(lab_params(5), ["skip_point"], wait_idle=False)
    assert runner.state is RunState.FINISHED and len(questions) == 4
    assert switching(lab) == [*START, *OFF]
    assert not any("nobody answered" in m for m in warnings(events))


def test_zero_means_never():
    runner, lab = build(lab_params(0))
    runner.start()
    assert wait_for(lambda: runner.pending_questions, timeout=10)
    time.sleep(0.3)
    assert "idle" not in runner.pending_questions[0]
    assert switching(lab) == START and lab.on["psu1"] and lab.on["load1"]
    runner.stop()
    assert runner.join(10)


def test_a_script_with_no_user_does_not_wait():
    runner, lab = build(lab_params(), unattended="skip_point")
    runner.start()
    assert runner.join(20) and runner.state is RunState.FINISHED
    assert switching(lab) == [*START, *OFF]


def test_an_output_that_cannot_be_switched_off_ends_the_run_and_the_others_are_off():
    lab = Lab()
    lab.fail[("load1", "load_off")] = MeasurementError("the load does not answer")
    runner, lab = build(lab_params(), lab)
    runner.start()
    assert runner.join(20) and runner.state is RunState.FAILED
    assert "the load does not answer" in runner.error["message"]
    assert not lab.on["psu1"] and runner.pending_questions == []
    assert switching(lab)[len(START) :] == [*OFF, *OFF]  # tried again at the end


def test_with_a_cooldown_every_output_is_on_again():
    # the last point of the first sweep is skipped, then the cooldown switches only the load off
    p = lab_params(cooldown_s=0.02, modes=("off_during_cooldown", "keep_on", "always_on"))
    runner, lab, _, events = run(p, ["skip_point"])
    assert runner.state is RunState.FINISHED, runner.error
    assert [round(r["efficiency"]) for r in points(events)] == [180] * 4
    second = switching(lab)[len(START) + 4 :]  # from the second question
    assert second[:5] == [*OFF, "load1.load_off", *ON]
    assert not lab.on["psu1"] and not lab.on["load1"]


def test_an_output_with_no_on_call_is_not_touched():
    p = lab_params()
    p["variables"][VIN]["output"].pop("on")
    p["power_order"] = ["iout"]
    runner, lab, questions, _ = run(p, ["abort"])
    assert questions[0]["idle"]["text_args"]["names"] == "iout"
    assert switching(lab)[:3] == ["psu2.output_on", "load1.load_on", "load1.load_off"]
    assert switching(lab)[3:] == ["load1.load_off", "psu1.output_off"]  # the end


# ----- the check of a value that was set ----------------------------------------------------------
def wrong_voltage():
    lab = Lab()
    lab.daq_vin_error = 0.1  # the logger reads 10 % more
    return lab


def test_skip_takes_all_the_readings_of_the_point_again():
    p = lab_params(wrong=False, verify=True)
    runner, lab, questions, events = run(p, ["skip"], wrong_voltage())
    assert runner.state is RunState.FINISHED, runner.error
    assert len(questions) == 2  # one for each voltage: the skip is remembered
    assert switching(lab) == [*START, *OFF, *ON, *OFF, *ON, *OFF]
    found = points(events)
    assert len(found) == 4 and all(r["verify_skipped"] == "vin" for r in found)
    samples = [(s["point"], s["attempt"], s["sample"]) for s in points(events, "samples")]
    assert samples[:3] == [(0, 1, 0), (0, 2, 0), (0, 2, 1)]  # none is from before
    assert [r["vin@daq"] for r in found] == pytest.approx([9.9, 9.9, 13.2, 13.2])


def test_retry_and_abort():
    lab = wrong_voltage()
    lab.daq_errors_left = 1
    p = lab_params(wrong=False, verify=True)
    runner, lab, questions, events = run(p, ["retry"], lab)
    assert runner.state is RunState.FINISHED and len(questions) == 1
    assert switching(lab) == [*START, *OFF, *ON, *OFF]
    assert not any("verify_skipped" in r for r in points(events))

    runner, lab, _, events = run(lab_params(wrong=False, verify=True), ["abort"], wrong_voltage())
    assert runner.state is RunState.STOPPED and points(events) == []
    assert switching(lab) == [*START, *OFF, *OFF]


# ----- the resistive efficiency -------------------------------------------------------------------
def test_the_loads_planned_again_wait_with_the_supply_off():
    p = resistive.learning_params()
    p["timing"]["answer_timeout_min"] = SOON
    vin = p["variables"][0]
    assert vin["output"]["on"] and vin["output"]["off"]
    bench = SimResistiveBench(
        channel_ohms=resistive.OHMS, vout_v=12.0, pmax_w=30.0, dropout_v=6.0
    )
    module = default_registry(user_dir="/nonexistent").create("resistive_efficiency", p)
    runner = Runner(module, {"instruments": [bench.supply, bench.meter, bench.switch]})
    seen = []
    runner.start()
    while not runner.join(0.005):
        for question in runner.pending_questions:
            if question["data"].get("kind") == "plan":
                if "idle" not in question:
                    continue
                seen.append(question["idle"]["text_args"]["names"])
            else:
                bench.manual_ohms = question["data"].get("r_ohm")
            runner.answer(question["id"], "continue")
    assert runner.state is RunState.FINISHED, runner.error
    assert seen == ["vin"]
    found = points(runner.drain())
    assert len(found) == 7 and all(r["vout@daq"] > 5 for r in found)


def test_the_first_point_on_the_resistors_too():
    p = resistive.params()
    p["timing"]["answer_timeout_min"] = SOON
    bench = SimResistiveBench(channel_ohms={k: 3 * v for k, v in resistive.OHMS.items()})
    module = default_registry(user_dir="/nonexistent").create("resistive_efficiency", p)
    runner = Runner(module, {"instruments": [bench.supply, bench.meter, bench.switch]})
    on = []
    runner.start()
    while not runner.join(0.005):
        for question in runner.pending_questions:
            if "idle" in question:
                on.append([e for e in bench.events if e.startswith("supply o")][-1])
                runner.answer(question["id"], "skip_point")
    assert runner.state is RunState.FINISHED, runner.error
    found = points(runner.drain())
    assert on == ["supply off"] * 4 and len(found) == 4
    assert all(in_error(r) and r["vout@daq"] > 1 for r in found)


# ----- the parameter ------------------------------------------------------------------------------
def test_ten_minutes_if_the_file_does_not_say_it():
    assert parse_params(good()).timing.answer_timeout_min == 10
    assert parse_params(lab_params(0)).timing.answer_timeout_min == 0
    p = good()
    p.pop("timing")
    assert parse_params(p).timing.answer_timeout_min == 10


@pytest.mark.parametrize("value", [-1, "ten", True])
def test_a_time_that_makes_no_sense_is_an_error_of_its_field(value):
    problems = validate_params(lab_params(value))
    assert [q.path for q in problems if q.severity == "error"] == ["timing.answer_timeout_min"]


def test_a_time_that_can_switch_nothing_off_is_told():
    def told(p):
        return [q.path for q in validate_params(p) if "nothing is switched off" in q.message]

    p = good()  # its supply is switched by the startup and shutdown calls
    assert told(p) == []  # the file does not ask for it
    p["timing"]["answer_timeout_min"] = 5
    assert told(p) == ["timing.answer_timeout_min"]
    p["timing"]["answer_timeout_min"] = 0
    assert told(p) == [] and told(lab_params()) == []


# ----- the runner ---------------------------------------------------------------------------------
class Asks(Measurement):
    """A measurement that only asks, with this ``on_idle``."""

    answer = None

    def run(self, ctx):
        self.answer = ctx.ask("?", ["yes", "no"], idle_s=0.05, on_idle=self.params["on_idle"])


def test_on_idle_is_called_once_and_its_note_is_in_the_question():
    called = []
    measurement = Asks({"on_idle": lambda: called.append(1) or {"text_key": "k"}})
    runner = Runner(measurement, {})
    runner.start()
    assert wait_for(lambda: "idle" in (runner.pending_questions or [{}])[0], timeout=10)
    time.sleep(0.2)
    (question,) = runner.pending_questions
    assert called == [1] and question["idle"] == {"text_key": "k"}
    runner.answer(question["id"], "no")
    assert runner.join(10) and measurement.answer == "no"


def test_an_error_of_on_idle_ends_the_run():
    def broken():
        raise MeasurementError("cannot switch it off")

    runner = Runner(Asks({"on_idle": broken}), {})
    runner.start()
    assert runner.join(10) and runner.state is RunState.FAILED
    assert runner.error["message"] == "cannot switch it off" and runner.pending_questions == []


def test_a_context_without_a_limit_asks_as_before():
    asked = []

    def ask(*args):  # the four arguments of before: an ``ask`` of a script still works
        asked.append(args)
        return "yes"

    ctx = MeasurementContext({}, lambda *_: None, None, None, ask=ask)
    assert ctx.ask("?", ["yes"]) == ctx.ask("?", ["yes"], idle_s=0, on_idle=dict) == "yes"
    assert [len(a) for a in asked] == [4, 4]
