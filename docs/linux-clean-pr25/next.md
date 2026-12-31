# Engineering plan for a 30-point Speedometer 3.1 run

PR #9 at `45c4b10` has a measured median of **7.114** on the four Linux hosts used for the release comparison. Its eight runs averaged 7.311. The target is a repeatable measured score of 30. Preview 25 and this PR executable serve as controls. The release comparison and raw action records are linked in the [benchmark report](README.md).

## How large an improvement the benchmark requires

Each row rescales one or both phases of every recorded action. The calculation recomputes all 20 suite durations, the geometric mean for each iteration and the ten-iteration session score. It gives equal weight to the eight sessions.

| Change applied to the archived durations | Mean score | Sessions below 30 |
| --- | ---: | ---: |
| Measured durations | 7.31 | 8 of 8 |
| Synchronous phases take half as long | 11.02 | 8 of 8 |
| Synchronous phases take one quarter as long | 15.31 | 8 of 8 |
| Synchronous phases take one tenth as long | 20.87 | 8 of 8 |
| Zero synchronous time, measured asynchronous time | 30.57 | 5 of 8 |
| Measured synchronous time, zero asynchronous time | 13.30 | 8 of 8 |
| Synchronous time divided by five, asynchronous time divided by three | 29.89 | 6 of 8 |

Only the first row is a browser measurement. Both phases can include JavaScript. To reproduce the calculation, save the four `linux-pr-confirm-0` through `linux-pr-confirm-3` ZIPs and the `linux-short-dispatch38` ZIP under their GitHub artifact names, then run `python tools/review_engine_bounds.py DIRECTORY`. [Scored sessions](https://github.com/sanderlingbrowser/sanderling/actions/runs/52966477140) · [Interpreter samples](https://github.com/sanderlingbrowser/sanderling/actions/runs/52945005621)

## Experiments on the current release

| Change | What would support shipping it |
| --- | --- |
| Carry the instruction position and remaining quota between short interpreter handlers. | Paired score improvement and correct debugger stops, exceptions, quota exhaustion and resume positions in both dispatch modes. [Candidate](https://github.com/sanderlingbrowser/sanderling/commit/bc8b9e67c1233f4c06f8af1f5202dfb245ba0492) |
| Skip entering a DOM object's realm when it already matches the active realm. | Measurable benefit after paying for the realm comparison. Check adopted elements and nested input, change and abort events across frames. [Candidate](https://github.com/sanderlingbrowser/sanderling/commit/ca80a3cf45fb921effe742e443d2e2efaacd88c4) |
| Refresh the Linux compiler profile on the current code. Test fresh counters alone and merged with the existing profile. | Improvements on held-out pages and Speedometer from ordinary release builds. The recorder uses an article, grid, mailbox, route planner and searchable journal. [Training workflow](https://github.com/sanderlingbrowser/sanderling/actions/runs/52969167892) · [Chromium's training process](https://chromium.googlesource.com/chromium/src/+/main/docs/pgo.md) |

The same check runs for each change. Compare the exact stripped binary with the released browser and PR in reversed run orders on each host. Recompute the official score from all 580 actions per session. Check pricing page load, first and warmed calls, report load and aggregation separately. Retain the browser logs, focused test results, geometry records, rendered frames and raw timings.

## Next engine decision

In an earlier trace using the same J8 executor and Cranelift sources as the PR, functions of 64 instructions or fewer awaiting initial compilation, deferred or pending accounted for 45.09% of sampled short dispatches in the first two iterations and 50.09% in the remaining eight, after weighting by suite duration. These are dispatch frequencies. They establish neither CPU savings nor coverage for any particular template. [Interpreter trace](https://github.com/sanderlingbrowser/sanderling/actions/runs/52945005621)

The completed census rejected the first straight-line template design. Its eligible calls accounted for an estimated 0.030% of action wall in the instrumented run. [Census and decision](first-tier.md)

The original pilot was to count complete straight-line leaf functions that actually execute repeatedly. Deduct the calls J8 already handles directly and instructions it already folds. If a common group consumes material time, prototype a first-tier path that executes the entire body with the normal JS frame and budget accounting. Compare a small set of shared templates with the existing threaded interpreter. A guard miss must resume at the first unexecuted operation. Measure cold startup and code size alongside the full benchmark. V8's Sparkplug and JavaScriptCore's baseline compiler describe related approaches that preserve compatible frames. [V8 Sparkplug](https://v8.dev/blog/sparkplug) · [JavaScriptCore tiers](https://webkit.org/blog/10308/speculation-in-javascriptcore/)

In parallel, measure the sender's serialization, transport and receiver decoding costs for real display lists. Rendering can dominate asynchronous phases on some suites. Sender and receiver can overlap, so their durations cannot be added as predicted savings. Check output equivalence before considering a production change. [Previous display measurements](../linux-display-work25/README.md) · [Current diagnostic](https://github.com/sanderlingbrowser/sanderling/actions/runs/52969374924)
