# Compiled call frames and cached stacking decisions

[PR #9 at 5ad3064](https://github.com/sanderlingbrowser/sanderling/commit/5ad306456edb9e5407ea2d3be5456102018d737c) remains the shipping candidate in these comparisons. Deferring J8 call-frame writes produced no measurable score gain. Caching stacking decisions showed a possible score gain and a possible slowdown in first pricing calls that was sensitive to run order.

| Change | Speedometer vs Preview 25 | Speedometer vs PR #9 | First pricing call vs PR #9 |
|---|---:|---:|---:|
| Deferred frames, 3 score hosts | +3.29% [+1.04, +5.59] | −0.47% [−2.66, +1.76] | +0.67% [−8.09, +10.26] |
| Stacking flags, first 3 score hosts | +4.08% [−1.01, +9.45] | +1.68% [−1.23, +4.68] | +3.67% [−6.56, +15.02] |
| Stacking flags, 6 confirmation score hosts | +4.39% [+2.67, +6.14] | +0.80% [−1.19, +2.82] | +1.37% [−0.21, +2.98] |
| Stacking flags, pooled | +4.29% [+3.00, +5.59] | +1.09% [−0.20, +2.39] | +2.13% [+0.07, +4.23] |

Brackets give approximate 95% intervals using independent host means of paired log ratios. Higher scores and shorter call times are better. Each candidate ran alongside the released executable and the exact PR #9 package on each VM. The intervals describe these workloads and machines. Absolute scores from different studies vary with host hardware.

The [frame candidate](https://github.com/sanderlingbrowser/sanderling/commit/aa952615e2834bee2e013c0eb56ab4f30c018da8) omitted 32 bytes of metadata stores on ordinary compiled calls and reconstructed the missing fields when the executor inspected a call. It passed callback, closure replacement and unwind checks. The study verified 10,440 official actions and 900 business-page navigations. [Hosted run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52986227710) · [All frame effects](frame-effects.csv)

The [stacking candidate](https://github.com/sanderlingbrowser/sanderling/commit/56a41ca3c463f733cea0066c193d7a5a432cbd1f) cached derived stacking decisions on box fragments. Eighteen style-mutation and hit-test snapshots matched, as did the geometry checks and complete reference frames. Across the two studies, 31,320 official actions and 2,700 business-page navigations completed. Pooled pricing load time changed by −0.05%, repeated pricing calls by −0.11%, reports load time by +0.34% and report aggregation time by −0.65% against PR #9. All four intervals included zero. [First run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52986483698) · [Independent confirmation](https://github.com/sanderlingbrowser/sanderling/actions/runs/52993436347) · [All stacking effects](stacking-effects.csv)

In the confirmation, the estimated first-call effect was −0.71% when the stacking candidate ran first and +3.49% when PR #9 ran first. Each host ran 30 pairs in each order. Across nine hosts the median within-host difference was 0.065 ms, and five of the nine leave-one-host-out intervals included zero. This limits how precisely the slowdown can be attributed to the code change.

## Indexed DOM roots

A [separate DOM candidate](https://github.com/sanderlingbrowser/sanderling/commit/fb9c9f28fe34fcb22a65e50b7213437ffb441cc9) replaced the reverse search on root removal with a checked slot index. The renderer and JavaScript engine matched PR #9. The candidate won one of six score pairs against PR #9. Its paired change was −2.59% [−7.32, +2.39]. Iterations 1–2 slowed by 1.55% on the score measure [−2.80, −0.30]. Against Preview 25 the estimated score change was +1.78% [−4.56, +8.53]. All five page-timing intervals against PR #9 included zero. The candidate stays on its experiment branch. [Hosted run](https://github.com/sanderlingbrowser/sanderling/actions/runs/53000670828) · [All indexed-root effects](indexed-roots-effects.csv)
