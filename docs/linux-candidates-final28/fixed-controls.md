# Repeated comparisons of unchanged browsers

Each of 5 fully reviewed screening studies measured the same three Linux executables on its own set of GitHub workers. These comparisons pool the within-worker log ratios from every qualifying screen, with equal weight per worker. The separately preregistered confirmation is excluded. Higher Speedometer scores and lower page times are better.

| Measure | Workers | J8 parent vs shipped 28 | J8 parent vs current PR | Shipped 28 vs current PR |
|---|---:|---:|---:|---:|
| Score | 30 | +1.61% [+1.19, +2.02] | +12.65% [+12.06, +13.24] | +10.87% [+10.20, +11.55] |
| Pricing load | 15 | +3.87% [+3.31, +4.43] | +15.09% [+14.40, +15.79] | +10.81% [+10.17, +11.44] |
| First pricing calls | 15 | +1.57% [+0.42, +2.73] | +13.97% [+11.85, +16.13] | +12.21% [+10.07, +14.38] |
| Warmed pricing calls | 15 | -23.49% [-24.70, -22.26] | +9.70% [+8.57, +10.84] | +43.37% [+41.47, +45.30] |
| Report load | 15 | -4.39% [-5.77, -2.99] | +14.94% [+13.64, +16.25] | +20.22% [+18.98, +21.48] |
| Aggregation | 15 | -16.62% [-17.97, -15.25] | +17.21% [+15.21, +19.24] | +40.57% [+38.42, +42.76] |

Each interval uses a two-sided Student t critical value. The analysis checks that all hosted runner IDs are distinct across studies. The three executable SHA-256 values were identical across every included screen. [Pooled estimates](fixed-controls.csv) · [Individual studies](README.md)

| Browser | Executable SHA-256 |
|---|---|
| Preview 28 J8 parent | `7b357831d83c37ea858d904068025df745ce3e26e93e7996887e7bb3c04a4151` |
| Published Preview 28 | `920a8ac6790b9c375264f71034b5a39055fabf53998620b1186f89468f1c308e` |
| PR 9 head | `3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6` |

GitHub hosts the raw results for [run 53082781730](https://github.com/sanderlingbrowser/sanderling/actions/runs/53082781730), [run 53083030203](https://github.com/sanderlingbrowser/sanderling/actions/runs/53083030203), [run 53084424227](https://github.com/sanderlingbrowser/sanderling/actions/runs/53084424227), [run 53084934698](https://github.com/sanderlingbrowser/sanderling/actions/runs/53084934698), [run 53086847894](https://github.com/sanderlingbrowser/sanderling/actions/runs/53086847894).
