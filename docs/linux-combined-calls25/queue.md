# J8 queue tie-break on the combined Preview 25 control

**Park the candidate.** The proposed rule would change 571 of 4,563 guarded JS dequeues. All of those opportunities occurred in the first two iterations. The alternate job and the displaced job were equally likely to be adopted in the same action phase. Pricing produced no subsequently adopted alternatives. Reports had no eligible tie. This evidence does not justify an additional production build.

[Hosted run 52955107556](https://github.com/sanderlingbrowser/sanderling/actions/runs/52955107556) used [C](https://github.com/sanderlingbrowser/sanderling/tree/79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d), the [pinned workflow](https://github.com/sanderlingbrowser/sanderling/blob/2e66ce5461eea4ca06b50873707142bd74046b5f/.github/workflows/speedometer-queue-work.yml), the [probe and reviewer](https://github.com/sanderlingbrowser/sanderling/blob/2e66ce5461eea4ca06b50873707142bd74046b5f/tools/trace_queue42.py) and [official Speedometer 3.1](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a). The [original scheduler](https://github.com/sanderlingbrowser/sanderling/blob/79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d/js/crates/j8cranelift/src/lib.rs#L222-L327) made every actual selection. No new policy was executed or scored.

## Absolute delays

All values below are independent medians in ms. Grouping uses enqueue time. Each recorded job completed queue, worker and publication stages. Uptake is measured only when installation began. A job without a matched adoption may have stopped being needed.

| Enqueued cohort | Jobs | Wait for dequeue | Enqueue to worker | Compile | Finish to publication | Enqueue to publication | Publication to adoption | Adopted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Official actions, foreground first | 3,412 | 39.757 | 39.770 | 2.258 | 0.620 | 48.495 | 9.549 | 2,080 |
| Official actions, replacements | 1,624 | 0.044 | 0.056 | 7.991 | 0.056 | 12.973 | 0.636 | 1,225 |
| Pricing, foreground first | 411 | 260.353 | 260.357 | 0.585 | 2.113 | 263.470 | 3.961 | 50 |
| Reports, foreground first | 5 | 0.809 | 0.816 | 6.332 | 0.050 | 8.153 | 0.244 | 4 |

For the in-action first jobs, the 90th percentile was 226.593 ms to dequeue, 10.497 ms compiling and 236.867 ms to publication. These waits run concurrently across jobs. Logging and scheduler observation can delay both threads. The ready timestamp follows slot publication, so adoption can race that record. All 13 negative in-action lags belonged to replacements and were retained.

## Choices under the original scheduler

Once work has reached zero, additional hurry requests increment a saturating counter for foreground first jobs. The probe compares the oldest minimum-rank winner with the most requested eligible job in the leading group of that same rank. Any ineligible member of that rank ends the group. Equal demand preserves FIFO. The bounded shadow rule reserves the next dequeue for the ordinary winner after a changed decision. It uses the real queues, including their unchanged contents and the decisions outside official actions. It cannot predict how actual promotions would reshape later choices.

| Decision window | JS dequeues | Eligible ties | Different unrestricted | Different bounded | Distinct bounded alternatives | Later hurry | Adopted at any time |
|---|---:|---:|---:|---:|---:|---:|---:|
| Official sync | 3,512 | 1,212 | 682 | 419 | 255 | 95 | 173 |
| Official async | 1,051 | 401 | 252 | 152 | 91 | 22 | 67 |
| Official combined | 4,563 | 1,613 | 934 | 571 | 337 | 111 | 234 |
| Pricing, whole process | 411 | 394 | 91 | 50 | 14 | 0 | 0 |
| Reports, whole process | 5 | 0 | 0 | 0 | 0 | 0 | 0 |

Distinct alternatives use process and job ID within each row. Some recur across phases. Unrestricted choices reached 346 distinct jobs in official actions. The bounded rule would change 227 decisions in iteration one and 344 in iteration two, across 92 guarded phase windows in 18 suites. Iterations 3–10 contained 1,638 JS decisions and zero eligible ties.

For each of the 337 distinct alternatives, take its earliest bounded opportunity inside an action, even if an earlier one fell outside. Residual wait to the actual dequeue had a median of 3.678 ms and 90th percentile of 21.068 ms. The same jobs actually took a median of 6.278 ms from dequeue through publication. For 138 jobs the residual wait exceeded their observed dequeue-to-publication duration. This comparison assumes unchanged worker costs solely to test timing plausibility.

- Of 111 jobs receiving further hurry requests before their actual dequeue, 94 eventually entered installation. Of those, 58 had residual wait exceeding the measured worker and publication interval. No winner counter saturated.
- Requiring the same guarded phase from that first decision through the start of adoption, both jobs were adopted in 96 pairs, only the alternate in 26, only the displaced winner in 26, and neither in 189. The original winners consumed a median 2.583 ms of compiler time versus 1.310 ms for the alternatives. Reordering might help individual short functions while delaying other useful work.
- The 14 pricing alternatives had median residual wait of 0.293 ms. All 14 lacked further queued demand and observed adoption. The existing [targeted pages](https://github.com/sanderlingbrowser/sanderling/blob/2e66ce5461eea4ca06b50873707142bd74046b5f/tools/bench_engine.py) returned pricing values 1,771,685 and 35,433,700 and report totals 6,000 / 1,000 / 2,000 / 600.

## Poll evidence and exclusions

The probe sampled about one in sixteen unsuccessful [take_up checks](https://github.com/sanderlingbrowser/sanderling/blob/79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d/js/crates/j8executor/src/machine.rs#L2313-L2332). Of 150,674 guarded misses, 149,195 involved replacement jobs, which cannot participate. The remaining 1,479 first-job misses split into 1,145 queued, 238 compiling, 82 awaiting publication, 11 between dequeue and compilation and 3 crossing a stage. Only 17 bounded alternatives had a sampled later queued miss and 16 had one in the same guarded phase as at least one opportunity. A missing sample cannot establish absence of demand. Pricing recorded 292 queued, four compiling and one awaiting publication. Both reports samples were compiling.

The [window rule](https://github.com/sanderlingbrowser/sanderling/blob/2e66ce5461eea4ca06b50873707142bd74046b5f/tools/trace_keys39.py#L255-L281) uses 1,160 official phase windows from 580 actions, with 1 ms margin plus measured drift of 0 µs. A job is grouped by enqueue, a decision by dequeue and a poll by its whole span. The page produced 6,227 JS enqueues. Excluded from in-action counts were 400 boundary or ambiguous enqueues and 791 outside. The analogous excluded JS dequeues were 275 and 1,389, including 27 and 205 bounded changes. Poll exclusions were 2,833 boundary or ambiguous and 157,117 outside. Each workload had one additional non-JS dequeue. Browser-channel logs contained no probe events. Coincident page activity can be unrelated to an action. Pricing and reports include startup and teardown with no subphase attribution.

## Offline verification

The seven captured Python sources matched the pinned harness byte for byte. Replaying `python -B tools/trace_queue42.py review queue42.zip NEW_DIR` verified the evidence manifest and official rows. All three CSV files matched exactly and summary JSON matched after normalizing Windows line endings.

- Archive SHA-256 `ed0c2b329500ba766a89b073b94f6e206c52417a2bcb5609322f91b1bf7406c0`
- Instrumented binary SHA-256 `a9773fa66f454295a2928ae2951341fe14f721a08bb5014a57b6bafd24ed6dbe`
- Hosted summary SHA-256 `3cbf837ae062c949509997f73ea4f1c144796b5a84696388c9ca322d5c81d7ad`
