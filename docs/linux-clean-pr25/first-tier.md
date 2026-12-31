# Small-function results on the current PR

The first-tier prototype would cover too little work to justify adding a code generator. A diagnostic on the PR counted ordinary openings of prepared functions before machine code took over. The proposed route required a complete, straight-line leaf body and checked the active realm, budget, debugger state and property guards. It excluded calls J8 already handles directly and discounted folded instructions. [Hosted run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52972422637) · [Instrumentation](https://github.com/sanderlingbrowser/sanderling/blob/b6e65dbb0ae0fdd331663657f29982cd9aecb421/tools/leaf44.rs)

| Timed actions across all ten iterations | Observation |
| --- | ---: |
| Sampled openings inside an official action | 95,017 |
| Samples with eligible body shapes | 3,101 |
| Samples reaching a guarded completion | 962 |
| Dispatches within those completed bodies, after folded instructions | 1,833 |
| Sampled spans scaled by the 1-in-64 sampling probability | 11.20 ms |
| Total action time used as the denominator | 37,473.64 ms |

The estimated span share was **0.030%**. Span timing included probe overhead and scheduling and excluded the opening of each frame. It gives a sense of coverage on this host. In separate pricing and report runs, none of the 914,889 and 15,325 observed openings, respectively, matched the required body shapes. Chrome and J8 agreed on the business-page and effects-control answers.

A broader issue remains in repeated calls during a single load. In the first iteration, 16,944 sampled entries followed at least 128 openings of the same prepared function within the same action phase. The compiler had already received a request in 10,594 of those samples. Another 6,350 were still interpreted. The excluded bodies had no individual duration measurements. A useful next test is to sample active interpreter time before a request, while compilation is pending and once a result is ready. That distinction can guide changes to compilation or promotion without penalizing independent cold navigations.

The reviewer reproduced the source pins, file hashes, checkpoint counts and 1,160 action windows. One benchmark content thread lacked its last checkpoint, leaving up to 4,096 uncounted entries across more than 7.72 million. Both business runs flushed fully. To replay, extract the artifact, run `sha256sum -c trace.sha256` and `python3 trace_leaf44.py review leaf44` from its root. The ZIP SHA-256 is `5027fa31ba16084cfcd2bdba17312663bab75b469b40eaf550c1a35999fc2cf1`. [Raw archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/52972422637/artifacts/18332613889)
