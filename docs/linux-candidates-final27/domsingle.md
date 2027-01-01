# Single-token DOM attributes

50 official sessions supplied 29,000 checked action results. The candidate median was 8.766. The score and page measurements used 11 distinct hosted workers. [Workflow and receipts](https://github.com/sanderlingbrowser/sanderling/actions/runs/53080133825) · [Source](https://github.com/sanderlingbrowser/sanderling/commit/cec0346fcba294b0bd430815aa52d6863a85bd40)

| Measure | vs parent E | vs shipped 27 | vs PR 9 |
|---|---:|---:|---:|
| Speedometer | +3.06% [-1.20, +7.51] | +3.57% [-0.37, +7.66] | +9.50% [+6.86, +12.20] |
| Pricing load | +0.04% [-2.15, +2.29] | -0.11% [-3.98, +3.93] | +11.05% [+8.10, +14.08] |
| First pricing calls | +0.71% [-6.07, +7.98] | +3.68% [-2.39, +10.12] | +17.16% [+2.15, +34.37] |
| Warmed pricing calls | +0.65% [-8.39, +10.57] | -7.36% [-11.33, -3.21] | +4.29% [+1.15, +7.53] |
| Report load | +0.33% [-9.35, +11.05] | -2.72% [-11.05, +6.39] | +12.56% [+2.84, +23.19] |
| Aggregation | +0.72% [-4.65, +6.39] | -13.95% [-18.30, -9.38] | +17.86% [+9.48, +26.88] |

Changes are relative percentages with 95% intervals over independent workers. Negative times indicate faster completion. [All trials and methods](README.md)

All five same-worker score changes favored the candidate. Four were between +0.97% and +2.28%. One EPYC 7763 worker measured +9.46%. Six additional workers ran 384 fresh card-grid navigations. On the ordinary card page, mean preparation time changed by +0.98 ms (95% interval −0.77 to +2.73). [Card preparation and class changes](card-grid/README.md)
