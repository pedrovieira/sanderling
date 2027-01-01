# Live DOM collection traversal on Preview 28

In a catalog of 576 mixed HTML and SVG elements, the direct wildcard iterator reduced the time for nonsequential index reads by 1.92 ms. All six hosts measured a reduction. Both wildcard page-load intervals include zero. [Source](https://github.com/sanderlingbrowser/sanderling/commit/67ad0e175d1535b8c07a44f2273804f6aa9e5176) · [Hosted page measurements](https://github.com/sanderlingbrowser/sanderling/actions/runs/53089285564)

| Collection | Jump traversal, time vs J8 parent | Difference (ms) | Full page, time vs J8 parent |
|---|---:|---:|---:|
| All tag names | −40.81% [−53.02, −25.44] | −1.92 | −4.72% [−11.09, +2.10] |
| All namespaces and local names | −31.39% [−51.19, −3.55] | −1.07 | −12.32% [−26.25, +4.23] |
| SVG namespace, all local names | +5.05% [−4.52, +15.57] | +0.10 | +0.97% [−3.84, +6.02] |
| HTML span | −5.88% [−13.18, +2.03] | −0.04 | −7.04% [−19.71, +7.63] |

The named controls also changed. An SVG-namespace forward pass took 0.063 ms longer (+11.86%, 95% interval +4.16 to +20.12). The forward pass over spans took 0.051 ms less (−15.59%, −27.17 to −2.18). The page checked every returned element against an independently maintained list, including length after insertion and removal. Each worker ran 64 fresh browser processes in balanced orders across four queries and four builds. Intervals use the six independent worker means of paired log time ratios and are unadjusted across phases. [All phases, release and PR comparisons](effects.csv) · [Worker CPU models](workers.json) · [Page source](https://github.com/sanderlingbrowser/sanderling/blob/1b4f2bbcbe32e06c3251215b5aea3fcffe82f33c/tests/pages/wildcard-collection-costs.html)

The change gives collections that match every descendant element a direct traversal. WebKit also uses a dedicated all-descendants collection for tag-name wildcard lookup. The existing Sanderling path served other tag and namespace combinations during these tests. A separate correctness fixture covers HTML, XML, SVG, shadow trees, detached roots, namespace matching, live mutations and indexing. [WebKit collection selection](https://github.com/WebKit/WebKit/blob/956ade84f0fac485d2ba4d8b60431796b05c59bc/Source/WebCore/dom/ContainerNode.cpp#L1306-L1319) · [Behavior checks](https://github.com/sanderlingbrowser/sanderling/blob/d181fea9092bbc0d5d0aec27809af50d72786992/tests/dom-wildcard-collections.js)

An independent native entry trace on the ordinary candidate counted 8,118 wildcard collection creations in official Speedometer action phases. TodoMVC-jQuery accounted for 5,400 and TodoMVC-Backbone for the remaining 2,718. Named-only lookup triggered the ordinary constructor and left the wildcard counter unchanged. Traced sessions are excluded from scoring. [Native trace](https://github.com/sanderlingbrowser/sanderling/actions/runs/53088157753) · [Independent ordinary Speedometer study](https://github.com/sanderlingbrowser/sanderling/actions/runs/53084934698)
