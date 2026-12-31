# Script-thread CPU during pricing and report aggregation

These measurements use the [initial Preview 27 main](https://github.com/sanderlingbrowser/sanderling/commit/0ec50c8dbf697ed7217f7ac93bbfc2d237360130). The [final Preview 27 integration](../linux-final-preview27/integration.md) includes a later upstream renderer and compiler profile.

On Preview 27, PR 9 reduced script-thread CPU by **12.85% during report aggregation** and **14.54% during warmed pricing calls** compared with stock. Report aggregation still used 8.25% more script CPU than the existing Preview 25 PR. The first pricing call was too short and variable for this experiment to distinguish the builds. [GitHub VM run and original recordings](https://github.com/sanderlingbrowser/sanderling/actions/runs/53024812410)

| Phase and comparison | Script CPU | Elapsed while sampling | Elapsed with observer disabled |
|---|---:|---:|---:|
| Warm pricing, PR 27 vs stock 27 | −14.54% [−19.68, −9.07] | −14.73% [−20.37, −8.69] | −14.15% [−25.49, −1.09] |
| Aggregation, PR 27 vs stock 27 | −12.85% [−18.37, −6.95] | −13.39% [−18.11, −8.39] | −16.44% [−24.13, −7.96] |
| Aggregation, PR 27 vs PR 25 | +8.25% [+5.80, +10.75] | +8.61% [+3.26, +14.23] | +1.91% [−5.92, +10.40] |
| Aggregation, stock 27 vs PR 25 | +24.21% [+16.94, +31.93] | +25.39% [+20.44, +30.55] | +21.96% [+9.68, +35.61] |

Three hosted Linux workers each ran six balanced blocks with all three browsers. Each pair comprises independent browser launches with the same page, host, block and sampling mode. Brackets are 95% Student intervals across worker means of paired log ratios. All 216 navigations returned the expected answers. The timing comes from a diagnostic page that preserves the business computation and adds two script requests outside the measured region. Use the [ordinary uninstrumented comparison](../linux-main-preview27/README.md) for page-load estimates.

The observer read the single script thread's cumulative Linux scheduler counters about once per millisecond. During aggregation, the mean interpolated CPU times were 22.82 ms for stock 27, 19.83 ms for PR 27 and 18.39 ms for PR 25. Corresponding mean recorded run-queue waits were 0.47, 0.25 and 0.11 ms. The largest bracket around an aggregation endpoint was 1.58 ms. The two cumulative reads surrounding an endpoint put bounds on CPU attribution. A short phase can have an interpolated CPU estimate just above its elapsed time. Reader-enabled and reader-disabled elapsed results are included above because the reader can itself affect the schedule.

The diagnoses here identify CPU consumed by the script thread. They do not assign that time to a particular J8 instruction or native subsystem. The independent replay checked all four GitHub archive hashes, every title and all 55 summary entries. [Full statistics](statistics.json) · [Archive hashes](artifacts.csv) · [Recorder and replay](https://github.com/sanderlingbrowser/sanderling/blob/d423e6d99938367e6fb4ab1eccb6e1bd661b0322/tools/account_business27.py)
