# Speedometer 3.1 on Linux with Chrome as a reference

[Run 52933415861](https://github.com/sanderlingbrowser/sanderling/actions/runs/52933415861) compared Preview 25 (R), [direct traversal](https://github.com/sanderlingbrowser/sanderling/commit/bcb27c15adc7790ab41f73fdeae8f90d94e0e165) (F) and Chrome 158.0.8127.88 (C) on two hosted Linux VMs. All sessions used [the same benchmark](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a) at 1280 × 900 CSS pixels and scale 1.

**F’s best host median was 6.634.** Its highest individual score was 6.673. The 30-point target is 4.52× that median. Only measured Sanderling scores count toward the target.

## Measured scores

| Host | Round | Order | R | F | C | R / C | F / C | F vs R |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | RFC | 6.50153 | 6.63402 | 20.53375 | 31.66% | 32.31% | +2.04% |
| 1 | 2 | FCR | 6.39704 | 6.46944 | 21.07738 | 30.35% | 30.69% | +1.13% |
| 1 | 3 | CRF | 6.33643 | 6.67286 | 21.48841 | 29.49% | 31.05% | +5.31% |
| 2 | 4 | CFR | 5.22093 | 5.25613 | 16.38176 | 31.87% | 32.09% | +0.67% |
| 2 | 5 | FRC | 5.24130 | 5.24258 | 16.76699 | 31.26% | 31.27% | +0.02% |
| 2 | 6 | RCF | 5.26329 | 5.24792 | 17.16951 | 30.65% | 30.57% | -0.29% |

The first three score columns below are session medians. Comparisons use the geometric mean of paired score ratios within each host and round. Higher scores are faster.

| Group | R | F | C | R / C | F / C | F vs R | F wins vs R |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Host 1 | 6.3970 | 6.6340 | 21.0774 | 30.49% | 31.34% | +2.81% | 3/3 |
| Host 2 | 5.2413 | 5.2479 | 16.7670 | 31.26% | 31.30% | +0.13% | 2/3 |
| Combined | 5.7999 | 5.8628 | 18.8516 | 30.87% | 31.32% | +1.46% | 5/6 |

## Where elapsed time differs

Each duration ratio divides the first browser’s time by the second’s. A value above 1 means the first took longer. Each suite has equal weight. We sum actions within each suite and iteration, average ten iterations per session, then take geometric means of paired ratios across suites and rounds.

| Group | Phase | R / C time | F / C time | F / R time |
| --- | --- | ---: | ---: | ---: |
| Host 1 | Sync | 3.38× | 3.26× | 0.96× |
| Host 1 | Async | 2.66× | 2.54× | 0.95× |
| Host 1 | Total | 3.32× | 3.22× | 0.97× |
| Host 2 | Sync | 3.34× | 3.29× | 0.98× |
| Host 2 | Async | 2.52× | 2.50× | 0.99× |
| Host 2 | Total | 3.22× | 3.22× | 1.00× |
| Combined | Sync | 3.36× | 3.28× | 0.97× |
| Combined | Async | 2.59× | 2.52× | 0.97× |
| Combined | Total | 3.27× | 3.22× | 0.99× |

## Hypothetical phase swaps

Each column combines synchronous durations from one browser and asynchronous durations from the other, matched by round, iteration, suite and action. We recompute all 20 suite totals and average the ten iteration scores. These calculations cannot predict a browser score. The phases interact, and asynchronous work includes script and scheduling.

| Host | Round | F sync + C async (hypothetical) | C sync + F async (hypothetical) |
| --- | ---: | ---: | ---: |
| 1 | 1 | 8.9832 | 12.7454 |
| 1 | 2 | 8.7903 | 12.9148 |
| 1 | 3 | 9.1440 | 13.1090 |
| 2 | 4 | 7.0549 | 10.3365 |
| 2 | 5 | 7.0563 | 10.4849 |
| 2 | 6 | 7.0934 | 10.6084 |

## Suite time across six paired rounds

| Suite | R / C total | F / C total | F / R total | F / C sync | F / C async |
| --- | ---: | ---: | ---: | ---: | ---: |
| TodoMVC-jQuery | 4.18× | 4.15× | 0.99× | 4.26× | 2.17× |
| TodoMVC-Angular-Complex-DOM | 4.04× | 4.04× | 1.00× | 4.33× | 2.90× |
| TodoMVC-Vue | 3.89× | 4.01× | 1.03× | 6.33× | 3.40× |
| TodoMVC-JavaScript-ES5 | 4.01× | 3.97× | 0.99× | 4.40× | 2.28× |
| TodoMVC-React-Redux | 4.17× | 3.89× | 0.93× | 4.13× | 2.26× |
| TodoMVC-JavaScript-ES6-Webpack-Complex-DOM | 3.91× | 3.81× | 0.97× | 4.25× | 2.56× |
| TodoMVC-Backbone | 3.78× | 3.71× | 0.98× | 3.60× | 4.12× |
| TodoMVC-Preact-Complex-DOM | 3.67× | 3.70× | 1.01× | 2.61× | 3.94× |
| React-Stockcharts-SVG | 3.81× | 3.64× | 0.96× | 3.46× | 4.20× |
| TodoMVC-Svelte-Complex-DOM | 3.45× | 3.50× | 1.01× | 1.99× | 3.91× |
| TodoMVC-Lit-Complex-DOM | 3.44× | 3.44× | 1.00× | 2.82× | 3.60× |
| TodoMVC-React-Complex-DOM | 3.61× | 3.37× | 0.93× | 3.52× | 2.75× |
| Charts-observable-plot | 3.26× | 3.27× | 1.00× | 2.88× | 4.62× |
| Editor-TipTap | 3.06× | 3.14× | 1.02× | 2.89× | 5.02× |
| TodoMVC-WebComponents | 2.89× | 2.85× | 0.99× | 3.26× | 2.26× |
| Perf-Dashboard | 2.79× | 2.63× | 0.94× | 3.46× | 0.30× |
| NewsSite-Nuxt | 2.74× | 2.60× | 0.95× | 2.13× | 2.85× |
| Editor-CodeMirror | 2.36× | 2.40× | 1.02× | 2.44× | 2.27× |
| NewsSite-Next | 2.40× | 2.40× | 1.00× | 2.55× | 2.28× |
| Charts-chartjs | 1.61× | 1.61× | 1.00× | 2.79× | 0.61× |

[Sessions](linux-reference25.csv) · [Paired rounds](linux-reference25-rounds.csv) · [Suite durations](linux-reference25-suites.csv) · [Action durations](linux-reference25-actions.csv)

The duration files show each round, each host and both hosts combined. Each action is summarized on its own. Grouped durations use geometric means across rounds. Ratios with a zero denominator are blank. Phase summaries can differ from the score ratios because the benchmark computes a score separately for each iteration.

## Checks and provenance

All 18 session scores were recomputed from 180 distinct iterations, each with the same ordered 20 suites and 58 actions. Checks covered both phase durations, all totals, the geometric mean, displayed scores and screenshot dimensions. The [harness](https://github.com/sanderlingbrowser/sanderling/blob/b40c41a/tools/bench_reference_linux.py) defines the execution order. Archive arguments identify the two hosts. The Chrome reference used WebDriver and Sanderling used MCP. Two hosts give limited information about other machines.

Each Chrome session’s X11 log had one nonzero active window ID throughout, with a Chrome window class and positive process ID. The [collector](https://github.com/sanderlingbrowser/sanderling/blob/b40c41a/tools/bench_references.py) checked that process’s executable on the host. It required page visibility, a stable viewport and document focus at checks during the run. Chrome could report lost document focus on the summary page only after all ten iterations had completed. The archives contain native window events. Page focus checks ran on the host.

- Host 1 used AMD EPYC 9V74 80-Core Processor on runner image 20261129.29.1. Archive SHA-256 was 9f253ee0407aea1bb4219cbf28681cf12ef84a71af9b599692725f9449b83822.
- Host 2 used AMD EPYC 7763 64-Core Processor on runner image 20261129.29.1. Archive SHA-256 was e49e10aeb3b9842d92c10db6f436e2dd836211003def7794fd98dfdca2914726.

Both hosts used ChromeDriver 158.0.8127.88 and reported identical executable hashes.

| Executable | SHA-256 |
| --- | --- |
| R | 2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79 |
| F | e720c8412f6ebe9915b89c68dcaa8dcdca80706b40e3f6ec49b7aabb2448e455 |
| C | 4d7a44aee38b1a1aa1f8d52b13b76208c6230098dc9a29b47a65d3f3a9c42998 |
| driver | ac59f77da1e3a6dfb1cb0551ab0ecfa2cc2cfea2ce2e4ca9eebbd9929551441b |
