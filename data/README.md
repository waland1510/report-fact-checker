# Data

Each folder has a `catalog.json`, which is all the model is told about its tables. `sample` gives a table's values a
margin of error, and `pre_averaged` lists columns that must not be averaged again. `released` names the column with the
release date, in tables that keep their past releases; the model is not told about it.

- `bixi/`: derived from the BIXI Montréal open data, 2025 yearly export (https://bixi.com/en/open-data/). Exact trips per
  day and borough, one row per station name, and a random sample of 200,000 of the 14,193,509 completed trips.
- `cpi/`: Statistics Canada table 18-10-0004, Canada and the provinces, 2019 to 2025.
- `population/`: Statistics Canada tables 17-10-0009, 17-10-0040, 17-10-0059 and 17-10-0121, as revised up to
  December 2026.
- `payroll/`: Statistics Canada tables 14-10-0331 and 14-10-0332, January 2023 to September 2026, in each of the 23
  releases from January 2025 to November 2026.

`scripts/build_statcan.py` builds the last three from the tables downloaded on December 23 and 24, 2026. Adapted from Statistics
Canada, under the Statistics Canada Open Licence. This does not constitute an endorsement by Statistics Canada of this
product.
