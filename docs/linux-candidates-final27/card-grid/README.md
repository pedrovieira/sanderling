# Single-token DOM attributes on the card grid

The new attribute representation did not produce a measurable improvement in card preparation. Six independent GitHub workers made 384 fresh navigations using the released Preview 27, the published PR, the J8 parent and the candidate. The normal page assigned 8,000 canonical single-token classes over two draws of 2,000 cards. A second page added spaces around the two assigned class values. CSS selects the same cards on both pages. Every load passed the existing checks for DOM size, sort order and layout height. [Hosted run](https://github.com/sanderlingbrowser/sanderling/actions/runs/53081885688) · [Card page](https://github.com/sanderlingbrowser/sanderling/blob/9c426a58a996f1cfa1f1235b9a89aff0d6f9e139/pages/app.html)

| Candidate minus parent | Milliseconds | 95% interval |
|---|---:|---:|
| Preparation on the normal page | +0.98 | −0.77 to +2.73 |
| Preparation with padded class values | +0.21 | −0.80 to +1.21 |
| Difference between the preparation effects | +0.77 | −0.97 to +2.51 |
| Class mutation on the normal page | +0.34 | −0.11 to +0.79 |
| Full normal-page navigation | −16.45 | −49.33 to +16.44 |

Full normal-page navigation changed by −2.03 ms against released Preview 27 (95% interval −8.86 to +4.79) and +7.08 ms against PR 9 (−13.20 to +27.36). Visits used the existing card page's seven phase clocks. Each worker balanced browser position and carryover across eight blocks. Intervals use six independent worker means. [All measured phases](effects.csv) · [Candidate source](https://github.com/sanderlingbrowser/sanderling/commit/cec0346fcba294b0bd430815aa52d6863a85bd40) · [Blink's handling of one-token attributes](https://chromium.googlesource.com/chromium/src/third_party/%2B/44452fddf7be79262385deee8c246e7c50b65a6f/blink/renderer/core/dom/space_split_string.cc)
