# Which action phases constrain the combined browser?

The published receipts contain 14 sessions of the same [combined browser](https://github.com/sanderlingbrowser/sanderling/commit/bc814c5513e34ce88f1eb15756bf1b88374352f0), two per Linux runner. Each session includes 580 actions. Synchronous work accounted for 64.63% of suite-weighted time in the [first study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53000167711) and 63.94% in the [second](https://github.com/sanderlingbrowser/sanderling/actions/runs/53000891202). JavaScript can execute in either phase.

| Study | Runner | Sync | Async | Set sync to zero | Set async to zero |
|---|---:|---:|---:|---:|---:|
| Three builds | 1000000679 | 65.70% | 34.30% | 25.95 | 10.36 |
| Three builds | 1000000680 | 63.44% | 36.56% | 16.82 | 7.95 |
| Three builds | 1000000687 | 64.74% | 35.26% | 27.64 | 11.92 |
| Four builds | 1000000690 | 64.60% | 35.40% | 31.69 | 13.89 |
| Four builds | 1000000691 | 62.14% | 37.86% | 37.45 | 19.31 |
| Four builds | 1000000692 | 64.71% | 35.29% | 26.48 | 11.49 |
| Four builds | 1000000693 | 64.32% | 35.68% | 31.22 | 13.86 |

The last two columns are algebraic bounds on a change confined to one phase. They hold the other phase at its measured duration, recompute each iteration from the geometric mean of 20 suite totals, then average across iterations and the two sessions on that host. Only 6 of 14 sessions would reach 30 if synchronous time vanished. All 14 remain below 20 if asynchronous time vanishes. These extremes give no estimate of a practical optimization’s gain.

For the phase percentages, every suite and iteration gets equal weight. An action contributes its measured share of its suite’s duration. Weighting iterations by their recorded score gives almost the same synchronous shares (64.60% and 63.91%). The largest differences are between suites. Perf-Dashboard spent 97% of its time in sync, while TodoMVC-Svelte spent about 12%.

Across 12 TodoMVC implementations, adding 100 items accounted for 28.18% and 28.12% of all suite-weighted wall time. Roughly 17 points came from the synchronous phase and 11 points from the asynchronous phase. Completing items accounted for 19.75% and 20.05%, deleting them for 12.06% and 11.83%.

## Why collect call stacks?

Two older Linux samples preserved the same J8 machine dispatcher and Cranelift source as the combined browser. They predate its Servo and WebIDL changes. A 16 KiB DWARF capture recovered zero browser callers among 8,011 timed script samples. Its only eight second frames were in libc or libm. The earlier capture retained only leaves. Their measured instruction locations identify candidates for follow-up.

| Script-thread leaf family | 1eb38e5, 28,506 samples | 79597cf, 8,011 samples |
|---|---:|---:|
| J8 runtime, interpreter and anonymous JIT ranges | 45.17% | 46.71% |
| Layout, style and reflow | 14.70% | 11.75% |
| DOM, bridge and parser | 11.80% | 12.13% |
| Native allocator | 4.30% | 3.96% |
| Recognized GC and tracing | 0.40% | 0.35% |
| Other and unresolved native | 9.73% | 9.31% |

Percentages estimate on-CPU user time on one script thread divided by all measured action wall time, averaged across suite-iteration pairs. Sample counts are converted to time with each recorder’s fixed period and capped at the matching suite, iteration and phase duration. Non-script time, scheduling and waiting explain part of the remainder. Counts do not identify the source of a blocked call or the owner of an allocation.

The J8 group contributed 8.75 and 10.10 percentage points during async alone. It consumed 77–79% of TodoMVC-React-Redux wall time, while DOM, bridge and parser instructions reached 39–40% in TodoMVC-jQuery. Async layout and style were particularly visible in TodoMVC-Svelte (33–35%). Prioritize an operation that crosses several frameworks. A getter or dispatcher can appear to dominate inclusively because the application runs beneath it.

## Reproduction

The offline scripts use Python’s standard library. In a directory containing the two studies under `three/receipts`, `three/hosted`, `receipts` and `hosted`, use the following commands with the original archive paths.

    python3 official_mix.py . output
    python3 review_gap47.py linux-process25.zip old-leaves
    python3 review_gap47.py stacks35.zip old-control

`official-hosts.csv` and `official-sessions.csv` keep each runner and session separate. The action CSVs show phase contributions and the first-order contribution to the score for a proportional reduction in that action’s duration. The seven production receipt digests and browser executable digest are pinned in the script.
