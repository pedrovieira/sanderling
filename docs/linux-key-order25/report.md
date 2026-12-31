# Linux Speedometer 3.1, PR 9 promotion and property enumeration

Verified 72 sessions, 41,760 actions and 1,800 navigation answers. All 6 builds passed the 23 JS cases. Geometry and frames matched within RICQB. H passed independently on Preview 22. Headless Chrome checked the two key fixtures separately and contributes no scores.

R = Published Preview 25 · I = PR 9 rebased on 25 · C = Direct traversal with native calls · Q = Ordinary numeric-looking names · B = PR 9 merged with main and the key-order fix · H = PR 9 head on Preview 22

B vs I isolates the key-order fix on the release-based PR. Q vs C tests the same fix on the experimental parent. B vs H compares the proposed update with the original PR head and includes upstream changes since Preview 22. B vs R compares it with the published release. Higher scores and shorter page times are faster.

| Build | Mean score |
| --- | ---: |
| R | 6.57685 |
| I | 6.57448 |
| C | 6.72554 |
| Q | 6.69168 |
| B | 6.55584 |
| H | 6.65747 |

| Pair | Score | 95% interval | Wins | Pricing load | First call | Warm calls | Report load | Metrics |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B vs I | -0.29% | -1.68% to +1.11% | 3/12 | +1.08% | +0.63% | +0.59% | -3.23% | -12.42% |
| Q vs C | -0.39% | -1.91% to +1.15% | 5/12 | +0.09% | -0.48% | +0.38% | -5.60% | -15.57% |
| B vs H | -1.51% | -2.50% to -0.51% | 1/12 | +0.24% | -0.28% | +1.44% | -4.54% | -12.80% |
| B vs R | -0.32% | -1.20% to +0.58% | 3/12 | -3.44% | +0.11% | -14.16% | -4.36% | -13.45% |
| B vs C | -2.46% | -4.14% to -0.76% | 1/12 | +0.06% | -0.87% | +0.66% | -6.43% | -13.52% |
| B vs Q | -2.08% | -3.21% to -0.95% | 0/12 | -0.03% | -0.39% | +0.28% | -0.88% | +2.43% |
| Q vs R | +1.81% | +0.70% to +2.92% | 11/12 | -3.41% | +0.50% | -14.40% | -3.51% | -15.50% |
| Q vs I | +1.83% | +0.30% to +3.38% | 10/12 | +1.11% | +1.02% | +0.31% | -2.37% | -14.50% |
| Q vs H | +0.59% | -0.94% to +2.14% | 8/12 | +0.27% | +0.11% | +1.16% | -3.69% | -14.87% |
| C vs R | +2.20% | +1.11% to +3.31% | 12/12 | -3.49% | +0.99% | -14.72% | +2.22% | +0.08% |
| C vs I | +2.23% | +1.25% to +3.21% | 12/12 | +1.02% | +1.51% | -0.07% | +3.42% | +1.27% |
| C vs H | +0.98% | -0.59% to +2.57% | 10/12 | +0.18% | +0.60% | +0.77% | +2.02% | +0.83% |
| I vs R | -0.02% | -0.75% to +0.71% | 5/12 | -4.47% | -0.51% | -14.66% | -1.17% | -1.18% |
| I vs H | -1.22% | -2.51% to +0.09% | 2/12 | -0.82% | -0.90% | +0.84% | -1.36% | -0.43% |
| R vs H | -1.20% | -2.27% to -0.11% | 3/12 | +3.81% | -0.39% | +18.17% | -0.19% | +0.75% |

Each of 6 independent scoring jobs ran its assigned order and reverse. Score intervals use the six host means. Wins count score rounds. Suite and phase comparisons are exploratory. All page estimates above combine three jobs per page.

## Navigation times across hosts

Each pricing job ran 30 reversed pairs, each reports job 20. We paired the two builds within each round, then averaged log time ratios within each job. The combined estimate gives each of the three job means equal weight. Its 95% interval uses Student’s t with two degrees of freedom. Host numbers identify separate jobs within each page. The three pricing jobs and three reports jobs ran on separate VMs. Negative changes mean shorter times.

| Pair | Measurement | Host 1 | Host 2 | Host 3 | Combined | Across-host 95% interval |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| B vs I | Pricing load | +0.75% | +0.59% | +1.89% | +1.08% | -0.67% to +2.85% |
| B vs I | First call | +1.78% | -2.02% | +2.18% | +0.63% | -5.01% to +6.60% |
| B vs I | Warm calls | +0.81% | -0.09% | +1.06% | +0.59% | -0.91% to +2.12% |
| B vs I | Report load | -3.35% | -2.56% | -3.77% | -3.23% | -4.74% to -1.70% |
| B vs I | Aggregation | -12.00% | -15.07% | -10.12% | -12.42% | -18.43% to -5.96% |
| Q vs C | Pricing load | -0.25% | +0.24% | +0.28% | +0.09% | -0.65% to +0.83% |
| Q vs C | First call | -2.86% | +0.18% | +1.28% | -0.48% | -5.69% to +5.01% |
| Q vs C | Warm calls | +1.37% | -0.10% | -0.11% | +0.38% | -1.70% to +2.51% |
| Q vs C | Report load | -10.76% | -2.65% | -3.17% | -5.60% | -16.37% to +6.55% |
| Q vs C | Aggregation | -16.26% | -16.04% | -14.39% | -15.57% | -18.06% to -13.00% |
| B vs H | Pricing load | +0.21% | +0.57% | -0.05% | +0.24% | -0.53% to +1.02% |
| B vs H | First call | -1.94% | -1.19% | +2.35% | -0.28% | -5.77% to +5.54% |
| B vs H | Warm calls | +2.42% | +0.78% | +1.12% | +1.44% | -0.68% to +3.61% |
| B vs H | Report load | -4.39% | -5.74% | -3.48% | -4.54% | -7.34% to -1.66% |
| B vs H | Aggregation | -12.90% | -15.15% | -10.28% | -12.80% | -18.65% to -6.53% |
| B vs R | Pricing load | -3.66% | -2.46% | -4.19% | -3.44% | -5.62% to -1.21% |
| B vs R | First call | +2.62% | -2.37% | +0.15% | +0.11% | -5.91% to +6.51% |
| B vs R | Warm calls | -15.06% | -15.71% | -11.64% | -14.16% | -19.38% to -8.60% |
| B vs R | Report load | -4.49% | -3.02% | -5.55% | -4.36% | -7.46% to -1.15% |
| B vs R | Aggregation | -11.71% | -17.62% | -10.85% | -13.45% | -22.23% to -3.67% |

`pages.csv` identifies each observation by job and round. `page-host-effects.csv` reports within-job intervals from the reversed pairs. In `effects.csv`, page wins count faster jobs out of three and page intervals use those three independent job means. The initial build list rotates by zero, two and four places before the same seeded shuffle.

GitHub can reuse hostnames. The repeated names were runnervmdxvd2. See `archives.csv` for the distinct workflow jobs.

[Hosted evidence](https://github.com/sanderlingbrowser/sanderling/actions/runs/52953767867)
