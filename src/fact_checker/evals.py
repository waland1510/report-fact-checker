"""Reports with known errors. Each figure is marked {{text|verdict|key|known error}}; the checker sees plain text.

Where more than one verdict is right, the mark lists them: supported/unverifiable. A first line such as
<!-- data: data/cpi --> names the data folder; without one it is data/bixi. It can also give the day the
report came out, as in <!-- data: data/payroll, published: 2025-11-27 -->.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .catalog import Catalog, with_digits
from .checker import Checker, Finding, Report
from .fake import ScriptedModel
from .figures import find_figures
from .model import Model, Proposal

ROOT = Path(__file__).resolve().parents[2]
_DATA = re.compile(r"<!-- data: ([\w/-]+)(?:, published: ([\d-]+))? -->\n")
_MARK = re.compile(r"\{\{(?P<text>[^{}|]+)\|(?P<verdict>[\w/]+)\|(?P<key>\w+)(?:\|(?P<planted>[^{}|]+))?\}\}")


@dataclass(frozen=True, slots=True)
class Expected:
    key: str
    text: str
    verdict: str
    planted: str | None


@dataclass(frozen=True, slots=True)
class Case:
    name: str
    text: str
    expected: list[Expected]
    data: Path = ROOT / "data" / "bixi"
    published: date | None = None


@dataclass(frozen=True, slots=True)
class Graded:
    expected: Expected
    finding: Finding

    @property
    def passed(self) -> bool:
        return self.finding.verdict in self.expected.verdict.split("/")


@dataclass(frozen=True, slots=True)
class Score:
    """A planted error marked supported is the worst outcome: the reader is told a wrong number was checked. Calling it
    right when published is as bad. A false alarm is anything else marked contradicted, including limits and figures the
    data cannot settle.
    """

    planted: int
    caught: int
    false_comfort: int
    others: int
    false_alarms: int
    correct: int
    total: int


def load_case(path: Path) -> Case:
    source = path.read_text()
    data = {}
    if named := _DATA.match(source):
        source, data = source[named.end() :], {"data": ROOT / named[1]}
        if named[2]:
            data["published"] = date.fromisoformat(named[2])
    expected = [Expected(m["key"], m["text"], m["verdict"], m["planted"]) for m in _MARK.finditer(source)]
    return Case(path.stem, _MARK.sub(lambda m: m["text"], source), expected, **data)


def grade(case: Case, report: Report) -> list[Graded]:
    findings = [f for f in report.findings if not re.fullmatch(r"(?:19|20)\d{2}", f.figure)]
    found, wanted = [f.figure for f in findings], [e.text for e in case.expected]
    if found != wanted:
        raise ValueError(f"{case.name}: the figures found do not match the marks.\nfound  {found}\nmarked {wanted}")
    return [Graded(e, f) for e, f in zip(case.expected, findings, strict=True)]


def score(graded: list[Graded]) -> Score:
    planted = [g for g in graded if g.expected.planted]
    others = [g for g in graded if not g.expected.planted]
    return Score(
        planted=len(planted),
        caught=sum(g.finding.verdict == "contradicted" for g in planted),
        false_comfort=sum(g.finding.verdict in ("supported", "revised") for g in planted),
        others=len(others),
        false_alarms=sum(g.finding.verdict == "contradicted" and not g.passed for g in others),
        correct=sum(g.passed for g in graded),
        total=len(graded),
    )


def load_golden(path: Path) -> dict[str, Proposal | None]:
    """The right answer for each key, or None for a figure that only says what another one is about."""
    answers: dict[str, Proposal | None] = {}
    for key, golden in json.loads(path.read_text()).items():
        if "sql" in golden:
            answers[key] = Proposal(kind="query", reading=key, sql=golden["sql"], unit=golden["unit"])
        elif "unverifiable" in golden:
            answers[key] = Proposal(kind="unverifiable", reading=key, reason=golden["unverifiable"])
        else:
            answers[key] = None
    return answers


def to_markdown(model: str, rounds: dict[str, list[list[Graded]]]) -> str:
    lines = [f"# Eval results · {model}", ""]
    lines += [
        "| Report | Round | Planted errors caught | Marked supported | False alarms | Correct |",
        "|---|---|---|---|---|---|",
    ]
    for name, runs in rounds.items():
        for i, graded in enumerate(runs, 1):
            s = score(graded)
            lines.append(
                f"| {name} | {i} | {s.caught} of {s.planted} | {s.false_comfort} | "
                f"{s.false_alarms} of {s.others} | {s.correct} of {s.total} |"
            )
    for name, runs in rounds.items():
        for i, graded in enumerate(runs, 1):
            wrong = [g for g in graded if not g.passed]
            if wrong:
                lines += ["", f"## {name}, round {i}: wrong verdicts", ""]
            for g in wrong:
                f = g.finding
                got = f"{f.verdict}, database says {f.actual}" if f.actual else f"{f.verdict}: {f.reason}"
                lines.append(f"- `{g.expected.key}` {f.figure}: expected {g.expected.verdict}, got {got}")
                if f.sql:
                    lines.append(f"  - `{' '.join(f.sql.split())}`")
    return "\n".join(lines) + "\n"


async def run(case: Case, model: Model) -> list[Graded]:
    checker = Checker(model, Catalog.load(case.data), case.data, case.published)
    return grade(case, await checker.check(case.text))


def scripted(case: Case, golden: dict[str, Proposal | None]) -> ScriptedModel:
    catalog = Catalog.load(case.data)
    con = catalog.connect(case.data)
    figures = [f for f in find_figures(case.text, with_digits(catalog.names(con))) if f.kind != "year"]
    con.close()
    answers = {f.id: golden[e.key] for f, e in zip(figures, case.expected, strict=True)}
    return ScriptedModel({i: [a] for i, a in answers.items() if a}, {i for i, a in answers.items() if a is None})
