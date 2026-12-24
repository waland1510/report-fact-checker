"""CLI.

`python -m fact_checker check report.md [--data data/bixi]` and `python -m fact_checker evals [--rounds 3]`.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

from . import evals, render
from .catalog import Catalog
from .checker import Checker
from .model import AzureModel

ROOT = Path(__file__).resolve().parents[2]


async def check(args: argparse.Namespace) -> int:
    model = AzureModel.from_env()
    report = await Checker(model, Catalog.load(args.data), args.data).check(args.report.read_text())
    text = report.model_dump_json(indent=2) if args.json else render.to_markdown(report, args.report.name)
    if args.out:
        args.out.write_text(text)
    else:
        print(text)
    print(f"{model.calls} model calls, {model.tokens:,} tokens", file=sys.stderr)
    return 1 if report.count("contradicted") else 0


async def run_evals(args: argparse.Namespace) -> int:
    azure = os.environ.get("RFC_MODE") == "azure"
    data, folder = ROOT / "data" / "bixi", ROOT / "evals"
    catalog, golden = Catalog.load(data), evals.load_golden(folder / "golden.json")
    paths = sorted((args.folder or folder / "reports").glob("*.md"))
    cases = [evals.load_case(p) for p in paths if args.report in (None, p.stem)]
    if not cases:
        raise ValueError("no reports found")
    shared = AzureModel.from_env() if azure else None
    jobs = [
        evals.run(case, shared or evals.scripted(case, golden, catalog, data), catalog, data)
        for case in cases
        for _ in range(args.rounds)
    ]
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
    c.add_argument("--json", action="store_true")
    c.add_argument("--out", type=Path)
    e = commands.add_parser("evals", help="check the reports with known errors")
    e.add_argument("--rounds", type=int, default=1)
    e.add_argument("--report", help="run one report by name, without writing the results file")
    e.add_argument("--folder", type=Path, help="marked reports kept elsewhere; needs RFC_MODE=azure")
    args = parser.parse_args(argv)
    try:
        return asyncio.run(check(args) if args.command == "check" else run_evals(args))
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
