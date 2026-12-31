# Linux Speedometer 3.1 with shared call records

Verified 50 sessions, 29,000 timed actions and 500 separate navigation answers. Each of five scoring jobs ran a five-build order and its reverse. Pricing and reports each ran in a separate hosted VM job.

R = Published Preview 25 · I = PR 9 rebased on 25 · C = Direct traversal with native calls · P = Shared call records on C · H = PR 9 head on Preview 22

H is the original PR 9 head on Preview 22. Comparisons against H include upstream version differences. I carries the inlining changes on Preview 25 for comparisons on that base.

| Host | Round | Order | R | I | C | P | H |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 1 | RIHCP | 7.90617 | 8.14587 | 7.98732 | 7.84395 | 8.22151 |
| 0 | 6 | PCHIR | 8.08136 | 8.12741 | 8.28457 | 7.97425 | 8.10373 |
| 1 | 2 | ICRPH | 8.53699 | 8.47875 | 8.42718 | 9.28160 | 9.17679 |
| 1 | 7 | HPRCI | 8.79840 | 8.73299 | 8.63574 | 8.76804 | 8.88666 |
| 2 | 3 | CPIHR | 6.87837 | 6.78519 | 6.74672 | 6.98993 | 6.87980 |
| 2 | 8 | RHIPC | 6.83567 | 6.93535 | 7.06539 | 7.16074 | 6.98333 |
| 3 | 4 | PHCRI | 6.85672 | 6.80383 | 7.22807 | 7.15600 | 7.15330 |
| 3 | 9 | IRCHP | 7.02153 | 6.92522 | 7.02383 | 7.16653 | 7.16287 |
| 4 | 5 | HRPIC | 7.97021 | 7.95631 | 8.22468 | 8.07874 | 7.73893 |
| 4 | 10 | CIPRH | 8.15136 | 8.00546 | 8.24078 | 8.05617 | 8.05884 |

## Paired score changes

Higher is faster. Each host contributes the mean of its two within-round log ratios. The approximate 95% intervals use five host means and four degrees of freedom. Early covers iterations 1–2 and late covers 3–10.

| Pair | Change | 95% interval | Wins | Early | Late |
| --- | ---: | ---: | ---: | ---: | ---: |
| P vs R | +1.88% | -0.88% to +4.72% | 6/10 | -0.44% | +2.32% |
| P vs I | +2.08% | -1.75% to +6.05% | 8/10 | +0.85% | +2.31% |
| P vs C | +0.74% | -3.45% to +5.11% | 5/10 | -0.16% | +0.91% |
| P vs H | +0.19% | -2.45% to +2.91% | 6/10 | -0.26% | +0.28% |
| C vs R | +1.13% | -0.95% to +3.26% | 7/10 | -0.28% | +1.40% |
| C vs I | +1.33% | -1.16% to +3.88% | 6/10 | +1.01% | +1.39% |
| C vs H | -0.54% | -4.76% to +3.86% | 5/10 | -0.10% | -0.62% |
| I vs R | -0.19% | -1.65% to +1.29% | 3/10 | -1.28% | +0.01% |
| I vs H | -1.85% | -4.89% to +1.30% | 2/10 | -1.10% | -1.98% |
| R vs H | -1.66% | -4.50% to +1.27% | 2/10 | +0.18% | -1.99% |

## Navigation times

Lower is faster. These geometric mean changes pair builds in each round. Page intervals in effects.csv use 30 reversed pairs from the pricing VM and 20 reversed pairs from the reports VM. Each page measures variation within its own job.

| Pair | Pricing load | Cold call | Warm calls | Report load | Aggregation |
| --- | ---: | ---: | ---: | ---: | ---: |
| P vs R | -3.89% | +1.58% | -15.58% | +0.27% | +2.58% |
| P vs I | +0.24% | +0.46% | +1.08% | -0.15% | +3.02% |
| P vs C | -1.93% | +1.13% | -1.61% | -0.03% | +3.76% |
| P vs H | +0.42% | -0.75% | +1.67% | +1.83% | +3.91% |
| C vs R | -2.00% | +0.44% | -14.20% | +0.29% | -1.14% |
| C vs I | +2.22% | -0.67% | +2.74% | -0.12% | -0.71% |
| C vs H | +2.40% | -1.87% | +3.34% | +1.85% | +0.15% |
| I vs R | -4.12% | +1.12% | -16.49% | +0.41% | -0.43% |
| I vs H | +0.18% | -1.21% | +0.59% | +1.98% | +0.87% |
| R vs H | +4.49% | -2.30% | +20.45% | +1.56% | +1.30% |

## Suite changes against the parent

These exploratory rows show the lowest and highest changes in suite time for P against C. Suite totals use geometric means over ten iterations. Sync and Async each use the mean of per-iteration phase sums. All changes use paired ratios. Zero phase means give n/a. Intervals in effects.csv have no adjustment for multiple comparisons.

| Pair | Suite | Total | Sync | Async |
| --- | --- | ---: | ---: | ---: |
| P vs C | Charts-chartjs | -4.01% | -2.06% | -12.16% |
| P vs C | NewsSite-Next | +2.69% | +0.26% | +7.32% |

All five source revisions and executable hashes are pinned. Each job's manifests and every scored session were checked against those values. The original PR head has a separate input manifest and lockfile. See builds.csv and archives.csv for provenance.

Job identity comes from the hosted workflow. GitHub can reuse hostnames across jobs.
Repeated hostnames include runnervmdxvd2. See archives.csv for the affected jobs.

P vs C measures the change from adding guarded records to shared code. R, I, C and P matched on six cross-navigation JS checks per build, fragment captures, 59 geometry records and 508 mixed-image targets. C and P matched on all three targeted RGB frames. H ran its own JS and rendering checks on Preview 22.

Recorded successful prerequisites include [speedometer-linux-build.yml](https://github.com/sanderlingbrowser/sanderling/actions/runs/52941043179), [speedometer-portable-checks.yml](https://github.com/sanderlingbrowser/sanderling/actions/runs/52945404172), [speedometer-portable-probe.yml](https://github.com/sanderlingbrowser/sanderling/actions/runs/52945404284), [speedometer-kept-compat.yml](https://github.com/sanderlingbrowser/sanderling/actions/runs/52942960291).
