# 7. Check a financial statement against itself

There is no database to check a financial statement against, but its totals, balances and notes repeat each other.

**Code finds the sums.** A row is a total when the rows above it add up to it in at least one column. That makes it a
rule for the other columns, so a mistake in one year is caught by the other. The same goes for columns that add across.
A table with a single column has nothing to prove the rule, so a wrong total there goes unnoticed.

**The model finds the links.** It sees the document with the amounts hidden, so it cannot choose relations because they
work, or keep quiet about one that does not. It writes ids and arithmetic; code evaluates them.

**Three narrow questions beat one broad one.** Asked for every kind of relation at once, the model proposed the condo's
contingency fund balance in 2 of 6 tries. Asked separately about balances that carry over, amounts that are split or
repeated, and notes, it did so in 4 of 4. The answers are merged. Low reasoning effort found as much as the default,
for half the tokens.

**An approval step did not work.** Asked which relations a correct statement could not break, the model approved nearly
all of them, and two audited statements got up to 14 false alarms a run. Now only relations that fail go back to it, to
correct, drop or confirm, and a correction counts only if it holds. A correction must keep part of the original: the
model once "corrected" a surplus that was not fully allocated into revenue less expenses, which is true and hides the
gap. What it drops is still listed.

**Most false alarms were reading faults.** A row holding only "491", a column of note numbers, a long label that pushed
an amount sideways and a cost column shown as positive each looked like bad accounting. Each has a test now.

**Planted errors need no model.** The links rest on labels, so they stay valid when an amount changes. Every report says
how many mistyped amounts the sums would notice, and how many more the links could. The second number is a best case:
the model may not propose the same link next time.
