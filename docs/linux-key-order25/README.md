# Reports, pricing and Speedometer on Preview 25

The four-line enumeration change lets ordinary digit-leading strings such as version names use the existing key cache. On the release-based PR it reduced report aggregation time by **12.42%** against its matched control (95% interval 5.96% to 18.43% less time). The reports page returned the same answers across all six builds. [Source](https://github.com/sanderlingbrowser/sanderling/commit/925ac2103327811f8f17d56c62ecfa4452b9a328) · [Cache counts](counters.md)

The narrow candidate, B, scored **1.51% below the original PR** on Speedometer (95% interval 0.51% to 2.50% below), with a lower two-run average on all six hosts. B also includes the upstream changes from Preview 22 to 25. Its score relative to the same release-based PR without the enumeration change was −0.29% (−1.68% to +1.11%). The six-host data separate the cost of the full update from the incremental change. [All comparisons](report.md)

Q combines the enumeration change with direct layout traversal, a fast path for ordinary native calls and weighted JIT sampling. Here are Q's paired changes. Higher scores and shorter times are faster.

| Measurement | Against published Preview 25 | Against original PR #9 |
| --- | ---: | ---: |
| Speedometer 3.1 | +1.81% (+0.70% to +2.92%) | +0.59% (−0.94% to +2.14%) |
| Pricing page load | −3.41% (−7.05% to +0.38%) | +0.27% (−2.48% to +3.11%) |
| First pricing call | +0.50% (−2.50% to +3.60%) | +0.11% (−10.90% to +12.49%) |
| Warm pricing calls | −14.40% (−18.25% to −10.36%) | +1.16% (−1.40% to +3.78%) |
| Reports page load | −3.51% (−7.28% to +0.41%) | −3.69% (−6.30% to −1.02%) |
| Report aggregation | −15.50% (−18.82% to −12.05%) | −14.87% (−16.02% to −13.69%) |

Q's median score was **6.863**. Its highest two-run host median was **7.863**. The 30-point target remains open. On the same experimental code without the enumeration change, Q reduced aggregation time by 15.57% (13.00% to 18.06% less time). Its incremental score change was −0.39% (−1.91% to +1.15%). [Exact Q source](https://github.com/sanderlingbrowser/sanderling/commit/c5959a8627162732a10d40adb28c2d262196180b)

Six public Linux VMs ran 72 full sessions, covering 41,760 official actions. Six separate page jobs ran 1,800 fresh navigations. Score intervals use six host means. Each page estimate uses three host means. The original PR was compiled from `e1de3a4` with its own lockfile. Chrome checked the new JS fixtures. The clean benchmark executables passed 23 JS cases and the Preview 25 variants matched on geometry and rendered frames. [Hosted run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52953767867) · [Offline reviewer](https://github.com/sanderlingbrowser/sanderling/blob/84d62124f0e597d6a7940ed76bb4384fdec2f688/tools/review_key_order.py)
