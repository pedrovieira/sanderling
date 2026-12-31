# DOM insertion and native dispatch on V

[Hosted run](https://github.com/sanderlingbrowser/sanderling/actions/runs/53013242644/job/164148007323) · [Recording](https://github.com/sanderlingbrowser/sanderling/actions/runs/53013242644/artifacts/18350937870) · [Recorder](https://github.com/sanderlingbrowser/sanderling/tree/fbadcbb62df2d15909b4e098ce31061664d4439b/tools) · [Browser source](https://github.com/sanderlingbrowser/sanderling/commit/bc814c5513e34ce88f1eb15756bf1b88374352f0)

**Keep the existing insertion and dispatch paths.** The second insertion scan spent 0.171% of action time walking subtrees that yielded no work. Higher-level native calls spend much of their time executing handlers, changing DOM state or forcing layout. The [independent frame-pointer study](https://github.com/sanderlingbrowser/sanderling/blob/1928a4801e0f8b5d2bce1488280cd0ce1d60fa1b/docs/linux-integrated-callers25/README.md) also puts little CPU in the wrapper instructions themselves.

The replay verified all 580 official actions and 1,160 phase windows from one instrumented session. The action CSV matched the hosted file byte for byte. The JSON summaries contained identical values. All observed main-thread batches were either inside a unique phase or outside the measured actions. The outer Mark and Measure wrappers used to drain the counters are excluded. The separate fixture returned 64 correct listener results and exercised both outcomes of both scans.

## Insertion work

| Nonleaf second walk | Roots | Visits | Elapsed across all actions | Adjacent clock control |
|---|---:|---:|---:|---:|
| Detached, no definition lookup | 119,078 | 989,926 | 19.16 ms | 3.03 ms |
| Detached, lookup | 0 | 0 | 0 | 0 |
| Connected, no recorded target | 336,827 | 4,365,022 | 70.16 ms | 8.04 ms |
| Connected, target recorded | 2,070 | 43,260 | 1.84 ms | 0.06 ms |

Empty walks accounted for 99.55% of scanned roots and 99.20% of visits. The nonempty walks collected 2,320 reaction candidates. The workload produced no scoped registry or post-connection targets in these scans. The independent fixture produced 32 post-connection targets and 32 detached lookups. No second walk occurred in the 160 nested insertions.

| Share of suite-weighted action wall | First iteration | Iterations 3–10 | All ten |
|---|---:|---:|---:|
| Link and bind in add_child | 0.792% | 0.865% | 0.843% |
| All second walks | 0.169% | 0.182% | 0.179% |
| Empty second walks | 0.162% | 0.174% | 0.171% |
| Clock control for empty walks | 0.019% | 0.023% | 0.022% |
| Outer native setup and return, sampled | 0.511% | 0.842% | 0.774% |
| Clock control for those two intervals | 0.297% | 0.404% | 0.381% |
| Diagnostic formatting and writes | 0.714% | 0.683% | 0.677% |

Only TodoMVC-ES5 exceeded 1% for empty walks (1.021%). The next two were jQuery at 0.669% and ES6 Webpack at 0.560%. No other suite exceeded 0.18%. Any shortcut still needs an independently maintained signal for shadow descendants, registry updates, upgrades, CSP and post-connection work. The scans offer little room to repay that complexity.

## Native dispatch

The 6,623,703 bridge entries included 3,095,165 getters, 760,048 setters, 2,732,370 methods and 36,120 generic calls. While native code was active, it entered JSAPI Call or Construct 116,370 times. There were 4,622,946 nested native entries, including 2,806,412 getters. The 62,392 sampled outer calls cover only the remaining 2,000,757 entries. A sampled native body can include JS callbacks and DOM changes, so its duration cannot be counted as wrapper overhead.

The table reports raw timing and clock controls separately. The native estimate multiplies sampled setup and return by 32. The control multiplies each sample’s adjacent-clock interval by 64. Percentages average 20 suite-level fractions using each suite’s summed action time across the selected iterations. The log row intersects actual flush intervals with those action windows. Additional counter, branch and code-layout costs remain unmeasured. These figures identify exposure on one diagnostic VM and cannot establish release performance.

[Methods and limits](scope.md) · [Suite rows](replay/exposure.csv) · [Independent CPU children](branches.csv)

The ZIP SHA-256 is `645075a236389246f542993d6fa33e5ac9bf7aa2a1794e113ed2b2d7ddefe3cc`. The instrumented executable SHA-256 is `45c8fd713f83d3050c84d9da6f890af5c6fa8fea83a1a34bd2d0ed8c8fb85e6f`. To replay, place the recording and its archived Python tools next to `exposure.py`. Run `python3 review_dom46.py review linux-dom46-V.zip replay` and `python3 exposure.py`. For the independent CPU check, put `branches.py` beside the integrated study’s `trees47.py` and `review_gap47.py`, then run `python3 branches.py linux-gap47-V.zip branches.csv`.
