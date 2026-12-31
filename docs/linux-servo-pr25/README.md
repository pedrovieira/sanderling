# Repaired Servo and J8 on Preview 25

The combined browser scored **7.39% above Preview 25** (95% interval +5.72% to +9.08%) and **4.09% above current PR #9** (+3.17% to +5.01%). It won all 14 paired rounds against each control. The two studies used seven independent score VMs, six VMs for each business page, 29,000 verified Speedometer actions and 2,100 navigations with checked answers. [Three-browser study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53000167711) · [Four-browser study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53000891202)

| Combined browser | Against Preview 25 | Against PR #9 |
|---|---:|---:|
| Speedometer 3.1 score | +7.39% [+5.72, +9.08] | +4.09% [+3.17, +5.01] |
| Pricing page load time | −5.57% [−6.35, −4.78] | −0.22% [−1.39, +0.96] |
| First pricing call time | −4.83% [−6.51, −3.12] | −1.75% [−5.35, +1.99] |
| Eight warmed pricing calls | −15.18% [−18.17, −12.08] | +0.14% [−2.31, +2.65] |
| Reports page load time | −6.41% [−8.68, −4.08] | +0.26% [−3.25, +3.90] |
| Report aggregation time | −18.56% [−20.62, −16.45] | −0.77% [−2.49, +0.98] |

Higher scores and shorter page times are better. The independent sampling unit was the VM. We averaged paired log ratios within each VM, weighted VMs equally, and used Student’s t intervals. Each browser ran in opposite orders on each score VM. Page orders were randomized and reversed in pairs. [Host-level effects](hosts.csv) · [Pooled estimates](pooled-effects.csv) · [Runner assignments](workers.csv)

## What each branch contributed

| Exact package | Source | Three-browser median | Four-browser median |
|---|---|---:|---:|
| R · Preview 25 release | [6889cf7](https://github.com/sanderlingbrowser/sanderling/releases/tag/v0.1.0-preview.25) | 5.309 | 6.925 |
| W · PR #9 | [5ad3064](https://github.com/sanderlingbrowser/sanderling/commit/5ad306456edb9e5407ea2d3be5456102018d737c) | 5.511 | 7.208 |
| U · PR #20 with four compatibility fixes | [aee4776](https://github.com/sanderlingbrowser/sanderling/commit/aee47761bcb45a25969b41827e1bca2f07a56dc9) | — | 7.203 |
| V · Corrected Servo with PR #9’s J8 changes and Linux profile | [bc814c5](https://github.com/sanderlingbrowser/sanderling/commit/bc814c5513e34ce88f1eb15756bf1b88374352f0) | 5.726 | **7.455** |

The two trials used different hosted machines. The percentages above use paired comparisons on the same VM. The target is 30.

On the four shared score hosts, U scored 4.50% above R [+0.75, +8.39]. V scored 2.85% above U [−1.42, +7.30]. The direct business-page comparison was more precise. Adding PR #9’s J8 and Linux profile to corrected Servo reduced warmed pricing time by 15.15% [−15.66, −14.64], report aggregation time by 19.48% [−22.67, −16.15], pricing load time by 5.54% [−9.26, −1.67] and reports load time by 8.09% [−15.00, −0.62]. The direct comparison measures the J8 and profile changes together. [Four-browser effects](four-browser-effects.csv)

## Reproduction and correctness

All timed browsers used the [official Speedometer 3.1 tree](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a), ten iterations, all 20 suites, visible 1280 × 900 windows at scale 1, and fresh processes. The browser-reported score was recomputed from all 580 actions in every session. The compiler, Cargo lockfile, resource package, source revisions and executable digests were checked. U and V have identical Servo source trees. [Benchmark driver](https://github.com/sanderlingbrowser/sanderling/blob/a3af4ce38939a1a1ae3bfd318bfde8bf83935753/tools/bench_release_variants.py) · [Receipt replay](https://github.com/sanderlingbrowser/sanderling/blob/a3af4ce38939a1a1ae3bfd318bfde8bf83935753/tools/review_release_variants.py)

All four executables matched on 25 JavaScript fixtures, 59 geometry records, 18 stacking states, the CSS and canvas checks, mixed images and the complete RGB frames. The compatibility patches cover rectangle snapping, CSS writes in detached documents, SVG upload batches and dialog glyph antialiasing. The original Servo branch stopped on the mixed-image page. Only builds that passed the checks were scored. [Compatibility evidence](https://github.com/sanderlingbrowser/sanderling/blob/485f88c7f3a52eb844c149203566213028a97b2f/docs/linux-servo-parity25/README.md)

| Executable | SHA-256 |
|---|---|
| R | `2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79` |
| W | `3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6` |
| U | `191c3a0e9cae503f1e37b3868883fa838e145adbd79d527140e2f65d4adfa738` |
| V | `a7d8fc77f4900a5897d4f9ca1550afc2c3ee73739d8ca6e76ad19dc6ef1b4940` |
