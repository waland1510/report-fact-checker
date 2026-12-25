"""CLI.

`python -m fact_checker check report.md [--data data/bixi]`, `python -m fact_checker agree statement.pdf` and
`python -m fact_checker evals [--rounds 3]`.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from datetime import date
from pathlib import Path

from . import evals, pdf, render
from .agree import agree
from .catalog import Catalog
from .checker import Checker
from .evals import ROOT
from .model import AzureModel
from .planted import plant
from .statement import read


async def check(args: argparse.Namespace) -> int:
    model = AzureModel.from_env()
    checker = Checker(model, Catalog.load(args.data), args.data, args.published)
    report = await checker.check(args.report.read_text())
    text = report.model_dump_json(indent=2) if args.json else render.to_markdown(report, args.report.name)
    if args.out:
        args.out.write_text(text)
    else:
        print(text)
    print(f"{model.calls} model calls, {model.tokens:,} tokens", file=sys.stderr)
    return 1 if report.count("contradicted") else 0


async def run_agree(args: argparse.Namespace) -> int:
    text = pdf.to_text(args.statement) if args.statement.suffix.lower() == ".pdf" else args.statement.read_text()
    statement = read(text)
    if not statement.tables:
        raise ValueError("no table of amounts found; is it a scan, or text without its columns?")
    model = None if args.totals_only else AzureModel.from_env()
    found = await agree(statement, model)
    report = render.agreement_to_markdown(found, args.statement.name, plant(found))
    if args.out:
        args.out.write_text(report)
    else:
        print(report)
    if model:
        print(f"{model.calls} model calls, {model.tokens:,} tokens", file=sys.stderr)
    return 1 if found.gaps else 0


async def run_evals(args: argparse.Namespace) -> int:
    azure = os.environ.get("RFC_MODE") == "azure"
    folder = ROOT / "evals"
    golden = evals.load_golden(folder / "golden.json")
    paths = sorted((args.folder or folder / "reports").glob("*.md"))
    cases = [evals.load_case(p) for p in paths if args.report in (None, p.stem)]
    if not cases:
        raise ValueError("no reports found")
    shared = AzureModel.from_env() if azure else None
    jobs = [evals.run(case, shared or evals.scripted(case, golden)) for case in cases for _ in range(args.rounds)]
    graded = await asyncio.gather(*jobs)
    rounds = {case.name: graded[i * args.rounds : (i + 1) * args.rounds] for i, case in enumerate(cases)}
    text = evals.to_markdown(shared.deployment if shared else "scripted fake", rounds)
    if args.report is None and args.folder is None:
        name = f"azure-{time.strftime('%Y%m%d')}" if azure else "latest"
        (folder / "results" / f"{name}.md").write_text(text)
    print(text)
    if shared:
        print(f"{shared.calls} model calls, {shared.tokens:,} tokens", file=sys.stderr)
    scores = [evals.score(g) for g in graded]
    return 0 if all(s.caught == s.planted and not s.false_alarms for s in scores) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fact_checker")
    commands = parser.add_subparsers(dest="command", required=True)
    c = commands.add_parser("check", help="check the figures in a report")
    c.add_argument("report", type=Path)
    c.add_argument("--data", type=Path, default=ROOT / "data" / "bixi")
    c.add_argument(
        "--published",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="when the report came out, to tell figures that were wrong from figures revised since",
    )
    c.add_argument("--json", action="store_true")
    c.add_argument("--out", type=Path)
    a = commands.add_parser("agree", help="check that a financial statement agrees with itself")
    a.add_argument("statement", type=Path, help="a PDF, or text that keeps its columns")
    a.add_argument("--totals-only", action="store_true", help="check the sums in the tables, without a model")
    a.add_argument("--out", type=Path)
    e = commands.add_parser("evals", help="check the reports with known errors")
    e.add_argument("--rounds", type=int, default=1)
    e.add_argument("--report", help="run one report by name, without writing the results file")
    e.add_argument("--folder", type=Path, help="marked reports other than evals/reports")
    args = parser.parse_args(argv)
    try:
        return asyncio.run({"check": check, "agree": run_agree, "evals": run_evals}[args.command](args))
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
