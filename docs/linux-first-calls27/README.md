# First and repeated business calls on the initial Preview 27 main

This study used [the initial Preview 27 main](https://github.com/sanderlingbrowser/sanderling/commit/0ec50c8dbf697ed7217f7ac93bbfc2d237360130) and [its PR integration](https://github.com/sanderlingbrowser/sanderling/commit/8453966391d52a7aafa4d0ebf46041f6ee1e96cd). The [fresh-browser study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53029062004) places the report slowdown in the first few calls. The Preview 27 PR build M took **18.7% longer on the original report calculation** than the earlier Preview 25 PR W. The same pattern appears upstream. Stock Preview 27 Y took 16.5% longer than stock Preview 25 R [+13.1%, +20.0%]. Within Preview 27, M took 15.4% less time than Y.

On all four workers M trailed W on the original report calculation and calls 2–4 of the repeated series. By calls 17–32, M led W on every worker. The M/W time ratio fell 21.4% [−24.1%, −18.6%] from the first series call to that later window. The timing data cannot distinguish compilation, allocation, or other causes.

## Original pages

These controls preserve the [existing business fixtures](https://github.com/sanderlingbrowser/sanderling/blob/2f6b68fa81720977f7e063277c039e151a8852c2/tools/bench_engine.py). Times are arithmetic means in milliseconds per call or page load. Load runs from the page request until the browser reports completion and includes JavaScript. The report page validates and aggregates 6,000 entries. The pricing page times call 1 and calls 14–21, with 12 warm-up calls in between. The table divides the last block by eight.

| Work | R | W | Y | M | M/W | M/Y |
|---|---:|---:|---:|---:|---:|---:|
| Reports first | 36.55 | 30.26 | 42.51 | 35.96 | +18.7% [+10.4, +27.6] | −15.4% [−21.0, −9.5] |
| Reports load | 139.75 | 119.44 | 138.32 | 134.60 | +12.5% [+6.1, +19.2] | −2.5% [−7.0, +2.2] |
| Pricing first | 9.50 | 8.84 | 10.00 | 10.30 | +16.1% [+8.5, +24.2] | +2.3% [−11.3, +18.0] |
| Pricing 14–21 | 6.27 | 5.20 | 5.70 | 5.30 | +1.3% [−16.1, +22.3] | −6.7% [−12.6, −0.3] |
| Pricing load | 245.99 | 232.73 | 259.58 | 255.64 | +9.8% [+6.2, +13.6] | −1.3% [−6.8, +4.6] |

The [earlier five-package run](https://github.com/sanderlingbrowser/sanderling/actions/runs/53020223864) measured M/W at +22.7% for the first report calculation and +16.3% for the first pricing call. The current controls reproduce both slowdowns. Cross-release comparisons include every browser change between the two versions.

## Calls within the same page

Each series executes the same calculation 32 times. Negative changes favor the left build.

| Work | Call 1 | Calls 2–4 | Calls 5–8 | Calls 9–16 | Calls 17–32 |
|---|---:|---:|---:|---:|---:|
| Reports M/W | +24.8% [+19.7, +30.0] | +35.1% [+21.4, +50.4] | +1.2% [−1.1, +3.6] | −6.3% [−16.3, +4.9] | −1.9% [−3.1, −0.8] |
| Reports M/Y | −14.5% [−21.8, −6.5] | −21.1% [−30.1, −11.0] | −25.3% [−26.1, −24.5] | −29.5% [−33.1, −25.7] | −33.1% [−34.4, −31.9] |
| Reports Y/R | +18.8% [+12.1, +26.0] | +18.5% [+4.9, +33.9] | −5.9% [−9.0, −2.7] | −7.4% [−13.8, −0.5] | −7.4% [−7.9, −6.9] |
| Pricing M/W | +12.7% [+1.8, +24.7] | +7.6% [−10.1, +28.7] | +9.1% [−4.5, +24.6] | +6.6% [+0.8, +12.7] | +10.6% [+0.8, +21.4] |
| Pricing M/Y | +3.3% [−6.1, +13.6] | +28.1% [+20.3, +36.3] | −14.6% [−22.0, −6.5] | −6.1% [−10.5, −1.6] | −10.0% [−18.4, −0.7] |
| Pricing Y/R | +5.9% [−14.1, +30.5] | +15.2% [+1.7, +30.5] | +19.6% [+5.4, +35.7] | −3.2% [−5.6, −0.8] | −7.0% [−16.0, +2.9] |

The [earlier MCP diagnostic](https://github.com/sanderlingbrowser/sanderling/actions/runs/53028345068) averaged 32 ordinary report repetitions and measured M/W at +1.5% [−4.4%, +7.8%]. Averaged over all 32 calls here, M/W was +4.0% [−0.1%, +8.2%]. Both averages obscure the initial cost. The MCP study added batch clocks only in separate visits. These series retain the original report-by-report order.

Pricing was still warming. W fell from 5.41 ms at call 16 to 3.16 ms at call 32, and M from 5.77 ms to 3.45 ms. The series showed +7.6% [+2.0%, +13.4%] for M/W at calls 14–21. The original control is much less precise. The prior MCP pricing result of −1.3% [−9.6%, +7.8%] covered 96 repetitions after navigation, under a different launch mode.

## Does the series change the first call?

The [diagnostic](https://github.com/sanderlingbrowser/sanderling/blob/2f6b68fa81720977f7e063277c039e151a8852c2/tools/business_trajectory27.py) adds a timing array and a loop around the calculation before its first timer. It checks and records each answer after stopping that timer. The pricing control times eight consecutive calls together, while the diagnostic times each separately. These changes can affect compilation and scheduling.

| Series vs original | R | W | Y | M | Effect on M/W |
|---|---:|---:|---:|---:|---:|
| Reports first | −1.0% | −3.0% | +0.9% | +2.0% | +5.1% [−0.7, +11.2] |
| Pricing first | −0.3% | +4.1% | +0.1% | +1.1% | −2.9% [−9.7, +4.3] |
| Pricing 14–21 | −0.6% | −2.0% | +4.8% | +4.1% | +6.2% [−11.0, +26.6] |

The last column is the change in the M/W time ratio when moving from the original page to the series. All twelve per-browser control intervals include zero. They do not establish equivalent timings. For the first report call, the series could overstate the M/W ratio by as much as 11.2% within this interval. Use the original pages for the size of the first-call effect.

## Receipt review

Four independent hosted Linux jobs each ran eight blocks of four executables, two pages and two modes. Each executable occupied each position twice per page and mode on each worker. The 512 fresh `--measure` launches include 256 series launches with 8,192 individually checked calls. We averaged paired log time ratios over the eight blocks within each worker. Brackets show unadjusted 95% Student t intervals across the four worker estimates with three degrees of freedom. Single-call and additional ratio comparisons are exploratory.

The [five receipts](receipts.csv) pin the archive hashes and jobs. Offline replay checked the binary identities, independently reconstructed HTML hashes, exact order and all recorded answers. It reproduced all 68 means, 85 between-build intervals and 12 series-to-control intervals in the [hosted summary](https://github.com/sanderlingbrowser/sanderling/actions/runs/53029062004/artifacts/18356707432). See [individual calls](calls.csv), [effects and control checks](effects.csv), [worker estimates](hosts.csv) and [the reconstructed summary](summary.json).
