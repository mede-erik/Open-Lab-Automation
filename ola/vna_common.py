# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""What the measurements made with a VNA have in common (no Qt).

A VNA measurement (cable, return loss, filter, antenna...) checks the same sweep, asks the user
once to calibrate and connect, sets the sweep, reads S-parameters (several sweeps averaged) and
normalises what the instrument answered. The modules call these helpers, so each one is only about
what it measures::

    check_sweep(params, problems)         # start / stop / points / scale / IF bandwidth / power
    check_common(params, problems, ...)   # frequencies of interest, limits, averages, confirm_setup
    freq, traces = acquire(ctx, handle, sweep, ["S11"], averages)
    ask_setup(ctx, "Connect the antenna to port 1.", sweep)     # raises Stopped if the user aborts

The two logical calls asked of every VNA are described in ``docs/vna-calls.md``.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from . import vna_coverage
from .call_errors import CallError
from .efficiency_spec import Problem
from .limits import LimitError, parse_limits
from .measurement import MeasurementContext, MeasurementError, Stopped
from .run_view import format_si

SCALES = ("linear", "log")
MAX_POINTS = 100_001
MAX_AVERAGES = 1000


def is_number(value: Any) -> bool:
    """True for a number that is not a bool and not NaN."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value


def frequency_label(f: float) -> str:
    """``433e6 -> "433MHz"``: for the names of result columns."""
    return format_si(f, "Hz").replace(" ", "")


# ----- checking the parameters -----------------------------------------------------------------
def check_sweep(
    params: Mapping[str, Any], out: List[Problem]
) -> Tuple[Optional[float], Optional[float]]:
    """Check ``params["sweep"]``; add the problems to ``out``. Returns ``(start, stop)`` in Hz,
    each None if it is not usable (so that later checks can skip what depends on them)."""
    sweep = params.get("sweep")
    if not isinstance(sweep, dict):
        out.append(Problem("sweep", "the sweep (start, stop, points) is missing"))
        return None, None
    start, stop = sweep.get("start_hz"), sweep.get("stop_hz")
    if not is_number(start) or start <= 0:
        out.append(Problem("sweep.start_hz", "the start frequency must be a number above 0 (Hz)"))
        start = None
    if not is_number(stop) or stop <= 0:
        out.append(Problem("sweep.stop_hz", "the stop frequency must be a number above 0 (Hz)"))
        stop = None
    if start is not None and stop is not None and start >= stop:
        out.append(Problem("sweep.stop_hz", "the stop frequency must be above the start frequency"))
    points = sweep.get("points")
    if not isinstance(points, int) or isinstance(points, bool) or not 2 <= points <= MAX_POINTS:
        text = f"the number of points must be a whole number from 2 to {MAX_POINTS}"
        out.append(Problem("sweep.points", text))
    if sweep.get("scale", "linear") not in SCALES:
        out.append(Problem("sweep.scale", f"must be one of {', '.join(SCALES)}"))
    if "if_bandwidth_hz" in sweep and (
        not is_number(sweep["if_bandwidth_hz"]) or sweep["if_bandwidth_hz"] <= 0
    ):
        out.append(
            Problem("sweep.if_bandwidth_hz", "the IF bandwidth must be a number above 0 (Hz)")
        )
    if "power_dbm" in sweep and not is_number(sweep["power_dbm"]):
        out.append(Problem("sweep.power_dbm", "the power must be a number (dBm)"))
    return start, stop


def check_asset(params: Mapping[str, Any], group: str, out: List[Problem]) -> None:
    """Check what ``params[group]`` says about the object measured, all optional: ``asset_id``, the
    code of a component of the registry (``CBL-0042``); ``dut_id``, the code of a device under test
    of the archive (``DUT-0001``), its ``version``, free text, and its ``variant``, a few named
    values (``ola.variants``)."""
    from .assets import normalize_code
    from .variants import problem as variant_problem

    item = params.get(group)
    if not isinstance(item, dict):
        return
    for key, example in (("asset_id", "CBL-0042"), ("dut_id", "DUT-0001")):
        value = item.get(key)
        if value not in (None, "") and not (isinstance(value, str) and normalize_code(value)):
            out.append(Problem(f"{group}.{key}", f"not a code (it looks like {example})"))
    if item.get("version") not in (None, "") and not isinstance(item["version"], str):
        out.append(Problem(f"{group}.version", "the version must be text"))
    message = variant_problem(item.get("variant"))
    if message:
        out.append(Problem(f"{group}.variant", message))


def apply_correction(
    ctx: MeasurementContext,
    params: Mapping[str, Any],
    freq: Sequence[float],
    s11: Sequence[complex],
    needs_phase: bool = False,
) -> Tuple[List[complex], Optional[Dict[str, Any]]]:
    """Take the cable, adapter or pad named by ``params["correction"]`` (``port1``, or ``cable`` as
    written before) out of a measured reflection (``ola.fixtures.deembed_one_port``): ``(s11,
    None)`` untouched if there is no correction, else ``(corrected, info)`` and a line in the log,
    with a warning for each doubt. ``needs_phase``: the measurement uses the phase (an impedance),
    so a fixture known only by its loss is an error."""
    from .deembed import DeembedError, corrected_reflection_for
    from .fixtures import one_port_spec

    if not one_port_spec(params.get("correction")):
        return list(s11), None
    try:
        corrected, info = corrected_reflection_for(params, freq, s11)
    except DeembedError as exc:
        raise MeasurementError(f"cable correction: {exc}") from exc
    if needs_phase and info["mode"] != "complex":
        raise MeasurementError(
            "cable correction: the impedance needs the phase of the cable, which this cable "
            f"({info['source']}) does not have: measure it in transmission or use the "
            "return loss measurement, which corrects the VSWR with the loss alone"
        )
    name = info["code"] or info["source"]
    ctx.log(
        f"corrected for the fixture {name} ({info['model']}, {info['mode']}, "
        f"{info['mean_one_way_loss_db']:.3g} dB one way on average)"
    )
    if info["over_unity_points"]:
        ctx.log(
            f"the correction makes the reflection exceed 1 at "
            f"{info['over_unity_points']} point(s): "
            "the cable data does not fit this measurement (another cable, or a calibration "
            "that is not at the same place); those points are limited just under 1",
            "warning",
        )
    for warning in info["warnings"]:
        ctx.log(f"cable {info['source']}: {warning}", "warning")
    return corrected, info


def apply_fixtures(
    ctx: MeasurementContext,
    params: Mapping[str, Any],
    freq: Sequence[float],
    traces: Mapping[str, Sequence[complex]],
) -> Tuple[Dict[str, List[complex]], Optional[Dict[str, Any]]]:
    """Take the fixtures named by ``params["correction"]`` out of the S-parameters of a transmission
    measurement (see ``ola.fixtures``): ``(traces, None)`` untouched if there is no correction,
    else ``(corrected, info)`` and a line in the log, with a warning for each doubt."""
    from .deembed import DeembedError
    from .fixtures import correct_traces

    if not params.get("correction"):
        return {k: list(v) for k, v in traces.items()}, None
    try:
        corrected, info = correct_traces(params, freq, traces)
    except DeembedError as exc:
        raise MeasurementError(f"fixture correction: {exc}") from exc
    parts = []
    for side, label in (("left", "port 1"), ("right", "port 2")):
        if side in info.get("sources", {}):
            name = info["codes"].get(side) or info["sources"][side]
            parts.append(f"{label}: {name} ({info[side + '_loss_db']:.3g} dB)")
    ctx.log(f"corrected for the fixtures, {'; '.join(parts)} ({info['model']}, {info['mode']})")
    if info["over_unity_points"]:
        ctx.log(
            f"the correction makes a reflection exceed 1 at {info['over_unity_points']} point(s): "
            "the fixture data does not fit this measurement (another cable, or a calibration "
            "that is not at the same place); those points are limited just under 1",
            "warning",
        )
    if info["gain_points"]:
        ctx.log(
            f"the device shows more than 0 dB of gain at {info['gain_points']} point(s) after the "
            "correction: right for an amplifier, otherwise the fixture data does not fit",
            "warning",
        )
    for warning in info["warnings"]:
        ctx.log(f"fixture: {warning}", "warning")
    return corrected, info


def check_common(
    params: Mapping[str, Any],
    out: List[Problem],
    start: Optional[float],
    stop: Optional[float],
    booleans: Sequence[str] = ("confirm_setup",),
) -> None:
    """Check the fields every VNA measurement has: ``frequencies_of_interest`` (inside the
    sweep), ``limits``, ``averages``, ``z0`` (the reference impedance of the VNA),
    ``group_delay_aperture``, ``require_calibration`` and the true / false ``booleans``."""
    wanted = params.get("frequencies_of_interest", [])
    if not isinstance(wanted, list) or not all(is_number(f) and f > 0 for f in wanted):
        out.append(Problem("frequencies_of_interest", "must be a list of frequencies above 0 (Hz)"))
    elif start is not None and stop is not None:
        outside = [f for f in wanted if not start <= f <= stop]
        if outside:
            shown = ", ".join(format_si(f, "Hz") for f in outside)
            text = f"outside the sweep ({shown}): nothing is measured there"
            out.append(Problem("frequencies_of_interest", text))
    try:
        parse_limits(params.get("limits"))
    except LimitError as exc:
        out.append(Problem("limits", str(exc)))
    averages = params.get("averages", 1)
    if (
        not isinstance(averages, int)
        or isinstance(averages, bool)
        or not 1 <= averages <= MAX_AVERAGES
    ):
        out.append(Problem("averages", f"must be a whole number from 1 to {MAX_AVERAGES}"))
    for key in tuple(booleans) + ("manual_reversal", "require_calibration"):
        if key in params and not isinstance(params[key], bool):
            out.append(Problem(key, "must be true or false"))
    if "z0" in params and (not is_number(params["z0"]) or params["z0"] <= 0):
        out.append(Problem("z0", "the reference impedance must be a number above 0 (ohm)"))
    aperture = params.get("group_delay_aperture", 1)
    if not isinstance(aperture, int) or isinstance(aperture, bool) or not 1 <= aperture <= 50:
        out.append(Problem("group_delay_aperture", "must be a whole number of points from 1 to 50"))


# ----- old names of the parameters -------------------------------------------------------------
# keys that the VNA measurements renamed so that the same thing has the same name everywhere:
# ``{old: new}``. A file written before keeps working: the old key is read when the new one is
# missing (``upgrade_params``), and the editor writes the new one.
RENAMED = {
    "also_return_loss": "also_s11",  # attenuator
    "gain_edge_db": "edge_db",  # amplifier
}
# the sweep of the S-parameters measurement was at the top of the file, not in ``sweep``
FLAT_SWEEP_KEYS = ("start_hz", "stop_hz", "points", "if_bandwidth_hz", "power_dbm", "scale")


def upgrade_params(
    params: Dict[str, Any], renamed: Mapping[str, str] = RENAMED, flat_sweep: bool = False
) -> bool:
    """Give the parameters of a file written before the common names their new names, in place:
    each old key of ``renamed`` becomes the new one (unless the new one is there: it wins), and with
    ``flat_sweep`` the sweep keys at the top move into ``sweep``. Returns True if anything
    changed."""
    changed = False
    for old, new in renamed.items():
        if old in params:
            value = params.pop(old)
            params.setdefault(new, value)
            changed = True
    if flat_sweep and not isinstance(params.get("sweep"), dict):
        moved = {k: params.pop(k) for k in FLAT_SWEEP_KEYS if k in params}
        if moved:
            params["sweep"] = moved
            changed = True
    return changed


def upgraded(
    params: Mapping[str, Any], renamed: Mapping[str, str] = RENAMED, flat_sweep: bool = False
) -> Dict[str, Any]:
    """A copy of ``params`` with the new names (see ``upgrade_params``); ``params`` is not
    changed."""
    out = copy.deepcopy(dict(params))
    upgrade_params(out, renamed, flat_sweep)
    return out


# ----- the sweep and the data -----------------------------------------------------------------
def sweep_frequencies(sweep: Mapping[str, Any]) -> List[float]:
    """The frequencies of a sweep: evenly spaced, or logarithmically spaced for ``scale: log``."""
    start, stop, n = float(sweep["start_hz"]), float(sweep["stop_hz"]), int(sweep["points"])
    if sweep.get("scale", "linear") == "log":
        ratio = (stop / start) ** (1 / (n - 1))
        return [start * ratio**k for k in range(n)]
    return [start + (stop - start) * k / (n - 1) for k in range(n)]


def as_trace(
    result: Any, fallback_freq: Sequence[float], what: str
) -> Tuple[List[float], List[complex]]:
    """Normalise what the VNA answered to ``(frequencies, complex values)``. Accepts
    ``{"frequency": [...], "values": [[re, im], ...]}`` or a plain list of complex numbers (or
    ``[re, im]`` pairs; the frequencies are then ``fallback_freq``). The message says what was
    wrong when it does not fit."""
    freq: Optional[Sequence[float]] = None
    values: Any = result
    if isinstance(result, dict):
        freq = result.get("frequency", result.get("freq"))
        values = result.get("values", result.get("s"))
    if not isinstance(values, (list, tuple)) or not values:
        raise MeasurementError(f"the VNA gave no data for {what} (got {type(result).__name__})")
    try:
        complex_values = [
            complex(*v) if isinstance(v, (list, tuple)) else complex(v) for v in values
        ]
    except (TypeError, ValueError) as exc:
        raise MeasurementError(f"the VNA data for {what} is not a list of complex numbers") from exc
    freq = list(freq) if freq is not None else list(fallback_freq)
    if len(freq) != len(complex_values):
        raise MeasurementError(
            f"the VNA gave {len(complex_values)} values for {what} at {len(freq)} frequencies"
        )
    return [float(f) for f in freq], complex_values


LIBRARY_SWEEP = "set_frequency_sweep"
LIBRARY_READ = "read_sparameters"


def uses_library_calls(handle: Any) -> bool:
    """True if the instrument has the calls of the instrument library's network analyzer category
    (``set_frequency_sweep``, ``run_sweep``, ``read_sparameters``); else the two simple calls
    (``set_sweep`` and ``read_sparameter``, see ``docs/vna-calls.md``)."""
    supports = getattr(handle, "supports", None)
    return bool(callable(supports) and supports(LIBRARY_SWEEP) and supports(LIBRARY_READ))


def _has(handle: Any, call: str) -> bool:
    supports = getattr(handle, "supports", None)
    return bool(callable(supports) and supports(call))


def can_set_power(handle: Any) -> bool:
    """True if the source power of the VNA can be set: the simple calls do it with the sweep, the
    library's category has the optional ``set_source_power`` (not every instrument has it)."""
    return not uses_library_calls(handle) or _has(handle, "set_source_power")


