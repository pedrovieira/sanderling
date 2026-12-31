# Report processing on Preview 27

These measurements use the [initial Preview 27 main](https://github.com/sanderlingbrowser/sanderling/commit/0ec50c8dbf697ed7217f7ac93bbfc2d237360130). The [final Preview 27 integration](../linux-final-preview27/integration.md) includes a later upstream renderer and compiler profile.

The [four-runner diagnostic](https://github.com/sanderlingbrowser/sanderling/actions/runs/53028345068) found **no consistent shift toward validation or aggregation in M relative to W**. M is the Preview 27 PR build, W the earlier Preview 25 PR, and Y upstream Preview 27. Repeated reports took 1.5% longer in M than W, with a 95% interval from −4.4% to +7.8%. Against Y, M took 29.7% less time. Its advantage appeared in the aggregation stage at both batch sizes.

Earlier [fresh navigations](https://github.com/sanderlingbrowser/sanderling/actions/runs/53020223864) with the same M and W executables measured 22.7% longer report computation in M [+16.8%, +28.8%] and 16.3% longer first pricing calls [+11.2%, +21.5%]. Those pages run once during loading via `--measure`. The diagnostic uses visible browser sessions, evaluates after navigation and averages many repetitions together. It cannot isolate the first invocation. A follow-up should retain the original interleaved loop and fresh process, recording the first result separately from subsequent calls under the same launch mode.

## Ordinary work

Times are mean milliseconds per repetition. Each report repetition validates and aggregates 6,000 entries. Every pricing visit checks 96 repetitions and every report visit checks 32. C is the runner’s Chrome 158.0.8127.88. Negative changes mean shorter times.

| Browser | Pricing | Reports | Pricing vs C | Reports vs C |
|---|---:|---:|---:|---:|
| W · PR Preview 25 | 2.46 | 8.44 | +263.9% [+168.9, +392.4] | +85.4% [+64.0, +109.6] |
| Y · upstream Preview 27 | 2.81 | 12.16 | +313.7% [+220.1, +434.9] | +167.8% [+135.6, +204.4] |
| M · PR Preview 27 | 2.45 | 8.52 | +259.3% [+179.7, +361.7] | +88.2% [+63.8, +116.3] |
| C · Chrome | 0.72 | 4.58 | reference | reference |

## Where the time went

`read` parses JSON and validates the result. `add` updates daily totals and per-platform and version counts. The last two rows compare the balance between these stages within each browser. The small M/W changes switch direction between widths.

| Work | M/W | M/Y |
|---|---:|---:|
| Pricing | −1.3% [−9.6, +7.8] | −13.2% [−17.1, −9.0] |
| Reports | +1.5% [−4.4, +7.8] | −29.7% [−34.9, −24.1] |
| Read 24 | −0.4% [−2.1, +1.4] | +5.8% [−5.9, +19.0] |
| Add 24 | +0.4% [−0.6, +1.3] | −63.8% [−66.9, −60.3] |
| Read 96 | +1.0% [−3.4, +5.6] | +3.2% [−0.9, +7.4] |
| Add 96 | −0.3% [−6.8, +6.6] | −67.7% [−68.2, −67.2] |
| Read/add ratio 24 | −0.8% [−2.1, +0.6] | +192.1% [+183.8, +200.7] |
| Read/add ratio 96 | +1.3% [−1.1, +3.7] | +219.6% [+207.8, +231.9] |

## Effect of taking measurements

The [probe](https://github.com/sanderlingbrowser/sanderling/blob/143c70e0cb8f17ded4aab6c5541878685e929e2d/tools/prepare_business_inspector.py) uses the repository’s [original functions](https://github.com/sanderlingbrowser/sanderling/blob/143c70e0cb8f17ded4aab6c5541878685e929e2d/metrics/counts.js). Batching allocates a pending array, retains up to 24 or 96 parsed objects and separates reads from updates. This changes object lifetimes and interleaving. The no-clock control keeps the same batch structure and outer timer with inner clocks disabled. Other time includes setup, checking and loop overhead.

| Build | Width | No clocks | Timed | Read | Add | Other | Batch vs ordinary | Timed vs no clocks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| W | 24 | 7.92 | 7.96 | 5.59 | 2.16 | 0.21 | −5.9% | +0.2% [−1.7, +2.1] |
| W | 96 | 7.81 | 7.23 | 5.22 | 1.84 | 0.17 | −7.8% | −7.0% [−12.6, −1.1] |
| Y | 24 | 11.35 | 11.32 | 5.21 | 5.93 | 0.18 | −6.3% | −0.1% [−3.6, +3.4] |
| Y | 96 | 11.44 | 10.99 | 5.14 | 5.71 | 0.14 | −6.1% | −4.6% [−10.2, +1.4] |
| M | 24 | 7.79 | 7.96 | 5.56 | 2.17 | 0.22 | −8.7% | +1.7% [−2.3, +5.7] |
| M | 96 | 7.93 | 7.32 | 5.29 | 1.84 | 0.19 | −7.9% | −7.6% [−10.9, −4.0] |
| C | 24 | 4.02 | 4.18 | 2.62 | 1.43 | 0.13 | −11.5% | +3.2% [−7.5, +15.2] |
| C | 96 | 4.49 | 4.76 | 2.97 | 1.65 | 0.13 | −4.0% | +5.1% [−1.8, +12.4] |

For M, batching alone reduced measured time by about 8%. Turning on the stage clocks at width 96 changed it by another −7.6%. These differences include compilation, ordering and run variation. Subtracting a fixed timer cost would give misleading estimates. The stage timings apply only to the corresponding batched loop.

## Chrome profile scope

The [runner](https://github.com/sanderlingbrowser/sanderling/blob/143c70e0cb8f17ded4aab6c5541878685e929e2d/tools/inspect_business.mjs) uses MCP for Sanderling and CDP for Chrome. Timings come from clocks inside the page. Chrome alone had eight additional profiled visits per workload, always after the page’s ordinary measurements. Those visits are excluded from every table. Their times differed from the ordinary Chrome visits by +21.3% [−5.8%, +56.2%] on pricing and −11.8% [−15.1%, −8.3%] on reports.

Of 1,025 report samples, 562 had `read` and 241 had `add` as the closest recognized workload ancestor. Of 2,608 pricing samples, 1,566 had a quote function and 867 a run function. The median recorded sampling interval was 1,067 μs on reports and 13 μs on pricing. Pricing had 1,948 intervals below 50 μs including four negative values. These counts cannot establish CPU time shares or identify Sanderling’s hot functions.

## Review

The four hosted Linux jobs ran rotating browser orders and their reverses. Within each job we averaged paired log time ratios across the two orders. Intervals use the four job estimates with equal weights and Student t with three degrees of freedom, without multiplicity adjustment. Each table gives percentage changes and 95% intervals where shown.

Offline replay verified the [five archive digests](receipts.csv), matching binaries and probe files, exact visit order, all 208 incremental records against final records, and 16 Chrome call trees. It reproduced the [hosted summary](https://github.com/sanderlingbrowser/sanderling/actions/runs/53028345068/artifacts/18355707385). The [earlier incomplete run](https://github.com/sanderlingbrowser/sanderling/actions/runs/53028028813) contributes no observations. See [stage times](stages.csv), [effects](effects.csv), [per-runner estimates](hosts.csv), [visit timings](visits.csv), [Chrome profiles](profiles.csv) and [binary hashes](verified.json).
