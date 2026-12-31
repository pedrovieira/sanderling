# Independent layout comparison on Linux against Preview 25

**The combined build again beat Preview 25 in all eight rounds.** This time the paired score gain was 1.57% (+0.73% to +2.42%). Against the PR inlining control on Preview 25, it gained 1.97% (+0.48% to +3.48%). Against scheduling alone it gained 0.32%, winning three of eight rounds. The interval of −1.78% to +2.46% leaves the contribution from layout uncertain.

The combined build cut pricing load time by 2.49% and warmed calls by 20.23% against the release. Against the inlining control, pricing load took 1.15% longer and report load took 2.47% longer. Both intervals include zero. These fixtures do not establish a consistent page-load improvement over the PR.

## Confirmation design

The [first study](linux-geometry25.md) compared two layout experiments with the release and the scheduling build. This run repeats the comparison for the selected direct traversal patch. It reverses the order of the eight rounds and replaces the compact-origins-only trial with the [PR inlining control](https://github.com/sanderlingbrowser/sanderling/tree/4ccb13ad40c4c2ed16f8ba26089b798c4a0cbdf0). All four executables come from the previous jobs. The inlining control applies the PR’s engine changes to the Preview 25 browser sources. The [actual PR head](https://github.com/sanderlingbrowser/sanderling/tree/e1de3a4ff8606faebd056083de5b9434bb12655f) has an earlier browser base.

This study uses separate VMs from the first study. The release, scheduling and traversal executable digests match across the two studies. A positive Speedometer change favors the first build in the pair. A negative page time means it completed faster. The comparison against scheduling estimates the extra contribution of the layout patch.

## Scores

The [GitHub run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52927465917) compared four builds with the same filter lists and extensions as the [published browser](https://github.com/sanderlingbrowser/sanderling/releases/tag/v0.1.0-preview.25). Each session used a fresh process and profile in a visible 1280 × 900 CSS pixel window with Mesa software graphics at scale 1.

Host 1 ran rounds 1–4 of [Speedometer 3.1](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a). Host 2 ran rounds 5–8. Each host ran each build once in each position. Reconstructing all 32 scores from 18,560 actions matched the reported results.

| Round | Order | R · Preview 25 | J · Depth and size | P · Inlining | F · Direct traversal |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | JRPF | 7.45263 | 7.70848 | 7.50305 | 7.48127 |
| 2 | PJFR | 7.96755 | 7.63341 | 7.66604 | 8.07643 |
| 3 | FPRJ | 7.99272 | 8.22526 | 8.16187 | 8.24728 |
| 4 | RFJP | 8.16768 | 8.23499 | 7.96079 | 8.19246 |
| Host 1 median |  | 7.98014 | 7.96687 | 7.81342 | 8.13444 |
| 5 | FRPJ | 5.42414 | 5.40431 | 5.37745 | 5.49888 |
| 6 | PFJR | 5.40226 | 5.55624 | 5.45432 | 5.49550 |
| 7 | JPRF | 5.39940 | 5.49246 | 5.44021 | 5.47989 |
| 8 | RJFP | 5.39616 | 5.56067 | 5.37903 | 5.54638 |
| Host 2 median |  | 5.40083 | 5.52435 | 5.40962 | 5.49719 |

## Paired score changes

Each comparison uses scores from the same round on the same host. The combined estimate takes the geometric mean of all eight ratios, giving each host equal weight. Approximate 95% intervals use the t distribution on log ratios and describe variation across these rounds. Two hosts give limited information about performance on other machines.

The score uses all ten iterations. The last two columns show changes for the indicated subsets.

| Host | Comparison | Paired score | Approx. 95% | Wins | First two iterations | Last eight |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Host 1 | Depth and size vs Preview 25 | +0.70% | -4.75% to +6.46% | 3/4 | -1.57% | +1.13% |
| Host 2 | Depth and size vs Preview 25 | +1.81% | -0.67% to +4.34% | 3/4 | +1.50% | +1.86% |
| Combined | Depth and size vs Preview 25 | +1.25% | -0.90% to +3.45% | 6/8 | -0.04% | +1.49% |
| Host 1 | Inlining vs Preview 25 | -0.91% | -5.18% to +3.55% | 2/4 | -0.65% | -0.96% |
| Host 2 | Inlining vs Preview 25 | +0.13% | -1.24% to +1.53% | 2/4 | +0.18% | +0.13% |
| Combined | Inlining vs Preview 25 | -0.39% | -2.02% to +1.27% | 4/8 | -0.24% | -0.42% |
| Host 1 | Direct traversal vs Preview 25 | +1.30% | -0.80% to +3.45% | 4/4 | -0.89% | +1.72% |
| Host 2 | Direct traversal vs Preview 25 | +1.84% | +0.83% to +2.87% | 4/4 | +1.66% | +1.88% |
| Combined | Direct traversal vs Preview 25 | +1.57% | +0.73% to +2.42% | 8/8 | +0.37% | +1.80% |
| Host 1 | Inlining vs Depth and size | -1.60% | -4.30% to +1.18% | 1/4 | +0.93% | -2.06% |
| Host 2 | Inlining vs Depth and size | -1.64% | -3.57% to +0.32% | 0/4 | -1.30% | -1.70% |
| Combined | Inlining vs Depth and size | -1.62% | -2.77% to -0.46% | 1/8 | -0.19% | -1.88% |
| Host 1 | Direct traversal vs Depth and size | +0.60% | -5.05% to +6.60% | 2/4 | +0.68% | +0.59% |
| Host 2 | Direct traversal vs Depth and size | +0.04% | -1.86% to +1.97% | 1/4 | +0.15% | +0.02% |
| Combined | Direct traversal vs Depth and size | +0.32% | -1.78% to +2.46% | 3/8 | +0.42% | +0.30% |
| Host 1 | Direct traversal vs Inlining | +2.23% | -1.58% to +6.19% | 3/4 | -0.24% | +2.71% |
| Host 2 | Direct traversal vs Inlining | +1.71% | -0.14% to +3.59% | 4/4 | +1.47% | +1.75% |
| Combined | Direct traversal vs Inlining | +1.97% | +0.48% to +3.48% | 7/8 | +0.61% | +2.23% |

## Separate navigation times

A third VM ran 60 pricing rounds and 36 report rounds. Each process navigated once. The table gives medians in milliseconds. A negative change means faster completion. Intervals group each randomized order with its reverse. These times do not enter the score.

| Task | Preview 25 | Depth and size | Inlining | Direct traversal |
| --- | ---: | ---: | ---: | ---: |
| Pricing load | 259.670 | 249.005 | 247.810 | 251.485 |
| Cold pricing call | 9.395 | 9.000 | 9.755 | 9.640 |
| Warmed calls | 53.340 | 45.820 | 45.450 | 45.765 |
| Report load | 132.455 | 136.925 | 130.722 | 135.049 |
| Aggregation | 37.685 | 37.155 | 37.060 | 38.070 |

All 384 page checks matched their expected values.

| Build vs reference | Task | Paired time | Approx. 95% | Faster |
| --- | --- | ---: | ---: | ---: |
| Depth and size vs Preview 25 | Pricing load | -3.51% | -4.61% to -2.41% | 47/60 |
| Depth and size vs Preview 25 | Cold pricing call | -2.06% | -7.16% to +3.33% | 35/60 |
| Depth and size vs Preview 25 | Warmed calls | -17.16% | -20.07% to -14.13% | 55/60 |
| Depth and size vs Preview 25 | Report load | +2.13% | -0.62% to +4.95% | 15/36 |
| Depth and size vs Preview 25 | Aggregation | +0.52% | -3.38% to +4.58% | 19/36 |
| Inlining vs Preview 25 | Pricing load | -3.60% | -5.06% to -2.11% | 43/60 |
| Inlining vs Preview 25 | Cold pricing call | +2.12% | -2.86% to +7.37% | 24/60 |
| Inlining vs Preview 25 | Warmed calls | -18.96% | -21.96% to -15.84% | 58/60 |
| Inlining vs Preview 25 | Report load | -1.18% | -3.32% to +1.00% | 19/36 |
| Inlining vs Preview 25 | Aggregation | +0.04% | -5.17% to +5.53% | 18/36 |
| Direct traversal vs Preview 25 | Pricing load | -2.49% | -3.90% to -1.07% | 38/60 |
| Direct traversal vs Preview 25 | Cold pricing call | +1.26% | -4.11% to +6.94% | 25/60 |
| Direct traversal vs Preview 25 | Warmed calls | -20.23% | -24.38% to -15.86% | 56/60 |
| Direct traversal vs Preview 25 | Report load | +1.26% | -1.70% to +4.31% | 13/36 |
| Direct traversal vs Preview 25 | Aggregation | +0.80% | -3.22% to +4.99% | 18/36 |
| Inlining vs Depth and size | Pricing load | -0.09% | -1.75% to +1.61% | 27/60 |
| Inlining vs Depth and size | Cold pricing call | +4.27% | -2.02% to +10.96% | 25/60 |
| Inlining vs Depth and size | Warmed calls | -2.18% | -6.52% to +2.37% | 36/60 |
| Inlining vs Depth and size | Report load | -3.24% | -6.04% to -0.35% | 23/36 |
| Inlining vs Depth and size | Aggregation | -0.48% | -6.16% to +5.54% | 17/36 |
| Direct traversal vs Depth and size | Pricing load | +1.06% | -0.23% to +2.36% | 20/60 |
| Direct traversal vs Depth and size | Cold pricing call | +3.39% | -2.66% to +9.82% | 29/60 |
| Direct traversal vs Depth and size | Warmed calls | -3.72% | -8.21% to +0.99% | 33/60 |
| Direct traversal vs Depth and size | Report load | -0.85% | -4.67% to +3.13% | 21/36 |
| Direct traversal vs Depth and size | Aggregation | +0.28% | -5.52% to +6.44% | 16/36 |
| Direct traversal vs Inlining | Pricing load | +1.15% | -0.39% to +2.71% | 25/60 |
| Direct traversal vs Inlining | Cold pricing call | -0.84% | -6.95% to +5.67% | 29/60 |
| Direct traversal vs Inlining | Warmed calls | -1.57% | -6.54% to +3.66% | 30/60 |
| Direct traversal vs Inlining | Report load | +2.47% | -1.27% to +6.36% | 14/36 |
| Direct traversal vs Inlining | Aggregation | +0.76% | -4.92% to +6.79% | 15/36 |

## Time by suite

Each cell uses the geometric mean of ten iteration times per session, followed by the geometric mean of eight within-round time ratios. Negative changes mean faster completion. These exploratory comparisons have no adjustment for selecting among 20 suites.

| Suite | Depth and size vs Preview 25 | Inlining vs Preview 25 | Direct traversal vs Preview 25 | Inlining vs Depth and size | Direct traversal vs Depth and size | Direct traversal vs Inlining |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TodoMVC-JavaScript-ES5 | +0.25% | +0.06% | +0.39% | -0.19% | +0.14% | +0.33% |
| TodoMVC-JavaScript-ES6-Webpack-Complex-DOM | -1.18% | -0.48% | -1.20% | +0.70% | -0.02% | -0.72% |
| TodoMVC-WebComponents | -2.64% | -0.80% | -2.19% | +1.90% | +0.47% | -1.41% |
| TodoMVC-React-Complex-DOM | -11.33% | -3.44% | -9.76% | +8.90% | +1.78% | -6.54% |
| TodoMVC-React-Redux | -8.61% | -1.11% | -6.18% | +8.20% | +2.66% | -5.13% |
| TodoMVC-Backbone | +0.04% | -0.08% | -0.90% | -0.12% | -0.94% | -0.82% |
| TodoMVC-Angular-Complex-DOM | +0.70% | +0.62% | -0.55% | -0.08% | -1.24% | -1.17% |
| TodoMVC-Vue | -3.53% | -2.70% | -1.23% | +0.86% | +2.38% | +1.51% |
| TodoMVC-jQuery | +0.94% | +1.41% | +0.59% | +0.47% | -0.34% | -0.81% |
| TodoMVC-Preact-Complex-DOM | +2.01% | +3.02% | +3.08% | +0.99% | +1.05% | +0.05% |
| TodoMVC-Svelte-Complex-DOM | +3.22% | +4.15% | +3.21% | +0.90% | -0.01% | -0.90% |
| TodoMVC-Lit-Complex-DOM | +3.42% | +3.39% | +0.10% | -0.02% | -3.21% | -3.19% |
| NewsSite-Next | +0.03% | +1.68% | +0.77% | +1.65% | +0.74% | -0.90% |
| NewsSite-Nuxt | -0.43% | +0.58% | -2.48% | +1.01% | -2.06% | -3.04% |
| Editor-CodeMirror | -2.21% | -0.23% | -6.52% | +2.02% | -4.41% | -6.30% |
| Editor-TipTap | +0.78% | +1.58% | +0.61% | +0.80% | -0.17% | -0.95% |
| Charts-observable-plot | +0.98% | +0.23% | -1.76% | -0.75% | -2.71% | -1.98% |
| Charts-chartjs | -1.46% | +0.01% | -1.58% | +1.50% | -0.12% | -1.59% |
| React-Stockcharts-SVG | -3.45% | -0.71% | -4.77% | +2.84% | -1.37% | -4.09% |
| Perf-Dashboard | +0.04% | +0.51% | +1.37% | +0.47% | +1.33% | +0.86% |

## Input checks

On each scoring host, all four builds produced identical fragment JSON and JPEG captures. All 59 geometry observations matched. The three mixed-image frames matched within each host, including 508 rectangles and hit targets. JPEG compression may conceal small pixel differences.

[Session CSV](linux-confirm25.csv) · [Page timings](linux-confirm25-pages.csv) · [Suite timings](linux-confirm25-suites.csv)

- [Preview 25](https://github.com/sanderlingbrowser/sanderling/tree/v0.1.0-preview.25) used SHA-256 `2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79`.
- [Depth and size](https://github.com/sanderlingbrowser/sanderling/tree/1eb38e59ca34a7b86825eaf6f80773492eac2180) used SHA-256 `127f18ca57c7c64d22a6b8e5bfa1492462fd96fde6e67f22fabd758589e7a62b`.
- [Inlining](https://github.com/sanderlingbrowser/sanderling/tree/4ccb13ad40c4c2ed16f8ba26089b798c4a0cbdf0) used SHA-256 `bf6163628a58b7224c827adacc54a3b521080e7b7f38fd86ade361ace2472326`.
- [Direct traversal](https://github.com/sanderlingbrowser/sanderling/tree/bcb27c15adc7790ab41f73fdeae8f90d94e0e165) used SHA-256 `e720c8412f6ebe9915b89c68dcaa8dcdca80706b40e3f6ec49b7aabb2448e455`.