def sweep_notes(handle: Any, sweep: Mapping[str, Any]) -> List[str]:
    """What of the sweep the instrument cannot do and will be left out: the library's category has
    a linear sweep only unless the instrument has ``set_sweep_type``, and the IF bandwidth and the
    source power are optional calls."""
    if not uses_library_calls(handle):
        return []
    notes = []
    if sweep.get("scale", "linear") == "log" and not _has(handle, "set_sweep_type"):
        notes.append("this VNA sweeps linearly: the logarithmic spacing is not used")
    if "if_bandwidth_hz" in sweep and not _has(handle, "set_if_bandwidth"):
        notes.append("this VNA has no IF bandwidth setting: it stays as it is on the instrument")
    if "power_dbm" in sweep and not _has(handle, "set_source_power"):
        notes.append("this VNA has no source power setting: it stays as it is on the instrument")
    return notes


def set_sweep(handle: Any, sweep: Mapping[str, Any]) -> List[str]:
    """Send the sweep to the VNA and return what the instrument could not do (readable notes).
    With the library's calls: ``set_if_bandwidth`` and ``set_source_power`` (if the file gives them
    and the instrument has them), ``set_frequency_sweep`` (always a **linear** sweep) and **then**
    ``set_sweep_type`` (if the instrument has it: a logarithmic sweep set before would be made
    linear again). An instrument that has the call but cannot do a logarithmic sweep (the LiteVNA
    answers that the value is not handled) gives a note and stays linear. Else ``set_sweep`` with
    the optional fields only if given."""
    notes: List[str] = []
    if uses_library_calls(handle):
        for key, call in (
            ("if_bandwidth_hz", "set_if_bandwidth"),
            ("power_dbm", "set_source_power"),
        ):
            if key in sweep and _has(handle, call):
                handle.call(call, value=float(sweep[key]))
        handle.call(
            LIBRARY_SWEEP,
            start_frequency=sweep["start_hz"],
            stop_frequency=sweep["stop_hz"],
            points=sweep["points"],
        )
        if _has(handle, "set_sweep_type"):
            log = sweep.get("scale", "linear") == "log"
            try:
                handle.call("set_sweep_type", sweep_type="LOG" if log else "LINEAR")
            except CallError:
                if not log:
                    raise
                notes.append("this VNA cannot sweep logarithmically: the sweep is linear")
        return notes
    extra = {
        name: sweep[key]
        for name, key in (("if_bandwidth", "if_bandwidth_hz"), ("power", "power_dbm"))
        if key in sweep
    }
    handle.call(
        "set_sweep",
        start_frequency=sweep["start_hz"],
        stop_frequency=sweep["stop_hz"],
        points=sweep["points"],
        sweep_type=sweep.get("scale", "linear"),
        **extra,
    )
    return notes


