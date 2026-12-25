import pytest

from fact_checker.figures import find_figures


def one(text, **kwargs):
    figures = find_figures(text, **kwargs)
    assert len(figures) == 1, figures
    return figures[0]


@pytest.mark.parametrize(
    ("text", "kind", "value", "unit"),
    [
        ("There were 4,643,362 trips.", "number", 4643362, None),
        ("There were 4.6 million trips.", "number", 4.6e6, None),
        ("There were 12k trips.", "number", 12000, None),
        ("It earned $62 million.", "number", 62e6, None),
        ("A share of 32.7%.", "percent", 32.7, None),
        ("A share of 32.7 percent.", "percent", 32.7, None),
        ("It took 631 minutes.", "duration", 631, "minutes"),
        ("A 45-minute ride.", "duration", 45, "minutes"),
        ("It was 5.7 times as many.", "multiple", 5.7, None),
        ("It was twice as many.", "multiple", 2, None),
        ("Nearly half of trips.", "percent", 50, None),
        ("A third of trips.", "percent", 100 / 3, None),
        ("At 17:00 sharp.", "time", 17, None),
        ("At 5 p.m. sharp.", "time", 17, None),
        ("At 12 am sharp.", "time", 0, None),
        ("In 2025 it grew.", "year", 2025, None),
        ("Records fell on seven days.", "number", 7, None),
        ("Twenty-one stations opened.", "number", 21, None),
        ("Some two hundred bikes.", "number", 200, None),
        ("It made three million trips.", "number", 3e6, None),
        ("Returns are seven times faster.", "multiple", 7, None),
        ("A ten-minute ride.", "duration", 10, "minutes"),
        ("Up five per cent.", "percent", 5, None),
        ("Gasoline (-9.4%) fell.", "percent", -9.4, None),
        ("Gasoline (\u22129.4%) fell.", "percent", -9.4, None),
        ("Growth (+418,634) slowed.", "number", 418634, None),
        ("Purchases (+$34.0 billion) rose.", "number", 34e9, None),
    ],
)
def test_figures_are_found_and_read(text, kind, value, unit):
    figure = one(text)

    assert (figure.kind, figure.unit) == (kind, unit)
    assert figure.value == pytest.approx(value)


@pytest.mark.parametrize(
    ("text", "month_day", "year"),
    [
        ("On June 11 it peaked.", (6, 11), None),
        ("On June 11, 2025 it peaked.", (6, 11), 2025),
        ("On 11 June 2025 it peaked.", (6, 11), 2025),
        ("On 2025-06-11 it peaked.", (6, 11), 2025),
        ("On Feb. 3rd it peaked.", (2, 3), None),
    ],
)
def test_dates_are_one_figure(text, month_day, year):
    figure = one(text)

    assert (figure.kind, figure.month_day, figure.year) == ("date", month_day, year)


def test_a_month_and_a_year_are_not_a_day():
    assert one("In June 2025 it peaked.").kind == "year"


@pytest.mark.parametrize(
    "text",
    [
        "1. Ottawa led.",
        "The 1st and 2nd stations.",
        "Model F1 was used.",
        "No one figure here, someone said.",
        "COVID-19 and table 18-10-0259-01.",
    ],
)
def test_what_is_not_a_figure(text):
    assert find_figures(text) == []


def test_a_number_inside_a_name_from_the_data_is_not_a_figure():
    assert one("10e Avenue / 4 Masson had 20 trips.", names=frozenset({"10e Avenue / 4 Masson"})).text == "20"


@pytest.mark.parametrize(
    ("text", "qualifier"),
    [
        ("more than 10 trips", "over"),
        ("fewer than 10 trips", "under"),
        ("about 10 trips", "about"),
        ("nearly 10 trips", "nearly"),
        ("just over 10 trips", "just_over"),
        ("over $10 a trip", "over"),
        ("10 more than Verdun", "exact"),
        ("moreover 10 trips", "exact"),
    ],
)
def test_words_that_loosen_a_figure(text, qualifier):
    assert one(text).qualifier == qualifier


@pytest.mark.parametrize(
    ("text", "step"),
    [
        ("4,643,362", 0.5),
        ("4.6 million", 50_000),
        ("14 million", 500_000),
        ("8.40%", 0.005),
        ("4,000,000", 40_000),
        ("92", 0.5),
    ],
)
def test_rounding_follows_how_precisely_the_figure_is_written(text, step):
    assert one(text).step == pytest.approx(step)


@pytest.mark.parametrize(
    ("counts", "step"),
    [
        ("58,000, 43,200, 19,100, 9,600 and 1,317", 50),
        ("-58,000, +43,200, -19,100, -9,600 and 1,317", 50),
        ("58,000, 43,217, 19,103, 9,600 and 1,317", 9),
        ("58,000, 43,200, 19,100 and 9,600", 9),
    ],
)
def test_a_report_that_rounds_to_hundreds_does_so_everywhere(counts, step):
    figures = find_figures(f"Changes of {counts}, then 900.")

    assert figures[-1].text == "900"
    assert figures[-1].step == pytest.approx(step)


def test_a_signed_figure_is_rounded_like_the_rest():
    figures = find_figures("Changes of 58,000, 43,200, 19,100, 9,600 and 1,317, led by paper (-900).")

    assert (figures[-1].value, figures[-1].step) == (-900, 50)


def test_a_report_that_rounds_to_thousands_does_so_everywhere():
    assert find_figures("Changes of 66,000, 43,000, 19,000, 9,000 and 12,000, then 7,000.")[-1].step == 500
