# Numeric literal folding in the J8 compiler

The [baseline compiler](https://github.com/sanderlingbrowser/sanderling/blob/9b0a91640b2799a2930e94f52d353e6ca477ba76/js/crates/j8compiler/src/js/expr.rs#L597) emits the operands and arithmetic operation for direct numeric literal pairs. Its existing [number emitter](https://github.com/sanderlingbrowser/sanderling/blob/9b0a91640b2799a2930e94f52d353e6ca477ba76/js/crates/j8compiler/src/js/mod.rs#L979) already preserves the floating-point bit pattern when deciding whether it can emit an integer constant.

Across nine production JavaScript bundles, **383 of 89,775 binary expressions (0.43%)** had an arithmetic operator and two direct numeric literals. Of 37,139 functions, 99 contained eligible expressions. Sixteen eligible sites appeared lexically in loops. Most projects offered little scope for this particular compiler change. A function with a single eligible site could still run frequently. These counts measure source coverage only. [Bundle URLs, checksums and per-operator counts](sites.csv)

| Source | Binary expressions | Eligible sites | Functions containing a site |
|---|---:|---:|---:|
| draw.io 26.2.2 | 53,317 | 292 | 38 |
| Monaco 0.52.2 | 19,591 | 52 | 33 |
| Three.js 0.171.0, renderer and core | 7,927 | 32 | 21 |
| Vue 3.5.13 | 1,553 | 3 | 3 |
| Lodash 4.17.21 | 1,097 | 2 | 2 |
| Chart.js 4.4.7 | 3,082 | 2 | 2 |
| jQuery 3.7.1 | 1,075 | 0 | 0 |
| React DOM 18.3.1 | 2,133 | 0 | 0 |

The seven runtime-library bundles contained 39 sites, all divisions. Twenty-nine spelled infinity as `1/0`. The draw.io application had 277 multiplications. Four sidebar palette builders alone held 193 eligible expressions. The separate unminified Lodash check found two sites.

In Sanderling's original pricing fixture the generator makes 128 eligible remainder expressions, one in each pricing-rule function. The report fixture has none. Timing pricing in isolation would give this transformation disproportionate weight. The source survey provides little support for prioritizing it as a general page-load or Speedometer improvement. No application code was changed or timed for this investigation. [Original workload and generator](https://github.com/sanderlingbrowser/sanderling/blob/f96459fac712c45571b5762792c58529e6a30d0d/tools/bench_engine.py)

The survey parsed the source with Node's bundled Acorn parser, preserving parentheses. It counted binary addition, subtraction, multiplication, division and remainder only when both operands were numeric literal nodes. Unary-minus expressions, bigint literals, property reads and calls were outside that set. Every source was read as data. The source manifest includes a hash of each original workload HTML file and the extracted script.