def points_note(sweep: Mapping[str, Any], freq: Sequence[float]) -> Optional[str]:
    """What to tell the user if the sweep that was read does not have the points asked, else None.
    An analyzer that refuses the number (its maximum depends on the model and on its options) says
    nothing and keeps the one it had."""
    if len(freq) == int(sweep["points"]):
        return None
    return (
        f"the VNA measured {len(freq)} points, not the {sweep['points']} asked: it may not take "
        "that number"
    )


def range_note(sweep: Mapping[str, Any], freq: Sequence[float]) -> Optional[str]:
    """What to tell the user if the sweep that was read does not go from the start to the stop
    frequency asked, else None. An analyzer that refuses a frequency (its range depends on the
    model and on its options, and the library does not give it for all) says nothing and keeps the
    one it had. Allowed: half a step, and the rounding of the step to 1 Hz (LiteVNA)."""
    if not freq:
        return None
    asked = sweep_frequencies(sweep)
    rounding = (len(asked) - 1) / 2 + 1
    for want, near, got in ((asked[0], asked[1], freq[0]), (asked[-1], asked[-2], freq[-1])):
        if abs(got - want) > max(abs(want - near) / 2, rounding, abs(want) * 1e-6):
            break
    else:
        return None
    return (
        f"the VNA measured from {format_si(freq[0], 'Hz')} to {format_si(freq[-1], 'Hz')}, not "
        f"from {format_si(asked[0], 'Hz')} to {format_si(asked[-1], 'Hz')}: it does not take "
        "these frequencies, change the sweep"
    )


