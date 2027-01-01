# Fresh report navigation and two script-free pages

The final-main J8 candidate took 5.40 ms longer to load a 37-byte HTML document than the existing PR did. The page contained a doctype and a static title. On each of the six workers, the median paired difference was positive, ranging from 6.16 to 10.03 ms. A page script is therefore unnecessary to reproduce part of the load regression. The existing PR used Preview 25. Both the published Preview 27 browser and the J8 candidate took longer on the equal-length static document. [Hosted run](https://github.com/sanderlingbrowser/sanderling/actions/runs/53076652583)

| Duration | J8 candidate E vs existing PR W | Shipped Preview 27 C vs W | E vs shipped C |
|---|---:|---:|---:|
| 37-byte static page load | +5.40 [1.84, 8.96] | +3.63 [−1.78, 9.03] | +1.77 [−1.92, 5.47] |
| 2,398-byte static page load | +14.29 [0.54, 28.04] | +7.38 [5.51, 9.25] | +6.91 [−7.23, 21.06] |
| Original report page load | +11.45 [7.34, 15.55] | +22.72 [8.88, 36.56] | −11.27 [−24.60, 2.05] |
| Report calculation | +5.29 [3.44, 7.13] | +10.86 [7.65, 14.08] | −5.58 [−7.74, −3.41] |
| Rest of the report page load | +6.16 [2.49, 9.83] | +11.86 [−3.02, 26.73] | −5.70 [−19.40, 8.00] |

All entries are mean paired differences in milliseconds with unadjusted 95% t intervals across six independent GitHub-hosted Linux workers. A positive value means the first browser took longer. Each worker ran twelve blocks and used all six browser orders twice for each page. The analysis includes every visit. The equal-length static document contains the same title followed by a whitespace-filled HTML comment. Its extra E/W delay relative to the short document was +8.89 ms [−2.57, 20.34]. That interval leaves the effect of byte length uncertain.

Each visit started a new browser process and requested the same loopback URL. The HTTP response used the project's ordinary server with caching disabled. The recorder checked the SHA-256 of each response and the browser-reported URL and title. The original report checked all four totals from its 6,000 input records. The browser's load clock spans the original page request through the load-complete notification. Startup time before the request and the later two-second measurement settle interval are outside it.

The packages came from the exact verified release-comparison artifact. Replay checked the sizes and GitHub digests of the six worker artifacts and the summary, validated 648 navigation records, matched all six worker IDs, and reproduced the hosted estimates. The data establish a residual on a static page. They cannot assign it to process startup after the request, HTTP processing, parsing, layout, painting, or delivery of the load-complete event. [Recorder](https://github.com/sanderlingbrowser/sanderling/blob/cb591b95e72bc87dbc074e192c3913f0ac13c771/tools/navigation_controls.py) · [Full results and worker estimates](verified.json) · [Individual visits](visits.csv)
