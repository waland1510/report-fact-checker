import json
from datetime import date

import duckdb
import pytest

from fact_checker.__main__ import main
from fact_checker.catalog import Catalog
from fact_checker.checker import Checker, Finding
from fact_checker.evals import Expected, Graded, load_case, score
from fact_checker.fake import ScriptedModel
from fact_checker.model import Proposal
from fact_checker.render import to_markdown

from .conftest import ROOT

NOVEMBER, DECEMBER = date(2025, 11, 27), date(2025, 12, 18)
SEPTEMBER = "select jobs from payroll where month = '2025-09-01'"
CHANGE = "select sum(case when month = '2025-09-01' then jobs else -jobs end) from payroll where month >= '2025-08-01'"
FALL = CHANGE.replace("then jobs else -jobs", "then -jobs else jobs")


@pytest.fixture
def releases(tmp_path):
    """August and September as first published in November, then as revised in December and in January."""
    rows = [
        (NOVEMBER, "2025-08-01", 1000),
        (NOVEMBER, "2025-09-01", 940),
        (DECEMBER, "2025-08-01", 1000),
        (DECEMBER, "2025-09-01", 970),
        (date(2026, 1, 29), "2025-08-01", 1000),
        (date(2026, 1, 29), "2025-09-01", 1020),
    ]
    values = ", ".join(f"(date '{r}', date '{m}', {jobs})" for r, m, jobs in rows)
    duckdb.sql(f"copy (select * from (values {values}) t(released, month, jobs)) to '{tmp_path}/payroll.parquet'")
    table = {
        "name": "payroll",
        "file": "payroll.parquet",
        "released": "released",
        "description": "jobs by month",
        "columns": {"month": "date", "jobs": "bigint"},
    }
    (tmp_path / "catalog.json").write_text(json.dumps({"tables": [table]}))
    return tmp_path


async def check(text, folder, sql, published=NOVEMBER, unit="number", more=()):
    script = [Proposal(kind="query", reading="jobs", sql=q, unit=unit) for q in (sql, *more)]
    model = ScriptedModel({"F1": script})
    report = await Checker(model, Catalog.load(folder), folder, published).check(text)
    return report.findings[0], model, report


@pytest.mark.parametrize(
    ("published", "jobs"),
    [(None, 1020), (NOVEMBER, 940), (date(2025, 12, 17), 940), (DECEMBER, 970), (date(2030, 1, 1), 1020)],
)
def test_the_release_of_the_day_is_the_last_one_until_then(releases, published, jobs):
    con = Catalog.load(releases).connect(releases, published)

    assert con.execute(SEPTEMBER).fetchall() == [(jobs,)]
    assert [c[0] for c in con.execute("select * from payroll").description] == ["month", "jobs"]


def test_a_date_before_the_first_release_is_refused(releases):
    with pytest.raises(ValueError, match="payroll has no release from 2025-11-26 or earlier"):
        Catalog.load(releases).connect(releases, date(2025, 11, 26))


def test_a_date_is_refused_when_no_table_keeps_its_releases(catalog, data):
    with pytest.raises(ValueError, match="none of these tables keeps its past releases"):
        catalog.connect(data, NOVEMBER)


async def test_a_figure_right_when_published_is_revised_not_wrong(releases):
    finding, model, report = await check("Payrolls had 940 jobs.", releases, SEPTEMBER)
    text = to_markdown(report, "r")

    assert (finding.verdict, finding.as_published, finding.actual) == ("revised", "940", "1,020")
    assert len(model.asked) == 1 and model.calls == len(model.read) + 1
    assert "1 revised since" in text and "- **940** is now **1,020**" in text


async def test_without_a_publication_date_it_is_contradicted(releases):
    finding, _, report = await check("Payrolls had 940 jobs.", releases, SEPTEMBER, published=None)

    assert (finding.verdict, finding.as_published, finding.actual) == ("contradicted", None, "1,020")
    assert "revised" not in to_markdown(report, "r")


async def test_a_figure_wrong_on_its_day_is_told_the_number_of_its_day(releases):
    finding, model, report = await check("Payrolls had 490 jobs.", releases, SEPTEMBER)

    assert (finding.verdict, finding.as_published, finding.actual) == ("contradicted", "940", "1,020")
    assert len(model.asked) == 2
    assert "**490** should have been **940** when this was published, and is now **1,020**" in to_markdown(report, "r")


