from datetime import date, datetime

import pytest

from fact_checker.compare import UnitMismatchError, convert, gap, likely_cause, show, supports, supports_within
from fact_checker.figures import find_figures


def fig(text):
    return find_figures(text)[0]


@pytest.mark.parametrize(
    ("claim", "actual", "expected"),
    [
        ("4,643,362", 4643362, True),
        ("4,643,362", 4643363, False),
        ("4.6 million", 4643362, True),
        ("4.7 million", 4643362, False),
        ("4,000,000", 4400000, False),
        ("32.7%", 32.71, True),
        ("32.7%", 32.8, False),
        ("about 39,000", 38886.3, True),
        ("about 45,000", 38886.3, False),
        ("more than 10 million", 14193509, True),
        ("more than 15 million", 14193509, False),
        ("fewer than 100", 99, True),
        ("nearly half of trips", 46.9, True),
        ("nearly half of trips", 40.0, False),
        ("just over 14 million", 14193509, True),
        ("just over 14 million", 19000000, False),
        ("twice as many", 1.32, False),
        ("twice as many", 2.05, True),
    ],
)
def test_a_figure_is_held_to_the_precision_it_is_written_with(claim, actual, expected):
    assert supports(fig(claim), actual) is expected


def test_dates_and_times():
    assert supports(fig("June 11"), date(2025, 6, 11))
    assert not supports(fig("June 11, 2024"), date(2025, 6, 11))
    assert supports(fig("around 5 p.m."), 17) and not supports(fig("5 p.m."), 5)
    assert show(fig("5 p.m."), 17.0) == "17:00"


@pytest.mark.parametrize(
    ("claim", "raw", "unit", "value"),
    [
        ("32.7%", 0.327, "fraction", 32.7),
        ("32.7%", 32.7, "percent", 32.7),
        ("10.5 minutes", 630, "seconds", 10.5),
        ("2 hours", 90, "minutes", 1.5),
        ("5.7 times", 5.67, "ratio", 5.67),
        ("100", 7, "number", 7),
        ("June 11", datetime(2025, 6, 11, 9), "date", date(2025, 6, 11)),
        ("June 11", "2025-06-11", "date", date(2025, 6, 11)),
    ],
)
def test_values_are_converted_to_the_unit_of_the_figure(claim, raw, unit, value):
    converted = convert(fig(claim), raw, unit)

    assert converted == (pytest.approx(value) if isinstance(value, float) else value)


@pytest.mark.parametrize(
    ("claim", "raw", "unit"),
    [
        ("32.7%", 5, "number"),
        ("631 minutes", 5, "number"),
        ("twice", 200, "percent"),
        ("400", 0.4, "fraction"),
        ("June 11", "soon", "date"),
        ("400", "many", "number"),
    ],
)
def test_a_mismatched_unit_is_refused_without_revealing_the_claim(claim, raw, unit):
    figure = fig(claim)
    with pytest.raises(UnitMismatchError) as error:
        convert(figure, raw, unit)

    assert figure.text not in str(error.value)


def test_likely_causes():
    assert likely_cause(fig("631 minutes"), 631 / 60) == "631 is right in seconds"
    assert likely_cause(fig("991,360"), 99136) == "too high by a factor of 10"
    assert likely_cause(fig("0.37%"), 3.72) == "too low by a factor of 10"
    assert likely_cause(fig("224,281"), 321376) is None


@pytest.mark.parametrize(
    ("claim", "actual", "margin", "expected"),
    [
        ("32.0%", 30.56, 2.75, True),
        ("32.0%", 30.56, 1.3, False),
        ("over 31%", 30.56, 0.5, True),
        ("over 32%", 30.56, 0.5, False),
        ("under 30%", 30.56, 0.6, True),
        ("nearly half of trips", 51.5, 1.0, True),
        ("nearly half of trips", 60.0, 1.0, False),
    ],
)
def test_a_margin_widens_what_a_figure_accepts(claim, actual, margin, expected):
    assert supports_within(fig(claim), actual, margin) is expected


def test_a_near_miss_is_described_and_a_real_one_is_not():
    assert gap(fig("98,618"), 98106) == "the report is 0.5% higher"
    assert gap(fig("98,000"), 98106) == "the report is 0.1% lower"
    assert gap(fig("99,500"), 98106) is None
    assert gap(fig("June 11"), date(2025, 6, 12)) is None
