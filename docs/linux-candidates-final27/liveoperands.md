# JIT liveness scratch reuse

50 official sessions supplied 29,000 checked action results. The candidate median was 8.751. The score and page measurements used 11 distinct hosted workers. [Workflow and receipts](https://github.com/sanderlingbrowser/sanderling/actions/runs/53079745687) · [Source](https://github.com/sanderlingbrowser/sanderling/commit/d9ed5e6977df00fe94768c5c070dfd92670c1115)

| Measure | vs parent E | vs shipped 27 | vs PR 9 |
|---|---:|---:|---:|
| Speedometer | +0.19% [-2.54, +2.99] | +1.14% [-0.54, +2.84] | +7.82% [+6.58, +9.07] |
| Pricing load | +0.51% [-1.56, +2.62] | -0.98% [-5.65, +3.92] | +10.17% [+4.45, +16.19] |
| First pricing calls | +1.64% [-5.32, +9.11] | +2.77% [-7.60, +14.29] | +17.04% [+16.06, +18.04] |
| Warmed pricing calls | -1.09% [-3.32, +1.20] | -9.72% [-17.22, -1.55] | +1.74% [-3.06, +6.76] |
| Report load | -2.26% [-9.54, +5.61] | -5.36% [-12.12, +1.93] | +10.75% [+5.31, +16.47] |
| Aggregation | -2.67% [-4.07, -1.25] | -16.06% [-23.25, -8.20] | +15.56% [+5.00, +27.18] |

Changes are relative percentages with 95% intervals over independent workers. Negative times indicate faster completion. [All trials and methods](README.md)
