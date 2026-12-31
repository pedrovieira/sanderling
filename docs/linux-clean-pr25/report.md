# Linux Speedometer 3.1, clean PR build

Verified 32 sessions, 18,560 actions and 1,200 navigation answers. All 4 builds passed the 23 JS cases. Geometry and frames matched within RQW. H passed independently on Preview 22. Headless Chrome checked the two key fixtures separately and contributes no scores.

R = Published Preview 25 · Q = Six-host candidate · W = Clean PR build · H = PR 9 head on Preview 22

The [first build](https://github.com/sanderlingbrowser/sanderling/actions/runs/52958987957) passed Rust unit tests. A missing graphics library prevented browser startup. The [Mesa run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52964503132) recorded 17 passing browser tests. The collector missed the pass markers after Mesa warnings and failed. We verified all 17 named results and the Rust summaries directly from the archived output. We also replayed the [23-case checks](https://github.com/sanderlingbrowser/sanderling/actions/runs/52964785150) and matched their executable hashes to the timing inputs. W and Q have different hashes. W vs H includes changes since Preview 22. W vs R compares with Preview 25. Higher scores and shorter page times are faster.

| Build | Mean score |
| --- | ---: |
| R | 7.14747 |
| Q | 7.31094 |
| W | 7.31134 |
| H | 7.32745 |

| Pair | Score | 95% interval | Wins | Pricing load | First call | Warm calls | Report load | Metrics |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| W vs Q | +0.03% | -1.39% to +1.48% | 4/8 | +0.28% | -0.18% | +1.03% | -1.01% | +0.22% |
| W vs H | -0.23% | -1.36% to +0.91% | 3/8 | +0.80% | +1.63% | -0.66% | -2.29% | -13.67% |
| W vs R | +2.26% | +0.01% to +4.56% | 8/8 | -3.57% | -0.90% | -14.19% | -4.65% | -15.62% |
| Q vs R | +2.23% | +0.25% to +4.24% | 8/8 | -3.85% | -0.72% | -15.07% | -3.68% | -15.81% |
| Q vs H | -0.27% | -1.92% to +1.42% | 3/8 | +0.52% | +1.82% | -1.67% | -1.30% | -13.86% |
| R vs H | -2.44% | -4.57% to -0.26% | 0/8 | +4.54% | +2.55% | +15.77% | +2.47% | +2.32% |

Each of 4 independent scoring jobs ran its assigned order and reverse. Score intervals use the four host means. Wins count score rounds. Suite and phase comparisons are exploratory. All page estimates above combine three jobs per page.

## Navigation times across hosts

Each pricing job ran 30 reversed pairs, each reports job 20. We paired the two builds within each round, then averaged log time ratios within each job. The combined estimate gives each of the three job means equal weight. Its 95% interval uses Student’s t with two degrees of freedom. Host numbers identify separate jobs within each page. The three pricing jobs and three reports jobs ran on separate VMs. Negative changes mean shorter times.

| Pair | Measurement | Host 1 | Host 2 | Host 3 | Combined | Across-host 95% interval |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| W vs Q | Pricing load | -1.28% | +0.83% | +1.31% | +0.28% | -3.09% to +3.77% |
| W vs Q | First call | -4.09% | +2.04% | +1.62% | -0.18% | -8.42% to +8.80% |
| W vs Q | Warm calls | +1.87% | +0.21% | +1.03% | +1.03% | -1.01% to +3.12% |
| W vs Q | Report load | +3.00% | -7.48% | +1.78% | -1.01% | -14.47% to +14.57% |
| W vs Q | Aggregation | +0.68% | -0.87% | +0.87% | +0.22% | -2.13% to +2.63% |
| W vs H | Pricing load | +0.01% | +1.98% | +0.42% | +0.80% | -1.75% to +3.41% |
| W vs H | First call | +1.22% | +1.03% | +2.66% | +1.63% | -0.55% to +3.87% |
| W vs H | Warm calls | -1.49% | -0.10% | -0.38% | -0.66% | -2.46% to +1.18% |
| W vs H | Report load | +1.02% | -6.88% | -0.84% | -2.29% | -12.13% to +8.64% |
| W vs H | Aggregation | -15.42% | -15.64% | -9.82% | -13.67% | -21.40% to -5.17% |
| W vs R | Pricing load | -4.64% | -3.38% | -2.69% | -3.57% | -6.01% to -1.08% |
| W vs R | First call | +0.05% | -3.15% | +0.44% | -0.90% | -5.70% to +4.15% |
| W vs R | Warm calls | -17.20% | -10.76% | -14.50% | -14.19% | -21.84% to -5.79% |
| W vs R | Report load | -6.15% | -6.80% | -0.90% | -4.65% | -12.29% to +3.66% |
| W vs R | Aggregation | -14.71% | -18.70% | -13.37% | -15.62% | -22.28% to -8.40% |

`pages.csv` identifies each observation by job and round. `page-host-effects.csv` reports within-job intervals from the reversed pairs. In `effects.csv`, page wins count faster jobs out of three and page intervals use those three independent job means. The initial build list rotates by zero, one and two places before the same seeded shuffle.

GitHub can reuse hostnames. The repeated names were runnervmdxvd2. See `archives.csv` for the distinct workflow jobs.

[Hosted evidence](https://github.com/sanderlingbrowser/sanderling/actions/runs/52966477140)
