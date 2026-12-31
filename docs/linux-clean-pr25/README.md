# Exact PR build on Linux Preview 25

Commit **`45c4b10`** won all eight Speedometer comparisons with the published release. The paired score gain was **2.26%** (95% interval +0.01% to +4.56%). Against the previous PR head the change was −0.23% (−1.36% to +0.91%). The PR's median absolute score was **7.114**, with a best two-run host median of **8.121**. The 30-point target remains open. [PR #9](https://github.com/sanderlingbrowser/sanderling/pull/9) · [Scored run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52966477140)

| Exact PR build | Against Preview 25 | Against prior PR head `e1de3a4` |
| --- | ---: | ---: |
| Speedometer 3.1 score | +2.26% (+0.01% to +4.56%) | −0.23% (−1.36% to +0.91%) |
| Pricing page load time | −3.57% (−6.01% to −1.08%) | +0.80% (−1.75% to +3.41%) |
| First pricing call time | −0.90% (−5.70% to +4.15%) | +1.63% (−0.55% to +3.87%) |
| Warm pricing call time | −14.19% (−21.84% to −5.79%) | −0.66% (−2.46% to +1.18%) |
| Report page load time | −4.65% (−12.29% to +3.66%) | −2.29% (−12.13% to +8.64%) |
| Report aggregation time | −15.62% (−22.28% to −8.40%) | −13.67% (−21.40% to −5.17%) |

Four scoring VMs ran the published Preview 25 binary, the previous PR on Preview 22, and both Preview 25 candidates in eight balanced rounds. The reviewer recomputed all 32 official scores from 18,560 actions. Three VMs per page completed 1,200 fresh navigations of the project's pricing and reports fixtures. Intervals use the independent job means. Lower page times are faster. [Raw-data tables and methods](report.md)

The runtime changes extend ordinary key enumeration to version strings, avoid some native call dispatch work, weight JIT samples by frame depth, and pass parent coordinates down the fragment tree. The earlier experimental binary and the clean PR binary contained identical machine code but differed in read-only data. Measuring both gave a +0.03% score difference (−1.39% to +1.48%). [Binary comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/52963751672) · [Earlier six-host comparison](../linux-key-order25/README.md)

All four executables passed the 23 JS cases. The Preview 25 builds matched on geometry and rendered frames. The exact PR executable passed the repository's 15 agent tests and both layout tests, plus 41 J8 unit tests (two ignored). The first integration host lacked Mesa. On the next host, Mesa's diagnostics split Rust's pass markers across lines, so the CI summary miscounted the results. The successful measurement run rechecked every test name, Rust summary, executable hash and conformance receipt against the archived logs. [Integration logs](https://github.com/sanderlingbrowser/sanderling/actions/runs/52964503132) · [Reviewer](https://github.com/sanderlingbrowser/sanderling/blob/fdb9d2e510fd0ba65c3cc2f5b1cbd7c02be1eec1/tools/pr_resume_study.py)
