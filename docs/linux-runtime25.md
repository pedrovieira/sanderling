# Small allocations and guarded Object.is on Linux against Preview 25

**Keep the scheduling control.** Direct page lookup gained 0.04% over scheduling, winning three of eight rounds. The `Object.is` build beat the release by 1.73% and scheduling by 0.83%. Its incremental gain was 1.67% on one VM and approximately zero on the other. Its four wins in eight rounds and interval of −0.90% to +2.60% leave that gain uncertain.

The `Object.is` build cut pricing load time by 3.98% and warmed calls by 14.75% against the release. Each of the five page-time intervals against scheduling includes zero. The direct page index added 2.01% to the report load time against scheduling, also with an interval that includes zero.

## What the profiles showed

A [separate sampling run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52920077284) used a symbol-bearing build. The executable code section matched the scored scheduling build byte for byte. The Linux profiler recorded one user CPU sample per roughly 1 ms in the page process during 580 actions. Of 28,506 script-thread samples inside the measurement windows, 818 landed in the allocator’s allocation entry point. The compiler threads contributed another 782 of their 21,035 samples there. These threads can run concurrently, so their times cannot be added to predict a score improvement.

The [direct page index](https://github.com/sanderlingbrowser/sanderling/commit/a24ee80c3b63526f73dd5f914d7d64aa52493330) follows [mimalloc’s small allocation design](https://github.com/microsoft/mimalloc/blob/v2.1.7/src/page-queue.c#L165). A thread heap can find the current page directly from the padded byte count up to 1,024 bytes. The extra 129 pointers cost 1,032 bytes per heap on x64. List changes update the corresponding slots before any removed page can be recycled. The trial keeps the existing size classes, checks on freed blocks, cross-thread handling and collection policy.

The [builtin trace](https://github.com/sanderlingbrowser/sanderling/actions/runs/52919055459) recorded 3,401,720 entries into `Object.is` in complete batches, including setup. [V8](https://github.com/v8/v8/blob/main/src/compiler/js-call-reducer.cc#L3236) and [JavaScriptCore](https://github.com/WebKit/WebKit/blob/main/Source/JavaScriptCore/dfg/DFGByteCodeParser.cpp#L4208) both recognize this builtin and emit a SameValue operation. The [J8 trial](https://github.com/sanderlingbrowser/sanderling/commit/1b27708f3c58c99bbe98f3e857be86f6c587cfd8) guards the actual function, compares identical words directly and checks for unequal numbers and identity-only values. Ambiguous comparisons such as strings, BigInts and NaNs with different payloads use the existing SameValue implementation. The helper table size also enters the disk cache version check. This build uses the original allocator.

The [JavaScript fixture](https://github.com/sanderlingbrowser/sanderling/blob/a5107ab5770f9eec53ba230e7f0edd4a403da16b/tests/j8-same-value.js) exercises direct and indirect calls, signed zero, NaN, BigInts, proxies, changed call targets, extra argument side effects and a throwing getter.

Both [builds](https://github.com/sanderlingbrowser/sanderling/actions/runs/52922876036) passed 41 enabled Rust engine tests with two ignored per build. All four browsers passed the [independent SameValue check](https://github.com/sanderlingbrowser/sanderling/actions/runs/52926360646). The new heap passed all 15 allocator tests. In a separate [comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/52926690141), a 300-second per-suite timeout stopped one stress test on both the original and direct heaps. [Removing that cap](https://github.com/sanderlingbrowser/sanderling/actions/runs/52927501381) allowed every test to finish on each build. The long test took 564 s on the original heap and 637 s on the direct heap on different VMs.

## Scores

The [GitHub run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52926600438) compared four builds with the same filter lists and extensions as the [published browser](https://github.com/sanderlingbrowser/sanderling/releases/tag/v0.1.0-preview.25). Each session used a fresh process and profile in a visible 1280 × 900 CSS pixel window with Mesa software graphics at scale 1.

Host 1 ran rounds 1–4 of [Speedometer 3.1](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a). Host 2 ran rounds 5–8. Each host ran each build once in each position. Reconstructing all 32 scores from 18,560 actions matched the reported results.

| Round | Order | R · Preview 25 | J · Depth and size | P · Direct pages | F · Object.is |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | RJFP | 6.62069 | 6.50903 | 6.48692 | 6.82318 |
| 2 | JPRF | 6.70192 | 6.59942 | 6.78592 | 6.76725 |
| 3 | PFJR | 6.69640 | 6.64040 | 6.69354 | 6.67030 |
| 4 | FRPJ | 6.60146 | 6.76613 | 6.67011 | 6.69627 |
| Host 1 median |  | 6.65854 | 6.61991 | 6.68183 | 6.73176 |
| 5 | RFJP | 5.41222 | 5.56218 | 5.47154 | 5.49447 |
| 6 | FPRJ | 5.37875 | 5.53572 | 5.50099 | 5.53232 |
| 7 | PJFR | 5.40251 | 5.43706 | 5.48485 | 5.54572 |
| 8 | JRPF | 5.38340 | 5.51960 | 5.51327 | 5.48119 |
| Host 2 median |  | 5.39295 | 5.52766 | 5.49292 | 5.51340 |

## Paired score changes

Each comparison uses scores from the same round on the same host. The combined estimate takes the geometric mean of all eight ratios, giving each host equal weight. Approximate 95% intervals use the t distribution on log ratios and describe variation across these rounds. Two hosts give limited information about performance on other machines.

The score uses all ten iterations. The last two columns show changes for the indicated subsets.

| Host | Comparison | Paired score | Approx. 95% | Wins | First two iterations | Last eight |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Host 1 | Depth and size vs Preview 25 | -0.40% | -3.44% to +2.73% | 1/4 | +0.51% | -0.57% |
| Host 2 | Depth and size vs Preview 25 | +2.21% | +0.53% to +3.92% | 4/4 | +1.07% | +2.43% |
| Combined | Depth and size vs Preview 25 | +0.89% | -0.78% to +2.60% | 5/8 | +0.79% | +0.91% |
| Host 1 | Direct pages vs Preview 25 | +0.05% | -2.32% to +2.47% | 2/4 | +1.18% | -0.16% |
| Host 2 | Direct pages vs Preview 25 | +1.82% | +0.84% to +2.82% | 4/4 | +1.46% | +1.89% |
| Combined | Direct pages vs Preview 25 | +0.93% | -0.26% to +2.14% | 6/8 | +1.32% | +0.86% |
| Host 1 | Object.is vs Preview 25 | +1.26% | -0.97% to +3.55% | 3/4 | +1.48% | +1.22% |
| Host 2 | Object.is vs Preview 25 | +2.21% | +1.19% to +3.24% | 4/4 | +2.12% | +2.23% |
| Combined | Object.is vs Preview 25 | +1.73% | +0.78% to +2.69% | 7/8 | +1.80% | +1.72% |
| Host 1 | Direct pages vs Depth and size | +0.45% | -2.38% to +3.38% | 2/4 | +0.66% | +0.41% |
| Host 2 | Direct pages vs Depth and size | -0.38% | -2.03% to +1.30% | 1/4 | +0.38% | -0.52% |
| Combined | Direct pages vs Depth and size | +0.04% | -1.16% to +1.25% | 3/8 | +0.52% | -0.06% |
| Host 1 | Object.is vs Depth and size | +1.67% | -2.30% to +5.80% | 3/4 | +0.96% | +1.80% |
| Host 2 | Object.is vs Depth and size | -0.00% | -2.21% to +2.26% | 1/4 | +1.03% | -0.19% |
| Combined | Object.is vs Depth and size | +0.83% | -0.90% to +2.60% | 4/8 | +1.00% | +0.80% |
| Host 1 | Object.is vs Direct pages | +1.21% | -2.87% to +5.47% | 2/4 | +0.30% | +1.38% |
| Host 2 | Object.is vs Direct pages | +0.38% | -0.74% to +1.51% | 3/4 | +0.64% | +0.33% |
| Combined | Object.is vs Direct pages | +0.79% | -0.72% to +2.33% | 5/8 | +0.47% | +0.85% |

## Separate navigation times

A third VM ran 60 pricing rounds and 36 report rounds. Each process navigated once. The table gives medians in milliseconds. A negative change means faster completion. Intervals group each randomized order with its reverse. These times do not enter the score.

| Task | Preview 25 | Depth and size | Direct pages | Object.is |
| --- | ---: | ---: | ---: | ---: |
| Pricing load | 264.993 | 256.020 | 254.236 | 253.788 |
| Cold pricing call | 9.530 | 9.110 | 9.255 | 9.325 |
| Warmed calls | 54.445 | 47.170 | 46.740 | 46.990 |
| Report load | 140.785 | 139.222 | 142.872 | 139.776 |
| Aggregation | 38.260 | 38.140 | 38.865 | 37.420 |

All 384 page checks matched their expected values.

| Build vs reference | Task | Paired time | Approx. 95% | Faster |
| --- | --- | ---: | ---: | ---: |
| Depth and size vs Preview 25 | Pricing load | -3.18% | -4.99% to -1.34% | 45/60 |
| Depth and size vs Preview 25 | Cold pricing call | +0.88% | -5.54% to +7.74% | 26/60 |
| Depth and size vs Preview 25 | Warmed calls | -13.47% | -16.05% to -10.80% | 55/60 |
| Depth and size vs Preview 25 | Report load | -0.36% | -3.47% to +2.86% | 19/36 |
| Depth and size vs Preview 25 | Aggregation | +2.53% | -2.32% to +7.63% | 16/36 |
| Direct pages vs Preview 25 | Pricing load | -4.44% | -5.78% to -3.07% | 50/60 |
| Direct pages vs Preview 25 | Cold pricing call | +0.72% | -5.87% to +7.76% | 31/60 |
| Direct pages vs Preview 25 | Warmed calls | -14.98% | -17.35% to -12.54% | 56/60 |
| Direct pages vs Preview 25 | Report load | +1.64% | -0.70% to +4.04% | 13/36 |
| Direct pages vs Preview 25 | Aggregation | +1.84% | -2.41% to +6.27% | 16/36 |
| Object.is vs Preview 25 | Pricing load | -3.98% | -5.82% to -2.11% | 47/60 |
| Object.is vs Preview 25 | Cold pricing call | +0.79% | -5.77% to +7.81% | 30/60 |
| Object.is vs Preview 25 | Warmed calls | -14.75% | -17.43% to -11.98% | 56/60 |
| Object.is vs Preview 25 | Report load | -1.17% | -3.95% to +1.68% | 18/36 |
| Object.is vs Preview 25 | Aggregation | -0.01% | -3.82% to +3.94% | 19/36 |
| Direct pages vs Depth and size | Pricing load | -1.30% | -2.79% to +0.22% | 35/60 |
| Direct pages vs Depth and size | Cold pricing call | -0.16% | -4.70% to +4.59% | 31/60 |
| Direct pages vs Depth and size | Warmed calls | -1.75% | -4.61% to +1.20% | 36/60 |
| Direct pages vs Depth and size | Report load | +2.01% | -0.65% to +4.74% | 14/36 |
| Direct pages vs Depth and size | Aggregation | -0.68% | -4.89% to +3.71% | 18/36 |
| Object.is vs Depth and size | Pricing load | -0.83% | -2.44% to +0.80% | 31/60 |
| Object.is vs Depth and size | Cold pricing call | -0.09% | -5.49% to +5.62% | 32/60 |
| Object.is vs Depth and size | Warmed calls | -1.48% | -4.45% to +1.58% | 33/60 |
| Object.is vs Depth and size | Report load | -0.82% | -3.69% to +2.13% | 21/36 |
| Object.is vs Depth and size | Aggregation | -2.48% | -6.57% to +1.78% | 21/36 |
| Object.is vs Direct pages | Pricing load | +0.47% | -1.06% to +2.03% | 31/60 |
| Object.is vs Direct pages | Cold pricing call | +0.07% | -5.10% to +5.53% | 26/60 |
| Object.is vs Direct pages | Warmed calls | +0.27% | -2.80% to +3.44% | 27/60 |
| Object.is vs Direct pages | Report load | -2.77% | -5.01% to -0.48% | 23/36 |
| Object.is vs Direct pages | Aggregation | -1.82% | -5.38% to +1.88% | 21/36 |

## Time by suite

Each cell uses the geometric mean of ten iteration times per session, followed by the geometric mean of eight within-round time ratios. Negative changes mean faster completion. These exploratory comparisons have no adjustment for selecting among 20 suites.

| Suite | Depth and size vs Preview 25 | Direct pages vs Preview 25 | Object.is vs Preview 25 | Direct pages vs Depth and size | Object.is vs Depth and size | Object.is vs Direct pages |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TodoMVC-JavaScript-ES5 | +1.14% | +0.79% | +0.53% | -0.35% | -0.61% | -0.26% |
| TodoMVC-JavaScript-ES6-Webpack-Complex-DOM | -1.09% | -1.90% | +0.52% | -0.81% | +1.63% | +2.46% |
| TodoMVC-WebComponents | +0.63% | +1.54% | +0.16% | +0.91% | -0.47% | -1.36% |
| TodoMVC-React-Complex-DOM | -6.94% | -5.57% | -4.58% | +1.48% | +2.54% | +1.05% |
| TodoMVC-React-Redux | -4.04% | -8.50% | -9.66% | -4.65% | -5.86% | -1.27% |
| TodoMVC-Backbone | -1.22% | -0.86% | -2.42% | +0.37% | -1.21% | -1.57% |
| TodoMVC-Angular-Complex-DOM | -1.57% | +1.10% | -0.58% | +2.71% | +1.00% | -1.66% |
| TodoMVC-Vue | +0.20% | -0.24% | -1.16% | -0.44% | -1.36% | -0.92% |
| TodoMVC-jQuery | +2.18% | +1.31% | -0.13% | -0.85% | -2.26% | -1.43% |
| TodoMVC-Preact-Complex-DOM | +1.01% | -0.32% | +1.20% | -1.32% | +0.18% | +1.52% |
| TodoMVC-Svelte-Complex-DOM | +0.62% | +0.73% | +2.33% | +0.11% | +1.70% | +1.59% |
| TodoMVC-Lit-Complex-DOM | +2.19% | +2.00% | -0.36% | -0.19% | -2.50% | -2.32% |
| NewsSite-Next | -2.28% | -1.06% | -2.24% | +1.25% | +0.04% | -1.20% |
| NewsSite-Nuxt | -1.46% | -0.95% | -1.11% | +0.52% | +0.35% | -0.17% |
| Editor-CodeMirror | -2.58% | -4.98% | -8.80% | -2.46% | -6.39% | -4.03% |
| Editor-TipTap | +1.14% | +0.28% | +0.02% | -0.85% | -1.10% | -0.26% |
| Charts-observable-plot | +0.04% | +0.48% | -0.42% | +0.44% | -0.46% | -0.89% |
| Charts-chartjs | +1.08% | -1.11% | -1.57% | -2.17% | -2.62% | -0.46% |
| React-Stockcharts-SVG | -4.78% | -3.03% | -4.32% | +1.84% | +0.49% | -1.33% |
| Perf-Dashboard | -1.19% | +1.94% | -0.53% | +3.16% | +0.67% | -2.42% |

## Input checks

On each scoring host, all four builds produced identical fragment JSON and JPEG captures. All 59 geometry observations matched. The three mixed-image frames matched within each host, including 508 rectangles and hit targets. JPEG compression may conceal small pixel differences.

[Session CSV](linux-runtime25.csv) · [Page timings](linux-runtime25-pages.csv) · [Suite timings](linux-runtime25-suites.csv)

- [Preview 25](https://github.com/sanderlingbrowser/sanderling/tree/v0.1.0-preview.25) used SHA-256 `2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79`.
- [Depth and size](https://github.com/sanderlingbrowser/sanderling/tree/1eb38e59ca34a7b86825eaf6f80773492eac2180) used SHA-256 `127f18ca57c7c64d22a6b8e5bfa1492462fd96fde6e67f22fabd758589e7a62b`.
- [Direct pages](https://github.com/sanderlingbrowser/sanderling/tree/a24ee80c3b63526f73dd5f914d7d64aa52493330) used SHA-256 `6c68c68cc6581675905b68aff9b46c01c8c240d0f05cbf960518224bec372312`.
- [Object.is](https://github.com/sanderlingbrowser/sanderling/tree/1b27708f3c58c99bbe98f3e857be86f6c587cfd8) used SHA-256 `9475ab9bf2d6cc12b70d5965b344e20dcc3038289dc30f688942e2839e3308fa`.
