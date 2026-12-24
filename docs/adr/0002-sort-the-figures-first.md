# 2. Sort the figures before checking them

Limits, group sizes and dates such as "on June 24" are not claims, and a query needs to see them. A separate step sorts
figures into findings and definitions, reading only labels.

Mistakes cost something both ways: a finding skipped as a definition is never checked, and a limit treated as a finding
hides what its count depends on. Single answers made both mistakes, so a majority of three decides.

Voting was not enough: on `verdun-memo` it still missed two limits in two rounds of three. So the queries now test the
sorting. A query that needs a hidden limit writes its label, as in `trips > F16`, and gets the value. A limit that no
query in its paragraph uses is checked as a claim, but only a person can call it wrong. Right verdicts on that report
went from 98 to 107 of 108.
