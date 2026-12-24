# Report fact-checker

Give it a written report and a database. It marks every figure in the report as **supported**, **contradicted** (with
the value from the data) or **could not be checked**.

> **224,281** should be **321,376** (total trips in 2025 that started in Verdun)

A full example: [the report](examples/year-in-numbers.md), with seven errors planted in it, and
[the result](examples/year-in-numbers.checked.md).

## How it works

The model never judges a figure, and never sees the one it is checking.

1. **Code finds the figures**: numbers, percentages, durations, dates, times and words such as "twice".
2. **The model sorts them**, with every figure replaced by a label. In "8% of trips ran longer than 30 minutes", the 8%
   is a finding and the 30 is only a limit. A majority of three answers decides.
3. **The model writes one query per finding**, from a passage where that finding is `[?]` and the others are hidden.
4. **Code runs the query** in a sandbox: one `SELECT`, only the catalog's tables, one value back.
5. **Code compares** the value with the figure, at the precision the report uses: "4.6 million" covers 4.55 to 4.65
   million. Values from a sample get a margin of error.
6. **Calling a figure wrong takes two separate queries.** If only one contradicts it, the figure goes to a person.

The reasons are in [docs/adr](docs/adr).

## Results

`gpt-5-mini`, three rounds per report ([details](evals/results/azure-20261223.md)):

| Report | Planted errors caught | Marked supported | False alarms | Right verdict |
|---|---|---|---|---|
| `verdun-memo`, not seen while building | 18 of 18 | 0 | 2 of 90 | 98 of 108 |
| `stations`, used for tuning | 12 of 12 | 0 | 0 of 66 | 75 of 78 |
| `year-in-numbers`, used for tuning | 21 of 21 | 0 | 0 of 51 | 72 of 72 |

The first row is the one to trust. It is still one short report about one dataset, written by the same author as the
checker, so expect worse on real documents.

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
figures takes about 45 model calls and 50,000 tokens. The exit code is 1 if anything is contradicted and 2 on an error.
`RFC_MODE=azure` runs the evals on the real model.

To use your own data, make a folder with Parquet or CSV files and a `catalog.json` like
[this one](data/bixi/catalog.json), then pass `--data`.

## What it misses

- **A limit mistaken for a finding.** It is then hidden, and the count that depends on it cannot be checked. Once the
  model made up a limit, which caused a false alarm. All but three of the wrong verdicts on `verdun-memo` or `stations`
  come from sorting mistakes like this.
- **Claims without a figure**, such as "Verdun grew fastest". They are listed as not checked. So are numbers written as
  words, such as "three".
- **A question read the wrong way.** If the query answers something else and the result happens to match, the figure is
  marked supported. The reading is printed beside each verdict so that you can check it.
- **Languages other than English**, and formats other than plain text and Markdown.
