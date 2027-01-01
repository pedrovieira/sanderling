# JIT queue admission across the pricing page's 21 calls

The Preview 28 queue candidate deferred 15,390 of 20,416 optional early checks during the twelve warmups across 16 observed visits. The queue had reached its limit on 15,387 checks. The nonblocking lock was unavailable on three. Of the 5,026 checks that found room, 460 reached an accepted compiler request in that same invocation. A successful check can instead start feedback collection or return through another guard. Every observed visit exercised the gate. [Candidate source](https://github.com/sanderlingbrowser/sanderling/commit/8e1277d578c6b3582c175caa596ddd91563a54b8) · [Hosted measurement](https://github.com/sanderlingbrowser/sanderling/actions/runs/53091502368)

| Across 16 observed visits | First pricing call | Twelve warmups | Final eight calls |
|---|---:|---:|---:|
| Queue had room | 0 | 5,026 | 0 |
| Queue at capacity | 0 | 15,387 | 66 |
| Queue lock unavailable | 0 | 3 | 0 |
| Accepted request through this early check | 0 | 460 | 0 |
| First compilation requested through any path | 0 | 460 | 5,446 |
| Code installations on the script thread | 0 | 180 | 1,649 |

The first two calls of the final eight accounted for 5,351 of the 5,446 accepted requests in that group. There were 1,719 on call 14 and 3,632 on call 15. These submissions reached ordinary compiler admission. The optional early check governs a narrower section of the runtime. The counters cannot separate the ordinary paths that followed global patience exhaustion, a function exhausting its individual waits or another trigger. The sixteen visits produced zero replacement requests. These counts track events and can include repeat checks for a function. [Per-call counts by visit](calls.csv)

One GitHub-hosted Linux VM with four Intel Xeon Platinum 8573C vCPUs ran 64 fresh browser processes. Sixteen balanced blocks crossed the ordinary and disposable binaries with the original page and a boundary-marked copy. The copy preserves the original pricing calculation, loop counts and expected results, 1,771,685 and 35,433,700. All visits returned both answers. The disposable browser recorded thread-local counter snapshots at both boundaries of each call and wrote one log after the last call. Counting queue pressure requires one nonblocking lock attempt per eligible check in both executables. The 336 observed calls include 192 warmups. [Observer build](https://github.com/sanderlingbrowser/sanderling/actions/runs/53091310546) · [Collector](https://github.com/sanderlingbrowser/sanderling/blob/ade54cb9aad8747638a9a0e6eab363d32ae5c94e/tools/pricing_queue28.py)

On the ordinary binary the marked page added 1.70 ms to average load and 5.28 ms to the final eight calls. On the original page the observer binary added 0.53 ms to average load and 8.21 ms to the final eight. On the marked page it reduced average load by 5.75 ms and added 1.24 ms to the final eight. Queue occupancy and install timing can vary with this perturbation. These single-host controls describe the observer. The ordinary browser comparison measures performance against other builds. [Control measurements](summary.json) · [Uninstrumented Speedometer and page study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53090626792)

The raw artifact has SHA-256 `8bf949f3acb5e3830065019025dd463e7d85d03e5da33ee75e99c0fbabc7af74`. Independent replay reproduced every counter row and timing summary. Extract the artifact and run `python3 -B tools/pricing_queue28.py review DIRECTORY` at the collector revision. [Raw inputs, checks and logs](https://github.com/sanderlingbrowser/sanderling/actions/runs/53091502368/artifacts/18382857388)
