# 8. A figure that was right on its day is not wrong

Statistics are revised. Checked against today's table, a release that was right when it came out looks full of errors.

A table can now keep its past releases, with the release date in a column named by `released` in `catalog.json`. The
model sees neither the column nor the publication date, and writes its query as before. When the newest data contradicts
a figure and the report has a publication date, code runs the same query again on the release that was current that day:

- it matches: **revised since**, with today's value. No further model calls are needed;
- it does not: **contradicted**, and the correction is the value of that day, next to today's.

A date is refused when no table keeps its releases, or when it is earlier than the first one.

## Measured in code only

Statistics Canada's payroll release of November 27, 2025, with 72 queries written by hand and no model. Without the date,
65 figures are called wrong. With it, those 65 are revised since and one is contradicted: "16 of 21 subsectors" leaves out
changes the release considers too small, which the table does not show. How well a model does on it is not yet measured.

It also showed that `-900` was rejected for a true value of -890. A figure may be off by its rounding, but by no more than
1%, or "200" would pass for 151. Now, if a report has at least five counts of 1,000 or more and 80% of them are round
hundreds or thousands, the whole report is read as rounded that way.

## Where past releases come from

Statistics Canada publishes them for some subjects, as "real-time" tables, under a licence that allows any use. Population
is not one of them. The St. Louis Fed's ALFRED has them for the United States, but its terms of use forbid using the data
in connection with the development of artificial intelligence software, so it is not used here.
