# Linux Speedometer 3.1, interpreter key counting

Verified 32 sessions, 18,560 actions and 1,200 navigation answers. All 4 builds passed the 24 JS cases. Geometry and frames matched within RBK. H passed independently on Preview 22. Headless Chrome checked the three key fixtures separately and contributes no scores.

R = Published Preview 25 · B = PR 9 merged with main and the key-order fix · K = B with interpreter key counting · H = PR 9 head on Preview 22

K vs B isolates interpreter key counting. K vs R measures the full change from Preview 25. K vs H includes upstream changes since Preview 22. The [Q/B checks](https://github.com/sanderlingbrowser/sanderling/actions/runs/52953767867) and [unscored diagnostic](https://github.com/sanderlingbrowser/sanderling/actions/runs/52955107571) passed before measurement. Higher scores and shorter page times are faster.

| Build | Mean score |
| --- | ---: |
| R | 7.40771 |
| B | 7.36663 |
| K | 7.37461 |
| H | 7.51490 |

| Pair | Score | 95% interval | Wins | Pricing load | First call | Warm calls | Report load | Metrics |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| K vs B | +0.15% | -0.69% to +1.01% | 6/8 | +1.01% | +1.09% | +0.37% | -0.24% | -2.24% |
| K vs R | -0.42% | -3.43% to +2.69% | 2/8 | -1.86% | +1.23% | -12.84% | -4.69% | -18.57% |
| K vs H | -1.83% | -3.54% to -0.09% | 0/8 | +1.49% | +0.64% | -0.42% | -3.50% | -15.49% |
| B vs R | -0.57% | -3.64% to +2.60% | 3/8 | -2.84% | +0.13% | -13.16% | -4.46% | -16.70% |
| B vs H | -1.98% | -3.94% to +0.02% | 1/8 | +0.48% | -0.45% | -0.79% | -3.26% | -13.55% |
| R vs H | -1.42% | -4.55% to +1.81% | 2/8 | +3.41% | -0.58% | +14.24% | +1.25% | +3.79% |

Each of 4 independent scoring jobs ran its assigned order and reverse. Score intervals use the four host means. Wins count score rounds. Suite and phase comparisons are exploratory. All page estimates above combine three jobs per page.

## Navigation times across hosts

Each pricing job ran 30 reversed pairs, each reports job 20. We paired the two builds within each round, then averaged log time ratios within each job. The combined estimate gives each of the three job means equal weight. Its 95% interval uses Student’s t with two degrees of freedom. Host numbers identify separate jobs within each page. The three pricing jobs and three reports jobs ran on separate VMs. Negative changes mean shorter times.

| Pair | Measurement | Host 1 | Host 2 | Host 3 | Combined | Across-host 95% interval |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| K vs B | Pricing load | +0.65% | +0.89% | +1.48% | +1.01% | -0.05% to +2.07% |
| K vs B | First call | +1.69% | +2.12% | -0.51% | +1.09% | -2.37% to +4.68% |
| K vs B | Warm calls | +0.70% | -1.41% | +1.85% | +0.37% | -3.66% to +4.58% |
| K vs B | Report load | -2.14% | -0.78% | +2.23% | -0.24% | -5.63% to +5.45% |
| K vs B | Aggregation | -0.86% | -3.08% | -2.78% | -2.24% | -5.17% to +0.77% |
| K vs R | Pricing load | -1.53% | -2.09% | -1.96% | -1.86% | -2.57% to -1.14% |
| K vs R | First call | +0.64% | +7.26% | -3.91% | +1.23% | -11.75% to +16.11% |
| K vs R | Warm calls | -10.20% | -17.23% | -10.91% | -12.84% | -22.04% to -2.54% |
| K vs R | Report load | -7.98% | -4.13% | -1.87% | -4.69% | -12.09% to +3.33% |
| K vs R | Aggregation | -20.03% | -17.61% | -18.06% | -18.57% | -21.72% to -15.30% |
| K vs H | Pricing load | +2.25% | +0.86% | +1.38% | +1.49% | -0.24% to +3.25% |
| K vs H | First call | -0.18% | +4.65% | -2.43% | +0.64% | -7.91% to +9.98% |
| K vs H | Warm calls | -0.56% | -2.44% | +1.77% | -0.42% | -5.52% to +4.95% |
| K vs H | Report load | -5.03% | -3.97% | -1.45% | -3.50% | -7.94% to +1.16% |
| K vs H | Aggregation | -14.52% | -15.71% | -16.23% | -15.49% | -17.63% to -13.29% |

`pages.csv` identifies each observation by job and round. `page-host-effects.csv` reports within-job intervals from the reversed pairs. In `effects.csv`, page wins count faster jobs out of three and page intervals use those three independent job means. The initial build list rotates by zero, one and two places before the same seeded shuffle.

GitHub can reuse hostnames. The repeated names were runnervmdxvd2. See `archives.csv` for the distinct workflow jobs.

[Hosted evidence](https://github.com/sanderlingbrowser/sanderling/actions/runs/52958278386)
