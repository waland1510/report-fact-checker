"""One verdict per figure. The model proposes a query without seeing the claim; code runs it and decides."""

from __future__ import annotations

import asyncio
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .catalog import Catalog, with_digits
from .compare import Unit, UnitMismatchError, convert, gap, likely_cause, show, supports, supports_within
from .figures import Figure, find_figures
from .model import Model, Proposal, Question, Retry
from .sandbox import Sandbox, UnusableQueryError

_NARROW = 0.05
_ID = re.compile(r"(?<![A-Za-z0-9])F\d+(?![A-Za-z0-9])")

Verdict = Literal["supported", "revised", "close", "contradicted", "unverifiable", "context"]


class Finding(BaseModel):
    id: str
    figure: str
    sentence: str
    verdict: Verdict
    actual: str | None = None
    as_published: str | None = None
    second_actual: str | None = None
    reading: str = ""
    reason: str | None = None
    likely_cause: str | None = None
    sql: str | None = None
    from_sample: bool = False
    needs: list[str] = Field(default_factory=list)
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
    published: date | None = None
    concurrency: int = 8
    max_figures: int = 200

    async def check(self, text: str) -> Report:
        then = self.catalog.connect(self.data, self.published) if self.published else None
        con = self.catalog.connect(self.data)
        try:
            names = self.catalog.names(con)
            figures = find_figures(text, with_digits(names))
            if len(figures) > self.max_figures:
                raise ValueError(f"The report has {len(figures)} figures; the limit is {self.max_figures}.")
            sandbox, gate = Sandbox(con, self.catalog, names), asyncio.Semaphore(self.concurrency)
            sandbox.when_published = Sandbox(then, self.catalog, names) if then else None
            definitions = await self._definitions(text, figures, gate)

            async def one(figure: Figure) -> Finding:
                async with gate:
                    return await self._check(text, figure, figures, definitions, sandbox)

            findings = {f.id: f for f in await asyncio.gather(*(one(f) for f in figures))}
            needed = {i for f in findings.values() for i in f.needs} - definitions
            unused = [f for f in figures if f.id in definitions and not _used(text, f, figures, findings)]

            async def again(figure: Figure) -> Finding:
                async with gate:
                    return await self._check(text, figure, figures, definitions - {figure.id}, sandbox)

            for finding in await asyncio.gather(*(again(f) for f in unused)):
                findings[finding.id] = _doubted(finding, "it reads as a limit, but nothing uses it")
            for i in needed:
                findings[i] = _doubted(findings[i], "another figure uses it as a limit")
        finally:
            con.close()
            if then:
                then.close()
        return Report(findings=list(findings.values()), not_checked=_sentences_without_figures(text, figures))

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
        if self.published and figure.kind == "date" and supports(figure, self.published):
            finding.verdict, finding.reason = "context", "the day the report was published"
            return finding
        if figure.id in definitions:
            finding.verdict, finding.reason = "context", "says what another figure is about"
            return finding

        def ask(visible: set[str]) -> Question:
            shown = passage(text, figure, figures, visible)
            sentence = next(shown[s:e].strip() for s, e in _spans(shown) if "[?]" in shown[s:e])
            return Question(figure.id, shown, sentence, _expects(figure))

        hidden = {f.id for f in figures if f.kind != "year"} - definitions - {figure.id}
        first = await self._answer(finding, figure, ask, definitions, hidden, sandbox)
        if first.verdict != "contradicted":
            return first
        fit = await self.model.fit(self.catalog.describe(), ask(definitions | set(first.needs)), first.sql or "")
        if fit.verdict == "different":
            reason = f"the data has {first.actual} for something close to it ({first.reading}), but {fit.difference}"
            unknown = {"verdict": "unverifiable", "actual": None, "as_published": None, "reason": reason}
            return first.model_copy(update=unknown)
        return _confirmed(first, await self._answer(finding, figure, ask, definitions, hidden, sandbox))

    async def _answer(
        self,
        blank: Finding,
        figure: Figure,
        ask: Callable[[set[str]], Question],
        visible: set[str],
        hidden: set[str],
        sandbox: Sandbox,
    ) -> Finding:
        finding, question, retry, failures = blank.model_copy(), ask(visible), None, 0
        fallback = None
        while failures < 3:
            proposal = await self.model.propose(self.catalog.describe(), question, retry)
            finding.attempts += 1
            finding.reading, finding.sql = proposal.reading, proposal.sql
            needed = set(_ID.findall(proposal.sql or "")) & hidden
            if needed and not finding.needs:
                finding.needs, question, retry = sorted(needed), ask(visible | needed), None
                continue
            if proposal.kind != "query" and fallback:
                break
            if proposal.kind != "query":
                finding.reason, finding.sql = proposal.reason, None
                return finding
            try:
                self._decide(finding, figure, proposal, sandbox)
                problem = _doubtful(finding, figure)
                if not problem or fallback:
                    return finding
                fallback = finding.model_copy()
                raise UnusableQueryError(problem)
            except (UnusableQueryError, UnitMismatchError) as error:
                failures += 1
                finding.reason = f"no usable query: {error}"
                retry = Retry(proposal, str(error))
        return fallback.model_copy(update={"attempts": finding.attempts}) if fallback else finding

    @staticmethod
    def _decide(finding: Finding, figure: Figure, proposal: Proposal, sandbox: Sandbox) -> None:
        if not proposal.sql or not proposal.unit:
            raise UnusableQueryError("A query needs both sql and unit.")
        value = sandbox.value(proposal.sql)
        actual = convert(figure, value.raw, proposal.unit)
        finding.actual, finding.from_sample, finding.reason = show(figure, actual), value.from_sample, None
        finding.as_published = None
        if supports(figure, actual):
            finding.verdict = "supported"
        elif value.from_sample and figure.kind not in ("date", "time"):
            Checker._decide_from_sample(finding, figure, actual, value.margin, proposal.unit)
        else:
            finding.verdict = "contradicted"
        if value.margin and figure.kind not in ("date", "time"):
            finding.actual += f" ± {show(figure, convert(figure, value.margin, proposal.unit))}"
        if finding.verdict == "contradicted" and (difference := gap(figure, actual)):
            finding.verdict, finding.reason = "close", difference
        elif finding.verdict == "contradicted":
            finding.likely_cause = likely_cause(figure, actual)
        if finding.verdict in ("contradicted", "close") and sandbox.when_published:
            Checker._decide_as_published(finding, figure, actual, proposal, sandbox.when_published)

    @staticmethod
    def _decide_as_published(
        finding: Finding, figure: Figure, actual: float | date, proposal: Proposal, sandbox: Sandbox
    ) -> None:
        """A figure that matches the data of its day was right, whatever the data says now."""
        try:
            then = convert(figure, sandbox.value(proposal.sql or "").raw, proposal.unit)
        except (UnusableQueryError, UnitMismatchError):
            return
        if then == actual:
            return
        finding.as_published = show(figure, then)
        if supports(figure, then):
            finding.verdict, finding.reason, finding.likely_cause = "revised", None, None
        elif difference := gap(figure, then):
            finding.verdict, finding.reason, finding.likely_cause = "close", difference, None
        else:
            finding.verdict, finding.reason = "contradicted", None
            finding.likely_cause = likely_cause(figure, then)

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


