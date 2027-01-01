# Speedometer 3.1 on Preview 28

These independent experiments contain 360 verified official sessions and 208,800 timed actions. Each row compares one change against its code parent, the actual Linux release package, and PR 9 head W at `5ad306456edb9e5407ea2d3be5456102018d737c` on its older base. [Build, behavior, replay and integration status](gates.md) · [Repeated controls across independent screens](fixed-controls.md) · [Released Linux package and Chrome comparison](../linux-published-preview28/README.md)

| Change | Parent | Candidate median | Score vs parent | vs shipped 28 | vs PR 9 |
|---|---|---:|---:|---:|---:|
| [PR 9 J8 changes on Preview 28](j8release28.md) | m | 7.973 | +1.64% [+0.41, +2.88] | +2.19% [+0.98, +3.42] | +13.20% [+11.77, +14.64] |
| [Solid-color compositor path](solid28.md) | e | 8.323 | +0.31% [-1.07, +1.70] | +1.81% [+0.39, +3.26] | +13.05% [+10.43, +15.73] |
| [Executor profile counts](executorprofile28.md) | e | 7.231 | -0.71% [-2.50, +1.11] | +0.30% [-0.48, +1.09] | +10.98% [+10.28, +11.70] |
| [Wildcard DOM collections](wildcard28.md) | e | 7.795 | -0.65% [-1.82, +0.54] | +1.21% [-0.67, +3.13] | +12.16% [+9.75, +14.63] |
| [Compiler control-flow graph reuse](cfgreuse28.md) | e | 8.101 | +0.48% [-1.51, +2.51] | +1.94% [-0.13, +4.05] | +13.22% [+10.82, +15.69] |

The stock rebuild m uses main commit `326427fc`. It shares the release tag's product source. The intervening changes were documentation and a wiki workflow. The J8 port on that main commit is e. Each scored process completed the official ten iterations. Worker assignments balanced order and immediate carryover. Point estimates pair measurements within the same worker and lap. Two-sided 95% intervals use the independent worker means of the log ratios. Raw medians reflect the host mix in each trial. The suite and action intervals are exploratory and have no multiple-comparison adjustment. [Source and test design](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a)

[All official and business-page comparisons](effects.csv) · [Per-worker scores and CPU models](workers.csv) · [Suite timings](suites.csv) · [Action timings](actions.csv)
