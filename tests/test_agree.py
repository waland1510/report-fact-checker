import re
from pathlib import Path

import pytest

from fact_checker.__main__ import main
from fact_checker.agree import agree, evaluate
from fact_checker.fake import ScriptedReader
from fact_checker.model import FOCUSES, AzureModel, Link, Links, Review
from fact_checker.pdf import _line
from fact_checker.planted import plant
from fact_checker.render import agreement_to_markdown
from fact_checker.statement import read
from fact_checker.totals import check

CONDO = Path(__file__).resolve().parents[1] / "evals" / "statements" / "jardins-plateau-2024.txt"

SMALL = """
Statement of operations
                                 2024         2023
Dues                         $ 40,000     $ 38,000
Interest                          900        1,100
                               40,900       39,100
Repairs                        12,000       11,000
Insurance                      20,000       19,000
Total expenses                 32,000       30,000
Excess of revenue            $  8,900     $  9,100
Allocated to the reserve        5,000        9,100
Allocated to operations         3,000            -

Note 2. Dues of $40,000 include $5,000 for the reserve.
"""


def ids(statement):
    return {(a.label, a.column): a.id for a in statement.amounts.values()}


def test_rows_columns_and_brackets_are_read():
    statement = read(
        "                         2024        2023\n"
        "Cash (note 3)      $    1,200   $   (300)\n"
        "Balance - end of year     500      1,500\n"
        "2025                    1,000      1 012 706\n"
    )

    rows = [(r.label, [c.value for c in r.cells.values()]) for r in statement.tables[0].rows]
    assert rows == [("Cash (note 3)", [1200, -300]), ("Balance - end of year", [500, 1500]), ("2025", [1000, 1012706])]
    assert {a.column for a in statement.amounts.values()} == {"2024", "2023"}


def test_a_sentence_that_ends_in_amounts_is_not_a_table_row():
    assert read("The credit line lets it borrow up to $500,000 (2023 - $500,000)\nat prime.").tables == []


def test_the_hidden_text_has_no_amounts():
    statement = read(CONDO.read_text())

    hidden = statement.hidden()

    assert not re.search(r"\d,\d{3}|\b\d+(\.\d+)? ?[$%]", hidden)
    assert "A1 $" in hidden and "Contingency fund" in hidden and "December 31, 2024" in hidden


def test_every_sum_in_the_tables_is_found_and_holds():
    checks = check(read(SMALL))

    assert all(c.holds for c in checks)
    assert {(c.total.label, c.total.value) for c in checks} == {
        ("", 40900),
        ("", 39100),
        ("Total expenses", 32000),
        ("Total expenses", 30000),
        ("Excess of revenue", 8900),
        ("Excess of revenue", 9100),
    }


@pytest.mark.parametrize(("right", "wrong"), [("12,000", "21,000"), ("32,000", "23,000"), ("$  8,900", "$  9,800")])
def test_a_mistyped_amount_breaks_the_sum_proved_by_the_other_year(right, wrong):
    failed = [c for c in check(read(SMALL.replace(right, wrong))) if not c.holds]

    assert failed
    assert all(c.total.column == "2024" for c in failed)


def test_columns_that_add_across_are_checked_in_each_row():
    text = (
        "                    Operating    Reserve      Total\n"
        "Opening balance        41,000    289,000    330,000\n"
        "Excess                  7,000     51,000     58,000\n"
        "Closing balance        48,000    340,000    389,000\n"
    )

    assert [(c.kind, c.total.label) for c in check(read(text)) if not c.holds] == [
        ("total", "Closing balance"),
        ("across", "Closing balance"),
    ]


def test_a_column_of_costs_is_subtracted_across():
    text = (
        "              Opening     Added      Spent     Closing\n"
        "Roof           90,000     5,000     80,000      15,000\n"
        "Paint          20,000     4,000          -      24,000\n"
        "Paving         30,000     6,000     10,000      25,000\n"
        "Pool           40,000     1,000          -      41,000\n"
    )

    failed = [c for c in check(read(text)) if not c.holds]

    assert [(c.total.label, c.computed) for c in failed] == [("Paving", 26000)]