def _check_range(sweep: Mapping[str, Any], freq: Sequence[float]) -> None:
    """``MeasurementError`` if the band measured is not the one asked: a limit would be judged on
    a part of its band only."""
    wrong = range_note(sweep, freq)
    if wrong:
        raise MeasurementError(wrong)


def _library_sweep(
    handle: Any, parameters: Sequence[str], nominal: Sequence[float]
) -> Tuple[List[float], Dict[str, List[complex]], bool]:
    """Run one sweep with the library's calls and read the asked S-parameters:
    ``(frequencies, {parameter: values}, calibrated)``."""
    freq, values, calibrated, _ = _library_read(handle, parameters, nominal)
    return freq, values, calibrated


def _library_read(
    handle: Any, parameters: Sequence[str], nominal: Sequence[float]
) -> Tuple[List[float], Dict[str, List[complex]], bool, List[str]]:
    """``_library_sweep`` and, as a fourth value, the asked parameters that the calibration applied
    to the instrument does not correct (empty if it says nothing: ``uncorrected`` is optional)."""
    handle.call("run_sweep")
    result = handle.call(LIBRARY_READ, sparameters=list(parameters))
    if not isinstance(result, Mapping) or not isinstance(result.get("parameters"), Mapping):
        raise MeasurementError(
            f"the VNA gave no S-parameters (got {type(result).__name__}: expected frequency, "
            "parameters and calibrated)"
        )
    freq = [float(f) for f in result.get("frequency", nominal)]
    values: Dict[str, List[complex]] = {}
    for name in parameters:
        data = result["parameters"].get(name)
        if not isinstance(data, Mapping) or "real" not in data or "imaginary" not in data:
            have = ", ".join(sorted(result["parameters"])) or "none"
            raise MeasurementError(f"the VNA did not give {name} (it gave: {have})")
        real, imag = list(data["real"]), list(data["imaginary"])
        if not len(real) == len(imag) == len(freq):
            raise MeasurementError(
                f"the VNA gave {len(real)} + {len(imag)} values for {name} "
                f"at {len(freq)} frequencies"
            )
        values[name] = [complex(a, b) for a, b in zip(real, imag)]
    uncorrected = [str(n) for n in (result.get("uncorrected") or []) if n in values]
    return freq, values, bool(result.get("calibrated", True)), uncorrected


