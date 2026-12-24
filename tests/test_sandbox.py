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