def test_a_small_amount_under_large_ones_is_a_row_and_a_page_number_is_not():
    statement = read(
        "                    2024       2023\n"
        "Pool               1,200      1,300\n"
        "Land                 491        491\n"
        "                   1,691      1,791\n"
        "                                          7\n"
    )

    assert [r.label for r in statement.tables[0].rows] == ["Pool", "Land", ""]
    assert all(c.holds for c in check(statement)) and len(check(statement)) == 2


def test_note_numbers_are_not_amounts():
    statement = read(
        "                 Note        2024        2023\n"
        "Cash                3      1,200       1,300\n"
        "Investments         4      2,000       2,100\n"
        "                           3,200       3,400\n"
    )

    assert [len(r.cells) for r in statement.tables[0].rows] == [2, 2, 2]
    assert len(statement.amounts) == 6 and all(c.holds for c in check(statement))


def test_a_long_label_does_not_move_amounts_to_another_column():
    statement = read(
        "                               Cost      Used       Net\n"
        "Building                     19,000     6,000    13,000\n"
        "Furniture and telephone equipment   1,500     1,400     100\n"
        "                             20,500     7,400    13,100\n"
    )

    assert [[a.value for a in r.cells.values()] for r in statement.tables[0].rows][1] == [1500, 1400, 100]
    assert all(c.holds for c in check(statement))


def test_a_bilingual_table_has_labels_on_both_sides():
    statement = read(
        "                             2024        2023\n"
        "Cash (note 4)           $   2,900   $   2,800      Encaisse (note 4)\n"
        "Inventory                     300         400      Stocks\n"
        "                            3,200       3,200\n"
    )

    assert [r.label for r in statement.tables[0].rows] == ["Cash (note 4)", "Inventory", ""]
    assert len(check(statement)) == 2 and all(c.holds for c in check(statement))


def test_a_label_on_two_lines_is_joined():
    statement = read("                    2024       2023\nExcess of revenue\nover expenses      1,200      1,300\n")

    assert statement.tables[0].rows[0].label == "Excess of revenue over expenses"


def test_a_fund_that_happens_to_balance_the_sheet_is_not_a_total():
    checks = check(read(CONDO.read_text()))

    assert all(c.holds for c in checks)
    assert "Contingency fund" not in {c.total.label for c in checks}
    assert "TOTAL NET ASSETS" in {c.total.label for c in checks}


async def test_a_gap_that_stands_is_reported():
    statement = read(SMALL)
    a = ids(statement)
    excess, reserve = a["Excess of revenue", "2024"], a["Allocated to the reserve", "2024"]
    operations = a["Allocated to operations", "2024"]
    reader = ScriptedReader(
        [Link(total=excess, parts=f"{reserve} + {operations}", reason="where the excess went")],
        [{1: Review(number=1, reason="", verdict="stands")}],
    )

    found = await agree(statement, reader)

    assert [(c.total.value, c.computed) for c in found.gaps] == [(8900, 8000)]
    assert "8,900" not in "".join(reader.read) and "40,000" not in "".join(reader.read)
    text = agreement_to_markdown(found, "small")
    assert "**Excess of revenue, 2024** is 8,900, not 8,000: a difference of 900." in text


async def test_unlabelled_totals_are_named_for_the_model():
    reader = ScriptedReader([])

    await agree(read(SMALL), reader)

    assert "A5 is the total of A1, A3." in reader.read[0]
    assert reader.failed == []


