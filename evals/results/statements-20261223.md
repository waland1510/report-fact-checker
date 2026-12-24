# Financial statements

Published audited statements for 2024, read from their PDFs. "New" means that neither the code nor its author had seen
the document. The texts are not in this repository.

## Sums, in code only

| Statement | Sums found | False alarms | Mistyped amounts noticed |
|---|---|---|---|
| [Kidney Foundation of Canada][k] (new) | 119 | 0 | 665 of 707 |
| [Canadian Olympic Foundation][o] (new) | 132 | 0 | 244 of 268 |
| [AFP Canada][a] (new) | 22 | 0 | 169 of 189 |
| **All three** | **273** | **0** | **1,078 of 1,164** |

Those three were run once, with the final code. Six others were new when first run, and led to fixes:

| Statement | False alarms at first | Cause |
|---|---|---|
| [Pine Ridge North Village IV][p] | 5 of 132 | a column of expenses shown as positive |
| [Professional Engineers Ontario][e] | 1 of 80 | a long label pushed an amount into the next column |
| [Canadian Paediatric Society][s] | nothing read | labels in French to the right of the amounts |
| [Canadian Psychological Association][y] | 0 of 59 | |
| [Grand River Conservation Foundation][g] | 0 of 67 | |
| [Brain Tumour Foundation of Canada][b] | 0 of 128 | |

## Links, with `gpt-5-mini`

One run each, when the document was new:

| Statement | Links that agree | Unexplained | Of those, real |
|---|---|---|---|
| Canadian Psychological Association | 4 | 0 | |
| Grand River Conservation Foundation | 35 | 4 | 0 |
| Pine Ridge North Village IV | 21 | 0 | |
| Brain Tumour Foundation of Canada | 8 | 0 | |
| Professional Engineers Ontario | 15 | 5 | 1 |

The real one: a note gives 26,850,499 as the 2023 investment in capital assets, and the balance sheet 27,213,403. There
may be a reason for it that the statement does not give.

The 8 false alarms came from two reading faults, an unlabelled total that was missed and note numbers read as amounts.

With both fixed, and the model asked three narrow questions instead of one broad one, one run each on two statements it
had not seen:

| Statement | Links that agree | Unexplained | To look at |
|---|---|---|---|
| AFP Canada | 14 | 0 | 1, a misreading |
| Canadian Olympic Foundation | 13 | 0 | 0 |

Then three errors were planted in a copy of the AFP statement, in amounts that no sum covers. Two came back "to look
at". The third was missed, because the relation was not proposed in that run.

## The fictional condo

Seven full runs with one broad question, while the review step was being built:

| Slip in the document | Found in |
|---|---|
| The surplus is not fully allocated to the two funds | 6 of 7 |
| The contingency fund does not carry over | 2 of 7, both counting the contribution twice |
| 300,000 $ billed when one instalment of 150,000 $ was due | 2 of 7 |

How often the model proposed the first two at all: with one broad question, 5 and 2 times in 6; with three narrow ones,
4 and 4 times in 4. One full run with the narrow questions reported the first as unexplained and listed the second "to
look at", with the right sum. That run is the example in this repository.

[k]: https://kidney.ca/KFOC/media/images/PDFs/KFOC_Financial-statements_2024.pdf
[o]: https://olympic.ca/wp-content/uploads/2025/05/Canadian-Olympic-Foundation-2024-FS-FINAL_signed.pdf
[a]: https://afpglobal.org/sites/default/files/attachments/generic/Audited%20Statements%20-%20AFP%20Canada%20-%202023-2024.pdf
[p]: https://static.spacecrafted.com/d4d7cfd4f79343bcbc90d33785dd4cd1/r/b50a96f07bd7410fa14b3bba34f87891/1/PRN%20IV%2012.31.24%20Final%20Financial%20Statement.pdf
[e]: https://www.peo.on.ca/sites/default/files/2025-04/peo-financial-statements-2024.pdf
[s]: https://cps.ca/uploads/publications/Canadian_Paediatric_Society-signed-fs24.pdf
[y]: https://cpa.ca/docs/File/Governance/2024-12-31%20Canadian%20Psychological%20Association%20wFS%20ENG.pdf
[g]: https://www.grandriver.ca/media/scfllp1m/2024-12-31-grand-river-conservation-foundation-fs.pdf
[b]: https://www.braintumour.ca/wp-content/uploads/2026/05/Audited-Financial-Statements-year-ended-Dec-31-2024.pdf
