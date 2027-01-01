# Reusing the compiler control-flow graph on Preview 28

Three GitHub-hosted Speedometer 3.1 visits produced 2,112 sampled J8 compiler jobs. On each job, the Preview 28 parent and the shared control-flow graph candidate emitted identical final Cranelift IR and machine bytes. The candidate spent 8.17% less elapsed time in the measured compiler passes (95% interval 4.58% to 11.63% less). This measurement excludes the final native backend and uses an instrumented browser. The uninstrumented browser trial measures page and suite performance. [Same-input diagnostic](https://github.com/sanderlingbrowser/sanderling/actions/runs/53083651806) · [Ordinary browser trial](https://github.com/sanderlingbrowser/sanderling/actions/runs/53086847894)

| Trial / original pass time | Paired change across workers | 95% interval |
|---|---:|---:|
| All sampled jobs | −8.17% | −11.63% to −4.58% |
| Original ran first | −16.87% | −25.96% to −6.66% |
| Trial ran first | +3.01% | −4.08% to +10.62% |
| Original received the cloned input | −9.01% | −13.72% to −4.05% |
| Trial received the cloned input | −7.02% | −13.27% to −0.32% |

The observer selected every eighth compiler job in each process, alternating execution order and which pipeline received a clone of the initial IR. Both sides lowered the exact same prepared function. Instrumentation timed the passes, then compared their final IR and emitted bytes outside the interval. The second pipeline benefited from running after the first. The interval from trial-first jobs includes zero. Across the three workers the overall changes were −8.82%, −6.53% and −9.14%. Host estimates use ratios of summed durations. The 95% interval uses the three host log ratios and two degrees of freedom. [Per-host data](compiler.json)

The window, store-sinking, integer and cleanup passes previously reconstructed the graph and traversal order individually. The candidate keeps both until a transformation changes the set of live blocks or a branch destination. Among the sampled jobs, 2,064 removed an unreachable block, 1,323 split a window edge, 1,494 changed an edge during store sinking, and 350 added blocks during integer conversion. A job may exercise several invalidations. Independent replay verified compiler records and normal viewport, suite and action identities for all three instrumented sessions. The diagnostic produced zero scored sessions. [Source change](https://github.com/sanderlingbrowser/sanderling/compare/20414e41bef50aa37f29c55dc0534ff372273e28...77222558c03f1af5c152067eb68b6b647d8337bc) · [Raw evidence](https://github.com/sanderlingbrowser/sanderling/actions/runs/53083651806/artifacts/18380850443)

The complete reviewed archive has SHA-256 `233e9f7b67dced42026d79e4dfb005b8d2be575e30841df49c415d154673fdc3`. Extract and run `python3 -B tools/review_flow28.py aggregate DIRECTORY` from the harness checkout. Independent replay matched every recorded compiler row and reproduced the timing intervals within 10⁻¹⁰ percentage points.
