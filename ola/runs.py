# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Run storage: results are written while the measurement runs (a crash loses nothing).

A run file is JSON Lines, one object per line::

    {"kind": "run",   ...header: run_id, author, host, software_version, measurement, params,
                      bindings, started_at...}
    {"kind": "point", "table": "points", "index": 0, "elapsed_s": 0.5, "values": {...}, "t": ...}
    {"kind": "trace", "name": "ch1", "trace_kind": "real|complex", "x": [...], "y": [...],
     "meta": {...}, "t": ...}
    {"kind": "log",   ...}   {"kind": "error", ...}
    {"kind": "question", "id": ..., "text": ..., "choices": [...], "data": {...}}   a question
    {"kind": "answered", "id": ..., "choice": "retry", "auto": false}               its answer
    {"kind": "bench", ...}   timing report, only when the benchmark mode was on (``ola.bench``)
    {"kind": "end",   "state": "finished|stopped|failed", "error": null | {...}}

A file without the final "end" line is a run that was interrupted: it can still be read.

A run that **failed** is not kept by default (``RunWriter(discard_failed=True)``: the file and the
folder of its waveforms are deleted when it ends; the error is in the log and in the window), so
that the history of a cable or of a device does not fill up with measurements that say nothing.
``delete_run`` deletes a run on purpose (the history window and the list of the runs of a project
use it).
Traces are stored inline as JSON (simple; very long waveforms will get a binary sidecar later).
"""

from __future__ import annotations

import csv
import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Union

from .identity import snapshot
from .measurement import Event
from .provenance import provenance
from .runner import FINAL_STATES, Runner

MAIN_TABLE = "points"


def _last_line(path: Union[str, Path], size: int = 4096) -> Optional[bytes]:
    """The last non-empty line of a file, read from its end: a tail of ``size`` bytes, made bigger
    (up to the whole file) only while the last line starts before it. The ``end`` line of a failed
    run holds the whole traceback and can be longer than the first tail. None for an empty file."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        length = f.tell()
        while True:
            start = max(0, length - size)
            f.seek(start)
            tail = f.read().rstrip(b"\r\n")
            cut = tail.rfind(b"\n")
            if cut >= 0:
                return tail[cut + 1:]
            if start == 0:
                return tail or None
            size *= 16


def end_state(path: Union[str, Path]) -> str:
    """How a run ended, from the last line of its file only (``finished``, ``stopped``, ``failed``,
    or ``interrupted`` if it is not an end line): cheap enough for a list of many runs."""
    try:
        line = _last_line(path)
    except OSError:
        return "interrupted"
    if not line:
        return "interrupted"
    try:
        item = json.loads(line.decode("utf-8", errors="replace"))
    except ValueError:
        return "interrupted"  # a truncated last line: the run was cut short
    if isinstance(item, dict) and item.get("kind") == "end":
        return str(item.get("state", "interrupted"))
    return "interrupted"


def delete_run(path: Union[str, Path], check: bool = True) -> List[str]:
    """Delete a run on purpose: its file and the folder of its waveforms (``ola.wavefiles``).
    Returns what was deleted, as paths. With ``check`` (the default) only a run file is deleted:
    ``ValueError`` for anything else, so that a wrong path never deletes another file. A run that
    is already gone is not an error."""
    from .wavefiles import delete_waves, wave_folder

    path = Path(path)
    if check and path.is_file():
        first = ""
        try:
            with open(path, encoding="utf-8") as f:
                first = f.readline()
        except OSError as exc:
            raise ValueError(f"{path}: cannot be read: {exc}") from exc
        try:
            header = json.loads(first)
        except ValueError:
            header = None
        if path.suffix != ".jsonl" or not isinstance(header, dict) or header.get("kind") != "run":
            raise ValueError(f"{path} is not a run file")
    removed: List[str] = []
    folder = wave_folder(path)
    if folder.is_dir():
        delete_waves(path)
        removed.append(str(folder))
    if path.is_file():
        path.unlink()
        removed.append(str(path))
    return removed


