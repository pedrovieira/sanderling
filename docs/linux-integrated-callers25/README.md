# Script CPU and native callers on the combined browser

[Hosted trace](https://github.com/sanderlingbrowser/sanderling/actions/runs/53009446726) · [Browser source](https://github.com/sanderlingbrowser/sanderling/commit/bc814c5513e34ce88f1eb15756bf1b88374352f0) · [Recorder](https://github.com/sanderlingbrowser/sanderling/blob/8f98d70838d245b9ef709d7329e9dc7f4ad86a0f/tools/trace_gap47.py)

**The main JS dispatch wrappers spend little time in their own instructions.** The larger targets span application code, style recalculation and layout. Reflow includes style recalculation, layout and display-list construction.

This unscored Linux diagnostic used the pinned Linux profile, native frame pointers and the unchanged Speedometer 3.1 workload. The profiler recorded 28,593 user CPU samples on one script thread during 1,160 sync and async intervals. All samples had at least five frames and a browser caller. Every stack started with the same instruction, symbol and module as the independent leaf export. The two replayed CSVs match the hosted results byte for byte. The clock offset moved by 311 ns. No action windows overlapped, and the largest discrepancy between a timeline duration and the reported phase was 0.17 ms.

## Where CPU time went

Percentages are points of total suite-weighted action wall time. The Sync and Async columns contribute to that total. Some JavaScript runs during Async.

| Sampled instruction | Sync | Async | Total |
|---|---:|---:|---:|
| J8 runtime outside interpreter handlers | 15.43 | 4.00 | 19.43 |
| Anonymous JIT ranges including shared stubs | 14.65 | 3.19 | 17.83 |
| Layout, style and reflow | 2.94 | 9.05 | 11.99 |
| DOM, bridge and parser | 8.81 | 2.44 | 11.24 |
| Interpreter module | 7.21 | 2.66 | 9.88 |
| Native allocator | 2.15 | 1.65 | 3.80 |

J8 plus JIT ranges account for 47.14 points, including 9.85 in Async. These instructions reach at least half of suite wall time in ten suites, led by TodoMVC-React-Redux at 75.09%. DOM, bridge and parser instructions reach 30.19% in TodoMVC-WebComponents. Across twelve TodoMVC implementations, adding items alone accounts for 11.71 points of J8 and JIT CPU, 4.73 points of DOM, bridge and parser CPU and 3.23 points of layout and style CPU.

## What callers actually contain

| Function | Entire subtree | Own instructions | Interpretation |
|---|---:|---:|---|
| mozjs call_native_method | 26.49 | 0.09 | 14.46 points reached JS execution, 6.39 reached other DOM work and 4.34 reached reflow |
| J8 machine_call | 21.40 | 0.13 | 12.29 points reached JS execution |
| Event dispatch_inner | 18.61 | 0.16 | Handler work dominates the dispatcher |
| J8 machine_getter | 4.02 | 0.20 | 3.20 points reached JS execution |
| J8 get_named_slowly | 3.94 | 0.40 | 1.40 points reached JS execution, 0.71 reached reflow and 0.82 remained in other non-bridge descendants |

These rows overlap. For each row the classifier charges each sample once, preferring visible reflow, then JS execution, DOM and bridge descendants. Attribution stops at the first unknown frame. An anonymous JIT range identifies an execution region only. Tail calls and inlined functions can remove a visible caller. Self time alone does not measure the savings from a replacement.

## Reflow

[LayoutThread::reflow](https://github.com/sanderlingbrowser/sanderling/blob/bc814c5513e34ce88f1eb15756bf1b88374352f0/engine/servo-layout/layout_impl.rs#L1430-L1478) covers 15.12 points. Its immediate children include 10.37 in restyle and tree building, 2.66 in display-list construction and 2.05 in stacking-context construction. Of 2,959 samples containing `restyle_and_build_trees`, 2,958 have the same visible return address in `LayoutThread::reflow`. One shows `Window::reflow` directly. There is no second prominent sampled call site for the optional container-query loop.

The restyle subtree contributes 3.19 sync and 7.18 async points across all 20 suites. It exceeds 1% of suite time in 19. Its direct inner method accounts for 10.34 points. The visible children below are disjoint branches of that inner method. Breadth counts suites where the branch reaches 1% of that suite’s wall time.

| Direct inner-method branch | Sync | Async | Total | Breadth |
|---|---:|---:|---:|---:|
| recalc_style_at | 1.32 | 1.35 | 2.67 | 9 |
| Full layout closure, mostly BlockFormattingContext::layout | 0.36 | 1.68 | 2.03 | 13 |
| Recursive damage and box-tree repair below dirty root | 0.28 | 1.03 | 1.31 | 11 |
| LayoutRoot::try_layout closure | 0.34 | 0.88 | 1.23 | 10 |
| Rayon worker processing a parallel style task | 0.10 | 0.64 | 0.74 | 7 |
| ElementDamageSet::apply_damage | 0.46 | 0.07 | 0.54 | 2 |
| DOM traversal closure | 0.06 | 0.46 | 0.52 | 5 |
| BoxTree::construct | 0.05 | 0.40 | 0.45 | 4 |

Style recalculation can also occur under other branches. The main `recalc_style_at` instantiation reaches 3.81 points including those nested calls. CPU in a Rayon worker frame includes executed tasks. It gives no direct measurement of blocked waiting.

Rendering updates account for 4.91 of the restyle points, all async. The getBoundingClientRect binding accounts for 2.82, mostly sync. Only 11 phase windows had samples in both origins. They contained 0.09 points of that binding’s restyle work. In 65 windows where both partial layout attempts and full layout were sampled, the attempts contributed 0.46 points. A shared phase cannot establish repeated work on the same tree or a failed partial layout. The [existing implementation](https://github.com/sanderlingbrowser/sanderling/blob/bc814c5513e34ce88f1eb15756bf1b88374352f0/engine/servo-layout/flow/mod.rs#L1519-L1526) already limits repeated failures.

## Reproduction and limits

The single hosted trace sampled user CPU every 1.000003 ms. Each suite, iteration and phase contributes estimated CPU capped at that phase’s measured wall time. Divide by that suite’s timed duration for the iteration and average over 200 suite-iteration pairs. This assigns 83.87% of action wall time to script-thread CPU. Other threads, sleeping and unsampled intervals remain outside that estimate. With equal weight per action the restyle share is 10.15%. Dropping samples within 1 ms plus clock drift of either boundary, without renormalizing, leaves 9.28 points. The diagnostic build differs from the shipping executable. The trace provides no score, confidence interval or measured speedup.

GitHub artifact `18349276729`, `linux-gap47-V.zip`, SHA-256 `b61ee281f98aa9779625798f7b0e62b5d8160793ce01bc8000b22ea81db58329`. Use the original archive with Python 3.11 or later and these local scripts.

    python3 review_gap47.py linux-gap47-V.zip replay
    python3 trees47.py linux-gap47-V.zip replay b61ee281f98aa9779625798f7b0e62b5d8160793ce01bc8000b22ea81db58329
    python3 restyle47.py linux-gap47-V.zip replay

[Phase bounds across the seven measured hosts](phase-bounds.md)
