import re

import pytest

from fact_checker.sandbox import Sandbox, UnusableQueryError


@pytest.fixture
def sandbox(con, catalog):
    return Sandbox(con, catalog)


def test_one_value_comes_back(sandbox):
    assert sandbox.value("select sum(trips) from daily_borough").raw == 14193509


def test_a_value_from_a_sample_is_marked(sandbox):
    assert sandbox.value("select median(duration_s) from trips").from_sample
    assert not sandbox.value("select count(*) from stations").from_sample


@pytest.mark.parametrize(
    ("sql", "why"),
    [
        ("delete from trips", "Exactly one SELECT"),
        ("select 1; select 2", "Exactly one SELECT"),
        ("select count(*) from trips where duration_s > ?", "has a parameter"),
        ("select count(*) from trips where duration_s > $limit", "has a parameter"),
        ("selec 1 from", r"does not parse: [^\x1b]+$"),
        ("select 14193509", "does not read any data"),
        ("select 14193509 from trips limit 1", "does not read any data"),
        ("select count(*) from read_csv('/etc/passwd')", "not allowed|no table"),
        ("select max(getenv('HOME')) from trips", "not allowed"),
        ("select count(*) from '/etc/passwd'", "no table"),
        ("select count(*) from information_schema.tables", "no table"),
        ("with tables as (select 1) select count(*) from information_schema.tables", "no table"),
        ("with sqlite_master as (select * from sqlite_master) select count(*) from sqlite_master", "no table"),
        ("select borough from stations", "more than one row"),
        ("select min(lat), max(lat) from stations", "2 column"),
        ("select max(trips) from daily_borough where borough = 'Nowhere'", "NULL"),
        ("select sum(nope) from trips", "failed"),
        ("select avg(avg_duration_s) from daily_borough", "already an average"),
        ("select median(median_duration_s) from daily_borough", "already an average"),
    ],
)
def test_a_query_that_cannot_settle_a_figure_is_refused(sandbox, sql, why):
    with pytest.raises(UnusableQueryError, match=why):
        sandbox.value(sql)


def test_a_slow_query_is_stopped(con, catalog):
    with pytest.raises(UnusableQueryError, match="longer than"):
        Sandbox(con, catalog, timeout_s=0.05).value("select count(*) from trips a, trips b, trips c")


def test_a_cte_named_like_a_table_works(sandbox):
    sql = "with trips as (select * from trips where duration_s > 60) select count(*) from trips"

    assert 0 < sandbox.value(sql).raw < 200_000


def test_a_sample_value_has_a_margin_and_an_exact_one_does_not(sandbox):
    mean = sandbox.value("select avg(duration_s) / 60 from trips where isodow(started_at) >= 6")
    rare = sandbox.value("select avg(duration_s) / 60 from trips where start_borough = 'Lachine'")

    assert 0.05 < mean.margin < 0.5
    assert rare.margin > mean.margin * 3
    assert sandbox.value("select sum(trips) from daily_borough").margin == 0


@pytest.fixture
def box(con, catalog):
    return Sandbox(con, catalog, catalog.names(con))


@pytest.mark.parametrize(
    ("sql", "problem"),
    [
        ("select sum(trips) from daily_borough where borough like '%[Verdun]%'", "No name in the data is like"),
        ("select sum(trips) from daily_borough where lower(borough) like '%Verdun%'", "The closest are: Verdun;"),
        (r"select count(*) from stations where regexp_matches(station, '\\d')", "Write it once"),
        ("select trips from daily_borough where borough = 'Verdun' limit 1", "picks one of several"),
        (
            "select (select trips from daily_borough where borough = 'Verdun' limit 1) + count(*) from stations",
            "picks one",
        ),
    ],
)
def test_a_filter_that_matches_nothing_or_anything_is_sent_back(box, sql, problem):
    with pytest.raises(UnusableQueryError, match=re.escape(problem)):
        box.value(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "select sum(trips) from daily_borough where borough ilike '%verdun%'",
        "select sum(trips) from daily_borough where lower(borough) like '%verdun%'",
        "select sum(trips) from daily_borough where borough not like '%total%'",
        "select sum(trips) from daily_borough where borough like 'Verdun%' or borough like 'Total%'",
        "select distinct borough = 'Verdun' from daily_borough where borough = 'Verdun' limit 1",
        "select trips from daily_borough where borough = 'Verdun' order by trips desc limit 1",
        r"select count(*) from stations where regexp_matches(station, '\d')",
    ],
)
def test_a_filter_that_settles_the_row_is_accepted(box, sql):
    assert box.value(sql).raw


def test_a_name_from_another_table_is_unknown_here(box, catalog, con):
    names = catalog.names(con)
    names["stations"]["borough"] = names["stations"]["borough"] | {"Elsewhere"}
    other = Sandbox(con, catalog, names)

    with pytest.raises(UnusableQueryError, match="The data has no 'Elsewhere'"):
        other.value("select sum(trips) from daily_borough where borough = 'Elsewhere'")
