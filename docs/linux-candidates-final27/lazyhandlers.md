# Bytecode dispatch before first-use tracking

50 official sessions supplied 29,000 checked action results. The candidate median was 7.832. The score and page measurements used 11 distinct hosted workers. [Workflow and receipts](https://github.com/sanderlingbrowser/sanderling/actions/runs/53079633558) · [Source](https://github.com/sanderlingbrowser/sanderling/commit/7b8d213285bc182a6ee864bac5a1eee9e66327d5)

| Measure | vs parent E | vs shipped 27 | vs PR 9 |
|---|---:|---:|---:|
| Speedometer | -0.25% [-0.80, +0.30] | +1.07% [-0.70, +2.87] | +8.59% [+5.95, +11.30] |
| Pricing load | +2.39% [-2.47, +7.50] | +1.04% [-5.09, +7.58] | +13.19% [+11.14, +15.28] |
| First pricing calls | +2.50% [-1.40, +6.54] | +4.08% [+0.97, +7.29] | +19.11% [+3.62, +36.91] |
| Warmed pricing calls | +1.04% [-3.18, +5.44] | -6.14% [-12.33, +0.49] | +4.43% [+0.86, +8.12] |
| Report load | +1.56% [-10.52, +15.26] | -4.53% [-9.20, +0.39] | +11.72% [+4.85, +19.04] |
| Aggregation | +2.67% [-2.64, +8.28] | -16.13% [-17.88, -14.35] | +18.01% [+16.04, +20.01] |

Changes are relative percentages with 95% intervals over independent workers. Negative times indicate faster completion. [All trials and methods](README.md)
