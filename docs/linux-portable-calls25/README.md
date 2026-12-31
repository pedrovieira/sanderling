# Shared J8 call records on Preview 25

Keeping call feedback local to each execution of shared machine code reduced pricing page load time by **1.93% against its parent**, with a 95% interval of 0.10% to 3.73% less time on the pricing VM. Against the published PR, pricing loaded 0.42% slower and aggregation took 3.91% longer. Both intervals include a gain and a loss. The experiment stays off PR #9. [Hosted comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/52948482338)

| Shared call records vs | Speedometer score | Pricing load | Cold pricing call | Warm pricing calls | Report load | Aggregation |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Published Preview 25 | +1.88% | −3.89% | +1.58% | −15.58% | +0.27% | +2.58% |
| Published PR #9 | +0.19% | +0.42% | −0.75% | +1.67% | +1.83% | +3.91% |
| PR #9 inlining on Preview 25 | +2.08% | +0.24% | +0.46% | +1.08% | −0.15% | +3.02% |
| Parent with native calls and direct traversal | +0.74% | −1.93% | +1.13% | −1.61% | −0.03% | +3.76% |

Positive score changes and negative time changes are faster. Each entry uses the geometric mean of within-round ratios. The score intervals span −0.88% to +4.72% against Preview 25, −2.45% to +2.91% against the published PR and −3.45% to +5.11% against the parent. Warm pricing took 16.49% less time with the rebased PR alone than with Preview 25. The published PR comparison for warmed pricing spans −1.57% to +5.03%. [All intervals](effects.csv)

The candidate scored a median **7.909** across ten sessions, with a best two-session host median of **9.025**. The 30-point goal remains open. Across five builds, five scoring VMs produced 50 complete Speedometer 3.1 sessions and 29,000 timed actions. Two more VMs ran 300 fresh pricing navigations and 200 fresh report navigations. Every page returned its expected answer. The published PR uses its original Preview 22 base and lockfile. The same-base PR comparison isolates its inlining work on Preview 25. [Every round](report.md) · [Revisions and executables](builds.csv)

## Cache behavior

The compiler records a 16-bit mask identifying which call sites use a checked local table. Code shared across pages looks up the table for the current execution. A changed target, unavailable table, or mismatched mask takes an existing fallback. The change adds no dependency. [Implementation](https://github.com/sanderlingbrowser/sanderling/commit/66b876e86339bd0698edd9c191e66dc3234b14f6)

The clean release build passed 41 Rust tests with two already ignored. It matched Preview 25 and its parent on 162 validated values over 18 browser navigations. A separate build with the compiler verifier enabled observed at least 737,280 direct hits and 43,958 misses in normal operation. Each of three forced conditions independently produced at least 737,280 metadata fallbacks and zero direct hits. Sparse call sites 0, 2 and 15 ran on fresh and reloaded code. These diagnostic counts do not contribute to Speedometer scores. [Clean browser checks](https://github.com/sanderlingbrowser/sanderling/actions/runs/52945404172) · [Four-mode diagnostic](https://github.com/sanderlingbrowser/sanderling/actions/runs/52945404284)

Two independently launched processes transferred compiled metadata for four functions. A 459-byte disk payload matched the parent byte for byte. The existing file build marker rejected the earlier build, and the new in-memory marker rejected the earlier transfer format. The scoring workflow also compared the same-base browser geometry, hit targets and captured pixels. [Transfer check](https://github.com/sanderlingbrowser/sanderling/actions/runs/52942960291) · [Rendering checks](https://github.com/sanderlingbrowser/sanderling/actions/runs/52948482338/job/163932017976)
