import json

import pytest

from fact_checker.evals import load_case, load_golden, run, score, scripted
from fact_checker.model import Proposal

from .conftest import ROOT

REPORTS = sorted((ROOT / "evals" / "reports").glob("*.md"))
GOLDEN = ROOT / "evals" / "golden.json"


@pytest.mark.parametrize("path", REPORTS, ids=[p.stem for p in REPORTS])
async def test_every_mark_in_the_reports_is_true(path, catalog, data):
    case = load_case(path)
    graded = await run(case, scripted(case, load_golden(GOLDEN), catalog, data), catalog, data)

    assert [(g.expected.key, g.finding.verdict, g.finding.actual) for g in graded if not g.passed] == []
    assert score(graded).planted == sum(1 for e in case.expected if e.verdict == "contradicted") >= 4


async def test_a_model_that_answers_for_the_wrong_borough_is_scored_as_false_comfort(catalog, data):
    case = load_case(ROOT / "evals" / "reports" / "year-in-numbers.md")
    golden = load_golden(GOLDEN)
    golden["verdun"] = Proposal(
        kind="query", reading="", unit="number", sql="select sum(trips) from daily_borough where borough = 'Outremont'"
    )
    result = score(await run(case, scripted(case, golden, catalog, data), catalog, data))

    assert (result.false_comfort, result.caught) == (1, result.planted - 1)


def test_every_golden_answer_is_used():
    used = {e.key for path in REPORTS for e in load_case(path).expected}

    assert used == set(json.loads(GOLDEN.read_text()))


async def test_a_limit_that_gets_checked_and_contradicted_is_a_false_alarm(catalog, data):
    case = load_case(ROOT / "evals" / "reports" / "stations.md")
    golden = load_golden(GOLDEN)
    golden["limit_50k"] = Proposal(
        kind="query", reading="", unit="number", sql="select min(departures_2025) from stations"
    )

    assert score(await run(case, scripted(case, golden, catalog, data), catalog, data)).false_alarms == 1
