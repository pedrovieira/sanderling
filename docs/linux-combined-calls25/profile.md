# Where the interpreter still runs

On the combined native-call and layout build, 12,951 of 20,845 sampled short interpreter operations in warm actions ran before the function's first compilation request. That's 62.13% of entries, or 67.16% when each suite and iteration contributes according to dispatches per millisecond. Only 0.64% of the weighted warm entries were waiting for a completed first compilation to install. The trace covers all 580 official actions and uses the original JavaScript workloads. The instrumented executable supplies no benchmark score. [Hosted trace](https://github.com/sanderlingbrowser/sanderling/actions/runs/52945005621)

| Iterations | Entries in timed actions | Entries before first request | Before first request, weighted | First compiler job still running, weighted |
| --- | ---: | ---: | ---: | ---: |
| 1–2 | 28,686 | 8,684 | 31.98% | 52.90% |
| 3–10 | 20,845 | 12,951 | 67.16% | 11.38% |

In 15 of the 20 suites, functions awaiting their first compilation request accounted for over half of the weighted warm entries. Among those operations, register moves contributed 20.77%, named property reads 11.31% and context loads 8.48%. These are dispatch frequencies. A short move and a property read can take different amounts of CPU time. The recorder sampled one entry in roughly 4,096 and matched its timestamp against the benchmark's 1,160 synchronous and asynchronous action intervals. [Recorder and offline reviewer](https://github.com/sanderlingbrowser/sanderling/blob/e1fcba6257e86ea746d1491101cb66c69932668d/tools/trace_short38.py)

The trace cannot distinguish many one-shot functions from repeated calls to fewer functions. J8 combines calls and loop back edges when it decides whether to request compilation. Separating those counts by function lifetime would show which case accounts for the sampled work. An earlier trial already let calls write directly into a fresh result window, including when an expression discarded the result. [J8 scheduling code](https://github.com/sanderlingbrowser/sanderling/blob/79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d/js/crates/j8executor/src/machine.rs) · [Earlier call-window experiment](https://github.com/sanderlingbrowser/sanderling/commit/568a864d2db19105a751ba4fd38f9bbf3c16a7e7)

## Native sampling limits

A separate run sampled user CPU in the browser's script process. The independent leaf export placed style and layout code at 6.59% of synchronous wall time and 26.69% of asynchronous wall time. Allocator leaves accounted for 3.45% and 5.49% respectively. The estimates cap script CPU at phase duration per thread and weight all 200 suite-iteration cells equally. They do not include time spent on other browser processes. [Hosted native sampling run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52944717971)

The caller check failed. All 23,544 sample headers matched across both exports, but 7,764 of the 8,011 timed script samples had an empty stack. Only eight had a second frame, all in system libraries. None identified a browser caller, so the data cannot identify which operation caused an allocation or forced a layout.
