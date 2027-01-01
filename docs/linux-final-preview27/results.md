# PR 9 and the published Linux release

## Shipped Preview 27

The J8 candidate with upstream's compiler profile scored **6.797** on Speedometer 3.1. The published Preview 27 Linux package scored **6.631**. The paired gain was **1.59%**, with an unadjusted 95% interval of 0.03% to 3.18%. Pricing and reports loaded sooner. The same candidate took longer than the existing PR to load both pages and run the report calculation. [Hosted comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/53032646370)

The PR's JavaScript changes were identical in the two candidate executables. E used the shared upstream profile and A used the Linux profile from PR #9. C was the unmodified Linux x64 download from the Preview 27 release, Z the stock source rebuild, and W the published PR #9 head on Preview 25. [Package identity](release.md) · [PR integration](integration.md) · [J8-only source](https://github.com/sanderlingbrowser/sanderling/commit/9b0a91640b2799a2930e94f52d353e6ca477ba76)

| Measurement | J8 + shared profile E vs shipped C | Full PR A vs shipped C |
|---|---:|---:|
| Speedometer score ↑ | +1.59% [+0.03, +3.18] | −2.37% [−3.65, −1.07] |
| Pricing load ↓ | −2.17% [−4.09, −0.21] | −1.50% [−5.60, +2.78] |
| First pricing call ↓ | −0.83% [−7.24, +6.03] | +1.80% [−5.68, +9.89] |
| Warm pricing calls ↓ | −2.12% [−12.91, +10.01] | −4.46% [−16.13, +8.84] |
| Reports load ↓ | −5.66% [−9.07, −2.12] | −2.49% [−7.32, +2.60] |
| Report aggregation ↓ | −15.67% [−16.52, −14.81] | −15.38% [−17.94, −12.74] |

The six score workers ran all six browsers twice each. The three pricing workers visited each browser 60 times, and the three reports workers visited each browser 40 times. We computed a mean paired log ratio per worker first. The percentages and intervals weight workers equally. Pooled medians across sessions are sensitive to which processors GitHub assigns. Each speed increase means a higher score. Each time decrease means the work finished sooner.

## Reproducibility across builds and workers

| Measurement | J8 alone E vs rebuild Z | Shared vs older Linux profile E/A | J8 candidate E vs existing PR W |
|---|---:|---:|---:|
| Speedometer score ↑ | +0.99% [−0.76, +2.78] | +3.78% [+2.72, +4.85] | +8.28% [+6.72, +9.86] |
| Pricing load ↓ | −1.30% [−2.69, +0.11] | −0.98% [−2.42, +0.48] | +9.30% [+7.72, +10.91] |
| First pricing call ↓ | +0.39% [−3.73, +4.68] | −2.13% [−6.83, +2.80] | +10.93% [+8.01, +13.93] |
| Warm pricing calls ↓ | −5.31% [−9.51, −0.90] | +1.21% [−1.06, +3.54] | +3.42% [+2.49, +4.35] |
| Reports load ↓ | −5.88% [−7.36, −4.38] | −3.73% [−6.32, −1.07] | +11.07% [+8.93, +13.26] |
| Report aggregation ↓ | −16.04% [−19.89, −12.00] | −2.21% [−5.39, +1.07] | +17.86% [+13.38, +22.51] |

The second table pools the two independent studies with E, using 11 score workers and six workers for each page. E/Z isolates the three production J8 changes on the same compiler profile. Its score interval includes zero. E/A compares packages that use different native compiler profiles. E/W includes the upstream changes since Preview 25. [Separate J8 comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/53030434224) · [Full PR comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/53029979430)

Across the four final-main studies, independent replay checked 204 full Speedometer sessions, 118,320 official actions and 6,000 fresh page navigations on 44 distinct GitHub-hosted Linux workers. The score used all 20 suites over ten iterations in a 1280 × 900 viewport at scale 1. The released executable, rebuild and both candidates matched each other’s JavaScript results, geometry and full frames on all 22 archived outputs. An earlier upstream renderer produces a different 292-pixel text region. Final-main comparisons use the new rendering throughout. [Earlier and final stocks](https://github.com/sanderlingbrowser/sanderling/actions/runs/53029846968) · [Pooled effects](final-effects.csv) · [Worker IDs](final-workers.csv)

## Historical Preview 14

The four published Preview 14 Windows runs scored 6.196300, 6.345003, 6.362761 and 6.362766. Their median was 6.353882. Replay covered all 2,320 official actions over 40 iterations. The machine, operating system and viewport differ from the Linux measurements above. Use the same-host Preview 27 comparisons for the current optimization decision. [Original run and paired results](https://github.com/sanderlingbrowser/sanderling/blob/8f8fd65f89dfc5f21afc035b59da9cea8c183406/docs/speedometer-22-calls.md) · [Raw Windows archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/52766310479/artifacts/18251966386)

The [native call profile](../linux-final27-cpu/README.md) separates cold calls from steady execution. A [source-coverage study](../linux-literal-folding27/README.md) examined an arithmetic optimization before implementing it.
