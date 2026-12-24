"""One verdict per figure. The model proposes a query without seeing the claim; code runs it and decides."""

from __future__ import annotations

import asyncio
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from .catalog import Catalog
from .compare import Unit, UnitMismatchError, convert, likely_cause, show, supports, supports_within
from .figures import Figure, find_figures
from .model import Model, Proposal, Question, Retry
from .sandbox import Sandbox, UnusableQueryError

_NARROW = 0.05

Verdict = Literal["supported", "contradicted", "unverifiable", "context"]


class Finding(BaseModel):
    id: str
    figure: str
    sentence: str
    verdict: Verdict
    actual: str | None = None
    second_actual: str | None = None
    reading: str = ""
    reason: str | None = None
    likely_cause: str | None = None
    sql: str | None = None
    from_sample: bool = False
    attempts: int = 0


class Report(BaseModel):
    findings: list[Finding]
    not_checked: list[str]

    def count(self, verdict: Verdict) -> int:
        return sum(1 for f in self.findings if f.verdict == verdict)


@dataclass(slots=True)
class Checker:
    model: Model
    catalog: Catalog
    data: Path
    concurrency: int = 8
    max_figures: int = 200

    async def check(self, text: str) -> Report:
        con = self.catalog.connect(self.data)
        try:
            figures = find_figures(text, self.catalog.names_with_digits(con))
            if len(figures) > self.max_figures:
                raise ValueError(f"The report has {len(figures)} figures; the limit is {self.max_figures}.")
            sandbox, gate = Sandbox(con, self.catalog), asyncio.Semaphore(self.concurrency)
            definitions = await self._definitions(text, figures, gate)

            async def one(figure: Figure) -> Finding:
                async with gate:
                    return await self._check(text, figure, figures, definitions, sandbox)

            findings = await asyncio.gather(*(one(f) for f in figures))
        finally:
            con.close()
        return Report(findings=findings, not_checked=_sentences_without_figures(text, figures))

    async def _definitions(self, text: str, figures: list[Figure], gate: asyncio.Semaphore) -> set[str]:
        """A majority of three: a finding skipped by mistake is never checked, and a limit checked is a false alarm."""

        async def ask(block: tuple[int, int]) -> set[str]:
            async with gate:
                return await self.model.definitions(labelled(text, block, figures))

        async def one(block: tuple[int, int]) -> set[str]:
            votes = Counter(i for answer in await asyncio.gather(*(ask(block) for _ in range(3))) for i in answer)
            return {i for i, count in votes.items() if count >= 2}

        starts = [f.start for f in figures if f.kind != "year"]
        blocks = [(start, end) for start, end in _blocks(text) if any(start <= at < end for at in starts)]
        return set().union(*await asyncio.gather(*(one(block) for block in blocks)))

    async def _check(
        self, text: str, figure: Figure, figures: list[Figure], definitions: set[str], sandbox: Sandbox
    ) -> Finding:
        finding = Finding(id=figure.id, figure=figure.text, sentence=_sentence(text, figure), verdict="unverifiable")
        if figure.kind == "year":
            finding.verdict, finding.reason = "context", "a year, read as the period the text is about"
            return finding
        if figure.id in definitions:
            finding.verdict, finding.reason = "context", "says what another figure is about"
            return finding
        question = Question(figure.id, passage(text, figure, figures, definitions), _expects(figure))
        first = await self._answer(finding, figure, question, sandbox)
        if first.verdict != "contradicted":
            return first
        return _confirmed(first, await self._answer(finding, figure, question, sandbox))

    async def _answer(self, blank: Finding, figure: Figure, question: Question, sandbox: Sandbox) -> Finding:
        finding, retry = blank.model_copy(), None
        for attempt in (1, 2):
            proposal = await self.model.propose(self.catalog.describe(), question, retry)
            finding.attempts, finding.reading, finding.sql = attempt, proposal.reading, proposal.sql
            if proposal.kind != "query":
                finding.reason, finding.sql = proposal.reason, None
                return finding
            try:
                self._decide(finding, figure, proposal, sandbox)
                return finding
            except (UnusableQueryError, UnitMismatchError) as error:
                finding.reason = f"no usable query: {error}"
                retry = Retry(proposal, str(error))
        return finding

    @staticmethod
    def _decide(finding: Finding, figure: Figure, proposal: Proposal, sandbox: Sandbox) -> None:
        if not proposal.sql or not proposal.unit:
            raise UnusableQueryError("A query needs both sql and unit.")
        value = sandbox.value(proposal.sql)
        actual = convert(figure, value.raw, proposal.unit)
        finding.actual, finding.from_sample, finding.reason = show(figure, actual), value.from_sample, None
        if supports(figure, actual):
            finding.verdict = "supported"
        elif value.from_sample and figure.kind not in ("date", "time"):
            Checker._decide_from_sample(finding, figure, actual, value.margin, proposal.unit)
        else:
            finding.verdict = "contradicted"
        if value.margin and figure.kind not in ("date", "time"):
            finding.actual += f" ± {show(figure, convert(figure, value.margin, proposal.unit))}"
        if finding.verdict == "contradicted":
            finding.likely_cause = likely_cause(figure, actual)

    @staticmethod
    def _decide_from_sample(finding: Finding, figure: Figure, actual: float, margin: float | None, unit: Unit) -> None:
        """A narrow margin settles a figure either way. A wide one is itself unreliable, so only a clear miss counts."""
        if margin is None:
            finding.verdict, finding.reason = "unverifiable", "the sample is too small to tell"
            return
        width = convert(figure, margin, unit)
        narrow = width <= abs(actual) * _NARROW
        if not supports_within(figure, actual, width if narrow else 2 * width):
            finding.verdict = "contradicted"
        elif narrow:
            finding.verdict = "supported"
        else:
            finding.verdict = "unverifiable"
            finding.reason = f"the sample is too small to tell: it says {show(figure, actual)} ± {show(figure, width)}"


