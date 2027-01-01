# Time outside the report calculation

The candidate with the shared compiler profile added 11.33 ms to the mean report page load relative to the existing PR. The report calculation accounted for 4.43 ms. The other 6.90 ms fell outside its timer. On the matched source rebuild, the candidate shortened the load by 7.52 ms and the calculation by 5.72 ms.

| Candidate and reference | Workers | Change in navigation, ms | Change in calculation, ms | Remaining difference, ms |
|---|---:|---:|---:|---:|
| J8 + shared profile E vs existing PR W | 6 | +11.33 [8.01, 14.65] | +4.43 [3.07, 5.80] | +6.90 [4.32, 9.47] |
| J8 + shared profile E vs matched rebuild Z | 6 | −7.52 [−10.84, −4.20] | −5.72 [−8.10, −3.34] | −1.80 [−4.86, 1.26] |
| J8 + shared profile E vs shipped Preview 27 C | 3 | −9.39 [−23.29, 4.52] | −5.29 [−8.35, −2.24] | −4.09 [−20.54, 12.36] |
| Full PR A vs existing PR W | 9 | +14.54 [9.04, 20.04] | +5.31 [4.18, 6.43] | +9.24 [4.26, 14.21] |

Each visit runs the original report calculation once during navigation. The page clock measures its synchronous execution. The browser measures elapsed time from its recorded request to its load-complete event. We subtracted the two durations within each visit, paired builds by measurement round, averaged the 40 differences per worker, and estimated the mean and 95% t interval across workers. The remainder can include process startup after the recorded request, parsing and compiling the script, network scheduling and load notification. These measurements do not distinguish those contributions. Milliseconds here are arithmetic differences. The percentages in the main comparison use paired log ratios.

[Page workload](https://github.com/sanderlingbrowser/sanderling/blob/f96459fac712c45571b5762792c58529e6a30d0d/tools/bench_engine.py) · [Browser load clock](https://github.com/sanderlingbrowser/sanderling/blob/106361c387ee038aa06339f42010da6879d7ff9a/src/browser.rs#L921) · [All estimates](report-costs.csv)
