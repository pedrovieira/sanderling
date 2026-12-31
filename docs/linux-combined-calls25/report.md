# Linux Speedometer 3.1 with native calls and direct traversal

Verified 72 sessions, 41,760 timed actions and 600 separate navigation answers. Each of six scoring jobs ran a six-build order and its reverse. Pricing and reports each ran in a separate hosted VM job.

R = Published Preview 25 · I = PR 9 rebased on 25 · F = Direct traversal · N = Native calls · C = Direct traversal with native calls · H = PR 9 head on Preview 22

H is the original PR 9 head on Preview 22. Comparisons against H include upstream version differences. I carries the inlining changes on Preview 25 for comparisons on that base.

| Host | Round | Order | R | I | F | N | C | H |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 1 | RIHFCN | 7.63331 | 7.49100 | 7.58905 | 7.66393 | 7.27262 | 7.66311 |
| 0 | 7 | NCFHIR | 7.88553 | 7.90510 | 7.44001 | 7.65992 | 7.67529 | 8.13294 |
| 1 | 2 | IFRNHC | 9.23997 | 9.12125 | 9.55279 | 9.43497 | 9.16748 | 9.28798 |
| 1 | 8 | CHNRFI | 8.45842 | 8.42927 | 8.84510 | 8.39778 | 9.17733 | 8.69677 |
| 2 | 3 | FNICRH | 7.42309 | 7.73347 | 7.75601 | 7.76742 | 7.89570 | 7.39942 |
| 2 | 9 | HRCINF | 7.60176 | 7.47285 | 8.18492 | 7.89995 | 7.45839 | 7.43090 |
| 3 | 4 | NCFHIR | 7.55740 | 7.62391 | 7.43368 | 7.69827 | 7.56338 | 7.49487 |
| 3 | 10 | RIHFCN | 7.59984 | 7.75755 | 7.95825 | 7.94651 | 7.96680 | 8.00658 |
| 4 | 5 | CHNRFI | 6.64495 | 6.43298 | 6.72281 | 6.72242 | 6.78674 | 6.70469 |
| 4 | 11 | IFRNHC | 6.85649 | 6.62016 | 6.75703 | 6.90167 | 6.76480 | 6.83333 |
| 5 | 6 | HRCINF | 6.96447 | 6.83839 | 6.94107 | 7.04204 | 7.09394 | 7.02567 |
| 5 | 12 | FNICRH | 6.75708 | 6.99811 | 7.04322 | 7.03691 | 7.06846 | 6.92882 |

## Paired score changes

Higher is faster. Each host contributes the mean of its two within-round log ratios. The approximate 95% intervals use six host means and five degrees of freedom. Early covers iterations 1–2 and late covers 3–10.

| Pair | Change | 95% interval | Wins | Early | Late |
| --- | ---: | ---: | ---: | ---: | ---: |
| C vs R | +1.34% | -1.53% to +4.30% | 7/12 | +0.07% | +1.58% |
| C vs I | +1.60% | -1.19% to +4.47% | 8/12 | -0.25% | +1.95% |
| C vs F | -0.30% | -2.20% to +1.62% | 9/12 | -0.69% | -0.23% |
| C vs N | -0.38% | -2.44% to +1.73% | 7/12 | -1.41% | -0.18% |
| C vs H | +0.29% | -2.92% to +3.61% | 7/12 | -1.89% | +0.71% |
| N vs R | +1.73% | -0.36% to +3.85% | 10/12 | +1.50% | +1.76% |
| N vs I | +1.98% | +0.30% to +3.69% | 10/12 | +1.18% | +2.13% |
| N vs F | +0.07% | -2.07% to +2.27% | 6/12 | +0.74% | -0.06% |
| N vs H | +0.67% | -2.25% to +3.68% | 9/12 | -0.48% | +0.89% |
| F vs R | +1.65% | -1.66% to +5.08% | 7/12 | +0.76% | +1.82% |
| F vs I | +1.91% | -1.08% to +4.98% | 10/12 | +0.44% | +2.19% |
| F vs H | +0.60% | -3.53% to +4.90% | 6/12 | -1.21% | +0.94% |
| I vs R | -0.25% | -2.14% to +1.67% | 5/12 | +0.32% | -0.36% |
| I vs H | -1.29% | -3.50% to +0.98% | 4/12 | -1.65% | -1.22% |
| R vs H | -1.04% | -2.39% to +0.34% | 4/12 | -1.96% | -0.86% |

## Navigation times

Lower is faster. These geometric mean changes pair builds in each round. Page intervals in effects.csv use 30 reversed pairs from the pricing VM and 20 reversed pairs from the reports VM. Each page measures variation within its own job.

| Pair | Pricing load | Cold call | Warm calls | Report load | Aggregation |
| --- | ---: | ---: | ---: | ---: | ---: |
| C vs R | -2.10% | -1.65% | -12.88% | +2.41% | -0.63% |
| C vs I | +0.71% | +1.07% | -0.42% | -0.88% | -2.53% |
| C vs F | +0.51% | -2.10% | -0.68% | +2.54% | +0.67% |
| C vs N | +1.14% | -3.60% | +1.31% | +1.30% | +1.06% |
| C vs H | +0.96% | +1.71% | -0.23% | +0.83% | +0.09% |
| N vs R | -3.20% | +2.02% | -14.01% | +1.10% | -1.67% |
| N vs I | -0.43% | +4.84% | -1.70% | -2.15% | -3.55% |
| N vs F | -0.62% | +1.55% | -1.96% | +1.23% | -0.39% |
| N vs H | -0.18% | +5.51% | -1.52% | -0.46% | -0.96% |
| F vs R | -2.60% | +0.46% | -12.29% | -0.13% | -1.29% |
| F vs I | +0.19% | +3.24% | +0.26% | -3.34% | -3.17% |
| F vs H | +0.44% | +3.90% | +0.45% | -1.67% | -0.58% |
| I vs R | -2.79% | -2.69% | -12.52% | +3.32% | +1.94% |
| I vs H | +0.25% | +0.64% | +0.19% | +1.73% | +2.68% |
| R vs H | +3.12% | +3.42% | +14.52% | -1.55% | +0.72% |

## Suite changes against each component

These exploratory rows show the lowest and highest changes in suite time for C against F and N. Suite totals use geometric means over ten iterations. Sync and Async each use the mean of per-iteration phase sums. All changes use paired ratios. Zero phase means give n/a. Intervals in effects.csv have no adjustment for multiple comparisons.

| Pair | Suite | Total | Sync | Async |
| --- | --- | ---: | ---: | ---: |
| C vs F | TodoMVC-Lit-Complex-DOM | -2.28% | -4.21% | -2.32% |
| C vs F | TodoMVC-React-Redux | +4.03% | +2.69% | +20.91% |
| C vs N | NewsSite-Next | -1.63% | -0.35% | -4.15% |
| C vs N | TodoMVC-React-Redux | +2.93% | +1.18% | +21.70% |

All six source revisions and executable hashes are pinned. Each job's manifests and every scored session were checked against those values. The original PR head has a separate input manifest and lockfile. See builds.csv and archives.csv for provenance.

Job identity comes from the hosted workflow. GitHub can reuse hostnames across jobs.
Repeated hostnames include runnervmdxvd2. See archives.csv for the affected jobs.

R, I, F, N and C matched on fragment captures, 59 geometry records and 508 mixed-image hit targets. F and C also matched on three targeted geometry states and full RGB frames. The browser job checks the other JS fixture answers inline and prints them to its log.

H has a separate CI job for its JavaScript and legacy rendering checks. This report does not verify that job's result or claim cross-version pixel equality.
