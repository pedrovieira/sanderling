# Executor profile counts

The candidate's median Speedometer 3.1 score was 7.231 across a study of 72 official sessions and 41,760 timed actions. The released browser scored 7.165 on these workers. [Source](https://github.com/sanderlingbrowser/sanderling/commit/538f486eba40072c448d92a9a5da356a14761841) · [Hosted workers and raw receipts](https://github.com/sanderlingbrowser/sanderling/actions/runs/53084424227)

| Measure | vs J8 parent | vs shipped 28 | vs shipped 27 | vs PR 9 |
|---|---:|---:|---:|---:|
| Score | -0.71% [-2.50, +1.11] | +0.30% [-0.48, +1.09] | +3.91% [+2.31, +5.53] | +10.98% [+10.28, +11.70] |
| Pricing load | +1.71% [-5.05, +8.94] | +4.70% [-0.11, +9.75] | +4.87% [+2.69, +7.09] | +16.54% [+10.57, +22.83] |
| First pricing calls | +2.49% [-0.76, +5.84] | +3.05% [-1.78, +8.11] | +3.27% [+0.84, +5.76] | +18.09% [+11.20, +25.40] |
| Warmed pricing calls | +3.26% [+1.35, +5.20] | -23.47% [-29.59, -16.82] | -2.03% [-4.96, +1.00] | +11.42% [+6.70, +16.35] |
| Report load | -1.96% [-6.33, +2.61] | -5.38% [-7.37, -3.35] | -2.39% [-6.05, +1.41] | +13.40% [+12.76, +14.03] |
| Aggregation | -2.81% [-7.09, +1.66] | -17.44% [-24.32, -9.93] | -15.74% [-17.83, -13.60] | +17.84% [+14.69, +21.06] |

Percent changes use a two-sided 95% interval across paired worker means. Higher scores and lower elapsed times are better. [Comparison methods and other trials](README.md)
