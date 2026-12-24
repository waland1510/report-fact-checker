"""Find the sums a statement's tables are built on, and check each one. No model."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import product
from typing import Literal

from .statement import Amount, Statement, Table

_ENOUGH = 100
_WIDEST = 7
_TOTAL = re.compile(
    r"^$|total|\bnet\b|excess|surplus|deficit|deficien|end of|ending|closing|increase|decrease"
    r"|excédent|insuffisance|à la fin|solde",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Check:
    kind: Literal["total", "across", "link"]
    total: Amount
    parts: tuple[tuple[int, Amount], ...]
    computed: float
    reason: str = ""
    formula: str = ""

    @property
    def difference(self) -> float:
        return self.total.value - self.computed

    @property
    def holds(self) -> bool:
        """Up to rounding. A link may use the other sign: a statement shows one amount both as a cost and as a use."""
        rounding = (len(self.parts) + 1) / 2
        turned = self.kind == "link" and abs(self.total.value + self.computed) <= rounding
        return abs(self.difference) <= rounding or turned

    @property
    def ids(self) -> set[str]:
        return {a.id for a in (self.total, *(p for _, p in self.parts)) if a.id}


def check(statement: Statement) -> list[Check]:
    return [c for table in statement.tables for c in (*_down(table), *_across(table))]


def _down(table: Table) -> Iterator[Check]:
    open_rows: list[int] = []
    for i, row in enumerate(table.rows):
        best: list[Check] = []
        taken = 0
        for start in range(len(open_rows) - 1):
            items = open_rows[start:]
            for sign in (1, -1):
                checks = []
                for column, total in row.cells.items():
                    cells = [table.rows[r].cells.get(column) for r in items]
                    parts = tuple((sign if n else 1, cell) for n, cell in enumerate(cells) if cell)
                    if len(parts) > 1 and any(cell.value for _, cell in parts):
                        checks.append(Check("total", total, parts, sum(s * p.value for s, p in parts)))
                held = sum(c.holds for c in checks)
                named = _TOTAL.search(row.label) or (sign > 0 and held == len(checks))
                if named and any(_proves(c) for c in checks) and held > sum(c.holds for c in best):
                    best, taken = checks, start
        if best:
            yield from best
            del open_rows[taken:]
        open_rows.append(i)


def _across(table: Table) -> Iterator[Check]:
    for at in range(2, len(table.columns)):
        best: list[Check] = []
        for start in range(max(0, at - _WIDEST), at - 1):
            for signs in product((1, -1), repeat=at - start - 1):
                checks = _row_checks(table, start, at, (1, *signs))
                held = sum(c.holds for c in checks)
                if sum(_proves(c) for c in checks) < 2 or held <= len(checks) / 2:
                    continue
                if held > sum(c.holds for c in best):
                    best = checks
        yield from best


def _row_checks(table: Table, start: int, at: int, signs: tuple[int, ...]) -> list[Check]:
    """Each row's last column against the ones before it. A sign of -1 is for a column of costs shown as positive."""
    checks = []
    for row in table.rows:
        total = row.cells.get(table.columns[at])
        shown = zip(signs, table.columns[start:at], strict=True)
        parts = tuple((sign, row.cells[column]) for sign, column in shown if column in row.cells)
        if total and len(parts) > 1:
            checks.append(Check("across", total, parts, sum(s * p.value for s, p in parts)))
    return checks


def _proves(c: Check) -> bool:
    """A sum that holds says nothing when all but one part is nil."""
    return c.holds and abs(c.total.value) >= _ENOUGH and sum(1 for _, p in c.parts if p.value) > 1
