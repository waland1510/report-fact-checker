from __future__ import annotations

import re

from .agree import Agreement
from .checker import Finding, Report
from .planted import Planted
from .statement import Amount
from .totals import Check

_TITLES = {
    "contradicted": "Contradicted",
    "revised": "Revised since",
    "close": "Close, but not equal",
    "unverifiable": "Could not be checked",
    "supported": "Supported",
    "context": "Not claims",
}


def to_markdown(report: Report, title: str) -> str:
    shown = [v for v in _TITLES if v != "revised" or report.count(v)]
    counts = " · ".join(f"{report.count(v)} {_TITLES[v].lower()}" for v in shown)
    lines = [f"# Fact check: {title}", "", counts]
    for verdict, label in _TITLES.items():
        findings = [f for f in report.findings if f.verdict == verdict]
        if findings:
            lines += ["", f"## {label}", ""]
            if verdict == "close":
                lines += ["Within 1%. This is more often another way of counting or rounding than a mistake.", ""]
            if verdict == "revised":
                lines += ["These matched the data when the report was published. The data has changed since.", ""]
            lines += [line for f in findings for line in _lines(f)]
    if report.not_checked:
        lines += ["", "## Sentences with no figure, not checked", ""] + [f"- {s}" for s in report.not_checked]
    return "\n".join(lines) + "\n"


def agreement_to_markdown(found: Agreement, title: str, planted: list[Planted] | None = None) -> str:
    sums = [c for c in found.gaps if c.kind != "link"]
    links = [c for c in found.gaps if c.kind == "link"]
    unsure = [c for c in found.doubtful if not c.holds]
    held = sum(c.holds for c in found.checks)
    counts = f"{held} checks agree · {len(sums)} sums that do not · {len(links)} unexplained · {len(unsure)} to look at"
    lines = [f"# Does it agree with itself? {title}", "", counts]
    for heading, note, checks in (
        ("Sums that do not add up", "The same sum works in another column or row.", sums),
        (
            "Unexplained",
            "By the labels and notes these are equal, and nothing in the document says why not.",
            links,
        ),
        ("To look at", "These would normally be equal, but there may be a good reason why they are not.", unsure),
    ):
        if checks:
            lines += ["", f"## {heading}", "", note, ""] + [line for c in checks for line in _gap(c, found)]
    if found.dropped:
        lines += [
            "",
            "## Set aside",
            "",
            "Not equal, but the model saw no firm reason in the document why they should be.",
            "",
        ]
        lines += [
            f"- {_name(c.total)}: {_money(c.total.value)}, against {_money(c.computed)}. {_with_values(why, found)}"
            for c, why in found.dropped
        ]
    if planted:
        sums = sum(p.by_sums for p in planted)
        lines += ["", f"If one amount were mistyped, the sums would notice {sums} times out of {len(planted)}."]
        if more := sum(p.caught for p in planted) - sums:
            lines[-1] += f" The links found in this run could notice {more} more."
    if found.uncovered:
        lines += ["", "## Amounts no check touches", ""] + [f"- {_name(a)}: {_money(a.value)}" for a in found.uncovered]
    return "\n".join(lines) + "\n"


def _gap(c: Check, found: Agreement) -> list[str]:
    parts = " ".join(f"{'-' if s < 0 else '+'} {_money(p.value)} ({_name(p)})" for s, p in c.parts).removeprefix("+ ")
    stated, computed = _money(c.total.value), _money(c.computed)
    lines = [f"- **{_name(c.total)}** is {stated}, not {computed}: a difference of {_money(c.difference)}."]
    if c.formula and re.search(r"[*/]", c.formula):
        parts = _with_values(c.formula, found) + ", from " + "; ".join(_name(p) for _, p in c.parts)
    lines.append(f"  - {parts}")
    if c.reason:
        lines.append(f"  - {_with_values(c.reason, found)}")
    return lines


def _with_values(text: str, found: Agreement) -> str:
    amounts = found.statement.amounts
    return re.sub(r"\bA\d+\b", lambda m: _money(amounts[m[0]].value) if m[0] in amounts else m[0], text)


def _name(a: Amount) -> str:
    label = a.label if len(a.label) <= 90 else "…" + a.label[-90:]
    return f"{label or 'unlabelled total'}{f', {a.column}' if a.column else ''}"


def _money(value: float) -> str:
    return f"{value:,.0f}" if value == round(value) else f"{value:,.2f}"


def _lines(f: Finding) -> list[str]:
    if f.verdict == "context":
        return [f"- **{f.figure}**: {f.reason or 'part of the question'}"]
    if f.verdict == "unverifiable":
        return [f"- **{f.figure}**: {f.reason or 'no reason given'}", f"  > {f.sentence}"]
    source = ", from a sample" if f.from_sample else ""
    if f.verdict == "revised":
        return [f"- **{f.figure}** is now **{f.actual}** ({f.reading})", f"  > {f.sentence}"]
    if f.verdict == "close":
        said = f"said **{f.as_published}** when this was published" if f.as_published else f"says **{f.actual}**"
        return [
            f"- **{f.figure}**: the data {said}{source}; {f.reason} ({f.reading})",
            f"  > {f.sentence}",
        ]
    if f.verdict == "supported":
        return [f"- **{f.figure}**: the data says {f.actual}{source} ({f.reading})"]
    right = f"should be **{f.actual}**"
    if f.as_published:
        right = f"should have been **{f.as_published}** when this was published, and is now **{f.actual}**"
    lines = [f"- **{f.figure}** {right}{source} ({f.reading})", f"  > {f.sentence}"]
    if f.second_actual:
        lines.append(f"  - A second query also contradicts it, but says {f.second_actual}")
    if f.likely_cause:
        lines.append(f"  - Likely cause: {f.likely_cause}")
    return [*lines, f"  - `{' '.join((f.sql or '').split())}`"]
