# Measuring two J8 compiler passes on identical input

One visible, instrumented Preview 27 browser ran the complete Speedometer 3.1 workload. Every eighth compilation ran the original and candidate analyses on the same bytecode and checked their output maps for equality. The observer alternated execution order. All 1,568 sampled functions matched, from 2 to 1,741 instructions. Independent replay reproduced every row and verified the 580 official actions. The browser was instrumented, so its score is excluded from release comparisons. [Hosted recording](https://github.com/sanderlingbrowser/sanderling/actions/runs/53081253520) · [Original logs and timings](https://github.com/sanderlingbrowser/sanderling/actions/runs/53081253520/artifacts/18378931543)

| Pass change | Stock total | Trial total | Trial first | Stock first |
| --- | ---: | ---: | ---: | ---: |
| Reuse operand storage during liveness | 23.873 ms | 21.371 ms | −16.94% | −2.76% |
| Borrow unchanged facts on branch edges | 12.530 ms | 12.726 ms | +13.74% | −9.16% |

Reusing operand storage cut total sampled liveness time by 10.48%. The median function took longer, and 1,118 functions with at most 32 instructions together took 29.16% longer. All 1,568 samples used at most 64 registers. This prompted a Preview 28 candidate that represents the set of live registers in a machine word and uses additional words for wider functions. The branch-facts change took 1.56% longer overall and reversed sign with execution order. It has been set aside. [Liveness change](https://github.com/sanderlingbrowser/sanderling/commit/d9ed5e6977df00fe94768c5c070dfd92670c1115) · [Branch-facts change](https://github.com/sanderlingbrowser/sanderling/commit/5c691fe8c9092ca022febd0d32b34de994f4f02c) · [Preview 28 register sets](https://github.com/sanderlingbrowser/sanderling/commit/86b949de0396088590d641bb81d92c7eda871fb7)

The timings cover the passes themselves on one VM. Each aggregate divides the sum of trial nanoseconds by the sum of stock nanoseconds. The two order groups contain 784 different compilations each. The independent ordinary-browser comparison measures the effect on web workloads. [Uninstrumented Preview 27 comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/53079745687)
