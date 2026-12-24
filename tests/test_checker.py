import re

import pytest

from fact_checker.checker import Checker, passage
from fact_checker.evals import load_case, load_golden, scripted
from fact_checker.fake import ScriptedModel
from fact_checker.figures import find_figures
from fact_checker.model import Proposal
from fact_checker.render import to_markdown

from .conftest import ROOT

VERDUN = "select sum(trips) from daily_borough where borough = 'Verdun'"
SHARE = "select sum(trips) filter (borough = 'Verdun') / sum(trips) from daily_borough"


def query(sql, unit="number"):
    return Proposal(kind="query", reading="trips in Verdun", sql=sql, unit=unit)


async def check(text, catalog, data, *script):
    model = ScriptedModel({"F1": list(script)})
    return await Checker(model, catalog, data).check(text), model


async def test_code_decides_between_supported_and_contradicted(catalog, data):
    right, _ = await check("Verdun had 321,376 trips.", catalog, data, query(VERDUN))
    wrong, _ = await check("Verdun had 224,281 trips.", catalog, data, query(VERDUN))

    assert right.findings[0].verdict == "supported"
    assert (wrong.findings[0].verdict, wrong.findings[0].actual) == ("contradicted", "321,376")


async def test_an_unusable_query_is_sent_back_once_with_the_reason(catalog, data):
    report, model = await check(
        "Verdun had 321,376 trips.", catalog, data, query("select borough from stations"), query(VERDUN)
    )

    assert (report.findings[0].verdict, report.findings[0].attempts) == ("supported", 2)
    assert "more than one row" in model.asked[1][1].problem


async def test_a_figure_with_no_usable_query_is_unverifiable_not_wrong(catalog, data):
    report, model = await check("Verdun had 321,376 trips.", catalog, data, query("select 1 from"), query("select 5"))

    assert report.findings[0].verdict == "unverifiable"
    assert "does not read any data" in report.findings[0].reason
    assert report.findings[0].actual is None and len(model.asked) == 3


async def test_a_mismatched_unit_is_sent_back(catalog, data):
    report, _ = await check(
        "Verdun had 2.3% of trips.",
        catalog,
        data,
        query(VERDUN),
        query(f"select ({VERDUN}) / sum(trips) from daily_borough", "fraction"),
    )

    assert (report.findings[0].verdict, report.findings[0].actual) == ("supported", "2.26%")


async def test_years_are_not_sent_to_the_model(catalog, data):
    report, model = await check("In 2025 riders were happy.", catalog, data)

    assert report.findings[0].verdict == "context" and model.calls == 0
    assert report.not_checked == ["In 2025 riders were happy."]


async def test_a_very_long_report_is_refused(catalog, data):
    with pytest.raises(ValueError, match="the limit is 2"):
        await Checker(ScriptedModel({}), catalog, data, max_figures=2).check("One 10, two 20, three 30.")


@pytest.mark.parametrize("name", ["year-in-numbers", "stations", "verdun-memo"])
async def test_the_model_never_sees_a_finding(name, catalog, data):
    case = load_case(ROOT / "evals" / "reports" / f"{name}.md")
    model = scripted(case, load_golden(ROOT / "evals" / "golden.json"))
    for script in model.answers.values():
        script.insert(0, query("select borough from stations"))
    await Checker(model, catalog, data).check(case.text)
    claims = {f.id: f for f in find_figures(case.text)}
    allowed = {claims[i].text for i in model.defining}

    contradicted = sum(1 for e in case.expected if e.verdict == "contradicted")
    assert len(model.asked) == 2 * len(model.answers) + contradicted
    for passage_read in model.read:
        assert [f for f in find_figures(re.sub(r"\[F\d+\]", "", passage_read)) if f.kind != "year"] == []
    for question, retry in model.asked:
        shown = [f.text for f in find_figures(question.passage) if f.kind != "year"]
        assert question.passage.count("[?]") == 1
        assert set(shown) <= allowed
        assert retry is None or claims[question.figure_id].text not in retry.problem


