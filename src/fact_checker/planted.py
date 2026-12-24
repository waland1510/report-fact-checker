"""Mistype each amount of a statement in turn and count how many of the mistakes are noticed.

The links that held are reused, so no model is needed: they rest on the labels, never on the amounts.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

from .agree import Agreement, test
from .model import Link
from .statement import Amount, Statement, read
from .totals import check


@dataclass(frozen=True, slots=True)
class Planted:
    amount: Amount
    typed: str
    caught: bool
    by_sums: bool


def plant(found: Agreement, seed: int = 0) -> list[Planted]:
    statement = found.statement
    links = [Link(total=c.total.id, parts=c.formula, reason="") for c in found.checks if c.kind == "link" and c.holds]
    before = {frozenset(c.ids) for c in found.gaps}
    results = []
    for amount, typed in _mistakes(statement, random.Random(seed)):
        changed = read(statement.text[: amount.start] + typed + statement.text[amount.end :])
        checks = check(changed)
        failed = [c for c in checks + test(links, changed, checks) if not c.holds]
        noticed = [c for c in failed if amount.id in c.ids and frozenset(c.ids) not in before]
        results.append(Planted(amount, typed, bool(noticed), any(c.kind != "link" for c in noticed)))
    return results


def _mistakes(statement: Statement, chance: random.Random) -> Iterator[tuple[Amount, str]]:
    """Two digits swapped, and one digit changed, for every amount of four digits or more."""
    for amount in statement.amounts.values():
        if abs(amount.value) < 1000:
            continue
        written = statement.text[amount.start : amount.end]
        at = [i for i, ch in enumerate(written) if ch.isdigit()]
        swaps = [(i, j) for i, j in pairwise(at) if written[i] != written[j] and written[j] != "0"]
        if swaps:
            i, j = chance.choice(swaps)
            yield amount, written[:i] + written[j] + written[i + 1 : j] + written[i] + written[j + 1 :]
        i = chance.choice(at[:-1])
        digit = chance.choice([d for d in "123456789" if d != written[i]])
        yield amount, written[:i] + digit + written[i + 1 :]
