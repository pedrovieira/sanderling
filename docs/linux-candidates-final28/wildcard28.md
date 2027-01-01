# Wildcard DOM collections

The candidate's median Speedometer 3.1 score was 7.795 across a study of 72 official sessions and 41,760 timed actions. The released browser scored 7.723 on these workers. [Source](https://github.com/sanderlingbrowser/sanderling/commit/67ad0e175d1535b8c07a44f2273804f6aa9e5176) · [Hosted workers and raw receipts](https://github.com/sanderlingbrowser/sanderling/actions/runs/53084934698)

| Measure | vs J8 parent | vs shipped 28 | vs shipped 27 | vs PR 9 |
|---|---:|---:|---:|---:|
| Score | -0.65% [-1.82, +0.54] | +1.21% [-0.67, +3.13] | +5.31% [+3.66, +6.98] | +12.16% [+9.75, +14.63] |
| Pricing load | +0.43% [-4.25, +5.33] | +4.74% [-0.37, +10.11] | +4.88% [+2.49, +7.32] | +15.40% [+14.05, +16.77] |
| First pricing calls | +0.92% [-0.76, +2.64] | +2.30% [-2.42, +7.24] | +3.47% [-0.67, +7.78] | +16.77% [+8.93, +25.17] |
| Warmed pricing calls | +2.53% [-1.86, +7.13] | -20.85% [-23.12, -18.52] | +2.44% [-3.87, +9.15] | +11.84% [+8.35, +15.44] |
| Report load | -0.76% [-7.37, +6.32] | -4.66% [-8.78, -0.35] | -2.12% [-7.16, +3.19] | +14.50% [+13.34, +15.66] |
| Aggregation | -0.99% [-7.18, +5.62] | -16.21% [-22.73, -9.13] | -15.13% [-18.79, -11.30] | +17.53% [+11.61, +23.77] |

Percent changes use a two-sided 95% interval across paired worker means. Higher scores and lower elapsed times are better. [Comparison methods and other trials](README.md)

Native tracing counted 8,118 wildcard collection creations during timed Speedometer actions. On six separate hosts, a mixed HTML/SVG page reduced wildcard jumping-index traversal by 40.81% for tag lookup and 31.39% for namespace lookup. In the ordinary Speedometer sessions, total action time was +0.98% [−2.76, +4.86] in TodoMVC-jQuery and +1.31% [−2.41, +5.16] in TodoMVC-Backbone. [Indexing, page loads and named controls](../linux-wildcard-collection28/README.md) · [Suite timings](suites.csv)
