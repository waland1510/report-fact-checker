# Report fact-checker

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
6. **Calling a figure wrong takes two separate queries.** If only one contradicts it, the figure goes to a person.

The reasons are in [docs/adr](docs/adr).

## Results

`gpt-5-mini`, three rounds each. **It is not ready for real documents**: on published articles, about one figure in nine
is wrongly called contradicted.

| | Known errors caught | Marked supported | False alarms | Right verdict |
|---|---|---|---|---|
| Three real articles, not seen while building | 0 of 3 | 0 | 21 of 192 | 159 of 195 |
| Three reports written for testing, used for tuning | 51 of 51 | 0 | 1 of 210 | 255 of 261 |

The articles are BIXI's [100 million trips release](https://s3.ca-central-1.amazonaws.com/cdn.bixi.com/wp-content/uploads/2025/11/Communique_BIXI_100Mdeplacements_EN.pdf)
and stories by [CBC](https://www.cbc.ca/lite/story/1.7559855) and [The Canadian Press](https://cfjctoday.com/?p=1016551)
on the June 2025 transit strike. Their text is not in this repository. The known error is CBC's: it dates the record of
98,500 trips to a Tuesday, and it fell on a Wednesday. The checker flagged that figure in every round, but twice as
close and once as two readings that disagree, never naming the day.

Details: [test reports](evals/results/azure-20261223.md), [articles](evals/results/real-articles-20261223.md),
[what they showed](docs/adr/0005-real-articles.md).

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
figures takes about 50 model calls and 60,000 tokens. The exit code is 1 if anything is contradicted and 2 on an error.
`RFC_MODE=azure` runs the evals on the real model, and `evals --folder` runs marked reports you keep elsewhere.

To use your own data, make a folder with Parquet or CSV files and a `catalog.json` like
[this one](data/bixi/catalog.json), then pass `--data`.

## What it misses

- **Data that measures something else.** This is the main cause of false alarms. Asked about bicycles counted on a path,
  the model sums BIXI departures nearby; asked about cities, it counts boroughs.
- **A question read the wrong way.** If the query answers something else and the result happens to match, the figure is
  marked supported. The reading is printed beside each verdict so that you can check it.
- **An error outside the figure**, such as a right number on the wrong day.
- **Claims without a figure**, such as "Verdun grew fastest". They are listed as not checked.
- **Languages other than English**, and formats other than plain text and Markdown.
