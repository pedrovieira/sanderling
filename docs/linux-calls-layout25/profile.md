# Where the J8 script thread spends time

The [hosted sampling run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52934177347) instrumented the scheduling control in a separate executable. It used the official Speedometer actions for diagnosis. Its timing is excluded from score comparisons.

Unresolved perf-map addresses consumed 18.33% of timed script CPU in the prior run. The instrumented run places 18.67% there. The largest part is compiled JavaScript. The shared call stub accounts for 3.21% of warm script CPU and 2.80% of one core over warm action windows. These are leaf samples. They do not identify the target or cache eligibility of each call.

All 5,590 timed perf-map samples were on script threads. 1,085 landed in launcher stubs, including 850 in call. Single live methods account for 1,509 named hits and 111 unnamed hits. The remaining 2,885 landed at shared addresses.

Of 2,885 shared hits, 2,581 (89.46%) agree on recorded identity across all live entries. 2,264 have names and 317 have only a path and span. The other 304 remain opaque. Early agreement is 9/38, warm agreement is 2,572/2,847. Including untimed samples, 2,774/3,096 agree. No shared token was selected. First and last mark source-text offsets in Loaded.source. Machine-code bounds and site counts also agree. The trace contains no independent bytecode bounds.

## Share of timed script CPU (%)

Early covers iterations 1–2 and warm covers 3–10. Prior and mapped are separate diagnostic runs of revision 1eb38e59. Equal suite and iteration weighting uses a 1.000003 ms sample period and caps each thread at one core within its suite and iteration. Core % divides estimated script CPU by timed wall duration. Other percentages divide by weighted script CPU. Counts are unweighted.

| Group | Prior map | Mapped | All named | Unnamed | Opaque | Stubs | call | Map core % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 18.33 | 18.67 | 12.58 | 1.58 | 0.91 | 3.59 | 2.84 | 16.01 |
| early | 10.47 | 10.62 | 7.54 | 0.95 | 0.38 | 1.75 | 1.24 | 8.52 |
| warm | 20.14 | 20.52 | 13.73 | 1.73 | 1.04 | 4.02 | 3.21 | 17.89 |

## Launcher stubs

| Stub | Hits | All % | Early % | Warm % |
|---|---:|---:|---:|---:|
| call | 850 | 2.844 | 1.244 | 3.213 |
| getter | 82 | 0.325 | 0.118 | 0.373 |
| careful | 74 | 0.188 | 0.121 | 0.204 |
| direct | 24 | 0.057 | 0.098 | 0.047 |
| reach | 22 | 0.070 | 0.092 | 0.065 |
| append | 21 | 0.063 | 0.040 | 0.069 |
| launch | 7 | 0.032 | 0.011 | 0.037 |
| construct | 3 | 0.009 | 0.013 | 0.008 |
| direct_far | 2 | 0.005 | 0.011 | 0.004 |

## Suite evidence

Prior and mapped include all iterations. The last five columns use warm iterations. Rankings group equal names, paths and source spans. A nonempty recorded name counts as named, including the literal name anonymous. Full paths where available and action breakdowns appear in the JSON output.

| Suite | Prior % | Mapped % | Warm map % | Stub % | call % | Opaque % | Leading named method (% script, hits) |
|---|---:|---:|---:|---:|---:|---:|---|
| TodoMVC-JavaScript-ES5 | 1.89 | 2.51 | 2.75 | 0.62 | 0.52 | 0.00 | forEach (0.43%, 4) |
| TodoMVC-JavaScript-ES6-Webpack-Complex-DOM | 1.39 | 1.58 | 1.86 | 0.34 | 0.34 | 0.12 | render (0.24%, 2) |
| TodoMVC-WebComponents | 8.82 | 6.03 | 6.70 | 1.93 | 1.57 | 0.00 | filter (1.78%, 5) |
| TodoMVC-React-Complex-DOM | 34.73 | 35.60 | 41.22 | 5.84 | 4.99 | 0.20 | Ou (4.31%, 45) |
| TodoMVC-React-Redux | 43.12 | 43.10 | 49.22 | 9.80 | 9.32 | 0.24 | c (4.41%, 55) |
| TodoMVC-Backbone | 14.24 | 15.97 | 17.34 | 2.61 | 1.90 | 7.73 | set (0.85%, 6) |
| TodoMVC-Angular-Complex-DOM | 36.06 | 34.69 | 39.10 | 9.55 | 7.98 | 1.48 | Es (2.54%, 30) |
| TodoMVC-Vue | 18.25 | 18.18 | 19.87 | 4.29 | 4.10 | 0.70 | Ue (0.90%, 5) |
| TodoMVC-jQuery | 12.36 | 11.92 | 12.13 | 2.06 | 1.35 | 2.50 | cleanData (2.12%, 70) |
| TodoMVC-Preact-Complex-DOM | 7.66 | 9.60 | 11.30 | 0.39 | 0.39 | 0.00 | T (2.23%, 6) |
| TodoMVC-Svelte-Complex-DOM | 3.76 | 2.29 | 2.38 | 0.43 | 0.00 | 0.00 | enter (0.44%, 1) |
| TodoMVC-Lit-Complex-DOM | 7.09 | 4.03 | 4.70 | 0.64 | 0.64 | 0.00 | p (0.61%, 2) |
| NewsSite-Next | 17.10 | 17.01 | 17.47 | 2.30 | 2.08 | 0.53 | i (1.01%, 18) |
| NewsSite-Nuxt | 15.56 | 17.96 | 17.74 | 5.29 | 4.81 | 0.55 | Ue (0.48%, 7) |
| Editor-CodeMirror | 14.83 | 18.13 | 21.95 | 4.96 | 2.96 | 0.82 | readToken (2.75%, 10) |
| Editor-TipTap | 15.22 | 15.16 | 17.49 | 5.23 | 1.70 | 1.87 | get nodeSize (2.88%, 34) |
| Charts-observable-plot | 18.66 | 19.09 | 20.72 | 2.81 | 1.60 | 1.14 | token (7.68%, 92) |
| Charts-chartjs | 27.94 | 29.74 | 32.81 | 7.68 | 7.47 | 0.00 | token (4.16%, 39) |
| React-Stockcharts-SVG | 29.18 | 30.28 | 32.60 | 7.35 | 6.58 | 2.52 | E (3.89%, 82) |
| Perf-Dashboard | 28.06 | 29.18 | 29.63 | 3.88 | 1.50 | 0.27 | findOptimalSegmentationInternal (17.38%, 197) |

Window membership uses monotonic time, the average measured clock offset and the most recent start in overlapping windows. Every registration and retirement was replayed and every saved sample token set checked. The maps identify sampled instruction locations. These two traces cannot establish a speedup or retroactively name addresses in the prior run.
