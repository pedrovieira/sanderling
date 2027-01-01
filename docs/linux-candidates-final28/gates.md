# Verification status on Preview 28

GitHub jobs checked 2027-01-01 05:12 UTC. The worker counts include the official benchmark and the pricing and report pages. A qualified result has a complete independent replay, a passed behavior/render gate and successful unit and browser integration tests for the measured source.

| Trial | Candidate unit suites | Candidate browser integration | Behavior and renderer | Completed workers | All builds passed | Final review | Independent replay |
|---|---|---|---|---:|---|---|---|
| [PR 9 J8 changes on Preview 28](https://github.com/sanderlingbrowser/sanderling/actions/runs/53082781730) | success | success | success | 12/12 | success | success | qualified |
| [Solid-color compositor path](https://github.com/sanderlingbrowser/sanderling/actions/runs/53083030203) | success | success | success | 12/12 | success | success | qualified |
| [Whole-program linking](https://github.com/sanderlingbrowser/sanderling/actions/runs/53083213014) | success | in progress | success | 12/12 | in progress | pending | workers replayed, gates pending |
| [Register liveness masks](https://github.com/sanderlingbrowser/sanderling/actions/runs/53083812350) | [success](https://github.com/sanderlingbrowser/sanderling/actions/runs/53083742363) · [recovery success](https://github.com/sanderlingbrowser/sanderling/actions/runs/53089487032) | [failure](https://github.com/sanderlingbrowser/sanderling/actions/runs/53083742363) · [recovery in progress](https://github.com/sanderlingbrowser/sanderling/actions/runs/53089487032) | success | 12/12 | failure | skipped | workers replayed, gates pending |
| [Executor profile counts](https://github.com/sanderlingbrowser/sanderling/actions/runs/53084424227) | success | success | success | 12/12 | success | success | qualified |
| [Wildcard DOM collections](https://github.com/sanderlingbrowser/sanderling/actions/runs/53084934698) | success | in progress | success | 12/12 | in progress | pending | workers replayed, gates pending |
| [JSON member-name and string scanning](https://github.com/sanderlingbrowser/sanderling/actions/runs/53084999609) | success | in progress | success | 12/12 | in progress | pending | workers replayed, gates pending |
| [Compiler control-flow graph reuse](https://github.com/sanderlingbrowser/sanderling/actions/runs/53086847894) | success | in progress | success | 12/12 | in progress | pending | workers replayed, gates pending |
| [Single-token DOM attributes](https://github.com/sanderlingbrowser/sanderling/actions/runs/53088383321) | success | in progress | success | 0/12 | in progress | pending | pending |
| [Queue admission for early compilation](https://github.com/sanderlingbrowser/sanderling/actions/runs/53090626792) | success | in progress | in progress | 0/12 | pending | pending | pending |
| [Guarded single-pass register allocation](https://github.com/sanderlingbrowser/sanderling/actions/runs/53091318111) | pending | pending | in progress | 0/12 | pending | pending | pending |
| [Prepared callee dispatch](https://github.com/sanderlingbrowser/sanderling/actions/runs/53091341266) | pending | pending | in progress | 0/12 | pending | pending | pending |
| [DOM attributes with whole-program linking](https://github.com/sanderlingbrowser/sanderling/actions/runs/53091411225) | pending | pending | in progress | 0/24 | pending | pending | pending |

The register-mask build's original hosted runner stopped while it was compiling the integration harnesses. The recovery checks the exact measured browser executable. Both GitHub runs are retained in its row. [Test steps for every source build](source-gates.csv) · [Raw job-status snapshot](jobs.json)

The first-tier allocator additionally requires the same-input machine-dataflow check on pricing, reporting and all 580 Speedometer actions. [Symbolic check, in progress](https://github.com/sanderlingbrowser/sanderling/actions/runs/53091494419)