async def test_a_limit_is_not_checked_and_stays_visible(catalog, data):
    count = "select count(*) from stations where departures_2025 > 50000"
    model = ScriptedModel({"F1": [query(count)]}, defining={"F2"})
    report = await Checker(model, catalog, data).check("In all, 17 stations had more than 50,000 departures.")

    assert [f.verdict for f in report.findings] == ["supported", "context"]
    assert set(model.read) == {"In all, [F1] stations had more than [F2] departures."}
    assert [q.passage for q, _ in model.asked] == ["In all, [?] stations had more than 50,000 departures."]


def test_a_definition_that_repeats_the_claim_elsewhere_is_hidden():
    text = "# Title\n\nPlateau had 4,643,362 trips.\n\nOf those 4.6 million trips, 32.7% were short."
    figures = find_figures(text)

    assert passage(text, figures[0], figures, {"F2"}) == (
        "# Title\n\nPlateau had [?] trips.\n\nOf those [F2] trips, [F3]% were short."
    )
    assert passage(text, figures[1], figures, set()).endswith("Of those [?] trips, [F3]% were short.")
    assert "[?]" in passage(text, figures[1], figures, {"F1"}) and "4,643,362" not in passage(
        text, figures[1], figures, {"F1"}
    )


def test_a_table_figure_is_shown_with_its_header_and_only_its_own_row():
    text = "# Title\n\n| Borough | Trips |\n|---|---|\n| Verdun | 321,376 |\n| LaSalle | 321,376 |"
    figures = find_figures(text)

    assert passage(text, figures[1], figures, set()) == "# Title\n\n| Borough | Trips |\n|---|---|\n| LaSalle | [?] |"


async def test_the_written_result_leads_with_what_is_wrong(catalog, data):
    report, _ = await check("Verdun had 3,213,760 trips. It was fun.", catalog, data, query(VERDUN))
    text = to_markdown(report, "report.md")

    assert text.index("## Contradicted") < text.index("## Sentences with no figure")
    assert "**3,213,760** should be **321,376**" in text
    assert "Likely cause: too high by a factor of 10" in text
    assert "- It was fun." in text


WEEKEND = "select avg(duration_s) / 60 from trips where isodow(started_at) >= 6"
LACHINE = "select avg(duration_s) / 60 from trips where start_borough = 'Lachine'"


@pytest.mark.parametrize(
    ("claim", "sql", "verdict"),
    [
        ("Weekend trips averaged 15.4 minutes.", WEEKEND, "supported"),
        ("Weekend trips averaged 15.5 minutes.", WEEKEND, "supported"),
        ("Weekend trips averaged 16.4 minutes.", WEEKEND, "contradicted"),
        ("Lachine trips averaged 32.0 minutes.", LACHINE, "unverifiable"),
        ("Lachine trips averaged 90.0 minutes.", LACHINE, "contradicted"),
    ],
)
async def test_a_sample_is_not_trusted_beyond_its_margin(claim, sql, verdict, catalog, data):
    report, _ = await check(claim, catalog, data, query(sql, "minutes"))

    assert report.findings[0].verdict == verdict, report.findings[0]
    assert "±" in report.findings[0].actual


async def test_true_figures_for_small_boroughs_are_never_contradicted_by_the_sample(catalog, data, con):
    exact = con.execute(
        "select borough, sum(avg_duration_s * trips) / sum(trips) / 60 from daily_borough "
        "where borough is not null group by 1 having sum(trips) > 15000"
    ).fetchall()
    text = "\n".join(f"{borough.replace(' ', '_')} averaged {minutes:.1f} minutes." for borough, minutes in exact)
    script = {
        f"F{i}": [query(f"select avg(duration_s) / 60 from trips where start_borough = $${borough}$$", "minutes")]
        for i, (borough, _) in enumerate(exact, 1)
    }
    report = await Checker(ScriptedModel(script), catalog, data).check(text)

    assert len(report.findings) == len(exact) > 15
    assert [(f.sentence, f.actual) for f in report.findings if f.verdict == "contradicted"] == []


OUTREMONT = "select sum(trips) from daily_borough where borough = 'Outremont'"


