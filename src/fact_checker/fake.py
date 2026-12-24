"""A scripted model for offline runs. Like the real one, it is asked by figure id and never sees the claim."""

from __future__ import annotations

from dataclasses import dataclass, field

from .model import Fit, Link, Proposal, Question, Retry, Review


@dataclass(slots=True)
class ScriptedModel:
    answers: dict[str, list[Proposal]]
    defining: set[str] = field(default_factory=set)
    misfits: dict[str, str] = field(default_factory=dict)
    read: list[str] = field(default_factory=list)
    asked: list[tuple[Question, Retry | None]] = field(default_factory=list)
    calls: int = 0
    tokens: int = 0

    async def definitions(self, passage: str) -> set[str]:
        self.calls += 1
        self.read.append(passage)
        return {i for i in self.defining if f"[{i}]" in passage}

    async def fit(self, schema: str, question: Question, sql: str) -> Fit:
        self.calls += 1
        difference = self.misfits.get(question.figure_id)
        return Fit(difference=difference or "", verdict="different" if difference else "same")

    async def propose(self, schema: str, question: Question, retry: Retry | None = None) -> Proposal:
        self.calls += 1
        turn = sum(1 for asked, _ in self.asked if asked.figure_id == question.figure_id)
        self.asked.append((question, retry))
        script = self.answers.get(question.figure_id)
        if not script:
            return Proposal(kind="unverifiable", reading="", reason="the scripted model has no answer for this figure")
        return script[min(turn, len(script) - 1)]


@dataclass(slots=True)
class ScriptedReader:
    proposed: list[Link]
    reviews: list[dict[int, Review]] = field(default_factory=list)
    read: list[str] = field(default_factory=list)
    failed: list[list[Link]] = field(default_factory=list)

    async def links(self, statement: str) -> list[Link]:
        self.read.append(statement)
        return self.proposed

    async def review(self, statement: str, failed: list[Link]) -> dict[int, Review]:
        self.read.append(statement)
        self.failed.append(failed)
        return self.reviews[len(self.failed) - 1] if len(self.failed) <= len(self.reviews) else {}
