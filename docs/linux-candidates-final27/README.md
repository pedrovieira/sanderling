# Preview 27 browser and engine trials

These 10 trials contain 500 verified official Speedometer 3.1 sessions and 290,000 timed actions. Every 95% interval for the score change against the direct parent includes zero.

| Change | Parent | Median score | vs parent | vs shipped 27 | vs PR 9 |
|---|---|---:|---:|---:|---:|
| [Stylo selector matching](stylo.md) | A | 8.947 | +0.33% [-1.62, +2.31] | -0.63% [-2.88, +1.67] | +7.01% [+5.12, +8.94] |
| [Literal JSON keys](jsonkeys.md) | E | 8.851 | -0.14% [-2.71, +2.49] | +1.18% [-0.40, +2.78] | +7.76% [+3.99, +11.67] |
| [Inline text for indexed array operations](inlineindex.md) | E | 8.772 | +0.08% [-1.05, +1.22] | +1.96% [+0.18, +3.77] | +8.95% [+6.86, +11.08] |
| [Bytecode dispatch before first-use tracking](lazyhandlers.md) | E | 7.832 | -0.25% [-0.80, +0.30] | +1.07% [-0.70, +2.87] | +8.59% [+5.95, +11.30] |
| [JIT liveness scratch reuse](liveoperands.md) | E | 8.751 | +0.19% [-2.54, +2.99] | +1.14% [-0.54, +2.84] | +7.82% [+6.58, +9.07] |
| [Property-name length filtering](shapelengths.md) | E | 9.023 | -0.26% [-1.05, +0.54] | +1.82% [+1.45, +2.20] | +9.80% [+7.85, +11.78] |
| [Single-token DOM attributes](domsingle.md) | E | 8.766 | +3.06% [-1.20, +7.51] | +3.57% [-0.37, +7.66] | +9.50% [+6.86, +12.20] |
| [Bulk property initialization](shapedfill.md) | E | 8.544 | +0.41% [-1.49, +2.35] | +1.43% [-0.83, +3.74] | +8.88% [+8.35, +9.42] |
| [Inline text layout](inline.md) | E | 6.021 | +0.37% [-1.19, +1.96] | +1.31% [-0.48, +3.14] | +8.25% [+7.08, +9.43] |
| [Prepared callee dispatch](callee27.md) | E | 8.744 | -0.03% [-0.82, +0.78] | +1.24% [+0.55, +1.94] | +8.38% [+7.10, +9.67] |

Each trial used the unchanged official benchmark with ten iterations per fresh browser process. Two reversed orders per worker balanced trial positions and each ordered pair of browsers. The comparisons use worker means of paired log ratios with two-sided 95% Student intervals. Timing reductions are beneficial. Higher Speedometer scores are beneficial. Each row has its own workers. Session medians can differ across trials even when the paired effects agree. [Per-worker CPU models and matched scores](workers.csv) · [Official workload](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a)

E denotes the J8 changes from PR 9 on the Preview 27 codebase. A is the direct parent of the Stylo experiment. C is the published Preview 27 Linux binary. W is the tested PR 9 head on its original base. [Release](https://github.com/sanderlingbrowser/sanderling/releases/tag/v0.1.0-preview.27) · [J8 parent E](https://github.com/sanderlingbrowser/sanderling/commit/9b0a91640b2799a2930e94f52d353e6ca477ba76) · [PR 9 control](https://github.com/sanderlingbrowser/sanderling/commit/5ad306456edb9e5407ea2d3be5456102018d737c)

The timing files contain all measured comparisons and the direct-parent suite and action breakdown. Suites and actions have individual intervals. These exploratory intervals have no multiple-comparison adjustment. [Score, pricing and report estimates](effects.csv) · [Suite timings](suites.csv) · [Action timings](actions.csv)

The executor-only profile build failed during ThinLTO linking because compiler modules had conflicting LLVM profile summaries. It produced no benchmark score. [Failed build study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53081748626)
