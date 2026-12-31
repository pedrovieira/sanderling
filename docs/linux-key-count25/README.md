# Interpreter shortcut for the length of Object.keys

A guarded interpreter change on top of the release-based PR skipped **7,629 of 12,000 result arrays** on the report aggregation fixture. Chrome and Sanderling returned the same answers on the dedicated JS cases. The unmodified official Speedometer workloads hit the shortcut 49 times inside action windows. [Source](https://github.com/sanderlingbrowser/sanderling/commit/c324edd7a4b4e193425f78b424246d0d495e6e42) · [Allocation evidence](../linux-key-order25/shortcut-counts.md)

| Adding the shortcut to its parent | Change | Across-host 95% interval |
| --- | ---: | ---: |
| Speedometer 3.1 score | +0.15% | −0.69% to +1.01% |
| Pricing load time | +1.01% | −0.05% to +2.07% |
| Warm pricing time | +0.37% | −3.66% to +4.58% |
| Report load time | −0.24% | −5.63% to +5.45% |
| Report aggregation time | −2.24% | −5.17% to +0.77% |

All three reports VMs measured lower aggregation time, by 0.86%, 3.08% and 2.78%. The interval across the three jobs includes a small slowdown. Against the original PR head, the score fell 1.83% (95% interval 0.09% to 3.54% lower). K's median score was 7.346. The earlier trial with direct layout traversal and faster native dispatch remains the stronger candidate for the PR. The interpreter shortcut stays experimental. [Six-build comparison](../linux-key-order25/README.md)

Four public Linux VMs ran 32 official sessions and 18,560 actions. Three pricing jobs and three reports jobs ran 1,200 fresh navigations. The clean builds passed 24 JavaScript cases. Chrome independently checked the three key fixtures. [Hosted run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52958278386) · [Full results](report.md)