async def test_a_contradiction_needs_a_second_blind_query(catalog, data):
    report, model = await check("Verdun had 321,376 trips.", catalog, data, query(OUTREMONT), query(VERDUN))
    finding = report.findings[0]

    assert (finding.verdict, finding.actual, finding.attempts) == ("unverifiable", None, 2)
    assert "224,281" in finding.reason and "321,376" in finding.reason
    assert model.asked[0] == model.asked[1]


async def test_a_second_query_that_also_contradicts_but_differs_is_shown(catalog, data):
    report, _ = await check("Verdun had 5 trips.", catalog, data, query(VERDUN), query(OUTREMONT))

    assert (report.findings[0].verdict, report.findings[0].second_actual) == ("contradicted", "224,281")
    assert "A second query also contradicts it, but says 224,281" in to_markdown(report, "r")


async def test_a_supported_figure_takes_one_query(catalog, data):
    _, model = await check("Verdun had 321,376 trips.", catalog, data, query(VERDUN))

    assert len(model.asked) == 1


@pytest.mark.parametrize(("votes", "verdict"), [(1, "contradicted"), (2, "unverifiable")])
async def test_skipping_a_figure_takes_a_majority_of_three(votes, verdict, catalog, data):
    class Wavering(ScriptedModel):
        async def definitions(self, passage):
            await super().definitions(passage)
            return {"F1"} if len(self.read) <= votes else set()

    model = Wavering({"F1": [query(VERDUN)]})
    report = await Checker(model, catalog, data).check("Verdun fell to 224,281 trips.")

    assert (report.findings[0].verdict, len(model.read)) == (verdict, 3)


DAYS = "select count(*) from (select day from daily_borough group by 1 having sum(trips) > 80000)"


async def test_a_near_miss_is_reported_as_close(catalog, data):
    report, model = await check("Verdun had 322,500 trips.", catalog, data, query(VERDUN))

    assert (report.findings[0].verdict, report.findings[0].actual) == ("close", "321,376")
    assert "the report is 0.3% higher" in to_markdown(report, "r") and len(model.asked) == 1


async def test_a_query_can_ask_for_a_limit_it_cannot_work_out(catalog, data):
    ask = query("select count(*) from (select day from daily_borough group by 1 having sum(trips) > :F2)")
    model = ScriptedModel({"F1": [ask, query(DAYS)]})
    report = await Checker(model, catalog, data).check("Forty-two days saw more than 80,000 trips.")

    assert [q.passage for q, _ in model.asked if q.figure_id == "F1"] == [
        "[?] days saw more than [F2] trips.",
        "[?] days saw more than 80,000 trips.",
    ]
    assert [f.verdict for f in report.findings] == ["supported", "context"]


async def test_a_limit_another_figure_asks_for_is_never_called_wrong(catalog, data):
    ask = query(DAYS.replace("80000", "/* REPLACE_WITH_F2 */ 10000"))
    average = query("select sum(trips) / count(distinct day) from daily_borough")
    model = ScriptedModel({"F1": [ask, query(DAYS)], "F2": [average]})
    report = await Checker(model, catalog, data).check("In all, 42 days saw more than 90,000 trips.")

    assert report.findings[1].verdict == "unverifiable"
    assert "another figure uses it as a limit" in report.findings[1].reason


async def test_the_claim_itself_cannot_be_asked_for(catalog, data):
    report, model = await check("Verdun had 321,376 trips.", catalog, data, query("select F1 from stations limit 1"))

    assert report.findings[0].verdict == "unverifiable"
    assert not any("321,376" in q.text() for q, _ in model.asked)


@pytest.mark.parametrize(("claim", "verdict"), [("31", "supported"), ("45", "unverifiable")])
async def test_a_limit_that_no_query_uses_is_checked_as_a_claim(claim, verdict, catalog, data):
    stations = query("select count(*) from stations where borough = 'Verdun'")
    model = ScriptedModel({"F1": [query(VERDUN)], "F2": [stations]}, defining={"F2"})
    report = await Checker(model, catalog, data).check(f"Verdun had 321,376 trips from {claim} stations.")

    assert [f.verdict for f in report.findings] == ["supported", verdict]


