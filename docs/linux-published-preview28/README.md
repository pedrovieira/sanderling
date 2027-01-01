# Published Preview 28, Preview 27 and Chrome 158

Preview 28 scored **2.96% higher than Preview 27** on Speedometer 3.1 in a direct comparison of their published Linux packages. One worker measured a 2.84% gain and the other measured 3.08%. Chrome 158 scored 2.79 times as high as Preview 28 across paired sessions. The official harness ran all 20 suites and 58 actions for ten iterations in each fresh browser. Offline replay checked all 18 sessions, 180 distinct iterations and 10,440 action records. [Hosted comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/53082844698) · [Official benchmark revision](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a) · [All session scores](sessions.csv)

| GitHub-hosted CPU | Preview 27 | Preview 28 | Chrome 158 | Paired 28 vs 27 |
|---|---:|---:|---:|---:|
| AMD EPYC 9V45 | 9.624 | 9.785 | 26.275 | +2.84% |
| AMD EPYC 7763 | 5.842 | 6.060 | 17.163 | +3.08% |
| Both workers | 7.408 | 7.685 | 21.364 | +2.96% |

The score columns are session medians. The paired comparison uses the geometric mean of three within-worker score ratios per worker, giving both workers equal weight. Absolute scores varied with the worker. Each machine ran nine sessions, with each browser occupying each position once. Together the machines covered all six browser orders. Each session used the same benchmark revision in a fresh visible window with a 1280 × 900 viewport at scale 1. Chrome and ChromeDriver were both 158.0.8127.88. These two independent workers provide a descriptive release reference. [Worker metadata](speed-jobs.json) · [Paired estimates](speed-summary.json)

## Suite timings

| Suite | Preview 28 ms | Chrome ms | 28 / Chrome time | 28 − Chrome sync ms | 28 − Chrome async ms | 28 − 27 total ms |
|---|---:|---:|---:|---:|---:|---:|
| TodoMVC jQuery | 455.62 | 125.30 | 3.57× | +322.20 | +2.69 | +16.29 |
| React Stockcharts SVG | 379.90 | 105.23 | 3.56× | +192.66 | +79.75 | −14.25 |
| TodoMVC React Redux | 221.03 | 54.81 | 3.97× | +161.34 | +3.41 | −7.94 |
| NewsSite Next | 293.28 | 117.97 | 2.37× | +57.05 | +89.08 | +2.98 |
| Charts Chart.js | 159.96 | 129.99 | 1.25× | +95.47 | −62.24 | −37.97 |
| TodoMVC WebComponents | 50.81 | 20.78 | 2.29× | +24.23 | +4.47 | −2.95 |

Each cell summarizes the six paired ten-iteration means. Differences use the median of matched samples, and ratios use their geometric mean. jQuery had the largest absolute gap relative to Chrome, with a median paired total difference of 324.67 ms. React Redux had the largest ratio. Chart.js came closest to Chrome overall, with a shorter async phase and a longer sync phase. [All 20 suites](suites.csv) · [All 58 actions](actions.csv)

## Renderer differences between releases

Four of the 22 compared outputs differed between the shipped 27 and 28 packages. Two fragment input elements moved one pixel right and down and shrank from 14 × 14 to 13 × 13. The corresponding JPEG differed at 2,280 decoded pixels within x=32–87 and y=328–375. In two targeted geometry snapshots, the transformed element's offset parent changed from `panel` to `transform`, with offset coordinates changing from (15,191) and (15,137) to (7,7). The three targeted lossless RGB buffers matched. Candidate comparisons within each release still require exact agreement with the corresponding stock package. [Hosted renderer check](https://github.com/sanderlingbrowser/sanderling/actions/runs/53082844738) · [Renderer summary](renderer-summary.json) · [Raw screenshots and geometry](https://github.com/sanderlingbrowser/sanderling/actions/runs/53082844738/artifacts/18379302586)

## Package provenance and replay

GitHub published Preview 28 at 03:00:57 UTC on January 1, 2027. Its Linux archive is 49,629,912 bytes with SHA-256 `8bcd70f89a4ac963960200cd66ff1edcb6b63e7798f06bc1ef825914ccd19a67`. The executable SHA-256 is `920a8ac6790b9c375264f71034b5a39055fabf53998620b1186f89468f1c308e`. Both checksummed release packages contain the same runtime lists and extension resources. [Published release](https://github.com/sanderlingbrowser/sanderling/releases/tag/v0.1.0-preview.28) · [Source at publication](https://github.com/sanderlingbrowser/sanderling/commit/0938709b15af6ded620d8adba2b96e307d28bf78) · [All 19 archive files](package.json) · [Publisher checksums](SHA256SUMS.txt)

Run `python docs/linux-published-preview28/verify_package.py PATH_TO_RELEASE_ARCHIVE` with Python 3.11 or newer to check the archive and each file without launching Sanderling. For the score replay, download the two original ZIPs into a directory and save the score artifact and job metadata there as `artifacts.json` and `jobs.json`. Run `python tools/review_published_chrome28.py RECEIPTS_DIR OUTPUT_DIR`. For the renderer replay, use its ZIP and metadata in a separate directory with `python tools/review_published_renderer28.py RECEIPTS_DIR OUTPUT_DIR`. [First score archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/53082844698/artifacts/18377539991) · [Second score archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/53082844698/artifacts/18379302571) · [Score artifact metadata](speed-artifacts.json) · [Renderer artifact metadata](renderer-artifacts.json) · [Renderer worker metadata](renderer-jobs.json)
