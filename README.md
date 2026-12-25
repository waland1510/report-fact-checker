# Report fact-checker

[![ci](https://github.com/waland1510/report-fact-checker/actions/workflows/ci.yml/badge.svg)](https://github.com/waland1510/report-fact-checker/actions/workflows/ci.yml)

Give it a written report and a database. It marks every figure in the report as **supported**, **contradicted** (with
the value from the data) or **could not be checked**.

> **224,281** should be **321,376** (total trips in 2025 that started in Verdun)

A full example: [the report](examples/year-in-numbers.md), with seven errors planted in it, and
[the result](examples/year-in-numbers.checked.md).

## How it works

The model never judges a figure, and never sees the one it is checking.

1. **Code finds the figures**: numbers in digits or words, percentages, durations, dates and times.
2. **The model sorts them**, with every figure replaced by a label. In "8% of trips ran longer than 30 minutes", the 8%
   is a finding and the 30 is only a limit. A majority of three answers decides, and the queries then test the result:
   a limit no query uses is checked as a claim.
3. **The model writes one query per finding**, from a passage where that finding is `[?]` and the others are hidden.
4. **Code runs the query** in a sandbox: one `SELECT`, only the catalog's tables, one value back.
5. **Code compares** the value with the figure, at the precision the report uses: "4.6 million" covers 4.55 to 4.65
   million. Values from a sample get a margin of error. A miss of 1% or less is reported as **close**, since it is more
   often another way of counting than a mistake.
6. **Calling a figure wrong takes two more answers.** Does the query measure what the sentence is about? Does a
   second, separate query also contradict the figure? If either answer is no, the figure goes to a person.

Some tables keep their past releases. With `--published 2025-11-27`, a figure that no longer matches is checked again
against the data of that day, and reported as **revised since** if it was right then:
`python -m fact_checker check report.md --data data/payroll --published 2025-11-27`.

The reasons are in [docs/adr](docs/adr).

## Results

`gpt-5-mini`, on documents it had not seen while the checker was being built, marked by hand from the data first:

| Two rounds each | Outdated figures caught | Marked supported | False alarms | Right verdict |
|---|---|---|---|---|
| Statistics Canada, consumer prices, October 2025 | none to catch | 0 | 4 of 86 | 78 of 86 |
| Statistics Canada, population, third quarter of 2025 | 59 of 68 | 1 | 1 of 70 | 124 of 138 |
| Washington, DC, on 15 years of Capital Bikeshare | none to catch | 0 | 0 of 42 | 42 of 42 |

The population release was right when it was published. Its estimates were preliminary, and the table has been revised
since: the quarter it reports as a fall of 76,068 people is now a rise of 114,941.

A payroll release tests that. It was checked once, with its publication date and eight errors planted: all eight were
caught, 57 of 58 figures revised since were recognised, and 4 of the other 92 were false alarms
([results](evals/results/payroll-20261224.md), [ADR 8](docs/adr/0008-wrong-or-revised-since.md)).

Three earlier articles were less kind: 21 false alarms in 192, which led to the first question in step 6. On the three
reports written for testing, all 17 planted errors are caught, with 1 false alarm in 70.

Details: [these documents](evals/results/new-documents-20261223.md),
[the earlier articles](evals/results/real-articles-20261223.md), [test reports](evals/results/azure-20261223.md), and
what they showed in ADRs [5](docs/adr/0005-real-articles.md) and [6](docs/adr/0006-does-the-query-fit.md).

## Does a financial statement agree with itself?

A financial statement has no database behind it, but its numbers have to agree with each other.
`python -m fact_checker agree statement.pdf` checks that in two steps:

1. **Sums, in code only.** It reads the tables, works out which rows and columns are totals, and checks each one. A sum
   counts as a rule once it works in one year, so it can fail in the other.
2. **Links between statements and notes.** The model sees the document with every amount hidden and says what must be
   equal, such as a surplus and where it was allocated. Code does the maths. What does not agree goes back to the model
   once or twice, still without amounts, to correct, drop or confirm.

It says "unexplained", not "wrong": there may be a good reason that the document does not give.

- **The sums can be relied on.** On three published statements that the code had never been tried on, it found 273 sums
  and raised no false alarm. If one amount in them were mistyped, the sums would notice 93% of the time.
- **The links are a help, not a guarantee.** On two new statements, 27 links agreed, nothing was wrongly called
  unexplained, and one misreading was listed "to look at". On five earlier ones they gave one real finding, a note and
  a balance sheet with different figures for the same thing, and 8 false alarms, from reading faults that are now fixed.
  They vary from run to run: of three errors planted where
  only a link could show them, two were listed "to look at" and one was missed.

An example: [a fictional condo's statements](evals/statements/jardins-plateau-2024.txt) and
[the result](examples/jardins-plateau-2024.agrees.md). Details: [results](evals/results/statements-20261223.md) and
[ADR 7](docs/adr/0007-does-it-agree-with-itself.md).

## Run it

```bash
python3.13 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q
.venv/bin/python -m fact_checker evals
```

Those run offline, with a scripted model. To check a report, point it at an Azure OpenAI deployment:

```bash
export RFC_FOUNDRY_ENDPOINT=https://<account>.services.ai.azure.com RFC_CHAT_DEPLOYMENT=gpt-5-mini
.venv/bin/python -m fact_checker check examples/year-in-numbers.md
```

It signs in with your Azure login; set `RFC_AZURE_CLI_SUBSCRIPTION` to pin a subscription. A report with about 25
figures takes about 60 model calls and 75,000 tokens; the population release, with 69, took about 400,000. The exit
code is 1 if anything is contradicted and 2 on an error. `RFC_MODE=azure` runs the evals on the real model, and `evals
--folder` runs marked reports you keep elsewhere.

Checking a financial statement takes 4 or 5 model calls and about 20,000 tokens; `--totals-only` needs no model.
Reading a PDF needs `pip install -e ".[pdf]"`; a scan will not work.

To use your own data, make a folder with Parquet or CSV files and a `catalog.json` like
[this one](data/bixi/catalog.json), then pass `--data`. The descriptions matter: they are all the model knows about what
the tables do and do not record.

## What it misses

- **The wrong period.** "The third quarter" was sometimes read as the change up to its first day. The check in step 6
  stops most of these from becoming false alarms, but the figure is then left for a person.
- **A question read the wrong way.** If the query answers something else and the result happens to match, the figure is
  marked supported. The reading is printed beside each verdict so that you can check it.
- **An error outside the figure**, such as a right number on the wrong day.
- **Claims without a figure**, such as "Verdun grew fastest". They are listed as not checked.
- **Languages other than English**, and formats other than plain text and Markdown.
- **In a financial statement**: an amount given only once, rules about dates, and anything another document would show.

## Licence

The code is under the [MIT licence](LICENSE). The data and the two Statistics Canada releases are not: they come from
BIXI Montréal and Statistics Canada and keep their own terms. See [data/README.md](data/README.md) and
[evals/releases/README.txt](evals/releases/README.txt).