def _confirmed(first: Finding, second: Finding) -> Finding:
    """Calling a figure wrong takes two blind queries. If only one says so, a person has to look."""
    attempts = first.attempts + second.attempts
    if second.verdict == "contradicted":
        other = second.actual if second.actual != first.actual else None
        return first.model_copy(update={"attempts": attempts, "second_actual": other})
    outcome = f"{second.actual} ({second.reading})" if second.actual else second.reason or "no answer"
    reason = f"two readings disagree: {first.actual} ({first.reading}), and {outcome}"
    return first.model_copy(
        update={"verdict": "unverifiable", "actual": None, "likely_cause": None, "attempts": attempts, "reason": reason}
    )


def labelled(text: str, block: tuple[int, int], figures: list[Figure]) -> str:
    return _replaced(text, block, {f: f"[{f.id}]" for f in figures if f.kind != "year"})


def passage(text: str, figure: Figure, figures: list[Figure], definitions: set[str]) -> str:
    """The headings, the paragraph before and the figure's own paragraph or table row, with every finding hidden."""
    blocks = _blocks(text)
    own = next(i for i, (start, end) in enumerate(blocks) if start <= figure.start < end)
    headings = [i for i in range(own) if text[blocks[i][0] :].startswith("#")]
    marks = {}
    for other in figures:
        visible = other.kind == "year" or other.id in definitions
        repeats = _gives_away(other, figure) and _sentence(text, other) != _sentence(text, figure)
        if other.id == figure.id:
            marks[other] = "[?]"
        elif not visible or repeats:
            marks[other] = "[another figure]"
    shown = [_replaced(text, blocks[i], marks) for i in sorted({*headings[:1], *headings[-1:], max(0, own - 1), own})]
    return "\n\n".join([*shown[:-1], _own_row(shown[-1])]).strip()


def _own_row(block: str) -> str:
    lines = block.split("\n")
    if len(lines) < 3 or not re.fullmatch(r"[\s|:-]+", lines[1]):
        return block
    return "\n".join([*lines[:2], *(line for line in lines[2:] if "[?]" in line)])


def _blocks(text: str) -> list[tuple[int, int]]:
    return [m.span() for m in re.finditer(r"[^\n](?:[^\n]|\n(?!\s*\n))*", text)]


def _replaced(text: str, block: tuple[int, int], marks: dict[Figure, str]) -> str:
    parts, (at, end) = [], block
    for figure, mark in marks.items():
        if block[0] <= figure.start < end:
            parts += [text[at : figure.start], mark]
            at = figure.end
    return "".join([*parts, text[at:end]])


def _gives_away(other: Figure, figure: Figure) -> bool:
    if other.kind != figure.kind or other.unit != figure.unit:
        return False
    return other.month_day == figure.month_day and abs(other.value - figure.value) <= max(other.step, figure.step)


def _expects(figure: Figure) -> str:
    return {
        "number": "a number",
        "percent": "a percentage",
        "duration": f"a duration in {figure.unit}",
        "multiple": "a multiple, how many times as many",
        "date": "a date",
        "time": "a time of day",
    }[figure.kind]


_SENTENCE = re.compile(r"(?:[^\n.!?]|[.!?](?!\s+[A-ZÀ-Ý]|\s*$|\s*\n))+[.!?]*")


def _spans(text: str) -> list[tuple[int, int]]:
    return [m.span() for m in _SENTENCE.finditer(text) if m.group(0).strip()]


def _sentence(text: str, figure: Figure) -> str:
    return next((text[s:e].strip() for s, e in _spans(text) if s <= figure.start < e), figure.text)


def _sentences_without_figures(text: str, figures: list[Figure]) -> list[str]:
    checked = [f for f in figures if f.kind != "year"]
    return [
        sentence
        for s, e in _spans(text)
        if (sentence := text[s:e].strip())
        and not sentence.startswith("#")
        and re.search(r"[^\W\d]", sentence)
        and not any(s <= f.start < e for f in checked)
    ]
