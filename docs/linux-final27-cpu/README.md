# Pricing call and return work on final Preview 27

The integrated PR spent an extra **2.74 ms of script-thread CPU per pricing call on invocations 2–4**. Sampling located 2.09 ms of that difference in three interpreter handlers. By calls 17–32 the PR used 0.97 ms less CPU per call. The first call took similar script CPU in the two builds. Report computation used less script CPU in the PR across every window. [Hosted profile](https://github.com/sanderlingbrowser/sanderling/actions/runs/53076303837)

| Calls | Pricing upstream | Pricing PR | Reports upstream | Reports PR |
|---|---:|---:|---:|---:|
| 1 | 7.300 | 7.250 | 28.175 | 23.088 |
| 2–4 | 5.742 | 8.483 | 14.129 | 9.746 |
| 5–16 | 7.488 | 6.673 | 13.690 | 9.178 |
| 17–32 | 5.063 | 4.095 | 13.468 | 9.031 |

Values are estimated user CPU milliseconds per checked invocation. The 75,529 retained samples cover 48 fresh processes on one AMD EPYC 7763 VM. Each process made 32 calls. The recorder alternated the two builds and excluded 100 µs plus measured clock drift from each end of each invocation. Each sample represented 200,003 ns of user CPU. The estimate includes leaves without a resolved name. [Counts and boundary sensitivity](windows-and-opcodes.csv)

| Pricing handler, calls 2–4 | Upstream samples | PR samples | Difference in estimated ms/call |
|---|---:|---:|---:|
| Call | 165 | 317 | +1.267 |
| Return | 77 | 136 | +0.492 |
| GetNamed | 81 | 121 | +0.333 |

The three handlers account for 76% of the sampled CPU difference in calls 2–4. Their combined contribution was 2.14 ms with untrimmed windows and 2.16 ms with 500 µs excluded at each end. A sample can fall in inlined code, and the number of visits to each handler was not measured. The [opcode definitions](https://github.com/sanderlingbrowser/sanderling/blob/dd8edb8c20e4f30c2d035167d7db294645b5600c/js/crates/j8bytecode/src/isa.rs) identify the three symbols.

Upstream is the [final-main rebuild](https://github.com/sanderlingbrowser/sanderling/commit/106361c387ee038aa06339f42010da6879d7ff9a). The [integrated PR](https://github.com/sanderlingbrowser/sanderling/commit/dd8edb8c20e4f30c2d035167d7db294645b5600c) includes both the J8 changes and a different native compiler profile. This single-machine comparison isolates neither change. The sampled workloads add boundary timestamps and run with perf attached. The [ordinary six-browser benchmark](https://github.com/sanderlingbrowser/sanderling/actions/runs/53032646370) measures elapsed time and includes the actual release download.

The first [capture](https://github.com/sanderlingbrowser/sanderling/actions/runs/53075749471) left one of its 48 processes without samples in the calculation window. The repeat waited for perf to acknowledge that sampling was enabled before releasing each HTTP response. All 1,536 calculations passed their result checks. Independent offline replay reproduced the ranking and per-launch tables, both symbol tables and the uncompressed contents of both sample tables. The verified [raw ZIP](https://github.com/sanderlingbrowser/sanderling/actions/runs/53076303837/artifacts/18375883328) has SHA-256 `498a11f963f742b57cfac9324ed89e3dd0503f4b143256c31e2b82e22e8d66e1`.

The [instruction-level breakdown](call-and-property-paths.md) maps the call and property-read samples to frame setup, slot reads and interpreter dispatch.
