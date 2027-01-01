# Speedometer 3.1 on Preview 28

These independent experiments contain 72 verified official sessions and 41,760 timed actions. Each row compares one change against its code parent, the actual Linux release package, and PR 9 head W at `5ad306456edb9e5407ea2d3be5456102018d737c` on its older base. [Build, behavior, replay and integration status](gates.md) · [Released Linux package and Chrome comparison](../linux-published-preview28/README.md)

| Change | Parent | Candidate median | Score vs parent | vs shipped 28 | vs PR 9 |
|---|---|---:|---:|---:|---:|
| [PR 9 J8 changes on Preview 28](j8release28.md) | m | 7.973 | +1.64% [+0.41, +2.88] | +2.19% [+0.98, +3.42] | +13.20% [+11.77, +14.64] |

The stock rebuild of the release source is labelled m. The J8 port on that source is e. Each scored process completed the official ten iterations. Worker assignments balanced order and immediate carryover. Point estimates pair measurements within the same worker and lap. Two-sided 95% intervals use the independent worker means of the log ratios. Raw medians reflect the host mix in each trial. The suite and action intervals are exploratory and have no multiple-comparison adjustment. [Source and test design](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a)

[All official and business-page comparisons](effects.csv) · [Per-worker scores and CPU models](workers.csv) · [Suite timings](suites.csv) · [Action timings](actions.csv)
