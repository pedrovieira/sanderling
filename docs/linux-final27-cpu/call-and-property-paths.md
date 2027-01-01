# Where the extra pricing samples landed

On pricing calls 2–4, the integrated PR spent extra interpreter time along the ordinary JavaScript closure-call path. Its `Call` handler collected 317 samples against 165 for the upstream rebuild. The difference covered eligibility checks, call feedback, callee-frame setup and the handoff to the next opcode. In `GetNamed`, the largest difference was in the handoff after reading the property. [Full profile and build identities](README.md)

| Sampled region during calls 2–4 | Upstream | PR | PR minus upstream |
|---|---:|---:|---:|
| **Call** | **165** | **317** | **+152** |
| Entry, budget, callee and native discriminator | 23 | 59 | +36 |
| Closure, prepared code and frame eligibility | 43 | 86 | +43 |
| Optional call-site feedback | 0 | 22 | +22 |
| Receiver and register window initialization | 24 | 18 | −6 |
| Leading ContextOf and entry PC | 20 | 39 | +19 |
| Write callee frame | 7 | 20 | +13 |
| Reload callee and dispatch next handler | 48 | 71 | +23 |
| Native argument and helper selection, identified blocks | 0 | 0 | 0 |
| Other or unresolved offsets | 0 | 2 | +2 |
| **GetNamed** | **81** | **121** | **+40** |
| Instruction cache entry and receiver type | 26 | 25 | −1 |
| Object and cached shape tests | 20 | 34 | +14 |
| Slot lookup and result checks | 11 | 12 | +1 |
| Dispatch next handler | 14 | 37 | +23 |
| Other or unresolved offsets | 10 | 13 | +3 |

Each column covers eight processes and 24 invocations. One hit corresponds to approximately 0.00833 ms per invocation. Checks and their exit branches share blocks, so a hit on an eligibility check does not identify the eventual branch outcome. The table covers instructions inside the two named handlers only. Any time spent in a separate slow-path function is outside these symbol counts. Zero samples in native-helper selection gives no exact invocation count.

The register initialization ranges contain the argument/register bounds and the fill stores. The callee-frame ranges include the contiguous frame-field stores and frame-length update. Next-opcode dispatch includes loading the callee's instruction and handler, advancing the PC, decrementing the budget and transferring control. For `GetNamed`, the slot ranges include in-object and out-of-line slot loads visible on the principal cached path. Secondary paths with ambiguous inlined operations remain in the final row. [Call preparation](https://github.com/sanderlingbrowser/sanderling/blob/dd8edb8c20e4f30c2d035167d7db294645b5600c/js/crates/j8executor/src/lib.rs#L1656) · [Threaded dispatch and call handling](https://github.com/sanderlingbrowser/sanderling/blob/dd8edb8c20e4f30c2d035167d7db294645b5600c/js/crates/j8executor/src/interp.rs#L1770)

Each sampled ELF instruction address was resolved against its build's verified sized symbol and disassembled instruction boundary. The offset table includes the actual instruction bytes from that executable. Register allocation and block placement differ between the builds. Only 9 of the 165 upstream `Call` samples and 17 of the 317 PR samples had identical instruction bytes at the same function offset in the other build. For `GetNamed` the counts were 20 on either side. Moving the same source operation can change its bytes and position. [All sampled offsets and bytes](opcode-offsets.csv) · [Time-window counts](opcode-blocks.csv)

Count successful ordinary closure-frame entries, failed eligibility checks and entries into machine code across calls 1–4 and 17–32 to establish whether the PR executes more interpreter work. Samples alone cannot distinguish extra visits from cost per visit. This single-worker comparison covers the integrated Linux-profile PR and the final-main rebuild. Neither the published PR on Preview 25 nor the isolated shared-profile J8 build was sampled.
