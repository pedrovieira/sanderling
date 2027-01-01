# Compiler control-flow graph reuse

The candidate's median Speedometer 3.1 score was 8.101 across a study of 72 official sessions and 41,760 timed actions. The released browser scored 7.967 on these workers. [Source](https://github.com/sanderlingbrowser/sanderling/commit/77222558c03f1af5c152067eb68b6b647d8337bc) · [Hosted workers and raw receipts](https://github.com/sanderlingbrowser/sanderling/actions/runs/53086847894)

| Measure | vs J8 parent | vs shipped 28 | vs shipped 27 | vs PR 9 |
|---|---:|---:|---:|---:|
| Score | +0.48% [-1.51, +2.51] | +1.94% [-0.13, +4.05] | +5.72% [+3.08, +8.43] | +13.22% [+10.82, +15.69] |
| Pricing load | -1.03% [-3.94, +1.96] | +3.11% [-0.53, +6.88] | +2.23% [-1.67, +6.29] | +14.31% [+10.30, +18.47] |
| First pricing calls | -0.02% [-0.88, +0.85] | +1.88% [-0.07, +3.87] | +0.19% [-1.83, +2.25] | +11.98% [+7.21, +16.97] |
| Warmed pricing calls | -1.65% [-7.98, +5.12] | -23.91% [-27.99, -19.59] | +2.22% [-5.03, +10.03] | +9.99% [+3.73, +16.62] |
| Report load | -1.65% [-9.93, +7.40] | -5.16% [-8.46, -1.74] | -3.57% [-8.40, +1.51] | +13.87% [+7.22, +20.94] |
| Aggregation | +0.77% [-2.96, +4.63] | -16.93% [-18.80, -15.01] | -16.68% [-18.84, -14.47] | +17.30% [+11.33, +23.58] |

Percent changes use a two-sided 95% interval across paired worker means. Higher scores and lower elapsed times are better. [Comparison methods and other trials](README.md)
