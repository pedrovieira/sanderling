# Preview 27 J8 and shipping Chrome

The median Speedometer 3.1 score was **6.94 for Sanderling and 19.70 for Chrome 158.0.8127.88**. Two Ubuntu workers with AMD EPYC 9V74 processors ran the same ten-iteration workload in fresh, visible 1280 × 900 browser windows at scale 1. Each worker ran both browsers twice in opposite orders. One worker measured Sanderling at 7.60 and 7.73, the other at 5.94 and 6.28. Compare the browsers within each worker when interpreting these differences. [GitHub Actions run](https://github.com/sanderlingbrowser/sanderling/actions/runs/53080637684) · [Sanderling source](https://github.com/sanderlingbrowser/sanderling/commit/9b0a91640b2799a2930e94f52d353e6ca477ba76) · [Official workload](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a)

| Suite | Sanderling ms | Chrome ms | Paired time ratio | Sync gap ms | Async gap ms |
|---|---:|---:|---:|---:|---:|
| TodoMVC jQuery | 502.77 | 135.86 | 3.77× | +363.94 | +5.29 |
| React Stockcharts SVG | 398.32 | 118.10 | 3.48× | +197.80 | +85.04 |
| TodoMVC React Redux | 212.73 | 53.37 | 4.05× | +156.33 | +3.90 |
| NewsSite Nuxt | 217.24 | 94.11 | 2.37× | +20.39 | +105.44 |
| Charts Chart.js | 203.99 | 128.40 | 1.62× | +109.48 | −31.85 |
| TodoMVC WebComponents | 53.84 | 21.55 | 2.56× | +22.98 | +9.52 |

The rows use the median of four paired ten-iteration means. Each column is estimated separately. jQuery had the largest absolute gap, including 174.11 ms of additional synchronous work when completing the list. React Redux had the largest relative gap. Chart.js had the smallest relative gap, and Sanderling finished its async phase sooner in those pairs. [All 20 suites](suites.csv) · [All 58 actions](actions.csv) · [Eight sessions](sessions.csv)

Synchronous phases accounted for **68.36%** of the log-score gap. The TodoMVC suites together contributed 68.79% across both phases. The largest single contribution was synchronous ES5 item creation at 4.02%. Async work in the Vue, Lit, Preact and Svelte suites contributed 17.86% in total. The decomposition uses the official suite and iteration weights. Its contributions sum to each pair's measured log-score ratio. Individual phases can include framework code, DOM calls, style, layout and scheduling. [Action and phase contributions](phase-gap.csv)

Offline replay reconstructed all 4,640 actions from 80 distinct raw iterations and checked the browser scores, screenshots, active Chrome window, executable hashes, benchmark revision and distinct GitHub worker IDs. Place both original archives and the accompanying metadata files in one directory, then run `python tools/review_preview27_chrome.py RECEIPTS OUTPUT`. [First archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/53080637684/artifacts/18377948267) · [Second archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/53080637684/artifacts/18377928409) · [Artifact metadata](artifacts.json) · [Worker metadata](jobs.json)
