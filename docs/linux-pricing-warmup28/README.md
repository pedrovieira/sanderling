# Pricing during the first 21 calls on Preview 28

The original pricing page took 8.67 ms longer with J8 than with the build of the same main commit that used stock JavaScript (95% interval +2.65 to +14.69). Against the published Preview 28 it took 11.22 ms longer (+6.80 to +15.65). Twelve independent GitHub workers completed 1,728 fresh navigations with the same three browser packages. [Run and raw receipts](https://github.com/sanderlingbrowser/sanderling/actions/runs/53089013263)

The page times one pricing call, runs twelve more and times the last eight. The companion page added exactly two clock reads around the middle twelve. Every navigation returned the expected first answer and final checksum. Differences below are J8 minus the comparison browser, in milliseconds. The four component estimates add to the instrumented load difference on each worker.

| Portion | vs stock rebuild, mean [95% interval] | vs shipped 28, mean [95% interval] |
|---|---:|---:|
| Original full load | +8.67 [+2.65, +14.69] | +11.22 [+6.80, +15.65] |
| Instrumented full load | +10.68 [+4.33, +17.03] | +12.72 [+8.95, +16.50] |
| First call | +0.14 [−0.12, +0.41] | +0.09 [−0.06, +0.24] |
| Calls 2–13 | +20.32 [+15.02, +25.63] | +21.95 [+17.81, +26.10] |
| Calls 14–21 | −12.83 [−14.24, −11.41] | −12.88 [−14.46, −11.31] |
| Outside all 21 calls | +3.04 [−0.89, +6.96] | +3.56 [+0.30, +6.82] |

**The probe missed its equivalence requirement.** Eleven of fifteen paired 90% intervals fell inside the prespecified ±2.50 ms margin. The four misses were all full-load checks. The J8-minus-stock difference shifted by +2.01 ms (90% interval −2.03 to +6.05), and J8-minus-release shifted by +1.50 ms (−1.98 to +4.98). The phase measurements describe the instrumented page. They leave the original page's outside-JavaScript cost unresolved. [All 15 equivalence checks](equivalence.csv) · [All phase estimates](effects.csv)

Each host balanced the six browser/fixture combinations over 24 complete blocks. Input bytes were pinned by size and SHA-256. The original page was 45,825 bytes. The companion was 45,913 bytes. Each load used a fresh process, original production settings, one loopback HTTP request and the same resource hashes. Effects use the arithmetic mean of paired differences on each worker and independent worker intervals. [Source and input identities](https://github.com/sanderlingbrowser/sanderling/blob/33419dfa4945a77f15d61d7c5f2795c2417fa544/tools/measure_pricing_warmup28.py) · [Host models](workers.json)
