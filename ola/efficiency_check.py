# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""An efficiency of 100 % or more is an error of the measurement, not a result (no Qt).

A converter always loses something: it cannot give the power it takes, or more. A point where the
computed efficiency is 100 % or more comes from a wrong reading: an ammeter with an offset, the
scale of another shunt, two channels exchanged, a range that is too low, a disturbance. The
measurement cannot tell which reading is wrong, but it knows that the point is, and asks: measure
the point again, or skip it. A point that is skipped is **saved with its values**, and has the
reason in the column ``point_error``: whoever draws or compares the points looks at that column
(``in_error``), so that the point is a red cross apart and not a part of the curve.

The efficiency is a formula of the file (``derived``), with the name and the scale the user chose:

* it is recognised by a word of its **name**: ``efficiency``, ``eff``, ``eta``, or the word of one
  of the languages of the program (``rendimento``, ``wirkungsgrad``...): ``efficiency_out2`` is one,
  ``effective_current`` is not;
* it is a **percentage** if the formula multiplies by 100 (``100 * pout / pin``, ``pout / pin /
  0.01``) or its name ends with ``pct``: the limit is 100. Otherwise, if it is a ratio (``pout /
  pin``), the limit is 1. A name that is neither (``efficiency_loss_w = pin - pout``) has no limit.

There is no tolerance: 100 % is an error too, whatever the rounding of the arithmetic.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .formula import Formula

POINT_ERROR = "point_error"  # the column of a point in error: the reason, as a short text
CODE = "[MEAS-011]"
ROUNDING = 1e-9  # relative
NAMES = frozenset(
    ("efficiency", "efficienza", "rendimento", "rendement", "eficiencia", "rendimiento",
     "effizienz", "wirkungsgrad")
)  # fmt: skip
SHORT_NAMES = frozenset(("eff", "eta"))  # only at the start: ``i_eff`` is an effective current


def in_error(row: Mapping[str, Any]) -> bool:
    """True if a point of the results has an efficiency that cannot be."""
    return bool(row.get(POINT_ERROR))


def is_efficiency(name: str) -> bool:
    """True if a word of ``name`` (``efficiency_out2``: ``efficiency``, ``out``) is one of
    ``NAMES``, or one of ``SHORT_NAMES`` and the first (``eff_out2``) or in a percentage
    (``boost_eff_pct``)."""
    words = re.split(r"[_\d]+", name.lower())
    short = words if words[-1] == "pct" else words[:1]
    return not NAMES.isdisjoint(words) or not SHORT_NAMES.isdisjoint(short)


def _is_percent(name: str, derived: Mapping[str, Formula]) -> bool:
    formula = derived[name]
    if name.lower().endswith("pct") or formula.multiplies_by(100):
        return True
    # another name of a percentage, or the mean of some efficiencies that are percentages
    alias = formula.text in derived
    return any(
        _is_percent(used, derived)
        for used in formula.names
        if used in derived and (alias or is_efficiency(used))
    )


def limits(derived: Mapping[str, Formula]) -> Dict[str, float]:
    """What each efficiency of ``derived`` must be below: ``{"efficiency": 100.0}``."""
    found = {}
    for name, formula in derived.items():
        if is_efficiency(name):
            if _is_percent(name, derived):
                found[name] = 100.0
            elif formula.is_ratio:
                found[name] = 1.0
    return found


@dataclass
class Impossible:
    """An efficiency that cannot be: its value, its limit and what it was computed from."""

    name: str
    value: float
    limit: float
    terms: Dict[str, Any] = field(default_factory=dict)  # the quantities of its formula
    sources: Dict[str, Any] = field(default_factory=dict)  # the readings and setpoints under them

    @property
    def text(self) -> str:
        """``efficiency 104.3 % >= 100 %``: the same in every language."""
        unit = " %" if self.limit == 100 else ""
        return f"{self.name} {self.shown} >= {self.limit:g}{unit}"

    @property
    def shown(self) -> str:
        """The value with its unit (``104.3 %``), with as many digits as it takes to tell it from
        the limit."""
        digits = 4
        if abs(self.value - self.limit) > ROUNDING * self.limit:
            while digits < 12 and float(f"{self.value:.{digits}g}") == self.limit:
                digits += 1
        return f"{self.value:.{digits}g}{' %' if self.limit == 100 else ''}"


def _sources(formula: Formula, derived: Mapping[str, Formula]) -> List[str]:
    """The readings and the setpoints a formula comes from, through the other formulas."""
    found: List[str] = []
    for name in sorted(formula.names):
        new = _sources(derived[name], derived) if name in derived else [name]
        found += [n for n in new if n not in found]
    return found


def evaluate(
    derived: Mapping[str, Formula], values: Mapping[str, Any]
) -> Tuple[Dict[str, Optional[float]], List[Impossible]]:
    """The formulas computed on ``values`` (``derived`` in an order where each one needs only
    earlier ones), and the efficiencies that cannot be."""
    highest = limits(derived)
    known = dict(values)
    out: Dict[str, Optional[float]] = {}
    impossible: List[Impossible] = []
    for name, formula in derived.items():
        known[name] = out[name] = value = formula.evaluate(known)
        limit = highest.get(name)
        if value is not None and limit is not None and value >= limit * (1 - ROUNDING):
            impossible.append(
                Impossible(
                    name, value, limit,
                    {n: known.get(n) for n in sorted(formula.names) if n in derived},
                    {n: known.get(n) for n in _sources(formula, derived)},
                )
            )  # fmt: skip
    return out, impossible
