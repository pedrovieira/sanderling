# Time spent building and sending display lists

The combined Preview 25 experiment spent **3.97% of action time building display lists and 3.98% sending them**. During asynchronous phases the shares were 10.82% and 10.24%. These are elapsed times from an instrumented Linux build. The benchmark was unmodified and the run supplies no performance score. [Hosted trace](https://github.com/sanderlingbrowser/sanderling/actions/runs/52952800678)

| Operation | All action time | Synchronous phases | Asynchronous phases |
| --- | ---: | ---: | ---: |
| Build display list | 3.97% | 0.28% | 10.82% |
| Send display list | 3.98% | 0.27% | 10.24% |
| Build stacking tree | 3.53% | 0.10% | 8.27% |

Each of the 200 suite and iteration combinations has equal weight. The collector matched all 1,160 official phase intervals to the browser's monotonic timestamps. The build interval covers the display-list builder. The send interval covers the paint API call, which includes channel creation, metadata handling and sending the payload. The trace cannot distinguish their individual costs. [Collector](https://github.com/sanderlingbrowser/sanderling/blob/ccd5f0d4eae2a3f14002439e089612d6369b766e/tools/trace_display39.py) · [Paint API](https://github.com/sanderlingbrowser/sanderling/blob/79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d/engine/servo-paint-api/lib.rs)

Of 2,101 complete build/send pairs, 1,018 fit inside an action phase. Of the 1,008 asynchronous pairs in that group, 979 lists visited a mixture of clean and dirty fragments, 20 visited only dirty fragments, and nine visited only clean fragments. The mixed lists visited 1,620,144 clean fragments. Their total duration cannot be assigned to those fragments, since each list also processed dirty content. Skipping the nine entirely clean lists would cover only 0.43 ms of building and 0.66 ms of sending across the run. [Breakdown](cohorts.csv)

The reviewer matched each build to its layout generation and checked nested spans, fixture geometry, raw logs and archive hashes. To reproduce the tables, download `linux-display-work-C` from the hosted run, then run `python tools/review_display39.py review linux-display-work-C.zip review-output` in the benchmark checkout. [Offline reviewer](https://github.com/sanderlingbrowser/sanderling/blob/ccd5f0d4eae2a3f14002439e089612d6369b766e/tools/review_display39.py)
