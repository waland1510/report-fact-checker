"""Check that a financial statement agrees with itself. The model says what must be equal; code does the maths."""

from __future__ import annotations

import ast
import operator
from dataclasses import dataclass, field

from .model import Link, Reader, Review
from .statement import Amount, Statement
from .totals import Check, check

_LARGEST_CONSTANT = 100
_REVIEWS = 2
_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


@dataclass(frozen=True, slots=True)
class Agreement:
    statement: Statement
    checks: list[Check]
    doubtful: list[Check] = field(default_factory=list)
    dropped: list[tuple[Check, str]] = field(default_factory=list)

    @property
    def gaps(self) -> list[Check]:
        return [c for c in self.checks if not c.holds]

    @property
    def uncovered(self) -> list[Amount]:
        seen = {i for c in self.checks for i in c.ids}
        return [a for a in self.statement.amounts.values() if a.id not in seen]


async def agree(statement: Statement, model: Reader | None = None) -> Agreement:
    checks, doubtful, dropped = check(statement), [], []
    if not model:
        return Agreement(statement, checks)
    hidden = _described(statement, checks)
    found = test(await model.links(hidden), statement, checks)
    checks += [c for c in found if c.holds]
    failed = [c for c in found if not c.holds]
    for _ in range(_REVIEWS):
        if not failed:
            break
        reviews = await model.review(hidden, [Link(total=c.total.id, parts=c.formula, reason=c.reason) for c in failed])
        again = []
        for n, c in enumerate(failed, 1):
            review = reviews.get(n)
            if review is None:
                doubtful.append(c)
            elif review.verdict == "stands":
                checks.append(c)
            elif review.verdict == "drop":
                dropped.append((c, review.reason))
            else:
                corrected = _corrected(c, review, statement)
                if corrected is None:
                    doubtful.append(c)
                elif not corrected.holds:
                    again.append(corrected)
                elif corrected.ids not in [k.ids for k in checks]:
                    checks.append(corrected)
        failed = again
    doubtful += failed
    return Agreement(statement, checks, doubtful, dropped)


def test(links: list[Link], statement: Statement, known: list[Check]) -> list[Check]:
    """Work out every usable link that no known check already covers."""
    seen = {frozenset(c.ids) for c in known}
    found = []
    for link in links:
        try:
            c = evaluate(link, statement)
        except (ValueError, ZeroDivisionError):
            continue
        if frozenset(c.ids) not in seen:
            seen.add(frozenset(c.ids))
            found.append(c)
    return found


def _corrected(c: Check, review: Review, statement: Statement) -> Check | None:
    """The relation as corrected, or None when it is unusable or has become a different one that leaves the gap open."""
    found = test(
        [Link(total=review.total or c.total.id, parts=review.parts or "", reason=review.reason)], statement, []
    )
    if not found or (len(c.parts) > 1 and not (found[0].ids & {p.id for _, p in c.parts})):
        return None
    return found[0]


def _described(statement: Statement, checks: list[Check]) -> str:
    unlabelled = {
        c.total.id: ", ".join(p.id or "nil" for _, p in c.parts)
        for c in checks
        if c.kind == "total" and not c.total.label
    }
    notes = "\n".join(f"{total} is the total of {parts}." for total, parts in unlabelled.items())
    return statement.hidden() + (f"\n\nTotals without a label:\n{notes}" if notes else "")


def evaluate(link: Link, statement: Statement) -> Check:
    total = statement.amounts.get(link.total.strip(" ()[]"))
    if total is None:
        raise ValueError("the total is not an amount in the statement")
    used: list[tuple[int, Amount]] = []
    try:
        tree = ast.parse(link.parts.strip(), mode="eval").body
    except SyntaxError as error:
        raise ValueError("not arithmetic") from error
    computed = _value(tree, statement, used, 1)
    if not used or total.id in {a.id for _, a in used}:
        raise ValueError("it does not compare the total with other amounts")
    return Check("link", total, tuple(used), computed, link.reason, link.parts.strip())


def _value(node: ast.expr, statement: Statement, used: list[tuple[int, Amount]], sign: int) -> float:
    match node:
        case ast.Name(id=name) if name in statement.amounts:
            used.append((sign, statement.amounts[name]))
            return statement.amounts[name].value
        case ast.Constant(value=int() as number) if 0 < number <= _LARGEST_CONSTANT:
            return number
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            return -_value(operand, statement, used, -sign)
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _OPERATORS:
            turned = -sign if isinstance(op, ast.Sub) else sign
            return _OPERATORS[type(op)](_value(left, statement, used, sign), _value(right, statement, used, turned))
    raise ValueError("only ids, + - * / and whole numbers up to 100 can be used")
