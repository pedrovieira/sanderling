# Solid-color compositor path

The candidate's median Speedometer 3.1 score was 8.323 across a study of 72 official sessions and 41,760 timed actions. The released browser scored 8.185 on these workers. [Source](https://github.com/sanderlingbrowser/sanderling/commit/3a82ce950a94cdf9b9bb8db55353c8165662d85f) · [Hosted workers and raw receipts](https://github.com/sanderlingbrowser/sanderling/actions/runs/53083030203)

| Measure | vs J8 parent | vs shipped 28 | vs shipped 27 | vs PR 9 |
|---|---:|---:|---:|---:|
| Score | +0.31% [-1.07, +1.70] | +1.81% [+0.39, +3.26] | +4.99% [+3.70, +6.29] | +13.05% [+10.43, +15.73] |
| Pricing load | +0.45% [-3.15, +4.17] | +4.22% [+2.71, +5.75] | +4.17% [-3.19, +12.10] | +14.91% [+13.32, +16.52] |
| First pricing calls | -1.05% [-5.94, +4.11] | +2.66% [-1.23, +6.71] | +5.89% [+0.67, +11.37] | +15.44% [+4.09, +28.04] |
| Warmed pricing calls | -0.65% [-6.00, +5.01] | -23.86% [-29.84, -17.37] | -2.47% [-6.69, +1.94] | +7.98% [+2.61, +13.64] |
| Report load | +0.46% [-1.02, +1.95] | -5.13% [-9.94, -0.06] | -1.16% [-3.75, +1.50] | +14.11% [+11.97, +16.29] |
| Aggregation | +0.29% [-3.21, +3.91] | -17.06% [-22.34, -11.41] | -16.00% [-17.96, -13.99] | +15.39% [+12.32, +18.54] |

Percent changes use a two-sided 95% interval across paired worker means. Higher scores and lower elapsed times are better. [Comparison methods and other trials](README.md)

In a separate run, the renderer and compositor entered their ordinary paths 769 and 666 times in 1,160 timed phases. Neither solid-fill routine ran during those phases. The score study therefore supplies no workload evidence for attributing a change to the fill path. [Native entry trace](https://github.com/sanderlingbrowser/sanderling/actions/runs/53086057478)