def acquire(
    ctx: MeasurementContext,
    handle: Any,
    sweep: Mapping[str, Any],
    parameters: Sequence[str],
    averages: int = 1,
    notes: bool = True,
    require_corrected: Sequence[str] = (),
    require_calibration: bool = False,
    status: Optional[Dict[str, Any]] = None,
    manual_reversal: bool = False,
) -> Tuple[List[float], Dict[str, List[complex]]]:
    """Set the sweep, read the S-parameters ``parameters`` ``averages`` times, and return
    ``(frequencies, {parameter: mean values})``. Reports progress and honours Stop.

    ``manual_reversal``: the VNA measures in one direction only (the LiteVNA: S11 and S21), so
    ``S22`` and ``S12`` are read by turning the device round (``acquire_reversed``): the operator
    is asked once, and the device stays turned round afterwards.

    An instrument with the library's calls reads all the parameters of one sweep together
    (``run_sweep``, then ``read_sparameters(sparameters=[...])``); one with the simple calls reads
    them one by one (``read_sparameter``). What the instrument cannot do (see ``sweep_notes``) is
    reported in the log (``notes=False`` for a sweep that is repeated many times), and so are a
    result that the instrument says is not calibrated and a sweep with fewer points than asked.
    A sweep that does not cover the band asked is a ``MeasurementError`` (see ``range_note``).

    ``require_corrected`` names parameters that must be corrected by the calibration: if the
    instrument says it did not correct one of them, ``MeasurementError`` is raised on the first
    sweep (a measurement that would give wrong numbers does not run). ``require_calibration``
    (the parameter of the same name of every VNA measurement) does the same for all the
    ``parameters``, and also stops when the instrument says its data are not calibrated. An
    instrument with the simple calls does not say: nothing is checked then.

    ``status``, if given, is filled with what the instrument said about the calibration of the
    first sweep: ``calibrated`` (True / False, None if it does not say) and ``uncorrected``."""
    if manual_reversal and set(parameters) & set(REVERSED):
        return acquire_reversed(
            ctx, handle, sweep, parameters, averages, notes, require_corrected,
            require_calibration, status,
        )  # fmt: skip
    library = uses_library_calls(handle)
    if notes:
        for note in sweep_notes(handle, sweep):
            ctx.log(note, "warning")
        # what the calibration made with the program corrects, against what is read (advisory)
        for note in vna_coverage.problems(getattr(handle, "calibration", None) or {}, parameters):
            ctx.log(note, "warning")
    for note in set_sweep(handle, sweep):
        if notes:
            ctx.log(note, "warning")
    nominal = sweep_frequencies(sweep)
    totals: Dict[str, List[complex]] = {}
    freq: List[float] = []
    for sweep_no in range(1, averages + 1):
        ctx.checkpoint()
        if library:
            freq, got, calibrated, uncorrected = _library_read(handle, parameters, nominal)
            _check_range(sweep, freq)
            if status is not None and sweep_no == 1:
                status["calibrated"], status["uncorrected"] = calibrated, list(uncorrected)
            if require_calibration and not calibrated:
                raise MeasurementError(
                    "the VNA says its data are not calibrated, and this measurement requires a "
                    "calibration: calibrate it (or apply its calibration) for this sweep first"
                )
            strict = list(parameters) if require_calibration else list(require_corrected)
            missing = [n for n in strict if n in uncorrected]
            if missing:
                raise MeasurementError(
                    f"{', '.join(missing)} is not corrected by the calibration of the VNA: "
                    "a one-port calibration (open, short, load) corrects S11 only. Make a thru "
                    "calibration (port 1 connected to port 2 without the cable) with the same "
                    "sweep, then measure again; or use the one-port (reflection) mode"
                )
            if sweep_no == 1 and notes:
                if not calibrated:
                    ctx.log(
                        "the VNA says its data are not calibrated: calibrate it (or apply its "
                        "calibration) before this measurement",
                        "warning",
                    )
                elif uncorrected:
                    ctx.log(
                        f"{', '.join(uncorrected)} not corrected: the calibration applied to the "
                        "VNA does not cover it (a one-port calibration corrects S11 only, S21 "
                        "needs a thru calibration)",
                        "warning",
                    )
            reads = list(got.items())
        else:
            if status is not None and sweep_no == 1:
                status["calibrated"], status["uncorrected"] = None, []
            reads = []
            for name in parameters:
                ctx.checkpoint()
                freq, values = as_trace(
                    handle.call("read_sparameter", parameter=name), nominal, name
                )
                reads.append((name, values))
            _check_range(sweep, freq)
        short = points_note(sweep, freq) if sweep_no == 1 and notes else None
        if short:
            ctx.log(short, "warning")
        for name, values in reads:
            if name in totals and len(totals[name]) != len(values):
                raise MeasurementError(f"the number of points of {name} changed between sweeps")
            totals[name] = (
                values if name not in totals else [a + b for a, b in zip(totals[name], values)]
            )
        ctx.progress(sweep_no, averages, f"sweep {sweep_no} of {averages}",
                     "run_p_sweep", n=sweep_no, m=averages)  # fmt: skip
    return freq, {name: [v / averages for v in values] for name, values in totals.items()}


