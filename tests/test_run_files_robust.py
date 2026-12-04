# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Run files and project files that do not lie: a failed write stops the run (issue 160), a long
end line is still read (issue 161), the project upgrade is written atomically (issue 162)."""

import json

from ola import project as project_module
from ola.project import Project
from ola.runner import Runner, RunState
from ola.runs import RunWriter, end_state, read_run
from tests.measurement_helpers import Scripted, run_to_end


class FailingFile:
    """A file whose ``fail_at``-th write raises ``OSError`` (a full disk), and every one after."""

    def __init__(self, real, fail_at):
        self.real, self.fail_at, self.writes, self.closed = real, fail_at, 0, False

    def write(self, text):
        self.writes += 1
        if self.writes >= self.fail_at:
            raise OSError(28, "No space left on device")
        return self.real.write(text)

    def flush(self):
        self.real.flush()

    def close(self):
        self.closed = True
        self.real.close()


def run_with_full_disk(tmp_path, fail_at=3, on_error=True):
    seen = {"points": 0}

    def run(ctx):
        for i in range(50):
            ctx.checkpoint()
            ctx.emit_point({"i": i})
            seen["points"] += 1

    runner = Runner(Scripted(run, params={}), {}, run_id="r1")
    writer = RunWriter(
        tmp_path / "run.jsonl",
        RunWriter.header_for(runner),
        on_error=runner.storage_failed if on_error else None,
    )
    fake = FailingFile(writer._f, fail_at)  # the header was the first write
    writer._f = fake
    runner.add_listener(writer)
    run_to_end(runner)
    return runner, writer, fake, seen


def test_a_failed_write_stops_the_run_and_it_ends_failed(tmp_path):
    runner, writer, fake, seen = run_with_full_disk(tmp_path)
    assert runner.state is RunState.FAILED  # not "finished" with a truncated file
    events = runner.drain()
    errors = [e.data for e in events if e.kind == "error"]
    assert len(errors) == 1 and errors[0]["phase"] == "storage"
    assert "No space left" in errors[0]["message"]
    assert seen["points"] < 50  # the measurement stopped
    assert fake.closed and writer._f is None and isinstance(writer.write_error, OSError)
    assert fake.writes == 3  # nothing more was tried after the first failure


def test_without_a_runner_the_error_is_kept_and_the_file_closed(tmp_path):
    runner, writer, fake, _ = run_with_full_disk(tmp_path, on_error=False)
    assert isinstance(writer.write_error, OSError) and fake.closed and writer._f is None


def test_the_file_is_closed_when_the_end_line_cannot_be_written(tmp_path):
    def run(ctx):
        ctx.emit_point({"a": 1})

    runner = Runner(Scripted(run, params={}), {}, run_id="r1")
    writer = RunWriter(tmp_path / "run.jsonl", RunWriter.header_for(runner))
    runner.add_listener(writer)
    # header, state running, point... the end line is the one that fails
    writer._observed = lambda: (_ for _ in ()).throw(OSError("share gone"))
    run_to_end(runner)
    assert writer._f is None


def write_run(path, end):
    lines = [{"kind": "run", "run_id": "r"}, {"kind": "point", "values": {"a": 1}}]
    text = "\n".join(json.dumps(x) for x in lines) + "\n"
    if end is not None:
        text += json.dumps(end) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_long_end_line_still_says_failed(tmp_path):
    for size in (5000, 70000, 2_000_000):  # longer than the first tail, and than the second
        end = {"kind": "end", "state": "failed", "error": {"traceback": "x" * size}}
        assert end_state(write_run(tmp_path / f"r{size}.jsonl", end)) == "failed"


def test_the_states_of_short_and_cut_runs(tmp_path):
    assert end_state(write_run(tmp_path / "a.jsonl", {"kind": "end", "state": "finished"})) == (
        "finished"
    )
    assert end_state(write_run(tmp_path / "b.jsonl", None)) == "interrupted"
    cut = tmp_path / "c.jsonl"
    cut.write_text('{"kind": "run"}\n{"kind": "end", "state": "fai', encoding="utf-8")
    assert end_state(cut) == "interrupted"  # the end line was cut while it was written
    (tmp_path / "d.jsonl").write_text("", encoding="utf-8")
    assert end_state(tmp_path / "d.jsonl") == "interrupted"
    assert end_state(tmp_path / "missing.jsonl") == "interrupted"
    crlf = tmp_path / "e.jsonl"
    crlf.write_bytes(b'{"kind": "run"}\r\n{"kind": "end", "state": "stopped"}\r\n')
    assert end_state(crlf) == "stopped"


def test_a_kept_failed_run_is_listed_as_failed(tmp_path):
    def run(ctx):
        raise RuntimeError("boom " + "y" * 6000)  # a long message: a long end line

    runner = Runner(Scripted(run, params={}), {}, run_id="r1")
    writer = RunWriter(tmp_path / "run.jsonl", RunWriter.header_for(runner))
    runner.add_listener(writer)
    run_to_end(runner)
    assert read_run(writer.path)["end"]["state"] == "failed"
    assert end_state(writer.path) == "failed"


def test_the_upgrade_of_a_project_is_written_atomically(tmp_path, monkeypatch):
    from tests.test_project_menu_flow import LEGACY

    path = tmp_path / "Old.json"
    path.write_text(json.dumps(LEGACY), encoding="utf-8")
    assert Project.needs_upgrade(path)
    written = []
    real = project_module.atomic_write_json
    monkeypatch.setattr(
        project_module, "atomic_write_json", lambda p, data: written.append(p) or real(p, data)
    )
    assert Project.upgrade_legacy(path, backup=False) is True
    assert written == [path]
    assert json.loads(path.read_text(encoding="utf-8"))["format_version"] == 2
