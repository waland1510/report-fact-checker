# 6. Before calling a figure wrong, ask whether the query fits

When a query contradicts a figure, the model is asked whether that query measures the very thing the sentence states. It
sees the sentence with the figure hidden and the query, but neither value. If the answer is no, the verdict is "could
not be checked", with the difference explained.

Tried alone first, it rejected 19 of the 21 queries behind the false alarms in ADR 5. It also rejected 8 of 39 good
ones, 5 of them over units that code converts anyway, so it is now told to ignore units.

It was then measured on three new documents, marked from the data before the model saw them, with the code frozen:
5 false alarms in 198, against 21 in 192 before. The documents differ, so this is not a like-for-like comparison.

Reading those documents before the run led to two other changes, so these were not a surprise to the checker: signs, as
in "(-9.4%)", are part of a figure, and a name that is not in the data comes back with the closest ones that are.

The population release shows the cost: 7 of its 68 outdated figures went to a person because the first query was
rejected. Five of those queries did use the wrong quarter. Two were right, and the check was too strict about a sentence
that gives one figure for two places. Sending a figure to a person is the better mistake.
