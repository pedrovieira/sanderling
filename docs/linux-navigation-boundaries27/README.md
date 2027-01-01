# Where the network helper starts during a blank navigation

In 288 ordinary visits per browser, a network helper was present in every released Preview 27 and J8 candidate process tree. No such process appeared in the previous PR's samples. Every observed helper started before the test server handled the HTTP request. For the J8 candidate the median lower and upper bounds on creation were 32.09 and 22.09 ms before the handler. This timing leaves open how much of the helper's initialization overlapped other work.

The ordinary J8 candidate took **6.31 ms longer** to load the 37-byte static page than the existing PR [4.66, 7.96]. Each trial ran one of the three original Linux executables in a fresh process. Twelve GitHub workers ran 24 blocks apiece, pairing ordinary and instrumented launches in counterbalanced order. All 1,728 visits returned the expected title. [Hosted run](https://github.com/sanderlingbrowser/sanderling/actions/runs/53077853123)

## Clock matching and measurement effects

The runner-only recorder retained the monotonic clock values returned on the browser's main thread and removed its own loader variables before the browser could start children. For **all 864 instrumented visits**, the browser’s reported startup and load durations matched one unique triple of nanosecond readings. The HTTP server recorded entry to its GET handler and the return from writing the response on the same clock.

The recorder passed eleven of twelve prespecified equivalence tests. The J8 candidate versus shipped Preview 27 differential load shift was −0.82 ms, with a 90% interval of −3.05 to +1.40 ms. This crossed the −2.50 ms margin. The other eleven intervals fit inside ±2.50 ms. We therefore stopped at descriptive timings. The measured ordinary regression has not been assigned to a browser phase.

| J8 candidate vs existing PR | Difference, ms | 95% interval, ms |
|---|---:|---:|
| Ordinary page request through load complete | +6.31 | +4.66 to +7.96 |
| Instrumented page request through load complete | +4.29 | +3.15 to +5.43 |
| Instrumented page request to HTTP handler entry | +1.35 | +0.25 to +2.45 |
| Instrumented handler entry through return from response write | +0.00 | −0.01 to +0.01 |
| Instrumented response write return through load complete | +4.02 | +2.26 to +5.78 |

The arithmetic estimate averages the median paired block difference on each worker. The medians for separate phases need not sum to the median total. Phase times sum to the reported request-to-load duration on every individual instrumented visit. The response-write timestamp marks a local socket write returning.

## Process inventory

The runner read process roles from a descendant snapshot 450 ms after the response. Kernel start times from `/proc/PID/stat` have 10 ms tick resolution. The bounds include that tick and the measured BOOTTIME/monotonic clock conversion uncertainty. They date process creation. A single snapshot can miss processes that exited sooner.

| Instrumented network helper starts relative to browser request | Entirely before | Overlapping request tick | Entirely after |
|---|---:|---:|---:|
| J8 candidate | 42 | 235 | 11 |
| Shipped Preview 27 | 56 | 216 | 16 |

The helper was already present before the HTTP handler in every ordinary and instrumented Preview 27 visit, including all of the cases whose tick overlapped the browser request. Further changes to startup or isolation would require a measurement of actual blocking. [Worker-level perturbation and timing intervals](effects.csv) · [All process bounds by role](process-starts.csv) · [Recorder](https://github.com/sanderlingbrowser/sanderling/blob/9f0da359719e3553c85b64b431d015dbddec61b5/tools/navigation_boundaries.py) · [Individual clock and HTTP receipts](https://github.com/sanderlingbrowser/sanderling/actions/runs/53077853123)