class RunWriter:
    """Listener for ``Runner`` that appends events to a run file."""

    def __init__(
        self,
        path: Union[str, Path],
        header: Mapping[str, Any],
        observed: Optional[Callable[[], Mapping[str, Any]]] = None,
        discard_failed: bool = False,
        on_error: Optional[Callable[[Exception], None]] = None,
    ):
        """``observed()``: called when the run ends, gives what the instruments were asked and gave
        (see ``ola.compat.observed_of``), which goes into the ``end`` record. ``discard_failed``:
        a run that ends as ``failed`` is deleted (``discarded`` is then True); stopped and finished
        runs are always kept.

        A write that fails (disk full, a network share gone) is not hidden: the writer stops
        writing, closes the file, keeps the error in ``write_error`` and calls ``on_error(error)``
        once (``Runner.storage_failed``: the run stops and ends as failed)."""
        self._observed = observed
        self._on_error = on_error
        self.write_error: Optional[OSError] = None
        self.discard_failed = discard_failed
        self.discarded = False
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._f = open(self.path, "w", encoding="utf-8", newline="\n")
        self._write({"kind": "run", **header})
        self.error: Optional[Dict[str, Any]] = None

    @staticmethod
    def header_for(runner: Runner, **extra: Any) -> Dict[str, Any]:
        """Header line of a run file built from a runner (run id, module, parameters, bound
        instruments); ``extra`` adds fields."""
        info = runner.measurement.info
        return {
            "run_id": runner.run_id,
            **provenance(),  # who, on which computer, with which version of the program
            "measurement": getattr(info, "id", type(runner.measurement).__name__),
            "module_version": getattr(info, "version", None),
            "params": runner.measurement.params,
            "bindings": {r: [h.name for h in hs] for r, hs in runner.bindings.items()},
            # who made the measurement: kept as it was that day (see ola.identity)
            "instruments": {r: [snapshot(h) for h in hs] for r, hs in runner.bindings.items()},
            **extra,
        }

    def __call__(self, event: Event) -> None:
        if self._f is None:
            return
        if event.kind == "state":
            state = event.data["state"]
            if state in {s.value for s in FINAL_STATES}:
                end = {"kind": "end", "state": state, "error": self.error, "t": event.t}
                try:
                    seen = self._observed() if self._observed else None
                    if seen:
                        end["observed"] = seen
                    self._write(end)
                finally:
                    self.close()  # even when the last write failed
                if state == "failed" and self.discard_failed:
                    self._discard()
            return
        if event.kind == "error":
            self.error = event.data
        self._write({**event.data, "kind": event.kind, "t": event.t})  # "kind" always wins

    def _write(self, obj: Mapping[str, Any]) -> None:
        if self._f is None:
            return
        line = json.dumps(obj, ensure_ascii=False, default=str, allow_nan=True) + "\n"
        try:
            self._f.write(line)
            self._f.flush()
        except OSError as exc:
            self._failed(exc)

    def _failed(self, exc: OSError) -> None:
        """The first failed write: stop writing, close the file, tell the runner once."""
        self.write_error = exc
        try:
            self._f.close()
        except OSError:
            pass  # the data that could not be flushed are lost anyway
        self._f = None
        if self._on_error is not None:
            self._on_error(exc)

    def _discard(self) -> None:
        """Delete the run file and its waveform folder (a failed run that is not kept)."""
        try:
            delete_run(self.path, check=False)
        except OSError:
            return  # it stays: better a failed run in the history than an error at the end of a run
        self.discarded = True

    def close(self) -> None:
        """Close the file (done automatically when the run ends)."""
        if self._f is not None:
            f, self._f = self._f, None
            try:
                f.close()
            except OSError as exc:  # the last data could not be flushed
                if self.write_error is None:
                    self.write_error = exc
                    if self._on_error is not None:
                        self._on_error(exc)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def read_run(path: Union[str, Path]) -> Dict[str, Any]:
    """Read a run file. Tolerates a truncated last line (interrupted run)."""
    run: Dict[str, Any] = {
        "header": None,
        "points": [],
        "tables": {},
        "traces": [],
        "logs": [],
        "errors": [],
        "questions": [],
        "bench": None,
        "end": None,
    }
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                break  # truncated final line
            kind = obj.get("kind")
            if kind == "run":
                run["header"] = obj
            elif kind == "point":
                table = obj.get("table", "points")
                if table == "points":
                    run["points"].append(obj)
                else:
                    run["tables"].setdefault(table, []).append(obj)
            elif kind == "trace":
                run["traces"].append(obj)
            elif kind == "log":
                run["logs"].append(obj)
            elif kind == "error":
                run["errors"].append(obj)
            elif kind in ("question", "answered"):
                run["questions"].append(obj)
            elif kind == "bench":
                run["bench"] = obj
            elif kind == "end":
                run["end"] = obj
    return run


def tables_with_rows(points: Sequence[Any], tables: Mapping[str, Any]) -> List[str]:
    """The names of the tables of a run to show and to export: the main one (``points``) first, if
    it has rows, then the others in order of appearance. The index of the waveform files is not
    one of them: the waveforms have their own window."""
    return ([MAIN_TABLE] if points else []) + [name for name in tables if name != "waves"]


def row_count(run: Mapping[str, Any]) -> int:
    """How many rows were measured in a read run: those of the main table or, in a run without it
    (a time log has a table for each source), those of the others."""
    if run["points"]:
        return len(run["points"])
    return sum(len(run["tables"][name]) for name in tables_with_rows((), run["tables"]))