@pytest.mark.parametrize(
    ("verdict", "parts", "gaps", "doubtful", "links"),
    [
        ("drop", None, 0, 0, 0),
        ("correct", "{reserve} + {operations} + {interest}", 0, 0, 1),
        ("correct", "{revenue} - {expenses}", 0, 1, 0),
        ("correct", "{reserve} + 900", 0, 1, 0),
        ("correct", "{reserve} + {expenses}", 0, 1, 0),
    ],
)
async def test_a_correction_must_hold_and_keep_the_question(verdict, parts, gaps, doubtful, links):
    statement = read(SMALL)
    a = ids(statement)
    names = {
        "reserve": a["Allocated to the reserve", "2024"],
        "operations": a["Allocated to operations", "2024"],
        "interest": a["Interest", "2024"],
        "revenue": a["", "2024"],
        "expenses": a["Total expenses", "2024"],
    }
    total = a["Excess of revenue", "2024"]
    review = Review(number=1, reason="", verdict=verdict, total=total, parts=parts and parts.format(**names))
    link = Link(total=total, parts=f"{names['reserve']} + {names['operations']}", reason="")

    found = await agree(statement, ScriptedReader([link], [{1: review}, {}]))

    kept = [c for c in found.checks if c.kind == "link"]
    assert (len(found.gaps), len(found.doubtful), len(kept)) == (gaps, doubtful, links)
    assert len(found.dropped) == (verdict == "drop")


async def test_every_kind_of_link_is_asked_for_and_the_answers_are_merged(monkeypatch):
    asked = []

    async def answer(self, messages, shape, **options):
        asked.append(messages[0]["content"])
        return Links(links=[Link(total=f"A{len(asked)}", parts="A9", reason="")])

    monkeypatch.setattr(AzureModel, "_ask", answer)

    links = await AzureModel(client=None, deployment="").links("Cash A1 A2")

    assert [x.total for x in links] == ["A1", "A2", "A3"]
    assert all(sum(focus in text for text in asked) == 1 for focus in FOCUSES)


async def test_the_same_relation_written_two_ways_is_reported_once():
    statement = read(SMALL)
    a = ids(statement)
    excess, reserve = a["Excess of revenue", "2024"], a["Allocated to the reserve", "2024"]
    operations = a["Allocated to operations", "2024"]
    links = [
        Link(total=excess, parts=f"{reserve} + {operations}", reason=""),
        Link(total=reserve, parts=f"{excess} - {operations}", reason=""),
    ]

    found = await agree(statement, ScriptedReader(links, [{1: Review(number=1, reason="", verdict="stands")}]))

    assert len(found.gaps) == 1 and found.doubtful == []


async def test_a_link_with_the_other_sign_agrees():
    statement = read("Operations\nAmortization          2,000\n\nCash flows\nAmortization         (2,000)\n")
    first, second = list(statement.amounts)[:2]

    found = await agree(statement, ScriptedReader([Link(total=second, parts=first, reason="same amount")]))

    assert found.gaps == [] and len(found.checks) == 1


@pytest.mark.parametrize("parts", ["A2 + 5000", "__import__('os')", "A2 ** 2", "A999", "", "A1"])
def test_a_link_can_only_use_amounts_and_small_numbers(parts):
    with pytest.raises(ValueError):
        evaluate(Link(total="A1", parts=parts, reason=""), read(SMALL))


async def test_planted_errors_are_counted():
    found = await agree(read(SMALL))

    planted = plant(found)

    missed = {p.amount.label for p in planted if not p.caught}
    assert sum(p.caught for p in planted) > len(planted) / 2
    assert missed <= {"Allocated to the reserve", "Allocated to operations", "Note 2"} | {
        a.label for a in found.statement.amounts.values() if not a.column
    }


def test_a_number_split_by_the_pdf_is_joined():
    words = [
        {"text": t, "x0": x0, "x1": x1} for t, x0, x1 in [("Cash", 50, 72), ("9", 300, 305), ("08,434", 305.04, 335)]
    ]

    assert _line(words).split() == ["Cash", "908,434"]


def test_the_command_checks_sums_without_a_model(capsys):
    assert main(["agree", str(CONDO), "--totals-only"]) == 0
    assert "12 checks agree · 0 sums that do not" in capsys.readouterr().out


def test_text_without_tables_is_refused(tmp_path, capsys):
    note = tmp_path / "note.txt"
    note.write_text("Nothing here.")

    assert main(["agree", str(note), "--totals-only"]) == 2
    assert "no table of amounts" in capsys.readouterr().err