@pytest.mark.parametrize(
    ("text", "sql", "unit"),
    [
        ("Of all trips, 8.4% ran longer than 30 minutes.", "duration_s > 1800", "fraction"),
        ("Of all trips, 8.4% started on June 11.", "started_at::date = '2025-06-11'", "fraction"),
    ],
)
async def test_a_limit_that_a_query_uses_is_left_alone(text, sql, unit, catalog, data):
    share = query(f"select avg(case when {sql} then 1.0 else 0 end) from trips", unit)
    model = ScriptedModel({"F1": [share]}, defining={"F2"})
    report = await Checker(model, catalog, data).check(text)

    assert report.findings[1].verdict == "context"
    assert {q.figure_id for q, _ in model.asked} == {"F1"}


def test_the_title_the_dateline_and_the_next_paragraph_are_always_shown():
    text = "Title\n\nPosted: June 13, 2025\n\nEarly.\n\nBefore.\n\nTuesday saw 98,500 rides.\n\nAfter.\n\nLate."
    figures = find_figures(text)

    assert passage(text, figures[1], figures, {"F1"}).split("\n\n") == [
        "Title",
        "Posted: June 13, 2025",
        "Before.",
        "Tuesday saw [?] rides.",
        "After.",
    ]


async def test_a_sample_too_small_to_tell_is_sent_back_for_an_exact_table(catalog, data):
    exact = "select sum(avg_duration_s * trips) / sum(trips) from daily_borough where borough = 'Lachine'"
    report, model = await check(
        "Lachine averaged 31.8 minutes.", catalog, data, query(LACHINE, "minutes"), query(exact, "seconds")
    )

    assert (report.findings[0].verdict, report.findings[0].from_sample) == ("supported", False)
    assert "31.8" not in model.asked[1][1].problem


async def test_the_question_ends_with_the_sentence_it_is_about(catalog, data):
    _, model = await check(
        "LaSalle is small. Verdun had 321,376 trips. It is near the river.", catalog, data, query(VERDUN)
    )

    assert model.asked[0][0].text().endswith("is a number, in: Verdun had [?] trips.")


async def test_a_second_look_at_a_limit_does_not_cast_doubt_on_a_finding(catalog, data):
    backwards = query("select count(*) from stations where departures_2025 > F2")
    model = ScriptedModel({"F1": [backwards], "F2": [query(VERDUN)]}, defining={"F1"})
    report = await Checker(model, catalog, data).check("The top 9 places had 5 trips.")

    assert report.findings[1].verdict == "contradicted"


async def test_a_query_that_measures_something_else_cannot_contradict(catalog, data):
    model = ScriptedModel({"F1": [query(VERDUN)]}, misfits={"F1": "the sentence is about crossings of a counter"})
    report = await Checker(model, catalog, data).check("The counter in Verdun saw 5,000 crossings.")

    assert report.findings[0].verdict == "unverifiable"
    assert "321,376" in report.findings[0].reason and "crossings of a counter" in report.findings[0].reason


FALL = (
    "select 100.0 * (sum(trips) filter (month(day) = 12) / sum(trips) filter (month(day) = 11) - 1) from daily_borough"
)


@pytest.mark.parametrize(
    ("claim", "sqls", "verdict", "asked"),
    [
        ("Trips changed (-86.5%) in December.", [FALL], "supported", 1),
        ("Trips changed (+86.5%) in December.", [FALL], "contradicted", 2),
        ("Trips fell 86.5% in December.", [FALL, FALL.replace("100.0", "-100.0")], "supported", 2),
        ("Trips rose 86.5% in December.", [FALL], "contradicted", 4),
    ],
)
async def test_the_direction_of_a_change_is_part_of_the_claim(claim, sqls, verdict, asked, catalog, data):
    report, model = await check(claim, catalog, data, *(query(sql, "percent") for sql in sqls))

    assert (report.findings[0].verdict, len(model.asked)) == (verdict, asked)


async def test_an_unknown_name_is_sent_back_with_the_closest_ones(catalog, data):
    report, model = await check(
        "Verdun had 321,376 trips.", catalog, data, query(VERDUN.replace("Verdun", "verdun")), query(VERDUN)
    )

    assert report.findings[0].verdict == "supported"
    assert "The data has no 'verdun'. The closest names are: Verdun;" in model.asked[1][1].problem