def _doubtful(finding: Finding, figure: Figure) -> str | None:
    """What to ask about a usable result. At most this tells the model that the figure is not 0 or not negative."""
    if finding.verdict == "unverifiable":
        return "The sample is too small for this. Use an exact table if one can answer it."
    if finding.verdict == "contradicted" and figure.kind == "number" and "0" in (finding.actual, finding.as_published):
        return "The result is 0. Check that every filter and join matches rows in the data."
    shown = (finding.actual or "", finding.as_published or "")
    if finding.verdict != "revised" and not figure.signed and any(value.startswith("-") for value in shown):
        return (
            "The result is negative, but the figure is written without a sign. "
            "If the sentence already says that it fell, return the size of the fall as a positive number."
        )
    return None


def _confirmed(first: Finding, second: Finding) -> Finding:
    """Calling a figure wrong takes two blind queries. If only one says so, a person has to look."""
    attempts = first.attempts + second.attempts
    if second.verdict == "contradicted":
        other = _of_its_day(second) if _of_its_day(second) != _of_its_day(first) else None
        return first.model_copy(update={"attempts": attempts, "second_actual": other})
    outcome = f"{_of_its_day(second)} ({second.reading})" if second.actual else second.reason or "no answer"
    reason = f"two readings disagree: {_of_its_day(first)} ({first.reading}), and {outcome}"
    unknown = {"verdict": "unverifiable", "actual": None, "as_published": None, "likely_cause": None}
    return first.model_copy(update={**unknown, "attempts": attempts, "reason": reason})


def _of_its_day(finding: Finding) -> str | None:
    return finding.as_published or finding.actual


def _doubted(finding: Finding, doubt: str) -> Finding:
    """The verdict on a figure that may only be a limit: it can be supported, but only a person can call it wrong."""
    if finding.verdict in ("supported", "revised", "context"):
        return finding
    if finding.verdict == "unverifiable":
        return finding.model_copy(update={"verdict": "context", "reason": "says what another figure is about"})
    reason = f"{doubt}; as a claim, the data says {finding.actual} ({finding.reading})"
    unknown = {"verdict": "unverifiable", "actual": None, "as_published": None, "likely_cause": None}
    return finding.model_copy(update={**unknown, "reason": reason})


def _used(text: str, figure: Figure, figures: list[Figure], findings: dict[str, Finding]) -> bool:
    """Whether a query for the same paragraph contains the figure, in any form it could be written in."""
    start, end = next(block for block in _blocks(text) if block[0] <= figure.start < block[1])
    queries = " ".join(findings[f.id].sql or "" for f in figures if start <= f.start < end)
    numbers = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", queries)}
    if figure.month_day:
        return set(figure.month_day) <= numbers
    value = figure.value
    forms = (value, value * 60, value * 3600, value / 100, 1 - value / 100, 100 - value)
    return any(abs(form - number) < 1e-6 for form in forms for number in numbers)


def labelled(text: str, block: tuple[int, int], figures: list[Figure]) -> str:
    return _replaced(text, block, {f: f"[{f.id}]" for f in figures if f.kind != "year"})


def passage(text: str, figure: Figure, figures: list[Figure], definitions: set[str]) -> str:
    """The title, dateline and heading, and the paragraphs around the figure, with every finding hidden."""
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
            marks[other] = f"[{other.id}]"
    near = {0, 1, *headings[-1:], own - 1, own, own + 1} & set(range(len(blocks)))
    shown = {i: _replaced(text, blocks[i], marks) for i in sorted(near)}
    return "\n\n".join(_own_row(block) if i == own else block for i, block in shown.items()).strip()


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
    if figure.signed:
        return f"a {'percentage' if figure.kind == 'percent' else 'number'} with a sign, negative for a decrease"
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
