# Array slice and splice on Linux against Preview 25

**Keep the original copy paths.** The slice change gained 0.02% over the scheduling control, and extending it to splice gained 0.45% over the same control. Both intervals include a loss of about 2%. Neither variant produced a clear gain in the separate pricing or report checks.

## What was copied

The [unscored trace](https://github.com/sanderlingbrowser/sanderling/actions/runs/52919055459) recorded 101,997 entries into array `slice` and 43,530 into the short path for `splice`. Of 82,828 slices that reached the dense copy, 61,100 requested one to four values. The trace counted entries from 453 sites, including helper calls and slice lengths, in 2,154 complete batches of 16,384. It includes page setup and drops each thread’s final partial batch. Entry counts measure frequency, and say little about the time a call takes.

The [slice experiment](https://github.com/sanderlingbrowser/sanderling/commit/ab2b69e1b9d2c16f84b4316c6bf6f4d077cee6a1) borrows the idea of a checked contiguous copy from [V8](https://github.com/v8/v8/blob/main/src/builtins/array-slice.tq) and [SpiderMonkey](https://github.com/mozilla-firefox/firefox/blob/main/js/src/builtin/Array.cpp). It uses J8’s existing write barriers to copy into a new leaf when the input fits in one contiguous run of up to 128 values. The result owns its storage. Longer and split ranges keep the vector copy. The [second patch](https://github.com/sanderlingbrowser/sanderling/commit/a4f638565d32a76205f3c1f80404454c05b3cfaf) copies removed items the same way before mutating the array. Both keep the original species, conversion, work-budget and termination checks. Neither uses foreign code or adds dependencies.

The [build jobs](https://github.com/sanderlingbrowser/sanderling/actions/runs/52919251303) ran 41 enabled Rust tests with two ignored per build. The [array cases](https://github.com/sanderlingbrowser/sanderling/blob/837ecd38624533cd5e40fd70ee6865841d9854be/tests/j8-array-slices.js) include sparse arrays, proxies, reentrant coercion, throwing result constructors, leaf boundaries, repeated splices and independent writes.

## Scores

The [GitHub run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52921605757) compared four builds with the same filter lists and extensions as the [published browser](https://github.com/sanderlingbrowser/sanderling/releases/tag/v0.1.0-preview.25). Each session used a fresh process and profile in a visible 1280 × 900 CSS pixel window with Mesa software graphics at scale 1.

Host 1 ran rounds 1–4 of [Speedometer 3.1](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a). Host 2 ran rounds 5–8. Each host ran each build once in each position. Reconstructing all 32 scores from 18,560 actions matched the reported results.

| Round | Order | R · Preview 25 | J · Depth and size | P · Slice | F · Slice and splice |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | RJFP | 7.77997 | 7.94759 | 8.17058 | 8.04981 |
| 2 | JPRF | 7.70536 | 8.26383 | 8.07271 | 7.95693 |
| 3 | PFJR | 7.97203 | 7.96292 | 7.92709 | 8.08821 |
| 4 | FRPJ | 7.93070 | 7.99930 | 8.07002 | 8.06379 |
| Host 1 median |  | 7.85534 | 7.98111 | 8.07137 | 8.05680 |
| 5 | RFJP | 7.91737 | 7.89221 | 7.90752 | 8.38846 |
| 6 | FPRJ | 8.24118 | 8.15880 | 8.43672 | 8.24092 |
| 7 | PJFR | 8.40316 | 8.44184 | 8.09127 | 8.31472 |
| 8 | JRPF | 8.46081 | 8.52740 | 8.52642 | 8.37006 |
| Host 2 median |  | 8.32217 | 8.30032 | 8.26400 | 8.34239 |

## Paired score changes

Each comparison uses scores from the same round on the same host. The combined estimate takes the geometric mean of all eight ratios, giving each host equal weight. Approximate 95% intervals use the t distribution on log ratios and describe variation across these rounds. Two hosts give limited information about performance on other machines.

The score uses all ten iterations. The last two columns show changes for the indicated subsets.

| Host | Comparison | Paired score | Approx. 95% | Wins | First two iterations | Last eight |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Host 1 | Depth and size vs Preview 25 | +2.50% | -2.52% to +7.78% | 3/4 | +1.42% | +2.70% |
| Host 2 | Depth and size vs Preview 25 | -0.02% | -1.29% to +1.27% | 2/4 | +0.27% | -0.07% |
| Combined | Depth and size vs Preview 25 | +1.23% | -0.87% to +3.38% | 5/8 | +0.85% | +1.30% |
| Host 1 | Slice vs Preview 25 | +2.72% | -1.44% to +7.05% | 3/4 | +2.72% | +2.72% |
| Host 2 | Slice vs Preview 25 | -0.20% | -4.24% to +4.02% | 2/4 | -2.16% | +0.18% |
| Combined | Slice vs Preview 25 | +1.25% | -1.14% to +3.70% | 5/8 | +0.25% | +1.44% |
| Host 1 | Slice and splice vs Preview 25 | +2.46% | +0.81% to +4.14% | 4/4 | +1.50% | +2.64% |
| Host 2 | Slice and splice vs Preview 25 | +0.91% | -4.23% to +6.33% | 1/4 | +0.25% | +1.05% |
| Combined | Slice and splice vs Preview 25 | +1.69% | -0.33% to +3.74% | 5/8 | +0.87% | +1.84% |
| Host 1 | Slice vs Depth and size | +0.21% | -3.16% to +3.71% | 2/4 | +1.28% | +0.02% |
| Host 2 | Slice vs Depth and size | -0.18% | -5.01% to +4.90% | 2/4 | -2.43% | +0.26% |
| Combined | Slice vs Depth and size | +0.02% | -2.04% to +2.12% | 4/8 | -0.59% | +0.14% |
| Host 1 | Slice and splice vs Depth and size | -0.04% | -3.96% to +4.05% | 3/4 | +0.08% | -0.06% |
| Host 2 | Slice and splice vs Depth and size | +0.93% | -4.80% to +7.01% | 2/4 | -0.03% | +1.13% |
| Combined | Slice and splice vs Depth and size | +0.45% | -2.01% to +2.97% | 5/8 | +0.03% | +0.53% |
| Host 1 | Slice and splice vs Slice | -0.25% | -2.83% to +2.39% | 1/4 | -1.18% | -0.08% |
| Host 2 | Slice and splice vs Slice | +1.11% | -5.01% to +7.64% | 2/4 | +2.46% | +0.87% |
| Combined | Slice and splice vs Slice | +0.43% | -1.96% to +2.88% | 3/8 | +0.62% | +0.39% |

## Separate navigation times

A third VM ran 60 pricing rounds and 36 report rounds. Each process navigated once. The table gives medians in milliseconds. A negative change means faster completion. Intervals group each randomized order with its reverse. These times do not enter the score.

| Task | Preview 25 | Depth and size | Slice | Slice and splice |
| --- | ---: | ---: | ---: | ---: |
| Pricing load | 145.503 | 140.807 | 143.225 | 142.474 |
| Cold pricing call | 4.735 | 4.815 | 4.770 | 4.795 |
| Warmed calls | 28.510 | 25.065 | 25.180 | 25.130 |
| Report load | 78.869 | 79.143 | 77.189 | 80.006 |
| Aggregation | 19.980 | 20.615 | 20.475 | 20.915 |

All 384 page checks matched their expected values.

| Build vs reference | Task | Paired time | Approx. 95% | Faster |
| --- | --- | ---: | ---: | ---: |
| Depth and size vs Preview 25 | Pricing load | -2.67% | -4.93% to -0.36% | 39/60 |
| Depth and size vs Preview 25 | Cold pricing call | +2.12% | -3.32% to +7.87% | 25/60 |
| Depth and size vs Preview 25 | Warmed calls | -11.59% | -12.98% to -10.18% | 58/60 |
| Depth and size vs Preview 25 | Report load | -0.12% | -3.36% to +3.22% | 18/36 |
| Depth and size vs Preview 25 | Aggregation | +3.18% | -0.90% to +7.43% | 14/36 |
| Slice vs Preview 25 | Pricing load | -1.61% | -3.85% to +0.68% | 34/60 |
| Slice vs Preview 25 | Cold pricing call | +4.28% | -1.70% to +10.61% | 23/60 |
| Slice vs Preview 25 | Warmed calls | -11.19% | -12.83% to -9.52% | 56/60 |
| Slice vs Preview 25 | Report load | -1.00% | -4.10% to +2.19% | 18/36 |
| Slice vs Preview 25 | Aggregation | +2.54% | -0.33% to +5.49% | 12/36 |
| Slice and splice vs Preview 25 | Pricing load | -2.10% | -4.18% to +0.02% | 31/60 |
| Slice and splice vs Preview 25 | Cold pricing call | +3.42% | -1.30% to +8.36% | 23/60 |
| Slice and splice vs Preview 25 | Warmed calls | -11.11% | -12.76% to -9.42% | 59/60 |
| Slice and splice vs Preview 25 | Report load | +1.26% | -3.08% to +5.80% | 15/36 |
| Slice and splice vs Preview 25 | Aggregation | +6.27% | +1.87% to +10.86% | 12/36 |
| Slice vs Depth and size | Pricing load | +1.09% | -0.96% to +3.18% | 24/60 |
| Slice vs Depth and size | Cold pricing call | +2.11% | -4.05% to +8.67% | 30/60 |
| Slice vs Depth and size | Warmed calls | +0.46% | -0.76% to +1.69% | 23/60 |
| Slice vs Depth and size | Report load | -0.88% | -3.33% to +1.63% | 20/36 |
| Slice vs Depth and size | Aggregation | -0.63% | -4.36% to +3.26% | 19/36 |
| Slice and splice vs Depth and size | Pricing load | +0.58% | -1.37% to +2.58% | 26/60 |
| Slice and splice vs Depth and size | Cold pricing call | +1.27% | -4.10% to +6.95% | 27/60 |
| Slice and splice vs Depth and size | Warmed calls | +0.55% | -0.38% to +1.48% | 32/60 |
| Slice and splice vs Depth and size | Report load | +1.39% | -1.99% to +4.89% | 14/36 |
| Slice and splice vs Depth and size | Aggregation | +2.99% | -0.78% to +6.91% | 17/36 |
| Slice and splice vs Slice | Pricing load | -0.50% | -2.55% to +1.59% | 32/60 |
| Slice and splice vs Slice | Cold pricing call | -0.82% | -5.95% to +4.59% | 32/60 |
| Slice and splice vs Slice | Warmed calls | +0.09% | -1.06% to +1.25% | 32/60 |
| Slice and splice vs Slice | Report load | +2.29% | -1.30% to +6.01% | 13/36 |
| Slice and splice vs Slice | Aggregation | +3.64% | +0.61% to +6.77% | 18/36 |

## Time by suite

Each cell uses the geometric mean of ten iteration times per session, followed by the geometric mean of eight within-round time ratios. Negative changes mean faster completion. These exploratory comparisons have no adjustment for selecting among 20 suites.

| Suite | Depth and size vs Preview 25 | Slice vs Preview 25 | Slice and splice vs Preview 25 | Slice vs Depth and size | Slice and splice vs Depth and size | Slice and splice vs Slice |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TodoMVC-JavaScript-ES5 | +1.21% | -0.71% | -1.19% | -1.90% | -2.37% | -0.48% |
| TodoMVC-JavaScript-ES6-Webpack-Complex-DOM | +0.59% | +2.75% | -0.03% | +2.14% | -0.62% | -2.71% |
| TodoMVC-WebComponents | -0.19% | +0.58% | -0.27% | +0.77% | -0.07% | -0.84% |
| TodoMVC-React-Complex-DOM | -9.50% | -10.17% | -8.91% | -0.74% | +0.65% | +1.40% |
| TodoMVC-React-Redux | -11.40% | -11.04% | -11.00% | +0.41% | +0.45% | +0.04% |
| TodoMVC-Backbone | -1.93% | -1.32% | +0.09% | +0.62% | +2.07% | +1.43% |
| TodoMVC-Angular-Complex-DOM | -0.28% | +1.17% | -1.26% | +1.45% | -0.99% | -2.40% |
| TodoMVC-Vue | +3.85% | -0.62% | +0.50% | -4.30% | -3.23% | +1.12% |
| TodoMVC-jQuery | +0.90% | +0.74% | +0.25% | -0.17% | -0.65% | -0.49% |
| TodoMVC-Preact-Complex-DOM | +1.46% | -0.44% | +2.01% | -1.87% | +0.54% | +2.46% |
| TodoMVC-Svelte-Complex-DOM | +2.04% | +1.57% | +4.79% | -0.46% | +2.70% | +3.17% |
| TodoMVC-Lit-Complex-DOM | +0.28% | +1.63% | -1.26% | +1.35% | -1.53% | -2.84% |
| NewsSite-Next | -0.18% | -0.28% | +0.07% | -0.10% | +0.25% | +0.35% |
| NewsSite-Nuxt | -4.06% | -3.32% | -3.97% | +0.77% | +0.09% | -0.68% |
| Editor-CodeMirror | +1.09% | -0.68% | -3.58% | -1.74% | -4.62% | -2.92% |
| Editor-TipTap | -0.74% | -1.30% | -2.20% | -0.57% | -1.47% | -0.91% |
| Charts-observable-plot | +0.97% | +0.12% | -1.09% | -0.84% | -2.04% | -1.21% |
| Charts-chartjs | -4.26% | -2.36% | -3.66% | +1.98% | +0.63% | -1.33% |
| React-Stockcharts-SVG | -3.26% | -0.04% | -2.40% | +3.33% | +0.89% | -2.36% |
| Perf-Dashboard | +0.99% | +1.27% | +1.99% | +0.28% | +0.99% | +0.71% |

## Input checks

On each scoring host, all four builds produced identical fragment JSON and JPEG captures. The three mixed-image frames matched within each host, including 508 rectangles and hit targets. JPEG compression may conceal small pixel differences.

[Session CSV](linux-arrays25.csv) · [Page timings](linux-arrays25-pages.csv) · [Suite timings](linux-arrays25-suites.csv)

- [Preview 25](https://github.com/sanderlingbrowser/sanderling/tree/v0.1.0-preview.25) used SHA-256 `2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79`.
- [Depth and size](https://github.com/sanderlingbrowser/sanderling/tree/1eb38e59ca34a7b86825eaf6f80773492eac2180) used SHA-256 `127f18ca57c7c64d22a6b8e5bfa1492462fd96fde6e67f22fabd758589e7a62b`.
- [Slice](https://github.com/sanderlingbrowser/sanderling/tree/ab2b69e1b9d2c16f84b4316c6bf6f4d077cee6a1) used SHA-256 `861bdd81162f98c6b5ee0689b8f336f727e7fcc484b6efc0df341bd7dbadccc5`.
- [Slice and splice](https://github.com/sanderlingbrowser/sanderling/tree/a4f638565d32a76205f3c1f80404454c05b3cfaf) used SHA-256 `7edfd63eef280736361d1b638a4d3f3b90790118d1a845fb4421c55dca252a2b`.
