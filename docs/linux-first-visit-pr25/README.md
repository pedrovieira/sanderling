# Script CPU at first use on Linux

**Hold further compiler scheduling changes.** The first 58 Speedometer actions spent 17.78% of sampled script CPU in interpreter handlers. The largest part, 10.14% of script CPU, ran before the first compilation request. Pending compilation was more prominent on the pricing page, where direct interpreter handlers accounted for 55.94% of script CPU. The corresponding total on reports was 19.28%.

[Hosted diagnostic](https://github.com/sanderlingbrowser/sanderling/actions/runs/52987628601) · [PR source](https://github.com/sanderlingbrowser/sanderling/tree/5ad306456edb9e5407ea2d3be5456102018d737c) · [Recorder and offline replay](https://github.com/sanderlingbrowser/sanderling/blob/b474e19659113aaeeb1f5ab72a1ee2ebb1eeaa4b/tools/trace_stage45.py)

| Share of retained Script# user CPU | First actions | Pricing | Reports |
|---|---:|---:|---:|
| Samples | 9,209 | 1,802 | 306 |
| Before first request | 10.14% | 18.31% | 9.48% |
| Initial compilation pending | 5.66% | 36.74% | 9.48% |
| Compiled, awaiting adoption | 0.90% | 0.89% | 0.33% |
| Interpreter fallback after installation | 1.08% | 0% | 0% |
| Generated methods | 10.46% | 4.44% | 4.90% |
| Shared launcher routines | 2.19% | 0% | 0.33% |
| J8 support functions | 23.49% | 4.50% | 38.89% |
| Visible recorder functions | 2.03% | 12.21% | 4.25% |
| Unresolved native samples | 4.57% | 12.15% | 10.46% |
| Other native code | 39.48% | 10.77% | 21.90% |

The percentage rows are disjoint. The first four sum to the interpreter share before rounding. Before-request work includes 162 first-action samples after startup deferral, 224 on pricing and 27 on reports. The other 772 first-action samples in that group had no recorded deferral. Each handler sample had a known stage at dispatch. J8 helpers and generated code never inherit the caller's stage.

The synchronous phases include 161 pre-request samples out of 433 in React Complex DOM and 116 of 514 in Angular Complex DOM. CodeMirror had 66 pending samples of 236. Chart.js had 67 of 459.

## Scope

One hosted VM ran 11 separate Sanderling processes. One started Speedometer 3.1 normally and captured the first occurrence of all 116 sync and async measures. Setup could already have compiled code. The observer collected no score. A 1,000,261 ns margin on each side excluded 676 boundary samples. Ten short measures had no interior left. The retained intervals covered 3,967.1 ms without overlap. The other launches loaded each business page in five fresh processes. Each page interval ran from delivery of the unchanged document through process exit. Chrome and J8 answers matched.

Percentages divide by all retained Script# user-mode CPU samples in that column, pooled across the five launches for each business page. The sampling period was 333,331 ns. Compiler workers can run concurrently and their time is excluded. The visible recorder share is a lower bound because timing calls and formatting can appear elsewhere. Tracing may alter the queue. Pricing's pending share ranged from 33.78% to 39.72%. Reports had just one ready sample.

## Decision

Pending means the first request still lacked a result at dispatch. Its 521 first-action samples include queueing, compilation and publication delays. The recorder cannot identify which job displaced another or how much earlier its code could run. The [earlier queue study](https://github.com/sanderlingbrowser/sanderling/blob/b474e19659113aaeeb1f5ab72a1ee2ebb1eeaa4b/docs/linux-combined-calls25/queue.md) found equal numbers of same-phase wins and losses under the proposed tie-break and zero subsequently adopted pricing alternatives. Only 83 first-action samples had completed code awaiting pickup. These observations support no new scheduling patch. A change would need job-specific evidence tying a removable delay to interpreter CPU in the same action.

## Verification

Artifact `linux-stage45-C`, ID `18340028015`, SHA-256 `2fc1e47aa56567828562dc84ecc5fbaf88cc3f6fb4969d613b4a62e5e40fd018`. The ZIP digest and CRCs matched. All 98 manifest files, source inputs, harness hashes and saved results were independently rechecked. From the extracted artifact root run

```sh
sha256sum -c trace.sha256
python3 trace_stage45.py review stage45
```
