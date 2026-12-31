# Encoding and transport on PR #9

Keep the current typed transport. Across one unscored Speedometer 3.1 run, encoding the lists eligible for an owned-buffer transfer took **0.459% of action time**. TipTap contributed 60.3% of that fraction. The candidate would still have to send a message and handle its spatial data. [Hosted run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52969374924) · [Instrumented source](https://github.com/sanderlingbrowser/sanderling/blob/e4650b350f39d23efc610b849c521cba22107a8b/tools/trace_display44.py)

| Observed work in the existing browser | Share of action time |
| --- | ---: |
| Complete display-list sends | 2.953% |
| Encoding across all 1,021 timed sends | 0.983% |
| Complete sends satisfying the proposed eligibility rules | 1.016% |
| Encoding for those 210 sends | 0.459% |
| OS send for those 210 sends | 0.416% |

The eligible lists appeared in eight suites and represented 71.50% of serialized bytes. None would cross the measured transport fragmentation threshold. Forty appends needed more logical capacity. All forty still fit within their current rounded allocation size. Timing the receiver separately found eligible decoding overlapped 0.242% of action time, including partial intervals. The sender and receiver run concurrently.

The probe exercised the normal protocol and matched the reference on 59 geometry mutations and three complete rendered states. Analysis used all 1,160 phase windows, with equal weight per suite and iteration. The archived Python tools reproduced all three CSVs and the normalized JSON. The ZIP SHA-256 is `1f08791580543d85a87d39873c8e11f78a449b585d6b77f35dd60745419399d6`. Run `python tools/trace_display44.py review ARCHIVE.zip NEW_DIR` and `python tools/review_display_bytes.py ARCHIVE.zip` to replay the evidence. [Artifact](https://github.com/sanderlingbrowser/sanderling/actions/runs/52969374924/artifacts/18333360684)

A different workload with sustained encoding cost or many near-threshold transfers would warrant a fresh measurement. This diagnostic measured the current typed path. A measured speedup would require a clean implementation, output checks and a direct paired comparison.
