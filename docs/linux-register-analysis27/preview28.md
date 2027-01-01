# Packed live-register sets on Preview 28

On one GitHub-hosted Linux worker, the packed register analysis took **14.689 ms** across 1,529 sampled compilations. The existing analysis took **15.650 ms** on the same bytecode, a reduction of **6.14%**. All 1,529 live-register maps matched. The original implementation ran first for 765 inputs, where the change took 7.25% less time. The candidate ran first on the other 764, where it took 5.24% less time. [Candidate source](https://github.com/sanderlingbrowser/sanderling/commit/86b949de0396088590d641bb81d92c7eda871fb7) · [Hosted compiler observer](https://github.com/sanderlingbrowser/sanderling/actions/runs/53084005753)

| Bytecode instructions | Sampled compilations | Change in total pass time |
|---|---:|---:|
| Up to 32 | 1,154 | +12.09% |
| 33–96 | 231 | −11.35% |
| 97–256 | 108 | −12.63% |
| Over 256 | 36 | −8.51% |

The browser observer sampled every eighth compilation during one full 580-action Speedometer 3.1 session. The real functions used 4 to 51 registers. A separate differential check exercised 39,840 combinations of bytecodes, register counts from zero through 129, and operands around word boundaries. This covers the multiword representation as well. Offline replay reproduced the recorded totals and all 1,529 timing rows from the raw logs. The archive SHA-256 is `ec8be5efc8511d5fefe9006dee3a08f89c634f584b6e30558bdd2c31cd5da355`. [Raw archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/53084005753/artifacts/18380257240) · [Replay tool](../../tools/read_register_masks28.py)

The sampled pass saved 0.961 ms in total. The change cost time on the smallest functions, which were three quarters of the sample. The production browser comparison measures the resulting effect on Speedometer, pricing and reports across independent workers. [Ordinary-browser comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/53083812350)
