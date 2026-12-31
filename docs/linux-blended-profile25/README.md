# PR 9 checkpoint on Linux

**The clean Linux package at [PR 9 commit 5ad3064](https://github.com/sanderlingbrowser/sanderling/commit/5ad306456edb9e5407ea2d3be5456102018d737c) improved Speedometer 3.1 by 3.72% over the original PR build and 5.24% over Preview 25.** It beat both controls in all 12 paired rounds across six runners. The median package score was 7.110, compared with 6.929 for the PR and 6.872 for Preview 25. In the comparisons, PR means the [pre-profile build at 45c4b10](https://github.com/sanderlingbrowser/sanderling/commit/45c4b10be6f8ce4ddcad5684e91c78c9f7a8ad81).

## Direct package measurements

The [package study](https://github.com/sanderlingbrowser/sanderling/actions/runs/52982327785) found lower pricing load and first-call times on all six pricing runners. Its intervals for warmed pricing, reports load and aggregation against the PR include zero. The aggregation improvement over Preview 25 was already present in the PR.

Positive score changes and negative time changes favor the candidate. Brackets give 95% confidence intervals.

| Metric | Package vs PR | Package vs Preview 25 |
|---|---:|---:|
| Speedometer 3.1 | +3.72% [+0.29, +7.27] | +5.24% [+1.14, +9.50] |
| Pricing load | −2.76% [−4.07, −1.42] | −5.44% [−6.53, −4.35] |
| First pricing call | −4.26% [−7.18, −1.24] | −3.85% [−6.68, −0.94] |
| Eight warmed calls | −0.86% [−2.31, +0.61] | −14.86% [−18.04, −11.57] |
| Reports load | −2.53% [−5.18, +0.20] | −7.54% [−9.67, −5.35] |
| Report aggregation | −0.01% [−1.23, +1.23] | −17.04% [−18.53, −15.52] |

## Package identity

The original plan required passing tests and an exact executable match before applying the blended profile results to the package. The [clean package](https://github.com/sanderlingbrowser/sanderling/commit/5ad306456edb9e5407ea2d3be5456102018d737c) passed its [build checks](https://github.com/sanderlingbrowser/sanderling/actions/runs/52978640310), with four profile selection tests, 41 J8 unit tests and 17 browser integration tests passed. Two J8 tests were ignored. Its executable hash differed despite identical profile data. The [ELF comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/52982327803) found a 128-byte reduction in `.rodata` and 345,504 differing bytes in `.text`. The package therefore had its own [pinned comparison](https://github.com/sanderlingbrowser/sanderling/blob/86dd727ea796d10733f38a0e3d30d53dcc2aedd9/tools/linux-shipping-profile25.json) against the same Preview 25 and [PR](https://github.com/sanderlingbrowser/sanderling/commit/45c4b10be6f8ce4ddcad5684e91c78c9f7a8ad81) controls.

| Linux executable | SHA-256 |
|---|---|
| Clean package | `3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6` |
| Blended experiment | `f8e1d68627abce77298d68248d0deecb8e2ed9e8e7477f03eb783fd4882cefac` |

## Earlier six-runner confirmation of the experimental build

In the [independent confirmation](https://github.com/sanderlingbrowser/sanderling/actions/runs/52977695761), the experimental build won all 12 paired rounds against the PR. Median scores were 6.353 for Preview 25, 6.526 for the PR and 6.714 for the blended profile.

| Metric | Blended vs PR | Blended vs Preview 25 |
|---|---:|---:|
| Speedometer 3.1 | +2.51% [+1.08, +3.95] | +4.51% [+3.63, +5.39] |
| Pricing load | −3.27% [−4.59, −1.94] | −4.98% [−6.08, −3.86] |
| First pricing call | −3.76% [−6.92, −0.50] | −4.83% [−7.42, −2.15] |
| Eight warmed calls | −2.04% [−3.22, −0.85] | −13.78% [−15.53, −12.00] |
| Reports load | −2.26% [−4.55, +0.09] | −6.86% [−8.81, −4.87] |
| Report aggregation | −1.74% [−3.91, +0.48] | −17.09% [−18.39, −15.77] |

## Initial studies

In the initial profile-guided optimization (PGO) study, the blended profile reduced pricing load time by 2.99% and first-call time by 4.03% against the PR. Both fell on all three page runners. Warmed pricing and Speedometer were inconclusive in this smaller sample. The [DOM reflector change](https://github.com/sanderlingbrowser/sanderling/commit/ca80a3cf45fb921effe742e443d2e2efaacd88c4) showed no clear advantage.

| Study | Median Preview 25 | Median PR | Candidate | Median candidate | Paired change vs PR (95% CI) |
|---|---:|---:|---|---:|---:|
| [Native profiles](https://github.com/sanderlingbrowser/sanderling/actions/runs/52970740023) | 7.741 | 7.822 | Blended PGO | 7.886 | +0.56% [−1.52, +2.69] |
| Native profiles | 7.741 | 7.822 | Fresh PGO | 7.793 | −1.86% [−5.03, +1.41] |
| [DOM](https://github.com/sanderlingbrowser/sanderling/actions/runs/52970739975) | 5.531 | 5.586 | Reflector | 5.510 | −0.43% [−3.64, +2.88] |
| [Interpreter](https://github.com/sanderlingbrowser/sanderling/actions/runs/52973170463) | 6.659 | 6.726 | Threaded cursor | 6.855 | +1.12% [−0.80, +3.08] |

Compare builds within each study. The cohorts used different CPU mixes. Even the identical PR executable had medians ranging from 5.586 to 7.822. The package and experimental builds never ran head-to-head. Against Preview 25, the PR scored +1.56% [−2.00, +5.25] in the profile study, +1.98% [−0.21, +4.23] in the DOM study and +1.90% [−1.12, +5.02] in the interpreter study.

The [threaded interpreter change](https://github.com/sanderlingbrowser/sanderling/commit/bc8b9e67c1233f4c06f8af1f5202dfb245ba0492) scored +3.04% [+1.74, +4.36] against Preview 25. Its incremental gain over the PR remains uncertain. **Report aggregation took 1.11% longer than on the PR** [+0.55, +1.67], with increases on all three runners. The package excludes this change.

### Initial page times against the PR

Negative changes mean less time. [Training](https://github.com/sanderlingbrowser/sanderling/actions/runs/52969167892) used separate navigation and interaction workloads. Both Linux PGO builds used the PR source. The blended profile combined the new recordings with the existing profile.

| Change (95% CI) | Blended PGO | Fresh PGO | DOM reflector | Interpreter |
|---|---:|---:|---:|---:|
| Pricing load | −2.99% [−5.72, −0.19] | −1.58% [−5.66, +2.67] | +0.22% [−5.15, +5.89] | +0.12% [−4.13, +4.57] |
| First pricing call | −4.03% [−5.71, −2.33] | −1.44% [−4.19, +1.39] | −0.28% [−12.11, +13.14] | +0.62% [−10.29, +12.86] |
| Eight warmed calls | +0.32% [−3.09, +3.86] | +0.47% [−2.81, +3.85] | −0.72% [−2.86, +1.48] | +1.47% [−7.31, +11.07] |
| Reports load | −4.83% [−14.88, +6.40] | −4.43% [−17.39, +10.55] | +0.27% [−3.37, +4.04] | −1.12% [−6.67, +4.76] |
| Report aggregation | −2.43% [−6.62, +1.95] | −1.74% [−8.15, +5.12] | +0.22% [−5.87, +6.72] | +1.11% [+0.55, +1.67] |

## Verification

The initial studies used four Speedometer runners for profiles and three each for DOM and interpreter changes, plus three runners per page in each study. The experimental confirmation and direct package study each used six new runners per workload. Every scoring runner tested two opposite orders. Each page runner measured 60 fresh pricing navigations or 40 report navigations per build. The warmed measurement follows 12 untimed calls. The five studies covered 140 sessions, 81,200 actions and 6,600 fresh page navigations.

All 64 measurement jobs passed. The first three reviews rejected repeated hostnames. The [corrected replay](https://github.com/sanderlingbrowser/sanderling/actions/runs/52977111492) checked distinct GitHub runner IDs and reused the original timings. Both six-runner studies passed their own reviews. The [paired results](checkpoint.csv) include individual runner effects, with the [runner IDs and receipt hashes](runners.csv) recorded separately. Intervals use Student’s t across equally weighted runner means of within-round log ratios. They are per comparison, without adjustment for multiple comparisons.