def csv_name(run_path: Union[str, Path], table: str) -> str:
    """The file name proposed for a table that is not the main one: ``<run>_<table>.csv``."""
    safe = re.sub(r"[^\w.-]+", "_", table)
    return f"{Path(run_path).stem}_{safe}.csv"


def export_points_csv(
    run_path: Union[str, Path], csv_path: Union[str, Path], table: str = "points"
) -> int:
    """Write the rows of one table of a run to CSV (columns: index, elapsed_s, then the values in
    order of first appearance). ``table`` is ``"points"`` or the name of another table, for
    example ``"samples"``. Returns the number of rows."""
    run = read_run(run_path)
    points: List[Dict[str, Any]] = (
        run["points"] if table == "points" else run["tables"].get(table, [])
    )
    columns: List[str] = []
    for p in points:
        for key in p["values"]:
            if key not in columns:
                columns.append(key)
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["index", "elapsed_s", *columns])
        for p in points:
            w.writerow([p["index"], p["elapsed_s"], *[p["values"].get(c, "") for c in columns]])
    return len(points)


def last_traces(run_path: Union[str, Path]) -> Dict[str, Dict[str, Any]]:
    """The latest trace of every name in a run file: ``{name: trace}`` (a trace is the dictionary
    stored in the file: ``x``, ``y``, ``trace_kind``, ``meta``). A measurement that repeats a
    sweep keeps all of them in the file; this gives the newest of each."""
    latest: Dict[str, Dict[str, Any]] = {}
    for trace in read_run(run_path)["traces"]:
        latest[trace["name"]] = trace
    return latest


def export_trace_csv(
    run_path: Union[str, Path], csv_path: Union[str, Path], name: Optional[str] = None
) -> int:
    """Write one trace of a run to CSV and return the number of rows. ``name``: which trace (the
    only one if the run has just one). A real trace gives ``x,y``; a complex one (S-parameters)
    gives ``x,re,im,magnitude_db,phase_deg``, the form most tools accept."""
    from . import rf

    traces = last_traces(run_path)
    if name is None:
        if len(traces) != 1:
            raise ValueError(f"the run has {len(traces)} traces ({sorted(traces)}): choose a name")
        name = next(iter(traces))
    if name not in traces:
        raise ValueError(f"no trace named {name!r} (the run has {sorted(traces)})")
    trace = traces[name]
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if trace.get("trace_kind") == "complex":
            values = rf.from_pairs(trace["y"])
            mag, ph = rf.magnitude_db(values), rf.phase_deg(values)
            w.writerow(["x", "re", "im", "magnitude_db", "phase_deg"])
            for x, v, m, p in zip(trace["x"], values, mag, ph):
                w.writerow([x, v.real, v.imag, m, p])
        else:
            w.writerow(["x", "y"])
            w.writerows(zip(trace["x"], trace["y"]))
    return len(trace["x"])


def export_touchstone(
    run_path: Union[str, Path],
    path: Union[str, Path],
    names: Optional[Mapping[str, str]] = None,
    z0: Optional[float] = None,
    fmt: str = "RI",
    unit: str = "HZ",
) -> int:
    """Write the S-parameter traces of a run as a Touchstone file and return the number of
    frequency points. ``names`` maps a parameter to the name of its trace, for example
    ``{"S21": "S21"}`` (the default: every trace called S11, S21, S12 or S22). All the traces
    must have the same frequencies. The file extension should be ``.s1p`` or ``.s2p``. The
    reference impedance written in the file is ``z0``, or the ``z0`` of the measurement (the
    reference impedance of the VNA), or 50 ohm."""
    from . import rf

    if z0 is None:
        params = (read_run(run_path).get("header") or {}).get("params") or {}
        given = params.get("z0") if isinstance(params, dict) else None
        z0 = float(given) if isinstance(given, (int, float)) and given > 0 else 50.0
    traces = last_traces(run_path)
    mapping = dict(names) if names else {k: k for k in ("S11", "S21", "S12", "S22") if k in traces}
    if not mapping:
        raise ValueError(f"the run has no S-parameter traces (it has {sorted(traces)})")
    freq: Optional[List[float]] = None
    params: Dict[str, List[complex]] = {}
    for param, trace_name in mapping.items():
        if trace_name not in traces:
            raise ValueError(f"no trace named {trace_name!r} (the run has {sorted(traces)})")
        trace = traces[trace_name]
        if trace.get("trace_kind") != "complex":
            raise ValueError(f"trace {trace_name!r} is not complex: it cannot be an S-parameter")
        if freq is not None and list(trace["x"]) != freq:
            raise ValueError("the S-parameter traces do not have the same frequencies")
        freq = list(trace["x"])
        params[param] = rf.from_pairs(trace["y"])
    rf.write_touchstone(path, freq or [], params, z0=z0, fmt=fmt, unit=unit)
    return len(freq or [])
