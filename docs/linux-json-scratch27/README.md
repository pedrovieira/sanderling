# JSON parser scratch storage on initial Preview 27

[The J8 candidate](https://github.com/sanderlingbrowser/sanderling/commit/25df171fc9c3be3d6584560b3f9431cf8f40365b) retains temporary property-shape storage while another JSON value can consume it. The parser also defers allocating that storage until it needs it. This targets repeated object parsing during report processing. The shared object-shape cache remains in use.

The isolated change gained 0.93% on Speedometer 3.1, with a 95% interval from −0.82% to +2.70%. Report aggregation took 1.68% less time, with an interval from −7.27% to +4.24%. None of the six measurements established an improvement over the parent. The published PR on Preview 25 still finished report aggregation sooner. The candidate stays on its experiment branch.

| Measurement | Candidate vs its PR parent M | Candidate vs initial upstream Y | Candidate vs published PR W |
|---|---:|---:|---:|
| Speedometer 3.1 ↑ | +0.93% [−0.82%, +2.70%] | +2.14% [−1.39%, +5.79%] | −1.53% [−2.91%, −0.12%] |
| Pricing load ↓ | +0.15% [−4.49%, +5.02%] | −0.59% [−3.38%, +2.28%] | +9.80% [+7.12%, +12.54%] |
| First pricing call ↓ | +2.26% [−2.18%, +6.90%] | +4.35% [−9.26%, +20.02%] | +19.44% [+6.29%, +34.22%] |
| Warm pricing calls ↓ | +0.82% [−6.02%, +8.16%] | −6.36% [−9.70%, −2.90%] | +2.53% [+1.18%, +3.90%] |
| Reports load ↓ | +1.43% [−6.27%, +9.77%] | −1.83% [−10.58%, +7.79%] | +13.65% [−0.71%, +30.10%] |
| Report aggregation ↓ | −1.68% [−7.27%, +4.24%] | −16.36% [−28.81%, −1.74%] | +18.81% [+11.82%, +26.24%] |

[Five score workers](https://github.com/sanderlingbrowser/sanderling/actions/runs/53026252021) each ran two sessions per browser. Every score uses ten official iterations. The 50 sessions supplied 29,000 checked actions. Six other workers ran 1,500 fresh page navigations. The effects average paired log ratios on independent workers. Brackets give unadjusted 95% t intervals. Each comparison uses the same VM for both builds.

The score hosts included an Intel Xeon and three AMD EPYC models. Candidate K scored between 4.96 and 8.48 across those machines. The pooled medians were 5.552 for K, 5.605 for parent M, 5.476 for Y and 5.730 for W. The improvement estimate above pairs builds before averaging. These measurements predate the [published Preview 27 comparison](../linux-final-preview27/release.md).

K passed the existing compiler and executor checks, the JSON builtins test and 19 browser integration tests. The new fixture checks nested objects, property order, duplicate names, escapes, parser errors and recursive reviver calls. Node supplied the external JS reference. The normal JS, layout and full-frame checks passed on the exact candidate executable. Independent replay reproduced the hosted results from all 13 measurement archives. [Source and fixtures](https://github.com/sanderlingbrowser/sanderling/commit/25df171fc9c3be3d6584560b3f9431cf8f40365b) · [Build and tests](https://github.com/sanderlingbrowser/sanderling/actions/runs/53026170159) · [All paired effects](effects.csv)
