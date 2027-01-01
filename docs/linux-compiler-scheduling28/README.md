# Scheduling background JIT compilation on Preview 28

Lowering J8 compiler-worker priority by three Linux nice levels changed the official Speedometer 3.1 score by **−0.64%**, with a 95% interval from **−2.28% to +1.02%**. Five of the six worker means favored ordinary scheduling. The median scores were 8.609 at normal priority and 8.479 at the lower priority. We kept the engine’s existing policy. [Hosted comparison and six raw archives](https://github.com/sanderlingbrowser/sanderling/actions/runs/53087516929)

The question arose from the action-level CPU trace and V8’s distinction between normal and best-effort background compilation. Six GitHub-hosted Linux VMs ran the same ordinary J8 executable from Preview 28. Each ran four fresh visible browser sessions, in ABBA order on three machines and BAAB order on the other three. A monitor checked the kernel’s reported priority on all 423 compiler threads it observed, 215 in the control and 208 in the treatment. All other threads kept their ordinary priority. Offline replay verified the 24 sessions and their 13,920 timed actions. [JIT CPU trace](https://github.com/sanderlingbrowser/sanderling/actions/runs/53085295443) · [V8 compiler work priorities](https://chromium.googlesource.com/v8/v8.git/+/HEAD/src/compiler-dispatcher/optimizing-compile-dispatcher.h)

| Hosted block | Lower-priority score relative to control |
|---|---:|
| 0 | −0.09% |
| 1 | −0.07% |
| 2 | +1.99% |
| 3 | −1.38% |
| 4 | −2.22% |
| 5 | −2.02% |

We averaged log score ratios within each worker before computing the interval across the six workers. Both arms ran the same 100 ms thread observer and priority system calls. Its median CPU consumption was 4.50% of one core in the control and 4.52% in the treatment. Workers could execute briefly before detection. These measurements describe the monitored Linux experiment. The ordinary executable had SHA-256 `7b357831d83c37ea858d904068025df745ce3e26e93e7996887e7bb3c04a4151`. [Observer](../../tools/measure_compiler_priority28.py) · [Raw-action and scheduling replay](../../tools/review_compiler_priority28.py)
