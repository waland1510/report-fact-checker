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
65 figures are called wrong. With it, those 65 are revised since and one is contradicted: "16 of 21 subsectors" leaves
out changes the release considers too small, which the table does not show.

This also showed that `-900` was rejected for a true value of -890. A figure may be off by its rounding, but by no more than
1%, or "200" would pass for 151. Now, if a report has at least five counts of 1,000 or more and 80% of them are round
hundreds or thousands, the whole report is read as rounded that way.

## Measured with a model

`gpt-5-mini` checked that release once, with eight errors planted in it. All eight were caught and none was called right
for its day, but 13 of the other 84 figures were false alarms. Most came from the sandbox and the data, not the idea:

- patterns written with a double backslash match nothing, so counts came back as 0. They are now sent back, as is any
  pattern that no name matches, a count of 0, and `LIMIT` without `ORDER BY` when it would pick one of several rows;
- a name was accepted if any table had it. It now has to be in a table the query uses;
- codes such as `[54,541]` are now `[54]`;
- the catalog now says that a change "since January" starts from December, and that the tables do not show which changes
  Statistics Canada considers too small to count.

With the code frozen, it then checked the release of April 30, 2026, which had not been read before, once and with eight
new errors: all eight caught, none called right, 4 false alarms in 92, and 57 of 58 revised figures recognised.

Two of the four came from the new catalog note, which the model also applied to "from June to January", where June is the
start. The note now says so, but that has not been measured again. The other two are about warehouse clubs, which the
tables do not have: the model used general merchandise retailers, and the check in ADR 6 let it through.

## Where past releases come from

Statistics Canada publishes them for some subjects, as "real-time" tables, under a licence that allows any use. Population
is not one of them. The St. Louis Fed's ALFRED has them for the United States, but its terms of use forbid using the data
in connection with the development of artificial intelligence software, so it is not used here.