async def test_the_likely_cause_is_judged_by_the_data_of_the_day(releases):
    finding, _, _ = await check("Payrolls had 9,400 jobs.", releases, SEPTEMBER)

    assert (finding.verdict, finding.likely_cause) == ("contradicted", "too high by a factor of 10")


async def test_a_near_miss_is_judged_by_the_data_of_the_day(releases):
    finding, _, report = await check("Payrolls had 943 jobs.", releases, SEPTEMBER)

    assert (finding.verdict, finding.reason) == ("close", "the report is 0.3% higher")
    assert "the data said **940** when this was published" in to_markdown(report, "r")


async def test_a_figure_close_to_todays_data_but_not_to_its_own_is_wrong(releases):
    finding, _, _ = await check("Payrolls had 1,019 jobs.", releases, SEPTEMBER)

    assert (finding.verdict, finding.as_published) == ("contradicted", "940")


async def test_a_fall_that_became_a_rise_is_revised(releases):
    finding, model, _ = await check("Payrolls fell by 60 jobs.", releases, CHANGE, more=[FALL])

    assert (finding.verdict, finding.as_published, finding.actual) == ("revised", "60", "-20")
    assert "size of the fall" in model.asked[1][1].problem


async def test_a_count_of_nothing_is_asked_again(releases):
    nothing = "select count(*) from payroll where jobs < 0"
    finding, model, _ = await check("Payrolls had 940 jobs.", releases, nothing, more=[SEPTEMBER])

    assert (finding.verdict, len(model.asked)) == ("revised", 2)
    assert "The result is 0." in model.asked[1][1].problem


async def test_the_day_of_publication_is_not_a_claim(releases):
    finding, model, _ = await check("November 27, 2025: payrolls fell.", releases, SEPTEMBER)

    assert (finding.verdict, finding.reason) == ("context", "the day the report was published")
    assert model.asked == []


async def test_the_day_of_publication_stays_no_claim_when_read_as_a_limit(releases):
    model = ScriptedModel({}, defining={"F1"})
    report = await Checker(model, Catalog.load(releases), releases, NOVEMBER).check("November 27, 2025: payrolls fell.")

    assert report.findings[0].verdict == "context"


async def test_two_readings_that_disagree_on_the_day_go_to_a_person(releases):
    finding, _, _ = await check(
        "Payrolls had 490 jobs.", releases, SEPTEMBER, more=["select max(jobs) / 2 - 10 from payroll"]
    )

    assert (finding.verdict, finding.as_published) == ("unverifiable", None)
    assert "two readings disagree: 940" in finding.reason


async def test_the_model_is_not_told_about_releases(releases):
    _, model, _ = await check("Payrolls had 490 jobs.", releases, SEPTEMBER)
    schema = Catalog.load(releases).describe()

    assert "released" not in schema
    assert all("2025-11-27" not in q.text() and retry is None for q, retry in model.asked)


def test_a_planted_error_called_right_for_its_day_is_false_comfort():
    finding = Finding(id="F1", figure="5", sentence="", verdict="revised")
    result = score([Graded(Expected("k", "5", "contradicted", "swapped"), finding)])

    assert (result.caught, result.false_comfort) == (0, 1)


def test_a_marked_report_can_name_its_day(tmp_path):
    path = tmp_path / "r.md"
    path.write_text("<!-- data: data/payroll, published: 2025-11-27 -->\nJobs fell by {{58,000|revised|fall}}.")
    case = load_case(path)

    assert (case.data, case.published, case.text) == (ROOT / "data" / "payroll", NOVEMBER, "Jobs fell by 58,000.")


def test_a_bad_date_is_a_message_not_a_traceback(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("RFC_FOUNDRY_ENDPOINT", "https://example.invalid")
    monkeypatch.setenv("RFC_CHAT_DEPLOYMENT", "none")
    report = tmp_path / "r.md"
    report.write_text("There were 5 trips.")

    assert main(["check", str(report), "--published", "2025-11-27"]) == 2
    assert "none of these tables keeps its past releases" in capsys.readouterr().err


def test_september_payrolls_as_published_and_as_they_stand():
    folder = ROOT / "data" / "payroll"
    sql = """select sum(case when month = '2025-09-01' then employees else -employees end) from payroll_by_industry
        where month in ('2025-08-01', '2025-09-01') and industry like 'Industrial aggregate including%'"""
    catalog = Catalog.load(folder)

    assert [int(catalog.connect(folder, day).execute(sql).fetchone()[0]) for day in (NOVEMBER, None)] == [
        -57969,
        -26844,
    ]
