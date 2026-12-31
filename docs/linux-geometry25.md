# Fragment origins and geometry walks on Linux against Preview 25

**Direct traversal beat Preview 25 in all eight rounds.** The average gain was 3.07%, with a 95% interval of +1.60% to +4.56%. Against the scheduling control it gained 1.09% on the first VM and 1.24% on the second. The combined interval of −0.28% to +2.63% still includes a small loss. Compact origins on their own won three of eight against scheduling. Neither patch showed a clear incremental change in pricing or report times.

Direct traversal took 2.38% less time on NewsSite-Next and 2.23% less on NewsSite-Nuxt than the scheduling build. The suite comparisons are exploratory. A [separate confirmation run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52927465917) reverses the round order and includes the PR’s inlining work on the same release base.

## Why change the geometry walk

A [separate diagnostic build](https://github.com/sanderlingbrowser/sanderling/actions/runs/52920298405) recorded 3,627 full traversals of the fragment tree. They visited 12,328,859 fragments and took 213.56 ms in total. Of the 2,767 traversals triggered by transformed border-box queries, 2,717 supplied only the initiating query. Across all query types, 194.24 ms went into walks with no subsequent read before a stacking rebuild, invalidation or teardown. Ten walks were still open in the last samples. The diagnostic includes page preparation, adds timing and counting overhead, and can miss the final partial batch. It supplies no score.

[Chromium’s fragment links](https://github.com/chromium/chromium/blob/main/third_party/blink/renderer/core/layout/physical_fragment_link.h) describe placement using offsets. Sanderling’s layout queries likewise consume only the parent’s translation. The [first trial](https://github.com/sanderlingbrowser/sanderling/commit/e1ab1da2677df94ca589c177f08db004f6577163) saves the two origin coordinates and omits the unused width and height. The [second](https://github.com/sanderlingbrowser/sanderling/commit/bcb27c15adc7790ab41f73fdeae8f90d94e0e165) also replaces the general search with a direct walk. It reads positions only for fragments with children and enters each layout root once. Both trials traverse the entire tree when the original calculation would run. The browser still handles scrolling, transforms and hit testing in the existing paths.

Both [builds](https://github.com/sanderlingbrowser/sanderling/actions/runs/52920664573) passed 41 enabled Rust tests, with two ignored per build. The [additional fixture](https://github.com/sanderlingbrowser/sanderling/blob/aba415e22bbff5841402d5bf607085f05d228df5/tests/geometry-mutations.js) records bounding boxes, individual client rectangles, offsets and scroll properties across dynamic restyling, reparenting and 18 rounds of same-frame changes.

## Scores

The [GitHub run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52923700458) compared four builds with the same filter lists and extensions as the [published browser](https://github.com/sanderlingbrowser/sanderling/releases/tag/v0.1.0-preview.25). Each session used a fresh process and profile in a visible 1280 × 900 CSS pixel window with Mesa software graphics at scale 1.

Host 1 ran rounds 1–4 of [Speedometer 3.1](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a). Host 2 ran rounds 5–8. Each host ran each build once in each position. Reconstructing all 32 scores from 18,560 actions matched the reported results.

| Round | Order | R · Preview 25 | J · Depth and size | P · Origins | F · Direct traversal |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | RJFP | 6.93722 | 7.15134 | 6.74790 | 7.05945 |
| 2 | JPRF | 6.55450 | 6.58885 | 6.55313 | 6.73959 |
| 3 | PFJR | 6.78258 | 7.07380 | 7.02713 | 7.09346 |
| 4 | FRPJ | 6.75618 | 6.69269 | 6.73931 | 6.90228 |
| Host 1 median |  | 6.76938 | 6.88324 | 6.74360 | 6.98086 |
| 5 | RFJP | 7.63958 | 7.95422 | 8.50011 | 8.11971 |
| 6 | FPRJ | 8.79041 | 8.62418 | 8.56957 | 8.86111 |
| 7 | PJFR | 8.31918 | 8.38256 | 8.95374 | 8.49904 |
| 8 | JRPF | 8.11057 | 8.54335 | 8.39807 | 8.44026 |
| Host 2 median |  | 8.21487 | 8.46295 | 8.53484 | 8.46965 |

## Paired score changes

Each comparison uses scores from the same round on the same host. The combined estimate takes the geometric mean of all eight ratios, giving each host equal weight. Approximate 95% intervals use the t distribution on log ratios and describe variation across these rounds. Two hosts give limited information about performance on other machines.

The score uses all ten iterations. The last two columns show changes for the indicated subsets.

| Host | Comparison | Paired score | Approx. 95% | Wins | First two iterations | Last eight |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Host 1 | Depth and size vs Preview 25 | +1.72% | -2.00% to +5.58% | 3/4 | -0.02% | +2.05% |
| Host 2 | Depth and size vs Preview 25 | +2.04% | -3.06% to +7.41% | 3/4 | +1.43% | +2.15% |
| Combined | Depth and size vs Preview 25 | +1.88% | -0.32% to +4.13% | 6/8 | +0.70% | +2.10% |
| Host 1 | Origins vs Preview 25 | +0.13% | -3.92% to +4.35% | 1/4 | -0.77% | +0.30% |
| Host 2 | Origins vs Preview 25 | +4.86% | -4.20% to +14.77% | 3/4 | +3.12% | +5.18% |
| Combined | Origins vs Preview 25 | +2.46% | -1.54% to +6.63% | 4/8 | +1.16% | +2.71% |
| Host 1 | Direct traversal vs Preview 25 | +2.83% | +0.87% to +4.82% | 4/4 | +0.62% | +3.25% |
| Host 2 | Direct traversal vs Preview 25 | +3.31% | -0.40% to +7.16% | 4/4 | +1.00% | +3.75% |
| Combined | Direct traversal vs Preview 25 | +3.07% | +1.60% to +4.56% | 8/8 | +0.81% | +3.50% |
| Host 1 | Origins vs Depth and size | -1.57% | -5.98% to +3.06% | 1/4 | -0.75% | -1.71% |
| Host 2 | Origins vs Depth and size | +2.76% | -4.37% to +10.42% | 2/4 | +1.67% | +2.97% |
| Combined | Origins vs Depth and size | +0.57% | -2.89% to +4.16% | 3/8 | +0.45% | +0.60% |
| Host 1 | Direct traversal vs Depth and size | +1.09% | -2.04% to +4.31% | 3/4 | +0.64% | +1.18% |
| Host 2 | Direct traversal vs Depth and size | +1.24% | -1.49% to +4.05% | 3/4 | -0.43% | +1.56% |
| Combined | Direct traversal vs Depth and size | +1.16% | -0.28% to +2.63% | 6/8 | +0.10% | +1.37% |
| Host 1 | Direct traversal vs Origins | +2.70% | +0.32% to +5.13% | 4/4 | +1.40% | +2.94% |
| Host 2 | Direct traversal vs Origins | -1.47% | -7.72% to +5.19% | 2/4 | -2.06% | -1.36% |
| Combined | Direct traversal vs Origins | +0.59% | -2.41% to +3.68% | 6/8 | -0.34% | +0.77% |

## Separate navigation times

A third VM ran 60 pricing rounds and 36 report rounds. Each process navigated once. The table gives medians in milliseconds. A negative change means faster completion. Intervals group each randomized order with its reverse. These times do not enter the score.

| Task | Preview 25 | Depth and size | Origins | Direct traversal |
| --- | ---: | ---: | ---: | ---: |
| Pricing load | 174.252 | 168.886 | 168.736 | 169.914 |
| Cold pricing call | 5.930 | 6.015 | 5.950 | 5.925 |
| Warmed calls | 35.740 | 31.225 | 31.270 | 31.290 |
| Report load | 93.823 | 91.597 | 92.520 | 93.272 |
| Aggregation | 23.560 | 23.840 | 24.475 | 23.980 |

All 384 page checks matched their expected values.

| Build vs reference | Task | Paired time | Approx. 95% | Faster |
| --- | --- | ---: | ---: | ---: |
| Depth and size vs Preview 25 | Pricing load | -1.68% | -4.04% to +0.75% | 36/60 |
| Depth and size vs Preview 25 | Cold pricing call | +2.98% | -2.72% to +9.01% | 29/60 |
| Depth and size vs Preview 25 | Warmed calls | -12.12% | -15.35% to -8.76% | 49/60 |
| Depth and size vs Preview 25 | Report load | -1.77% | -5.00% to +1.58% | 24/36 |
| Depth and size vs Preview 25 | Aggregation | +2.35% | -2.27% to +7.19% | 18/36 |
| Origins vs Preview 25 | Pricing load | -1.44% | -3.41% to +0.56% | 38/60 |
| Origins vs Preview 25 | Cold pricing call | +1.96% | -3.01% to +7.19% | 27/60 |
| Origins vs Preview 25 | Warmed calls | -12.52% | -15.30% to -9.65% | 52/60 |
| Origins vs Preview 25 | Report load | +0.30% | -3.20% to +3.93% | 16/36 |
| Origins vs Preview 25 | Aggregation | +4.94% | -0.27% to +10.43% | 14/36 |
| Direct traversal vs Preview 25 | Pricing load | -1.08% | -3.34% to +1.23% | 36/60 |
| Direct traversal vs Preview 25 | Cold pricing call | +2.49% | -1.81% to +6.98% | 28/60 |
| Direct traversal vs Preview 25 | Warmed calls | -12.11% | -14.93% to -9.19% | 50/60 |
| Direct traversal vs Preview 25 | Report load | -1.59% | -4.90% to +1.84% | 21/36 |
| Direct traversal vs Preview 25 | Aggregation | +2.65% | -0.82% to +6.25% | 15/36 |
| Origins vs Depth and size | Pricing load | +0.24% | -2.44% to +2.98% | 28/60 |
| Origins vs Depth and size | Cold pricing call | -0.99% | -7.32% to +5.78% | 29/60 |
| Origins vs Depth and size | Warmed calls | -0.46% | -3.97% to +3.18% | 29/60 |
| Origins vs Depth and size | Report load | +2.11% | -2.00% to +6.39% | 20/36 |
| Origins vs Depth and size | Aggregation | +2.53% | -3.07% to +8.46% | 15/36 |
| Direct traversal vs Depth and size | Pricing load | +0.61% | -1.97% to +3.25% | 26/60 |
| Direct traversal vs Depth and size | Cold pricing call | -0.48% | -6.05% to +5.43% | 25/60 |
| Direct traversal vs Depth and size | Warmed calls | +0.01% | -3.09% to +3.21% | 31/60 |
| Direct traversal vs Depth and size | Report load | +0.18% | -3.39% to +3.88% | 19/36 |
| Direct traversal vs Depth and size | Aggregation | +0.29% | -5.09% to +5.99% | 14/36 |
| Direct traversal vs Origins | Pricing load | +0.37% | -1.97% to +2.76% | 25/60 |
| Direct traversal vs Origins | Cold pricing call | +0.52% | -4.51% to +5.81% | 27/60 |
| Direct traversal vs Origins | Warmed calls | +0.47% | -3.18% to +4.26% | 28/60 |
| Direct traversal vs Origins | Report load | -1.89% | -4.55% to +0.85% | 21/36 |
| Direct traversal vs Origins | Aggregation | -2.19% | -7.46% to +3.39% | 20/36 |

## Time by suite

Each cell uses the geometric mean of ten iteration times per session, followed by the geometric mean of eight within-round time ratios. Negative changes mean faster completion. These exploratory comparisons have no adjustment for selecting among 20 suites.

| Suite | Depth and size vs Preview 25 | Origins vs Preview 25 | Direct traversal vs Preview 25 | Origins vs Depth and size | Direct traversal vs Depth and size | Direct traversal vs Origins |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TodoMVC-JavaScript-ES5 | -0.56% | +0.11% | +0.12% | +0.67% | +0.68% | +0.01% |
| TodoMVC-JavaScript-ES6-Webpack-Complex-DOM | -1.11% | -1.18% | +0.37% | -0.07% | +1.50% | +1.57% |
| TodoMVC-WebComponents | -2.41% | -3.79% | -4.31% | -1.42% | -1.95% | -0.54% |
| TodoMVC-React-Complex-DOM | -8.74% | -6.84% | -8.91% | +2.08% | -0.19% | -2.22% |
| TodoMVC-React-Redux | -8.47% | -9.91% | -11.90% | -1.57% | -3.75% | -2.22% |
| TodoMVC-Backbone | -1.18% | +0.58% | -0.41% | +1.78% | +0.78% | -0.99% |
| TodoMVC-Angular-Complex-DOM | -2.17% | -0.42% | -2.23% | +1.79% | -0.06% | -1.82% |
| TodoMVC-Vue | +1.08% | +1.24% | -0.26% | +0.16% | -1.33% | -1.48% |
| TodoMVC-jQuery | +2.04% | +1.81% | +3.80% | -0.22% | +1.73% | +1.96% |
| TodoMVC-Preact-Complex-DOM | +3.98% | -0.96% | -2.84% | -4.75% | -6.56% | -1.90% |
| TodoMVC-Svelte-Complex-DOM | -4.87% | -7.66% | -1.60% | -2.94% | +3.43% | +6.56% |
| TodoMVC-Lit-Complex-DOM | -4.27% | -1.76% | -2.36% | +2.62% | +1.99% | -0.61% |
| NewsSite-Next | -0.12% | -1.10% | -2.49% | -0.98% | -2.38% | -1.41% |
| NewsSite-Nuxt | -3.35% | -3.76% | -5.51% | -0.43% | -2.23% | -1.81% |
| Editor-CodeMirror | -1.07% | -5.62% | -6.33% | -4.60% | -5.32% | -0.75% |
| Editor-TipTap | +2.71% | +3.98% | +1.37% | +1.24% | -1.31% | -2.51% |
| Charts-observable-plot | +0.41% | +2.37% | +0.43% | +1.95% | +0.02% | -1.89% |
| Charts-chartjs | -2.50% | -3.20% | -5.64% | -0.72% | -3.23% | -2.52% |
| React-Stockcharts-SVG | -3.12% | -7.58% | -5.22% | -4.60% | -2.17% | +2.55% |
| Perf-Dashboard | -1.55% | -2.61% | -2.54% | -1.08% | -1.01% | +0.07% |

## Input checks

On each scoring host, all four builds produced identical fragment JSON and JPEG captures. All 59 geometry observations matched. The three mixed-image frames matched within each host, including 508 rectangles and hit targets. JPEG compression may conceal small pixel differences.

[Session CSV](linux-geometry25.csv) · [Page timings](linux-geometry25-pages.csv) · [Suite timings](linux-geometry25-suites.csv)

- [Preview 25](https://github.com/sanderlingbrowser/sanderling/tree/v0.1.0-preview.25) used SHA-256 `2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79`.
- [Depth and size](https://github.com/sanderlingbrowser/sanderling/tree/1eb38e59ca34a7b86825eaf6f80773492eac2180) used SHA-256 `127f18ca57c7c64d22a6b8e5bfa1492462fd96fde6e67f22fabd758589e7a62b`.
- [Origins](https://github.com/sanderlingbrowser/sanderling/tree/e1ab1da2677df94ca589c177f08db004f6577163) used SHA-256 `82c34f016ca086844498b3e53fb2fd9aa657a18b20a5893fce33ee20abd5f173`.
- [Direct traversal](https://github.com/sanderlingbrowser/sanderling/tree/bcb27c15adc7790ab41f73fdeae8f90d94e0e165) used SHA-256 `e720c8412f6ebe9915b89c68dcaa8dcdca80706b40e3f6ec49b7aabb2448e455`.
