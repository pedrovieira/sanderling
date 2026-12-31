# Where PR 9 spends time relative to Chrome

[Run 52987010861](https://github.com/sanderlingbrowser/sanderling/actions/runs/52987010861) compared [PR 9 at 5ad3064](https://github.com/sanderlingbrowser/sanderling/commit/5ad306456edb9e5407ea2d3be5456102018d737c) with Chrome 158.0.8127.88 on [Speedometer 3.1](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a). Each worker ran two pairs in opposite order, with fresh profiles and visible 1280 × 900 windows at scale 1 on software graphics. Replay verified all 4,640 actions in 80 distinct iterations.

**Synchronous work accounted for 64.4% of the score gap** on a logarithmic scale, with 64.3% and 64.5% on the two workers. The table separates the mean seconds spent on 580 timed actions per session from the weighted gap.

| Phase | PR 9 seconds | Chrome seconds | Share of log gap |
|---|---:|---:|---:|
| Sync | 18.866 | 5.485 | 64.4% |
| Async | 7.945 | 3.186 | 35.6% |
| Total | 26.811 | 8.671 | 100% |

TodoMVC accounted for 66.8% of the log gap. Adding 100 items across its implementations accounted for 28.3%, including 18.1 percentage points in Sync. ES5 adding items had the largest individual Sync contribution at 4.0%. In raw time, jQuery completing all items led with a mean 137.1 ms gap per iteration, 132.5 ms in Sync.

Preact, Svelte, Lit and Vue together accounted for 18.2 percentage points in Async. That interval can include JavaScript, rendering and scheduling. These shares identify work to investigate. A controlled comparison against the same Sanderling build with one change is needed to establish a speedup.

[Phase contributions](phase-gap.csv) divide each paired log score ratio among actions using logarithmic means at the suite and iteration levels. They sum to the measured gap across four equally weighted pairs. [Session data, suite medians and archive hashes](peer45.md) accompany the [action timings](actions.csv).

Both VMs reported the same hostname. Their concurrent GitHub jobs recorded distinct worker IDs in setup.

- [First](https://github.com/sanderlingbrowser/sanderling/actions/runs/52987010861/job/164059909868) `53a5c226-232b-4431-be2f-90d38f3c9bfc`
- [Second](https://github.com/sanderlingbrowser/sanderling/actions/runs/52987010861/job/164059909392) `bfd1241e-c8c7-4e3a-a655-c013a7b6b0e2`
