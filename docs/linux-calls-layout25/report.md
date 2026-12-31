# Native calls and border queries on Preview 25

Native dispatch beat the release in six of six rounds and scored 1.09% higher than PR 9 rebased on Preview 25. Pricing loaded 3.96% faster than the release, but 1.11% slower than the rebased PR. Against the previous direct traversal build the first pricing call took 6.40% longer (95% interval +1.11% to +11.98%). This tradeoff keeps the candidate on the benchmark branch.

The border shortcut scored 0.24% below its scheduling control. It found a rectangle directly on 3,204 of 3,263 attempts that reached the ancestry walk in a separate run. Border queries account for too little of this workload to establish a page-level win in these measurements. The shortcut walks verified fragment ancestors to obtain one box’s coordinates, an approach also used in Blink. [Blink coordinate mapping](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/third_party/blink/renderer/core/layout/layout_object.cc) · [Coverage run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52936688297)

The official score target is 30. The highest individual score here was 6.990 for native calls. The absolute scores vary with the host. The three-host interval for native dispatch versus the release spans −0.50% to +4.10%. All four controls and both candidates ran with the release resources, scale 1 and a 1280 × 900 viewport. [Timed runs and behavior checks](https://github.com/sanderlingbrowser/sanderling/actions/runs/52933730754) · [Separate Chrome comparison](../linux-reference25.md)

Verified 36 sessions, 20,880 timed actions and 576 separate navigation answers. Each of three scoring hosts ran a six-build order and its reverse. A fourth host ran the page fixtures.

R = Published Preview 25 · I = PR 9 on 25 · J = Scheduling · F = Direct traversal · N = Native calls · T = Targeted layout

| Host | Round | Order | R | I | J | F | N | T |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 1 | RITJNF | 6.41371 | 6.47465 | 6.46033 | 6.42910 | 6.52300 | 6.39955 |
| 0 | 4 | FNJTIR | 6.48998 | 6.49930 | 6.59203 | 6.44421 | 6.55356 | 6.48864 |
| 1 | 2 | IJRFTN | 6.87341 | 6.91178 | 6.73398 | 6.89696 | 6.99015 | 6.94084 |
| 1 | 5 | NTFRJI | 6.87459 | 6.83572 | 6.84018 | 6.96492 | 6.91511 | 6.92099 |
| 2 | 3 | JFINRT | 6.72176 | 6.66245 | 6.66880 | 6.70569 | 6.73825 | 6.61455 |
| 2 | 6 | TRNIFJ | 6.47047 | 6.72206 | 6.84148 | 6.74943 | 6.82656 | 6.68542 |

## Paired score changes

Higher is faster. Each host contributes the mean of its two within-round log ratios. The approximate 95% intervals use three host means and two degrees of freedom. Early covers iterations 1–2 and late covers 3–10.

| Pair | Change | 95% interval | Wins | Early | Late |
| --- | ---: | ---: | ---: | ---: | ---: |
| N vs R | +1.77% | -0.50% to +4.10% | 6/6 | +1.19% | +1.88% |
| N vs I | +1.09% | +0.40% to +1.80% | 6/6 | +1.24% | +1.07% |
| N vs J | +1.01% | -2.02% to +4.13% | 4/6 | +0.26% | +1.15% |
| N vs F | +0.90% | -0.67% to +2.50% | 5/6 | +1.06% | +0.87% |
| T vs R | +0.51% | -0.84% to +1.89% | 3/6 | +0.37% | +0.54% |
| T vs I | -0.16% | -2.25% to +1.98% | 2/6 | +0.41% | -0.26% |
| T vs J | -0.24% | -5.16% to +4.93% | 2/6 | -0.56% | -0.18% |
| T vs F | -0.35% | -2.08% to +1.41% | 2/6 | +0.24% | -0.46% |

## Navigation times

Lower is faster. These geometric mean changes pair builds in each round. Page intervals in effects.csv use 30 reversed pricing pairs and 18 reversed report pairs on one host.

| Pair | Pricing load | Cold call | Warm calls | Report load | Aggregation |
| --- | ---: | ---: | ---: | ---: | ---: |
| N vs R | -3.96% | +2.42% | -18.72% | -1.58% | -2.58% |
| N vs I | +1.11% | +3.60% | +0.13% | -0.34% | -0.78% |
| N vs J | -2.31% | +0.30% | -1.06% | -2.47% | -3.73% |
| N vs F | +0.74% | +6.40% | +1.80% | +0.52% | +1.06% |
| T vs R | -3.85% | -0.89% | -20.88% | +0.31% | +0.32% |
| T vs I | +1.23% | +0.25% | -2.54% | +1.57% | +2.18% |
| T vs J | -2.20% | -2.94% | -3.69% | -0.60% | -0.87% |
| T vs F | +0.86% | +2.96% | -0.91% | +2.45% | +4.07% |

## Largest suite changes against scheduling

These exploratory rows show the lowest and highest changes in total time for each candidate. Suite totals use geometric means over ten iterations. Sync and Async each use the mean of per-iteration phase sums. All changes use paired ratios. Zero phase means give n/a. Intervals in effects.csv have no adjustment for multiple comparisons.

| Pair | Suite | Total | Sync | Async |
| --- | --- | ---: | ---: | ---: |
| N vs J | TodoMVC-Svelte-Complex-DOM | -4.90% | -4.53% | -5.57% |
| N vs J | Charts-chartjs | +1.24% | -0.95% | +10.21% |
| T vs J | NewsSite-Nuxt | -3.88% | -14.00% | +0.79% |
| T vs J | Editor-CodeMirror | +3.82% | +3.52% | +9.84% |

All six executable hashes were pinned and checked against each session and all five jobs. [Builds](builds.csv) · [Host and archive metadata](archives.csv) · [Sessions](sessions.csv) · [Page loads](pages.csv) · [Suite timings](suites.csv) · [Paired estimates and intervals](effects.csv)

All six builds matched on fragment captures, 59 geometry records and 508 mixed-image hit targets. J, F, N and T also matched on three targeted geometry states and full RGB frames. The browser job checks the other JS fixture answers inline and prints them to its log.
