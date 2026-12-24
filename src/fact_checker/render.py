from __future__ import annotations

from .checker import Finding, Report

_TITLES = {
    "contradicted": "Contradicted",
    "close": "Close, but not equal",
    "unverifiable": "Could not be checked",
    "supported": "Supported",
    "context": "Not claims",
}


def to_markdown(report: Report, title: str) -> str:
    counts = " · ".join(f"{report.count(v)} {label.lower()}" for v, label in _TITLES.items())
    lines = [f"# Fact check: {title}", "", counts]
    for verdict, label in _TITLES.items():
        findings = [f for f in report.findings if f.verdict == verdict]
        if findings:
            lines += ["", f"## {label}", ""]
            if verdict == "close":
                lines += ["Within 1%. This is more often another way of counting or rounding than a mistake.", ""]
            lines += [line for f in findings for line in _lines(f)]
    if report.not_checked:
        lines += ["", "## Sentences with no figure, not checked", ""] + [f"- {s}" for s in report.not_checked]
    return "\n".join(lines) + "\n"


def _lines(f: Finding) -> list[str]:
    if f.verdict == "context":
        return [f"- **{f.figure}**: {f.reason or 'part of the question'}"]
    if f.verdict == "unverifiable":
        return [f"- **{f.figure}**: {f.reason or 'no reason given'}", f"  > {f.sentence}"]
    source = ", from a sample" if f.from_sample else ""
    if f.verdict == "close":
        return [
            f"- **{f.figure}**: the data says **{f.actual}**{source}; {f.reason} ({f.reading})",
            f"  > {f.sentence}",
        ]
    if f.verdict == "supported":
        return [f"- **{f.figure}**: the data says {f.actual}{source} ({f.reading})"]
    lines = [f"- **{f.figure}** should be **{f.actual}**{source} ({f.reading})", f"  > {f.sentence}"]
    if f.second_actual:
        lines.append(f"  - A second query also contradicts it, but says {f.second_actual}")
    if f.likely_cause:
        lines.append(f"  - Likely cause: {f.likely_cause}")
    return [*lines, f"  - `{' '.join((f.sql or '').split())}`"]
