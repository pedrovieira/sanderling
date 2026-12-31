# Native calls and layout traversal on Preview 25

Warmed pricing calls took **12.88% less time** on the combined build than on Preview 25. The PR's inlining change alone cut the same time by **12.52%** when built on Preview 25. Against the published head of PR #9 the combined build took **0.23% less time**, with a 95% interval from 3.32% faster to 2.95% slower. Neither the pricing page load nor report aggregation showed a clear gain against that PR. The changes stay on the experiment branch. [Hosted comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/52942692173)

The combined build scored a median **7.511** across its twelve Speedometer 3.1 sessions. Its best two-run host median was **9.172**. The table gives the geometric mean of within-round changes on the same host. A positive score change is faster. A negative time change is faster.

| Combined build vs | Speedometer score | Pricing load | Cold pricing call | Warm pricing calls | Report load | Aggregation |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Published Preview 25 | +1.34% | −2.10% | −1.65% | −12.88% | +2.41% | −0.63% |
| Published PR #9 head | +0.29% | +0.96% | +1.71% | −0.23% | +0.83% | +0.09% |
| PR #9 inlining on Preview 25 | +1.60% | +0.71% | +1.07% | −0.42% | −0.88% | −2.53% |
| Direct traversal alone | −0.30% | +0.51% | −2.10% | −0.68% | +2.54% | +0.67% |
| Native calls alone | −0.38% | +1.14% | −3.60% | +1.31% | +1.30% | +1.06% |

The 95% score intervals were −1.53% to +4.30% against Preview 25 and −2.92% to +3.61% against the published PR. Both component comparisons also crossed zero. The earlier isolated native-call trial found a cold pricing slowdown against traversal. In this comparison, adding native calls to traversal changed cold pricing time by −2.10%, with an interval of −7.07% to +3.12%. [Intervals and wins](effects.csv) · [Previous isolated trial](https://github.com/sanderlingbrowser/sanderling/blob/81415e46ebd2bf1a658abeefe00afff0ae076069/docs/linux-calls-layout25/report.md)

Six GitHub-hosted Linux VMs each ran a block and its reverse, with ten iterations of all 20 suites per session. Two other VMs ran 360 fresh pricing navigations and 240 fresh report navigations. The page intervals describe variation on one VM per workload. The PR head uses its original Preview 22 base and lockfile. The inlining control carries the PR's changes on Preview 25. [Full results](report.md) · [Source revisions and executable hashes](builds.csv)

The five builds on Preview 25 matched on the saved rendering fixtures. The original PR head passed its own JavaScript and rendering checks. The browser produced the expected answers on every timed navigation. The combined change adds no dependencies. [Same-base checks](https://github.com/sanderlingbrowser/sanderling/actions/runs/52942692173/job/163912658667) · [Published PR checks](https://github.com/sanderlingbrowser/sanderling/actions/runs/52942692173/job/163912658654)
