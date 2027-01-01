# PR 9 J8 changes on Preview 28

The candidate's median Speedometer 3.1 score was 7.973 across a study of 72 official sessions and 41,760 timed actions. The released browser scored 7.737 on these workers. [Source](https://github.com/sanderlingbrowser/sanderling/commit/20414e41bef50aa37f29c55dc0534ff372273e28) · [Hosted workers and raw receipts](https://github.com/sanderlingbrowser/sanderling/actions/runs/53082781730)

| Measure | vs stock rebuild | vs shipped 28 | vs shipped 27 | vs PR 9 |
|---|---:|---:|---:|---:|
| Score | +1.64% [+0.41, +2.88] | +2.19% [+0.98, +3.42] | +5.51% [+4.58, +6.45] | +13.20% [+11.77, +14.64] |
| Pricing load | +4.39% [+2.24, +6.58] | +4.17% [+0.42, +8.07] | +1.52% [+0.35, +2.72] | +16.08% [+15.04, +17.13] |
| First pricing calls | -0.47% [-4.80, +4.07] | +0.33% [-5.16, +6.12] | -0.45% [-3.59, +2.80] | +10.37% [+6.11, +14.79] |
| Warmed pricing calls | -23.79% [-35.89, -9.40] | -22.71% [-28.10, -16.93] | +2.43% [-3.12, +8.29] | +11.03% [+6.15, +16.13] |
| Report load | -3.94% [-10.94, +3.60] | -5.39% [-11.32, +0.93] | -2.50% [-5.04, +0.11] | +14.31% [+12.39, +16.26] |
| Aggregation | -16.71% [-24.58, -8.02] | -17.79% [-24.22, -10.80] | -15.57% [-19.19, -11.79] | +14.76% [+3.74, +26.95] |

Percent changes use a two-sided 95% interval across paired worker means. Higher scores and lower elapsed times are better. [Comparison methods and other trials](README.md)

A separate 12-worker study measured the twelve preparation calls between the first and last eight pricing calls. On the instrumented page these took 20.32 ms longer than stock, while the last eight took 12.83 ms less. Four full-load probe-equivalence checks missed their limits. [Original and instrumented pages](../linux-pricing-warmup28/README.md)
