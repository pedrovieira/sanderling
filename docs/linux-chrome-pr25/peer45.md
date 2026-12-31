# PR 9 and Chrome action times on Linux

[Run 52987010861](https://github.com/sanderlingbrowser/sanderling/actions/runs/52987010861) compared [PR 9 at 5ad30645](https://github.com/sanderlingbrowser/sanderling/commit/5ad306456edb9e5407ea2d3be5456102018d737c) (W) with the image's Chrome (C) using [Speedometer 3.1](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a). Each session used a fresh profile and a visible 1280 × 900 viewport at scale 1 on software graphics. These cross-browser durations diagnose where the time goes. They provide no release gain estimate.

- [First](https://github.com/sanderlingbrowser/sanderling/actions/runs/52987010861/job/164059909868) ran Google Chrome 158.0.8127.88 and 158.0.8127.88 (driver) on AMD EPYC 9V45 96-Core Processor, image 20261129.29.1.
- [Second](https://github.com/sanderlingbrowser/sanderling/actions/runs/52987010861/job/164059909392) ran Google Chrome 158.0.8127.88 and 158.0.8127.88 (driver) on AMD EPYC 9V45 96-Core Processor, image 20261129.29.1.

Both VMs used the same hostname. The concurrent GitHub jobs recorded distinct worker IDs in the setup logs. The archive hashes match the upload logs.

## Timed actions over all ten iterations

Each row sums the 580 measured actions in seconds. The separate harness_s column in sessions.csv includes export, startup, polling and teardown.

| Host | Pair | Order | Engine | Sync s | Async s | Total s |
|---|---:|---|---|---:|---:|---:|
| first | 1 | WC | W | 19.829 | 8.455 | 28.283 |
| first | 1 | WC | C | 5.881 | 3.435 | 9.316 |
| first | 2 | CW | C | 5.502 | 3.269 | 8.771 |
| first | 2 | CW | W | 19.523 | 8.333 | 27.856 |
| second | 1 | CW | C | 5.290 | 2.984 | 8.274 |
| second | 1 | CW | W | 17.995 | 7.552 | 25.547 |
| second | 2 | WC | W | 18.118 | 7.439 | 25.557 |
| second | 2 | WC | C | 5.266 | 3.057 | 8.324 |

## Suite timings per iteration

Each session contributes the mean of ten iterations. The table gives medians across four pairs on two hosts. Gaps are paired W minus C and the ratio uses paired W divided by C. Positive gaps mean W took longer. Each median is calculated separately. The mean_gap columns in the CSV files allow additive phase and action breakdowns. Ranking by elapsed time gives larger suites more weight than the official geometric mean.

| Suite | W ms | C ms | W/C | Sync gap ms | Async gap ms | Total gap ms |
|---|---:|---:|---:|---:|---:|---:|
| TodoMVC-jQuery | 375.59 | 85.76 | 4.31× | +278.86 | +6.51 | +287.42 |
| React-Stockcharts-SVG | 275.97 | 79.93 | 3.46× | +143.14 | +53.76 | +195.86 |
| Editor-TipTap | 189.01 | 59.71 | 3.17× | +98.98 | +29.16 | +129.42 |
| NewsSite-Next | 203.11 | 82.79 | 2.48× | +59.91 | +61.38 | +121.29 |
| Charts-observable-plot | 155.11 | 48.76 | 3.18× | +69.80 | +37.65 | +106.47 |
| NewsSite-Nuxt | 167.66 | 61.56 | 2.65× | +27.46 | +75.69 | +103.15 |
| TodoMVC-React-Redux | 134.05 | 34.90 | 3.80× | +92.69 | +6.46 | +99.15 |
| TodoMVC-Angular-Complex-DOM | 135.50 | 36.76 | 3.68× | +81.86 | +17.24 | +99.11 |
| TodoMVC-JavaScript-ES5 | 114.61 | 29.08 | 3.99× | +77.06 | +9.83 | +86.78 |
| TodoMVC-React-Complex-DOM | 123.51 | 35.53 | 3.48× | +69.02 | +18.57 | +86.72 |
| Perf-Dashboard | 146.31 | 58.01 | 2.43× | +99.62 | -12.71 | +86.62 |
| TodoMVC-JavaScript-ES6-Webpack-Complex-DOM | 108.04 | 29.59 | 3.56× | +62.53 | +15.52 | +78.26 |
| TodoMVC-Backbone | 86.03 | 22.04 | 3.89× | +37.46 | +26.40 | +63.35 |
| TodoMVC-Vue | 77.36 | 22.14 | 3.61× | +18.74 | +37.44 | +56.18 |
| Charts-chartjs | 140.64 | 93.52 | 1.46× | +69.80 | -24.22 | +43.75 |
| TodoMVC-Preact-Complex-DOM | 49.17 | 13.43 | 3.58× | +3.17 | +31.81 | +35.06 |
| TodoMVC-Lit-Complex-DOM | 52.68 | 17.61 | 2.99× | +4.48 | +30.06 | +34.52 |
| Editor-CodeMirror | 56.26 | 23.25 | 2.30× | +26.58 | +5.10 | +31.68 |
| TodoMVC-Svelte-Complex-DOM | 40.52 | 11.72 | 3.49× | +2.10 | +26.79 | +28.80 |
| TodoMVC-WebComponents | 38.23 | 15.83 | 2.44× | +14.26 | +8.24 | +22.29 |

[Build 52978640310](https://github.com/sanderlingbrowser/sanderling/actions/runs/52978640310) used executable SHA-256 `3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6`.

- first archive SHA-256 `61d3e79f3db3f086414f55104aeef923af57db275f3fbcbdb1e9afe1856b4c19`
- first chrome SHA-256 `4d7a44aee38b1a1aa1f8d52b13b76208c6230098dc9a29b47a65d3f3a9c42998`
- first driver SHA-256 `ac59f77da1e3a6dfb1cb0551ab0ecfa2cc2cfea2ce2e4ca9eebbd9929551441b`
- second archive SHA-256 `51e234f2f1a592a8b570ca110bf76de26c164ab1559e4aadf3efa82f4229cc2c`
- second chrome SHA-256 `4d7a44aee38b1a1aa1f8d52b13b76208c6230098dc9a29b47a65d3f3a9c42998`
- second driver SHA-256 `ac59f77da1e3a6dfb1cb0551ab0ecfa2cc2cfea2ce2e4ca9eebbd9929551441b`
