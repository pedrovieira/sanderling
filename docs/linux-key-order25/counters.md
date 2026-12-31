# Object.keys cache reuse

[R and C](https://github.com/sanderlingbrowser/sanderling/actions/runs/52947000770) are instrumented builds of Preview 25 and the combined change. [Q](https://github.com/sanderlingbrowser/sanderling/actions/runs/52950667492) adds [one change to C](https://github.com/sanderlingbrowser/sanderling/commit/c5959a8627162732a10d40adb28c2d262196180b). It checks whether a digit-leading name is an array index before sending enumeration to the sorting path. Version strings such as `0.1.0-preview.7` stay in insertion order.

## Report aggregation

Q recorded **5,989 additional cache hits** over C and 5,999 fewer regular calls. All three runs returned `[6000, 1000, 2000, 600]` and allocated the same number of JavaScript result arrays. The cache keeps a private name list. Each successful `Object.keys` still returns a fresh copy.

| Count | R | C | Q |
| --- | ---: | ---: | ---: |
| Fresh JavaScript result arrays | 12,000 | 12,000 | 12,000 |
| Elements in those arrays | 101,945 | 101,945 | 101,945 |
| Quick calls reusing cached names | 5,999 | 5,999 | 11,988 |
| Quick calls building a name list | 2 | 2 | 12 |
| Regular builtin calls | 5,999 | 5,999 | 0 |
| Elements in results from cache hits | 41,993 | 41,993 | 101,883 |

The fixture enumerates a report and a version map on every pass. Both controls recorded 59,945 elements on the regular path, exactly the total expected for the nonempty map. Q built 10 additional private lists, all within the first 32 calls. That fits the map growing to ten keys. The trace contains no key strings or shape identifiers.

## Speedometer 3.1

| Count | R | C | Q |
| --- | ---: | ---: | ---: |
| Full process arrays observed | 866,304 | 866,240 | 866,176 |
| Outside actions | 10,976 | 10,976 | 11,040 |
| Unresolved at boundaries or across gaps | 25,601 | 35,840 | 41,312 |
| Inside an action | 829,727 | 819,424 | 813,824 |
| Cached names inside actions | 826,167 | 816,011 | 810,551 |
| New name lists inside actions | 3,521 | 3,373 | 3,233 |
| Regular calls inside actions | 39 | 40 | 40 |
| Cached, immediate length overwrite | 41 | 37 | 42 |
| Cached, move before length overwrite | 703 | 671 | 707 |
| Cached, compiled quick call with another use | 797,199 | 788,530 | 779,970 |

Inside actions, 99.58% of result arrays on C and 99.60% on Q used cached names. TodoMVC React Redux and React Complex DOM accounted for 95.6% of those hits on Q. The last three rows describe selected bytecode uses inside actions. An intervening move can leave another reference to the array.

Each run covered 580 actions in 10 iterations. The reviewer assigns an entire page batch to an action only when its timestamps fit one of the 1,160 sync or async marks with a margin of 1 ms plus measured clock drift. The unresolved share varies by run. Up to 31 trailing calls per run may be absent. These allocation counts cannot establish a speed change.

## Offline replay

From the repository root run `python3 tools/review_keys39.py keys39-R.zip keys39-C.zip keys39-Q.zip` with the three downloaded artifacts. The reviewer checks the recorded executable hashes, inputs, trace hashes, fixture answers and saved summaries, then independently assigns batches to action intervals.