# the parameters of the reverse direction and what they are when the device is turned round
REVERSED = {"S22": "S11", "S12": "S21"}
REVERSE_KEY = "run_q_reverse_device"  # the question, translated by the window
FORWARD_KEY = "run_q_forward_device"


def ask_forward_again(ctx: MeasurementContext) -> None:
    """After ``acquire_reversed``: ask the operator to put the device back the right way round,
    for a part of the measurement that reads the forward direction again (the compression test of
    an amplifier). ``Stopped`` if the operator aborts."""
    text = "Put the device back the right way round: its input on port 1, its output on port 2."
    info = {"kind": "reverse", "text_key": FORWARD_KEY, "text_args": {}}
    if ctx.ask(text, ["continue", "abort"], default="abort", data=info) == "abort":
        raise Stopped()


def acquire_reversed(
    ctx: MeasurementContext,
    handle: Any,
    sweep: Mapping[str, Any],
    parameters: Sequence[str],
    averages: int = 1,
    notes: bool = True,
    require_corrected: Sequence[str] = (),
    require_calibration: bool = False,
    status: Optional[Dict[str, Any]] = None,
) -> Tuple[List[float], Dict[str, List[complex]]]:
    """The four S-parameters (or those of ``parameters``) with a VNA that drives port 1 only: the
    forward ones (``S11``, ``S21``) are read as they are; then the operator turns the device
    round (its input on port 2, its output on port 1) and ``S11`` and ``S21`` are read again:
    they are the ``S22`` and the ``S12`` of the device. ``Stopped`` if the operator aborts; the
    device is left turned round.

    The reverse parameters are as good as the forward ones with the same calibration (a one-port
    calibration on port 1 and a thru), but the match of port 2 (the load match) is corrected in
    neither direction: a full two-port calibration of a two-port VNA is better."""
    forward = [n for n in parameters if n not in REVERSED]
    backward = [n for n in parameters if n in REVERSED]
    data: Dict[str, List[complex]] = {}
    freq: List[float] = []
    if forward:
        freq, got = acquire(
            ctx, handle, sweep, forward, averages, notes, require_corrected,
            require_calibration, status,
        )  # fmt: skip
        data.update(got)
    text = (
        "Turn the device round: its input on port 2 and its output on port 1 of the VNA, with "
        f"the same cables; then continue to read {', '.join(backward)}."
    )
    info = {
        "kind": "reverse",
        "text_key": REVERSE_KEY,
        "text_args": {"parameters": ", ".join(backward)},
    }
    if ctx.ask(text, ["continue", "abort"], default="abort", data=info) == "abort":
        raise Stopped()
    wanted = sorted({REVERSED[n] for n in backward}, key=["S11", "S21"].index)
    strict = [REVERSED[n] for n in backward if n in require_corrected]  # as read, turned round
    # the notes and the state of the calibration come from the first reading; the turned-round one
    # only when there was no other (S12 or S22 alone)
    rev_freq, got = acquire(
        ctx, handle, sweep, wanted, averages, notes=notes and not forward,
        require_corrected=strict, require_calibration=require_calibration,
        status=None if forward else status,
    )  # fmt: skip
    if freq and (
        len(rev_freq) != len(freq)
        or any(abs(a - b) > 1e-6 * max(abs(a), 1.0) for a, b in zip(freq, rev_freq))
    ):
        raise MeasurementError("the frequencies changed between the two directions")
    for name in backward:
        data[name] = got[REVERSED[name]]
    ctx.log(f"{', '.join(backward)} read with the device turned round (manual reversal)")
    return rev_freq if not freq else freq, data


