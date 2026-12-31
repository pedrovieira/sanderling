# Sanderling Preview 25 on Speedometer 3.1

The [combined J8 and layout build](https://github.com/sanderlingbrowser/sanderling/tree/bcb27c15adc7790ab41f73fdeae8f90d94e0e165) beat Preview 25 in **16 of 16 rounds on four Linux VMs**. The mean paired score gain across VMs was **2.32%**. The best measured median across all studies remains **8.671** for the J8 scheduling build on Windows, well short of 30.

## Layout confirmation

The [initial trial](linux-geometry25.md) and [confirmation](linux-confirm25.md) used the same matching executables. Each VM contributed four round ratios, averaged on the log scale. Intervals use the variation among the four VM means. The first trial selected the patch, so the independent confirmation is the better guide to repeatability.

| Comparison | Change | Approx. 95% interval | Faster VMs | Wins |
| --- | ---: | ---: | ---: | ---: |
| Direct traversal vs Preview 25 | +2.32% | +0.88% to +3.78% | 4/4 | 16/16 |
| Direct traversal vs Depth and size | +0.74% | -0.12% to +1.61% | 4/4 | 9/16 |

The confirmation on two new VMs gained 1.57% against Preview 25 and 1.97% against the PR inlining work on the same release base. The smaller gain over scheduling alone was 0.32%, with three wins in eight rounds. Neither experiment isolates a reliable gain from the layout change alone. The comparison against the PR uses the [inlining patch on Preview 25](https://github.com/sanderlingbrowser/sanderling/tree/4ccb13ad40c4c2ed16f8ba26089b798c4a0cbdf0). The published PR uses an earlier browser base.

| Direct traversal elapsed time | Pricing load | Cold call | Warmed calls | Report load | Aggregation |
| --- | ---: | ---: | ---: | ---: | ---: |
| [First trial vs Preview 25](linux-geometry25.md) | −1.08% | +2.49% | −12.11% | −1.59% | +2.65% |
| [Confirmation vs Preview 25](linux-confirm25.md) | −2.49% | +1.26% | −20.23% | +1.26% | +0.80% |
| [Confirmation vs inlining](linux-confirm25.md) | +1.15% | −0.84% | −1.57% | +2.47% | +0.76% |

Lower times favor direct traversal. The warmed pricing gains against the release repeated. Both report metrics and the cold call remain uncertain. The branch keeps the scheduling code and the layout change is available separately in [the tested revision](https://github.com/sanderlingbrowser/sanderling/tree/bcb27c15adc7790ab41f73fdeae8f90d94e0e165). PR 9 remains unchanged.

## Scheduling on Windows and Linux

The [depth and size build](https://github.com/sanderlingbrowser/sanderling/tree/1eb38e59ca34a7b86825eaf6f80773492eac2180) gained **2.43% on Windows** and **2.20% on Linux** against the [published browser](https://github.com/sanderlingbrowser/sanderling/releases/tag/v0.1.0-preview.25). It won 15 of the initial 16 paired rounds and all eight in a [third comparison](linux-host25.md). A score of 30 would require another 3.46× increase from the Windows median.

The first Linux VM took 3.51% longer to load the report page with that build. Timing the aggregation inside the page gave a much smaller difference of −0.66%. A [second Linux VM](linux-repeat25.md) did not reproduce the slowdown. Its report load time fell by 0.88% with a 95% interval from −3.01% to +1.31%. I kept the scheduling changes on the benchmark branch while the discrepancy remains unresolved.

## Additional Linux comparisons

Every Linux scoring VM ran the published browser and the same Linux depth and size executable. Each of the four additional trials used two VMs for four rounds each and a third VM for page timings. Each VM contributed a mean paired log ratio. The intervals below use variation among VMs, giving them equal weight even when the round counts differ. Wins count individual rounds. Positive scores and negative times favor the scheduling build.

| Depth and size vs release | VMs | Change | Approx. 95% interval | Wins |
| --- | ---: | ---: | ---: | ---: |
| Speedometer 3.1 | 10 | +1.45% | +0.73% to +2.17% | 37/48 |
| Pricing load | 7 | -3.36% | -4.24% to -2.48% | 352/480 |
| Cold pricing call | 7 | +0.28% | -1.38% to +1.96% | 242/480 |
| Warmed calls | 7 | -14.52% | -17.01% to -11.96% | 432/480 |
| Report load | 7 | +0.45% | -1.21% to +2.14% | 145/288 |
| Aggregation | 7 | +0.97% | -0.57% to +2.53% | 149/288 |

The next table compares each variant with the scheduling build on its own VM. The confirmation repeats the layout experiment and includes the PR inlining control.

| Experiment | Score vs control | Approx. 95% interval | Wins |
| --- | ---: | ---: | ---: |
| [Slice](linux-arrays25.md) | +0.02% | -2.04% to +2.12% | 4/8 |
| [Slice and splice](linux-arrays25.md) | +0.45% | -2.01% to +2.97% | 5/8 |
| [Origins](linux-geometry25.md) | +0.57% | -2.89% to +4.16% | 3/8 |
| [Direct traversal](linux-geometry25.md) | +1.16% | -0.28% to +2.63% | 6/8 |
| [Direct pages](linux-runtime25.md) | +0.04% | -1.16% to +1.25% | 3/8 |
| [Object.is](linux-runtime25.md) | +0.83% | -0.90% to +2.60% | 4/8 |
| [Inlining (confirmation)](linux-confirm25.md) | -1.62% | -2.77% to -0.46% | 1/8 |
| [Direct traversal (confirmation)](linux-confirm25.md) | +0.32% | -1.78% to +2.46% | 3/8 |

The [host-call study](linux-host25.md) and these trials share release inputs with the original comparisons. Across Windows and Linux, all 224 sessions supplied 129,920 timed actions. The separate page checks cover 3,456 navigations. The tables below describe the original comparisons unless indicated otherwise.

## Initial scored sessions

| Host | Build | Median | Change vs release | Approx. 95% interval | Wins |
| --- | --- | ---: | ---: | ---: | ---: |
| [Windows](windows-tier25.md) | Preview 25 | 8.516 | | | |
| Windows | PR 9 on 25 | 8.424 | −0.19% | −1.75% to +1.39% | 3/8 |
| Windows | Depth | 8.554 | +0.46% | −0.60% to +1.53% | 5/8 |
| Windows | Depth and size | 8.671 | +2.43% | +0.84% to +4.04% | 8/8 |
| [Linux](linux-tier25.md) | Preview 25 | 6.887 | | | |
| Linux | PR 9 on 25 | 6.983 | +0.44% | −0.84% to +1.73% | 5/8 |
| Linux | Depth | 6.904 | +0.43% | −0.67% to +1.55% | 5/8 |
| Linux | Depth and size | 7.070 | +2.20% | +0.36% to +4.08% | 7/8 |

[PR 9 on 25](https://github.com/sanderlingbrowser/sanderling/tree/4ccb13ad40c4c2ed16f8ba26089b798c4a0cbdf0) applies the inlining work from [PR 9](https://github.com/sanderlingbrowser/sanderling/pull/9) to [main](https://github.com/sanderlingbrowser/sanderling/tree/26ac4c690ddc94b0f48a84a79cad03087ad8c6aa). The published [PR head](https://github.com/sanderlingbrowser/sanderling/tree/e1de3a4ff8606faebd056083de5b9434bb12655f) uses an older browser base. [Depth](https://github.com/sanderlingbrowser/sanderling/commit/4f925dcfc603b9fd6b6d62f4629c203bf0de4e28) gives the active JavaScript function full credit for each stack sample and halves the weight with each caller. [Depth and size](https://github.com/sanderlingbrowser/sanderling/commit/1eb38e59ca34a7b86825eaf6f80773492eac2180) also delays recompilation of larger functions by one observation interval per 128 instructions, to a maximum of four intervals. The runtime changes are confined to J8’s machine.rs. All candidates use the release dependencies.

Against the inlining control, depth and size gained 2.63% on Windows (+0.84% to +4.44%) and 1.76% on Linux (+0.69% to +2.83%). Adding the size adjustment to depth alone gained 1.96% and 1.76%, respectively. On Windows the combined build lost 0.77% against the release in the first two iterations and gained 2.99% in the last eight. All ten enter the official result.

## Page timings

Each value is the change in elapsed time for depth and size against Preview 25. A negative number means the operation completed faster. A page load includes the calls made by the fixture. First-call and warmed measurements time the JavaScript inside the page. Each round used a fresh browser process per build.

| Job | Pricing load | Cold call | Warmed calls | Report load | Aggregation |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Windows](windows-tier25.md) | −1.40% | +2.45% | −9.36% | −0.24% | −1.51% |
| [Linux](linux-tier25.md) | −4.53% | −0.35% | −16.96% | +3.51% | −0.66% |
| [Linux replication](linux-repeat25.md) | −4.02% | −1.25% | −12.25% | −0.88% | −0.21% |
| [Linux host calls](linux-host25.md) | −3.90% | −0.30% | −17.84% | +0.72% | −0.86% |

Each job except the replication ran 60 pricing rounds and 36 report rounds. The replication ran 120 and 72 rounds, respectively, including each permutation of the four builds five times for pricing and three times for reports. Timing intervals use pairs of rounds with reversed order. All 1,920 navigations in this table returned the expected values. These navigations do not enter the Speedometer score.

### Where report time changed

The page timer starts when the tab opens and stops at the first completed load. The script times creation, validation and aggregation of 6,000 reports. Subtracting this interval leaves everything before and after the timed script, including result serialization. The remainder cannot identify a particular browser subsystem.

The millisecond columns give the arithmetic mean of paired differences between the scheduling build and the release. Percentages and wins use the remaining time only. Each pair of reversed browser orders supplies one observation for the interval.

| Job | Load Δ (ms) | Script Δ (ms) | Remainder Δ (ms) | Remainder | Approx. 95% interval | Faster |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |

| Windows | -0.354 | -0.399 | +0.045 | +0.23% | -5.56% to +6.37% | 17/36 |
| Linux | +3.761 | -0.190 | +3.951 | +5.23% | +2.45% to +8.08% | 11/36 |
| Linux replication | -0.810 | -0.034 | -0.776 | -1.18% | -4.00% to +1.73% | 41/72 |
| Linux host calls | +1.090 | -0.331 | +1.421 | +1.32% | -2.13% to +4.89% | 17/36 |

On the first Linux VM, the time outside the measured script accounted for the entire increase in report load time. The other three intervals for that portion include zero. The script itself ran slightly faster on average in all four jobs.

## Host calls

In [eight more paired rounds](linux-host25.md) on a separate Linux VM the scheduling build gained 1.75% (+1.09% to +2.41%) against Preview 25. Its median was 5.450 against 5.365 for the release on that host. Reducing the size of short argument frames changed the score by −0.13% against the scheduling build. Inlining the DOM dispatcher lost 0.89% and trailed in all eight rounds. Both experiments remain separate from the scheduling patch.

## Time by suite

Each cell compares the depth and size build with its indicated baseline. Lower times are better. For each suite the calculation takes the geometric mean of all ten iteration times in a session and then the geometric mean of the eight paired ratios. The official score uses the mean of iteration scores. These exploratory comparisons have no adjustment for selecting among 20 suites.

[Linux timings](linux-tier25-suites.csv) · [Windows timings](windows-tier25-suites.csv)

| Suite | Linux vs release | Linux vs PR control | Windows vs release | Windows vs PR control |
| --- | ---: | ---: | ---: | ---: |
| TodoMVC-JavaScript-ES5 | -1.83% | -0.36% | -2.02% | -0.04% |
| TodoMVC-JavaScript-ES6-Webpack-Complex-DOM | -1.20% | -1.00% | -0.69% | -0.07% |
| TodoMVC-WebComponents | -0.92% | -0.85% | -3.37% | -1.67% |
| TodoMVC-React-Complex-DOM | -10.40% | -11.71% | -7.82% | -11.61% |
| TodoMVC-React-Redux | -4.77% | -5.78% | -9.54% | -10.34% |
| TodoMVC-Backbone | -0.54% | +1.08% | -1.21% | -0.30% |
| TodoMVC-Angular-Complex-DOM | -1.51% | -1.41% | +0.14% | -0.99% |
| TodoMVC-Vue | +0.04% | -0.43% | -2.04% | +0.25% |
| TodoMVC-jQuery | -0.85% | -1.24% | -0.89% | -0.90% |
| TodoMVC-Preact-Complex-DOM | +1.35% | -2.11% | -0.77% | -3.51% |
| TodoMVC-Svelte-Complex-DOM | -0.56% | +1.31% | +1.94% | -0.79% |
| TodoMVC-Lit-Complex-DOM | +0.26% | -0.58% | +0.96% | +0.29% |
| NewsSite-Next | -2.00% | +0.51% | -2.90% | -2.26% |
| NewsSite-Nuxt | -1.12% | -3.25% | -4.26% | -3.20% |
| Editor-CodeMirror | -6.03% | -1.69% | -2.88% | -4.06% |
| Editor-TipTap | -3.45% | -2.66% | +0.78% | -0.74% |
| Charts-observable-plot | -4.22% | -1.89% | -3.03% | +0.02% |
| Charts-chartjs | -2.09% | -2.86% | -0.01% | -0.09% |
| React-Stockcharts-SVG | +0.70% | -0.03% | -4.76% | -5.03% |
| Perf-Dashboard | -1.68% | +1.57% | -0.45% | -0.45% |

## Verification

- [Release verification](https://github.com/sanderlingbrowser/sanderling/actions/runs/52901647185) checked the [tag](https://github.com/sanderlingbrowser/sanderling/tree/6889cf77503a0725d4bed18a0093929ae17cbb46), archive sizes and SHA-256 digests against GitHub’s release metadata. Each scored job also checked the packaged executable. The candidates used the release filter lists and extension resources.
- Each [Windows](https://github.com/sanderlingbrowser/sanderling/actions/runs/52901647167) and [Linux](https://github.com/sanderlingbrowser/sanderling/actions/runs/52901647382) build passed 41 enabled Rust tests with two ignored. The browser fixtures include JS calls, property reads, DOM, repeated navigation, fragment geometry, images and hit targets. The Linux JPEG comparisons may hide small pixel differences.
- [Windows](https://github.com/sanderlingbrowser/sanderling/actions/runs/52904855680) used an AMD EPYC 9V45 at 850 × 650. [Linux](https://github.com/sanderlingbrowser/sanderling/actions/runs/52904423298) used an AMD EPYC 9V74 at 1280 × 900. Each session opened a fresh visible browser with software graphics at scale 1. Compare each build with its control on the same VM.
- The two initial jobs and the host-call comparison each ran eight balanced rounds of four browsers. All 96 sessions in those jobs completed the [unmodified Speedometer 3.1 release](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a) with 20 suites, ten iterations and 580 actions per session. Recalculating every iteration from 55,680 actions reproduced all reported scores. Percentage changes use the geometric mean of paired ratios. The approximate 95% intervals use the t distribution on log ratios.
- Run `python tools/review_release.py --preview 25` to check the detailed comparison tables and per-suite results from the CSV files. The [Preview 24 report](https://github.com/sanderlingbrowser/sanderling/blob/93482c0527c90827c341df9db91823ea1f3b96ac/docs/release-24.md) uses other browser builds and VMs.
