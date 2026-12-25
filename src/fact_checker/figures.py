"""Finds every figure in a report. Code does this, so no number can be skipped by a model that did not notice it."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal

Kind = Literal["number", "percent", "duration", "multiple", "date", "time", "year"]
Qualifier = Literal["exact", "about", "over", "under", "nearly", "just_over"]

MONTHS = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]
_MONTH = "|".join(f"{m}|{m[:3]}\\.?" for m in MONTHS)
_DATE = re.compile(
    rf"\b(?:(?P<m1>{_MONTH})\s+(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(?P<y1>\d{{4}})\b)?"
    rf"|(?P<d2>\d{{1,2}})\s+(?P<m2>{_MONTH})\b(?:\s+(?P<y2>\d{{4}})\b)?"
    r"|(?P<y3>\d{4})-(?P<m3>\d{2})-(?P<d3>\d{2})\b)",
    re.IGNORECASE,
)
_TIME = re.compile(
    r"\b(?P<h>\d{1,2})(?::(?P<min>\d{2}))?(?:\s?(?P<half>[ap])\.?m\b\.?|(?<=:\d\d)(?!\w))", re.IGNORECASE
)
_NUMBER = re.compile(
    r"(?<![\w.,])(?<!\w-)(?:(?P<sign>(?<!\w)[+\u2212-])\$?)?(?P<int>\d{1,3}(?:,\d{3})+|\d+)(?:\.(?P<dec>\d+))?"
    r"(?:\s?(?P<scale>thousand|million|billion)\b|(?P<short>k|M|bn)\b)?(?![\w]|-\d)"
)
_UNIT_AFTER = re.compile(
    r"\s?(?:(?P<pct>%|per\s?cent\b)|(?P<times>times\b|x\b)|-?(?P<unit>second|minute|min|hour)s?\b)", re.I
)
_WORDS: list[tuple[re.Pattern[str], Kind, float]] = [
    (re.compile(r"\b(?:twice|double)\b", re.I), "multiple", 2),
    (re.compile(r"\btriple\b", re.I), "multiple", 3),
    (re.compile(r"\bthree[- ]quarters(?= of\b)", re.I), "percent", 75),
    (re.compile(r"\btwo[- ]thirds(?= of\b)", re.I), "percent", 200 / 3),
    (re.compile(r"\bhalf(?= (?:of|the|all)\b)", re.I), "percent", 50),
    (re.compile(r"\b(?:a|one)[- ]third(?= of\b)", re.I), "percent", 100 / 3),
    (re.compile(r"\b(?:a|one)[- ]quarter(?= of\b)", re.I), "percent", 25),
]
_UNITS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen"]
_UNITS += ["fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_SPELLED = re.compile(
    rf"(?<![\w-])(?:(?P<ten>{'|'.join(_TENS)})(?:[- ](?P<one>{'|'.join(_UNITS[:9])}))?"
    rf"|(?P<unit>{'|'.join(_UNITS[1:])}))"
    r"(?:\s(?P<scale>hundred|thousand|million|billion))?(?![\w]|-(?!second|minute|hour))",
    re.IGNORECASE,
)
_SCALES = {"hundred": 1e2, "thousand": 1e3, "k": 1e3, "million": 1e6, "M": 1e6, "billion": 1e9, "bn": 1e9}
_QUALIFIERS: list[tuple[Qualifier, str]] = [
    ("just_over", r"just over|slightly (?:more than|over)|a little over"),
    ("nearly", r"nearly|almost|close to|just under|just short of"),
    ("about", r"about|around|roughly|approximately|some|an estimated|~"),
    ("over", r"more than|over|above|at least|exceed(?:ed|ing)|topped"),
    ("under", r"less than|fewer than|under|below|at most|up to"),
]
_LIST_MARKER = re.compile(r"^\s*\d+[.)]\s", re.MULTILINE)
_APPROXIMATE = 0.05


@dataclass(frozen=True, slots=True)
class Figure:
    id: str
    start: int
    end: int
    text: str
    kind: Kind
    value: float
    step: float = 0.0
    unit: str | None = None
    qualifier: Qualifier = "exact"
    signed: bool = False
    month_day: tuple[int, int] | None = None
    year: int | None = None


def find_figures(report: str, names: frozenset[str] = frozenset()) -> list[Figure]:
    """Names from the data that contain digits, such as a station on 10e Avenue, are not figures."""
    taken = [m.span() for m in _LIST_MARKER.finditer(report)]
    for name in names:
        taken += [m.span() for m in re.finditer(re.escape(name), report)]
    found: list[dict] = []

    def add(start: int, end: int, **fields: object) -> None:
        if not any(start < e and s < end for s, e in taken):
            taken.append((start, end))
            found.append({"start": start, "end": end, "text": report[start:end], **fields})

    for m in _DATE.finditer(report):
        if parsed := _date(m):
            add(m.start(), m.end(), kind="date", value=0.0, month_day=parsed[:2], year=parsed[2])
    for m in _TIME.finditer(report):
        hour = int(m["h"]) % 12 + (12 if m["half"].lower() == "p" else 0) if m["half"] else int(m["h"])
        add(m.start(), m.end(), kind="time", value=hour + int(m["min"] or 0) / 60)
    for pattern, kind, value in _WORDS:
        for m in pattern.finditer(report):
            add(m.start(), m.end(), kind=kind, value=value, step=value * _APPROXIMATE)
    for m in _NUMBER.finditer(report):
        add(m.start(), m.end(), **_number(m, report))
    for m in _SPELLED.finditer(report):
        add(m.start(), m.end(), **_spelled(m, report))

    ordered = sorted(found, key=lambda f: f["start"])
    figures = [Figure(id=f"F{i}", qualifier=_qualifier(report, f["start"]), **f) for i, f in enumerate(ordered, 1)]
    unit = _rounded_to(figures)
    return [replace(f, step=max(f.step, unit / 2)) if unit and _is_multiple(f, unit) else f for f in figures]


def _rounded_to(figures: list[Figure]) -> int | None:
    """The unit a whole report rounds its counts to, if it has one: then 900 covers 850 to 950."""
    counts = [f for f in figures if f.kind == "number" and abs(f.value) >= 1000]
    for unit in (1000, 100):
        if len(counts) >= 5 and sum(_is_multiple(f, unit) for f in counts) >= 0.8 * len(counts):
            return unit
    return None


def _is_multiple(figure: Figure, unit: int) -> bool:
    return figure.kind == "number" and figure.value != 0 and figure.value % unit == 0


def _date(m: re.Match[str]) -> tuple[int, int, int | None] | None:
    if m["m3"]:
        month, day, year = int(m["m3"]), int(m["d3"]), int(m["y3"])
    else:
        name = (m["m1"] or m["m2"]).lower().rstrip(".")
        month = next(i for i, full in enumerate(MONTHS, 1) if full.startswith(name))
        day = int(m["d1"] or m["d2"])
        year = int(m["y1"] or m["y2"]) if (m["y1"] or m["y2"]) else None
    try:
        date(year or 2024, month, day)
    except ValueError:
        return None
    return month, day, year


def _number(m: re.Match[str], report: str) -> dict[str, object]:
    digits, decimals = m["int"].replace(",", ""), m["dec"] or ""
    scale = _SCALES.get(m["scale"] or m["short"] or "", 1.0)
    value = float(f"{digits}.{decimals or 0}") * scale
    kind, unit = _kind(report, m.end())
    if kind == "number" and re.fullmatch(r"(?:19|20)\d{2}", m.group(0)):
        kind = "year"
    step = _rounding(digits, decimals, scale, value)
    value = -value if m["sign"] in ("-", "\u2212") else value
    return {"kind": kind, "value": value, "unit": unit, "step": step, "signed": bool(m["sign"])}


def _spelled(m: re.Match[str], report: str) -> dict[str, object]:
    tens = 10 * (_TENS.index(m["ten"].lower()) + 2) if m["ten"] else 0
    ones = m["one"] or m["unit"]
    scale = _SCALES[m["scale"].lower()] if m["scale"] else 1.0
    value = (tens + (_UNITS.index(ones.lower()) + 1 if ones else 0)) * scale
    kind, unit = _kind(report, m.end())
    return {"kind": kind, "value": value, "unit": unit, "step": 0.5 * scale}


def _kind(report: str, end: int) -> tuple[Kind, str | None]:
    after = _UNIT_AFTER.match(report, end)
    if not after:
        return "number", None
    if after["pct"]:
        return "percent", None
    if after["times"]:
        return "multiple", None
    return "duration", {"min": "minute"}.get(after["unit"].lower(), after["unit"].lower()) + "s"


def _rounding(digits: str, decimals: str, scale: float, value: float) -> float:
    """How far the true value may be before the figure is wrong as written: 4.6 million covers 4.55 to 4.65."""
    if decimals or scale > 1:
        return 0.5 * 10 ** -len(decimals) * scale
    zeros = len(digits) - len(digits.rstrip("0"))
    return max(0.5, min(0.5 * 10**zeros, value * 0.01))


def _qualifier(report: str, start: int) -> Qualifier:
    before = report[max(0, start - 30) : start]
    for qualifier, words in _QUALIFIERS:
        if re.search(rf"(?:^|\W)(?:{words})\s*(?:the |an? )?\$?$", before, re.IGNORECASE):
            return qualifier
    return "exact"
