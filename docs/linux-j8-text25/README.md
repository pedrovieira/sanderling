# J8 text conversion and generated-code samples

Both Preview 25 text candidates have regressions on ordinary inputs. Keep the existing conversion routines. The official comparison, isolated pages and one-host text timings measure different workloads.

[V](https://github.com/sanderlingbrowser/sanderling/commit/bc814c5513e34ce88f1eb15756bf1b88374352f0) is the integrated control. [S](https://github.com/sanderlingbrowser/sanderling/commit/6643ef3761029ba8fa0b6a0744d78eaf57d99350) counts UTF-16 units from UTF-8 leading bytes and widens ASCII runs in blocks. [T](https://github.com/sanderlingbrowser/sanderling/commit/938524d7447dec65f7459d9faa43374587502a68) starts again from V and selects bulk widening only after finding a 16-byte ASCII run in one of three disjoint probes. [Q](https://github.com/sanderlingbrowser/sanderling/actions/runs/53014070257) rebuilds V. The [binary receipts](binaries.csv) identify all four executable hashes.

## Speedometer 3.1 and isolated pages

[S study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53009590830) · [T study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53014444319) · [Paired results](study.csv)

| Change vs V, 95% interval | S | T |
|---|---:|---:|
| Speedometer score ↑ | −0.40% [−2.73, +1.99] | −0.19% [−3.08, +2.79] |
| Pricing load ↓ | −0.13% [−1.79, +1.57] | −1.04% [−2.40, +0.35] |
| Pricing calls ↓ | +0.41% [−0.87, +1.70] | −0.15% [−5.15, +5.10] |
| Pricing repeated calls ↓ | +0.61% [−2.40, +3.71] | −0.95% [−2.46, +0.58] |
| Reports load ↓ | −1.63% [−8.46, +5.71] | −1.78% [−7.63, +4.45] |
| Reports metrics ↓ | −0.17% [−6.89, +7.03] | −0.53% [−6.87, +6.25] |

Each [Linux comparison](https://github.com/sanderlingbrowser/sanderling/blob/10aac794faa1f21d1f6c1ad8fed9ef0f4bdfd64f/tools/review_release_variants.py) pairs two sessions per executable on four hosts, with balanced positions and reversed order. Sessions use ten iterations at 1280 × 900. Each page has three separate hosts, giving 180 pricing and 120 reports pairs. Page durations are milliseconds. Effects use the mean paired log ratio on each host and a Student t interval across hosts. The table uses each candidate’s own contemporaneous V. The isolated pages contribute no score.

Replay checked the eleven input archives for each study and reproduced both hosted summaries, covering 64 sessions, 37,120 actions and 2,400 page visits across all packages. All intervals in the table include zero.

## DOM attributes and JSON

[First 48 cases](https://github.com/sanderlingbrowser/sanderling/actions/runs/53010133281) · [Four-build repeat with 48 additional cases](https://github.com/sanderlingbrowser/sanderling/actions/runs/53014766498) · [Input, operation and length estimates](throughput.csv)

| Throughput ↑ on the four-build host | Original | Held out |
|---|---:|---:|
| Q/V, same source | +5.94% [+4.46, +7.45] | +5.63% [+5.48, +5.78] |
| S/V | +1.94% [+0.84, +3.04] | +13.74% [+13.44, +14.04] |
| T/V | +1.37% [+0.29, +2.45] | +4.78% [+3.39, +6.19] |
| T/Q | −4.32% [−6.07, −2.53] | −0.80% [−2.03, +0.45] |

The [fixture and independent checks](https://github.com/sanderlingbrowser/sanderling/blob/da3f65a641739864fe6ed535bcb1f7bf4f0076c8/tools/mixed_runs48.py) cover ASCII, mixed and dense Unicode, then varying run positions with astral characters and JSON escapes. All 2,304 process-cell responses passed. Each estimate uses six process blocks on one host and per-process medians of three timed batches. Intervals describe variation across blocks. The case breakdown is exploratory.

S/V ASCII JSON stringify lost 20.81% on the first host and 19.75% on the repeat. T/Q dense Unicode lost 11.41%. V and Q shared source, compiler, lockfile and training inputs, yet their executables differed. The rebuild effect makes it hard to attribute small gains to the conversion loop.

## Where generated code spent time

[Unscored V recording](https://github.com/sanderlingbrowser/sanderling/actions/runs/53013688873) · [Attribution code](https://github.com/sanderlingbrowser/sanderling/blob/4c4cdef2178fa148bbcc9a57f658fb5f6a668f41/tools/review_pc48.py) · [Operation breakdown](pc48.csv)

Of 38,250 timed script samples, 9,030 landed in generated code and 6,338 mapped to bytecodes. Estimates below express sampled CPU as a fraction of one core over action wall time, averaged equally over suites and iterations. The recording spans 58 actions × 2 phases × 10 iterations. Warm covers iterations 3–10.

| Generated operation | Samples | All | Warm |
|---|---:|---:|---:|
| All | 9,030 | 18.16% | 20.07% |
| GetNamed | 1,706 | 3.52% | 3.98% |
| Call stub | 1,304 | 2.56% | 2.86% |
| GetKeyed | 785 | 1.64% | 1.79% |
| CallNamed | 502 | 1.03% | 1.12% |

GetNamed appeared in 19 suites. Normal blocks of cached or multiply leased bodies accounted for 1,021 of those samples and 2.24% of action wall. The recording cannot establish how many reads qualified for a particular optimization. Cold blocks include compiled fallback work. The native-J8 rows separately classify runtime stacks by their nearest generated caller.
