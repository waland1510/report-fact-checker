"""What the model is asked and what it may answer. It never learns what the report claims."""

from __future__ import annotations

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


class Role(BaseModel):
    id: str
    role: Literal["finding", "definition"]


class Roles(BaseModel):
    roles: list[Role]


class Fit(BaseModel):
    difference: str
    verdict: Literal["same", "different"]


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
            azure_endpoint=endpoint, azure_ad_token_provider=tokens, api_version="2024-10-21", timeout=90, max_retries=3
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

    async def _ask[T: BaseModel](self, messages: list[dict[str, str]], shape: type[T]) -> T | None:
        response = await self.client.chat.completions.parse(
            model=self.deployment, messages=messages, response_format=shape
        )
        self.calls += 1
        self.tokens += response.usage.total_tokens if response.usage else 0
        return response.choices[0].message.parsed
