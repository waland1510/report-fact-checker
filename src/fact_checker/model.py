"""What the model is asked and what it may answer. It never learns what the report claims."""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel

from .compare import Unit

ROLES = """
Each figure in this passage from a report is replaced by an id such as [F3]. Decide the role of every id.
- finding: a result the passage reports. A reader could look it up and find it wrong.
- definition: it only sets what a finding is about, such as a limit, the size of a group, or the day a count is for.

To tell them apart, imagine a different value there. If the sentence would then be false, it is a finding. If it would
only be about something else, and another figure would have to change with it, it is a definition.

Examples:
- "[F1]% of orders were above [F2] dollars": F1 is a finding, F2 a definition.
- "The [F3] largest clients bring in [F4]% of sales": F3 is a definition, F4 a finding.
- "On [F5] we shipped [F6] orders": F5 is a definition, F6 a finding.
- "Our best day was [F7], when a sale brought in [F8] orders": both are findings. The sentence says which day it was.
- "Orders in May fell to [F10]": F10 is a finding.
- "We shipped more than [F9] orders": F9 is a finding.
When unsure, answer finding.
""".strip()

INSTRUCTIONS = """
You help check the figures in a report against a database. One figure is hidden from you and shown as [?].
Write the query whose result belongs in that place. You are not told what the report says there: code compares.
Ids such as [F7] mark the report's other findings, hidden because they may be wrong. Work out from the database
anything you need from them. If your query needs one that only the author could have chosen, such as the limit in
"[?] orders were above [F2] dollars", write its id in the SQL (amount > F2) and you will be given its value. Never make
up a value for it.

Answer with a kind:
- query: one DuckDB SELECT returning one row and one column, the true value of the hidden figure. Say in unit what
  your query returns: number, percent (0 to 100), fraction (0 to 1), seconds, minutes, hours, ratio (3 for "3 times as
  many"), date, or hour_of_day (0 to 23).
- unverifiable: the tables cannot answer it, for example another year, money, plans or causes, or [?] is itself a limit
  the author chose. Say in reason what is missing.

Rules:
- Take names from the sentence, not from its conclusions. For "X was the busiest, with [?] trips", count the trips of X.
- Follow the table descriptions, including which table is exact and which is a sample.
- In reading, say in a few words what the hidden figure measures.

Database:
{schema}
""".strip()


FIT = """
A sentence in a report has a hidden figure, shown as [?]. Someone wrote a query to find its true value. Decide whether
the query measures the very thing the sentence states.

Answer different when it only measures something near it, for example:
- the sentence is about visitors and the query counts tickets sold;
- the sentence is about branches open today and the query counts every branch name ever recorded;
- the sentence is about one place, period or kind and the query covers another;
- the tables do not record the thing at all, so the query uses a stand-in.
Answer same when the query computes what the sentence says, even if you would have written it another way, or from a
sample described as fit for the purpose. Do not judge rounding, style or units: seconds are converted to minutes,
and fractions to percentages, afterwards. Say in difference what does not match.

Database:
{schema}
""".strip()


LINKS = """
You help check that a financial statement agrees with itself. Every amount is hidden and shown as an id such as A12.
(A12) in brackets is a negative amount. Write the relations that must hold between the amounts: code does the maths.

Look only for this kind, everywhere in the document:
{focus}
Skip plain sums of the rows of one table, unless the total comes first. They are checked already.

Write each relation as total = parts. total is one id. parts is arithmetic on ids with + - * / and brackets, and whole
numbers up to 100 when the text states them. An id in brackets in the text is already negative, so add it: A7 + A8.
Give one relation per year or column. In reason, say in a few words why it must hold. Include a relation when the
document says it must hold, even if you suspect that it will not.
""".strip()

FOCUSES = (
    """
- a balance that carries over: opening balance + what was added - what was used = closing balance. Go through every
  fund, reserve, deferred amount, cash and total net assets in turn. The closing balance of one year is the opening
  balance of the next. Something added can appear in two places, such as a contribution that is also shown as an
  allocation: count it once.
""".strip(),
    """
- the same amount given in two statements;
- an amount split into parts: a surplus and where it was allocated, a total and its shares;
- the main identity: assets = liabilities + net assets.
""".strip(),
    """
- the notes against the statements: a note that repeats a line or breaks it down, for each year it gives;
- a sentence that ties amounts together, such as instalments due so far, a share of a total, or a rate and its result.
""".strip(),
)

REVIEW = """
A financial statement has its amounts hidden and shown as ids such as A12; (A12) is a negative amount. Someone listed
relations that ought to hold between them. Code tested these, and they do not hold. For each one, look up every id again
in the document: its row, its year or column, its statement or note. Then choose:
- correct: the relation has a mistake that you can fix, such as an id from the wrong row, year or column, or an item
  that the document shows and the relation leaves out. Write the whole relation again in total and parts. Code will
  test it.
- drop: the document gives no firm reason why these should be equal. They are only related, they cover different things,
  or items that the document does not show would normally lie between them.
- stands: every id is the right one, the document's own labels or notes say these are equal, and nothing in it accounts
  for a difference. A reader would want an explanation. This includes a fund, cash or net assets whose opening balance
  and the year's additions do not lead to the closing balance, when the document shows no use or transfer that could
  explain it. If it shows one, answer correct and add it.
Do not defend a relation because it sounds like good accounting: go by this document. Say why in reason.
""".strip()