# Which ports have a fixture: the key of the window and the sentence in English
FIXTURE_TEXTS = {
    (True, False): (
        "run_fixture_port1",
        "The fixture that was measured stays between the test lead of port 1 (calibrated at its "
        "end, WITHOUT the fixture) and the device.",
    ),
    (False, True): (
        "run_fixture_port2",
        "The fixture that was measured stays between the test lead of port 2 (calibrated at its "
        "end, WITHOUT the fixture) and the device.",
    ),
    (True, True): (
        "run_fixture_both",
        "The two fixtures that were measured stay between the test leads (calibrated at their "
        "ends, WITHOUT the fixtures) and the device.",
    ),
}


def ask_setup(
    ctx: MeasurementContext,
    connect: str,
    sweep: Mapping[str, Any],
    connect_key: str = "",
    connect_args: Optional[Mapping[str, Any]] = None,
    correction: Any = None,
    **data: Any,
) -> None:
    """Ask once whether the VNA is calibrated for this sweep and how to connect the device
    (``connect`` is that sentence, in English: for the log and the text of the question). The
    window translates the question from ``connect_key`` (a key of ``frontend/lang/modules/run``)
    and ``connect_args``. ``correction`` is the one of the parameters: the fixtures on ``port1``
    and ``port2`` that the measurement takes out must be there, and the question says so. Raises
    ``Stopped`` if the user chooses to abort: nothing has been sent to
    the instrument yet."""
    fixtures = correction if isinstance(correction, Mapping) else {}
    fixture_key, fixture_text = FIXTURE_TEXTS.get(
        (bool(fixtures.get("port1")), bool(fixtures.get("port2"))), ("", "")
    )
    connect = f"{connect} {fixture_text}".rstrip()
    text = (
        "Is the VNA calibrated for this device and this frequency range "
        f"({format_si(sweep['start_hz'], 'Hz')} to {format_si(sweep['stop_hz'], 'Hz')})? "
        f"{connect} Then continue."
    )
    info = {
        "kind": "calibration",
        "start_hz": sweep["start_hz"],
        "stop_hz": sweep["stop_hz"],
        "points": sweep["points"],
        "connect_key": connect_key,
        "connect_args": dict(connect_args or {}),
        "fixture_key": fixture_key,
        **data,
    }
    if ctx.ask(text, ["continue", "abort"], default="abort", data=info) == "abort":
        raise Stopped()
