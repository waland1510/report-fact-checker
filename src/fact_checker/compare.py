"""Decides whether a value from the database supports a figure. Only code sees both."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from .figures import Figure

Unit = Literal["number", "percent", "fraction", "seconds", "minutes", "hours", "ratio", "date", "hour_of_day"]
_SECONDS = {"seconds": 1, "minutes": 60, "hours": 3600}
_NEAR = 0.01
_EXPECTED = {
    "number": "a plain number (unit number)",
    "percent": "a percentage (unit percent on a 0-100 scale, or fraction on a 0-1 scale)",
    "duration": "a duration (unit seconds, minutes or hours)",
    "multiple": "a multiple (unit ratio)",
    "date": "a date (unit date)",
    "time": "a time of day (unit hour_of_day)",
}


class UnitMismatchError(ValueError):
    pass


def convert(figure: Figure, raw: Any, unit: Unit) -> float | date:
    """The database value in the unit the figure is written in."""
    problem = UnitMismatchError(
        f"The hidden figure is {_EXPECTED[figure.kind]}, but the query returns {raw!r} as {unit}."
    )
    if figure.kind == "date":
        if isinstance(raw, datetime):
            return raw.date()
        if isinstance(raw, date):
            return raw
        try:
            return date.fromisoformat(str(raw)[:10])
        except ValueError:
            raise problem from None
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        raise problem
    value = float(raw)
    if figure.kind == "percent" and unit in ("percent", "fraction"):
        return value * 100 if unit == "fraction" else value
    if figure.kind == "duration" and unit in _SECONDS:
        return value * _SECONDS[unit] / _SECONDS[figure.unit or unit]
    if figure.kind == "multiple" and unit == "ratio":
        return value
    if figure.kind == "time" and unit == "hour_of_day":
        return value
    if figure.kind == "number" and unit not in ("percent", "fraction", "date"):
        return value
    raise problem


def supports(figure: Figure, actual: float | date) -> bool:
    if isinstance(actual, date):
        return (actual.month, actual.day) == figure.month_day and figure.year in (None, actual.year)
    claimed, slack = figure.value, figure.step + 1e-9
    if figure.kind == "time":
        return int(actual) == int(claimed)
    match figure.qualifier:
        case "over":
            return actual >= claimed
        case "under":
            return actual <= claimed
        case "about":
            return abs(actual - claimed) <= max(slack, abs(claimed) * 0.05)
        case "nearly":
            return claimed * 0.9 <= actual <= claimed + slack
        case "just_over":
            return claimed - slack <= actual <= claimed * 1.1
    return abs(actual - claimed) <= slack


def supports_within(figure: Figure, actual: float, margin: float) -> bool:
    """Whether any value within the margin supports the figure. The closest one to the claim or an end decides."""
    low, high = actual - margin, actual + margin
    return any(supports(figure, value) for value in (low, high, min(max(figure.value, low), high)))


def gap(figure: Figure, actual: float | date) -> str | None:
    """How a near miss differs: 1% or less is more often another way of counting or rounding than a mistake."""
    if isinstance(actual, date) or figure.kind in ("date", "time") or not actual:
        return None
    share = figure.value / actual - 1
    if abs(share) > _NEAR:
        return None
    return f"the report is {abs(share) * 100:.1g}% {'higher' if share > 0 else 'lower'}"


def show(figure: Figure, actual: float | date) -> str:
    if isinstance(actual, date):
        return actual.isoformat()
    if figure.kind == "time":
        return f"{int(actual)}:{round(actual % 1 * 60):02d}"
    number = (
        f"{actual:,.0f}"
        if float(actual).is_integer() or abs(actual) >= 1000
        else f"{actual:,.2f}".rstrip("0").rstrip(".")
    )
    suffix = {"percent": "%", "duration": f" {figure.unit}", "multiple": " times"}.get(figure.kind, "")
    return number + suffix


def likely_cause(figure: Figure, actual: float | date) -> str | None:
    if isinstance(actual, date) or figure.kind in ("date", "time") or not actual:
        return None
    if figure.kind == "duration":
        for unit, seconds in _SECONDS.items():
            in_unit = actual * _SECONDS[figure.unit or unit] / seconds
            if unit != figure.unit and supports(figure, in_unit):
                return f"{figure.text} is right in {unit}"
    for power in (10, 100, 1000):
        if supports(figure, actual * power):
            return f"too high by a factor of {power}"
        if supports(figure, actual / power):
            return f"too low by a factor of {power}"
    return None
