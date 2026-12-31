# Native function placement on Linux

**Keep the ordinary link for PR #9.** Changing function placement alone improved Speedometer 3.1 by 0.87% across four hosted runners. Pricing and reports showed no clear benefit. A separate fresh-process comparison found no clear launch improvement over the historical integrated browser.

Both studies used [the same integrated source](https://github.com/sanderlingbrowser/sanderling/commit/bc814c5513e34ce88f1eb15756bf1b88374352f0) and Linux compiler profile. The [first study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53009031496) compared the ordered package L with the historical executable V. An ordinary rebuild produced a different code digest from V. Only the [second study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53015978747) held compiler objects fixed, comparing the ordered link P with the ordinary link N.

| Metric | First packages L / V | Same objects P / N |
|---|---:|---:|
| Speedometer 3.1 ↑ | −0.49% [−2.68, +1.75] | +0.87% [+0.32, +1.42] |
| Pricing load ↓ | +0.23% [−3.98, +4.63] | +0.63% [−1.55, +2.87] |
| Pricing first calls ↓ | +1.50% [−1.74, +4.85] | +1.99% [−9.52, +14.96] |
| Pricing warm calls ↓ | +0.32% [+0.14, +0.51] | +1.19% [−2.16, +4.65] |
| Reports load ↓ | −2.11% [−5.71, +1.63] | −1.48% [−5.47, +2.68] |
| Reports aggregation ↓ | −0.04% [−1.44, +1.37] | +1.24% [−1.62, +4.18] |
| Launch to journal document ↓ | −0.51% [−1.35, +0.34] | Unmeasured |

P beat N in one of two reversed rounds on each runner. Host means were +0.39%, +1.09%, +0.85% and +1.15%. Individual rounds ranged from −3.11% to +4.96%. Median scores were 6.4921 for P and 6.4332 for N. Separate runners measured 8.2816 for L and 8.2960 for V. Absolute scores across cohorts are not comparable.

[LLVM training](https://github.com/sanderlingbrowser/sanderling/actions/runs/53008858413) used article, mail, application and rail pages. Journal was held out of the order file. Replaying both symbol maps confirmed 5,861 relative reversals among 13,057 comparable adjacent pairs. The first 1,024 matched journal function entries occupied 433 distinct 4 KiB code pages in N and 180 in P. These are static addresses. The [128-launch study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53010196944) used fresh processes and profiles with the filesystem cache warmed. Timing included browser initialization and a validated journal document, ending before the screenshot.

The [link wrapper](https://github.com/sanderlingbrowser/sanderling/blob/48a4ce04f1435aa61be685d5c4e13c3c591a4cd8/tools/link_same_objects.py) checked identical code digests on two ordinary links and added only the order-file option for P. The [original build](https://github.com/sanderlingbrowser/sanderling/actions/runs/53011353922) later failed while compiling integration tests with the temporary wrapper. Scoring stopped at that gate. [Independent verification](https://github.com/sanderlingbrowser/sanderling/actions/runs/53015853026) used a clean test compiler and passed 41 unit tests with two ignored and 18 integrations per original executable. The reuploaded package contents matched byte for byte.

Each study independently replayed 32 scored sessions, 18,560 actions and 1,200 pricing or reports navigations. Estimates average paired log ratios within each runner and then across runners. Brackets give unadjusted 95% Student t intervals in percent, using four hosts for scoring and launch and three for each page workload. The [effect table](native-placement.csv) includes Preview 25 and the prior PR #9 executable as controls.
