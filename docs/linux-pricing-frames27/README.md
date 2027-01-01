# Pricing frames and JIT transfers on E and W

The first two pricing invocations opened exactly 73,710 interpreted frames apiece in both counter builds, on every visit. On the second call, both submitted 128 JIT jobs and completed zero installations or interpreter-to-machine transfers. The second call averaged 8.94 ms in E and 6.97 ms in W with counters, a paired increase of 25.93% across hosts (95% interval +6.09% to +49.48%). Clean executables running the unchanged series averaged 8.60 ms and 6.43 ms, with a paired increase of 26.62% (−6.06% to +70.65%). [Hosted measurement](https://github.com/sanderlingbrowser/sanderling/actions/runs/53078520154) · [Per-invocation controls](individual-calls.csv)

E is the J8 changes on final Preview 27 with the shared compiler profile. W is the published PR #9 head on Preview 25 with the Linux profile. Both also differ in upstream code. The first invocation in each observer used 72,966 short, 271 in-place and 473 generic ordinary interpreted entries. The second used 72,953 short and 757 in-place. Neither observer submitted any JIT job during the first call. [Disposable overlay and build](https://github.com/sanderlingbrowser/sanderling/actions/runs/53077982669)

| Calls | W interpreted frames per call | E interpreted frames per call | W interpreter-to-machine transfers per call | E interpreter-to-machine transfers per call |
|---|---:|---:|---:|---:|
| 1 | 73,710 | 73,710 | 0 | 0 |
| 2–4 | 73,350.8 | 73,051.4 | 4.32 | 5.22 |
| 5–16 | 60,878.9 | 61,043.7 | 28.04 | 27.47 |
| 17–32 | 39,810.6 | 40,986.1 | 61.46 | 59.27 |

For calls 2–4, E minus W was −299 interpreted frames per call (95% interval −742 to +143) and +0.90 interpreter-to-machine transfers (−1.17 to +2.96). The first job was requested in invocation 2 in all 64 observer visits. First installation was in invocation 3, 4 or 6. Median elapsed time from the first marker to the first request and installation was 6.53 and 16.37 ms for W, and 7.43 and 19.75 ms for E. Those timestamps include the JavaScript that ran before the event. They cannot be paired to obtain the queue delay of a specific job. The experiment recorded no replacement requests within the marked interval. [Counts and intervals](counts.csv) · [Compiler events](event-milestones.csv)

| Clean or counted E/W comparison | First call | Calls 2–4 | Calls 5–16 | Calls 17–32 |
|---|---:|---:|---:|---:|
| Unchanged series, clean binaries | +10.05% | +19.19% | +13.03% | +6.57% |
| Marked series, clean binaries | +17.47% | +29.12% | +9.67% | +4.18% |
| Marked series, counter binaries | +12.22% | +19.20% | +15.39% | +2.95% |

Across calls 2–4, the marked clean and instrumented E/W estimates differed by 9.92 percentage points. The ratio of the two paired ratios was −7.68% (−22.05% to +9.34%). The interval spans changes larger than the 10-point sensitivity cutoff. The original page's first call took 17.57% longer in E (+7.71% to +28.33%), while its warm aggregate changed −0.86% (−6.12% to +4.69%). Pooling six workers from earlier clean studies produced +10.93% and +3.42% respectively. Four workers alone provide limited precision, particularly for small warm differences. [All timing controls](effects.csv) · [Earlier unmodified packages](../linux-final-preview27/results.md)

The second-call result directs attention to work done per interpreted operation and per job submission. Altering the global tier-up threshold has no support from these counts. The interpreter transfer counter increments at the generated-code launcher. Compiled calls inside generated code, inlining, and the separate built-in callback shortcut are outside its coverage. The fixture makes up to 256 Array.from mapper callbacks per invocation. The A/Z native sampling identified call and dispatch instructions in a separate pair of builds. Its program counters cannot establish how E and W divide their time. [A/Z native sampling](../linux-final27-cpu/README.md)

The four GitHub-hosted Linux workers ran eight balanced blocks each. The hardware included two AMD EPYC 9V45 workers, one Intel Xeon Platinum 8573C and one Xeon 6975P-C. Each block launched eight fresh processes across the original pricing page, unmarked series, marked clean series and marked counter series for each build. Replay validated 256 process receipts, 2,048 counter invocations and 31,731 compiler events, plus all answer checks and build, fixture and worker identities. Confidence intervals use four independent host means with three degrees of freedom. The raw archive SHA-256 is `9b9f9b67caa1e8009b78e32225fc553c80a5bbe4401a249cb633aa9fb9d3c765`. Extract and run `python3 -B tools/pricing_frames27.py review DIRECTORY`. All call and event rows matched independent replay byte-for-byte. The maximum difference in timing percentages across platforms was 7.2 × 10⁻¹⁵ percentage points. [Raw data](https://github.com/sanderlingbrowser/sanderling/actions/runs/53078520154/artifacts/18376294351)