class Role(BaseModel):
    id: str
    role: Literal["finding", "definition"]


class Roles(BaseModel):
    roles: list[Role]


class Fit(BaseModel):
    difference: str
    verdict: Literal["same", "different"]


class Link(BaseModel):
    total: str
    parts: str
    reason: str


class Links(BaseModel):
    links: list[Link]


class Review(BaseModel):
    number: int
    reason: str
    verdict: Literal["correct", "drop", "stands"]
    total: str | None = None
    parts: str | None = None


class Reviews(BaseModel):
    reviews: list[Review]


@dataclass(frozen=True, slots=True)
class Question:
    figure_id: str
    passage: str
    sentence: str
    expects: str

    def text(self) -> str:
        return f"Passage:\n\n{self.passage}\n\nThe hidden figure [?] is {self.expects}, in: {self.sentence}"


class Proposal(BaseModel):
    kind: Literal["query", "unverifiable"]
    reading: str
    sql: str | None = None
    unit: Unit | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class Retry:
    proposal: Proposal
    problem: str


class Model(Protocol):
    async def definitions(self, passage: str) -> set[str]: ...

    async def fit(self, schema: str, question: Question, sql: str) -> Fit: ...

    async def propose(self, schema: str, question: Question, retry: Retry | None = None) -> Proposal: ...


class Reader(Protocol):
    async def links(self, statement: str) -> list[Link]: ...

    async def review(self, statement: str, failed: list[Link]) -> dict[int, Review]: ...


@dataclass(slots=True)
class AzureModel:
    client: object
    deployment: str
    calls: int = 0
    tokens: int = 0

    @classmethod
    def from_env(cls) -> AzureModel:
        endpoint, deployment = os.environ.get("RFC_FOUNDRY_ENDPOINT"), os.environ.get("RFC_CHAT_DEPLOYMENT")
        if not endpoint or not deployment:
            raise RuntimeError("RFC_FOUNDRY_ENDPOINT and RFC_CHAT_DEPLOYMENT are required in azure mode.")

        from azure.identity import AzureCliCredential, DefaultAzureCredential, get_bearer_token_provider
        from openai import AsyncAzureOpenAI

        subscription = os.environ.get("RFC_AZURE_CLI_SUBSCRIPTION")
        credential = (
            AzureCliCredential(subscription=subscription, process_timeout=60)
            if subscription
            else DefaultAzureCredential(process_timeout=60)
        )
        tokens = get_bearer_token_provider(credential, "https://cognitiveservices.azure.com/.default")
        client = AsyncAzureOpenAI(
            azure_endpoint=endpoint,
            azure_ad_token_provider=tokens,
            api_version="2024-10-21",
            timeout=240,
            max_retries=3,
        )
        return cls(client, deployment)

    async def definitions(self, passage: str) -> set[str]:
        messages = [{"role": "system", "content": ROLES}, {"role": "user", "content": passage}]
        answer = await self._ask(messages, Roles)
        return {role.id.strip("[]") for role in answer.roles if role.role == "definition"} if answer else set()

    async def fit(self, schema: str, question: Question, sql: str) -> Fit:
        messages = [
            {"role": "system", "content": FIT.format(schema=schema)},
            {"role": "user", "content": f"{question.text()}\n\nQuery:\n{sql}"},
        ]
        return await self._ask(messages, Fit) or Fit(difference="", verdict="same")

    async def propose(self, schema: str, question: Question, retry: Retry | None = None) -> Proposal:
        messages = [
            {"role": "system", "content": INSTRUCTIONS.format(schema=schema)},
            {"role": "user", "content": question.text()},
        ]
        if retry:
            messages += [
                {"role": "assistant", "content": retry.proposal.model_dump_json()},
                {"role": "user", "content": f"That cannot be used. {retry.problem} Answer again."},
            ]
        answer = await self._ask(messages, Proposal)
        return answer or Proposal(kind="unverifiable", reading="", reason="the model gave no usable answer")

    async def links(self, statement: str) -> list[Link]:
        async def look(focus: str) -> list[Link]:
            messages = [
                {"role": "system", "content": LINKS.format(focus=focus)},
                {"role": "user", "content": statement},
            ]
            answer = await self._ask(messages, Links, reasoning_effort="low")
            return answer.links if answer else []

        found = await asyncio.gather(*(look(focus) for focus in FOCUSES))
        return [link for links in found for link in links]

    async def review(self, statement: str, failed: list[Link]) -> dict[int, Review]:
        listed = "\n".join(f"{n}. {x.total} = {x.parts} ({x.reason})" for n, x in enumerate(failed, 1))
        messages = [
            {"role": "system", "content": REVIEW},
            {"role": "user", "content": f"{statement}\n\nRelations that do not hold:\n{listed}"},
        ]
        answer = await self._ask(messages, Reviews)
        return {r.number: r for r in answer.reviews} if answer else {}

    async def _ask[T: BaseModel](self, messages: list[dict[str, str]], shape: type[T], **options: str) -> T | None:
        response = await self.client.chat.completions.parse(
            model=self.deployment, messages=messages, response_format=shape, **options
        )
        self.calls += 1
        self.tokens += response.usage.total_tokens if response.usage else 0
        return response.choices[0].message.parsed
