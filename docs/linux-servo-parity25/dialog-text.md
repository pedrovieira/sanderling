# The modal text changed antialiasing on one word

[Run 52992312966](https://github.com/sanderlingbrowser/sanderling/actions/runs/52992312966/job/164077720043) stopped before scoring. I compared the lossless X11 frames and geometry in [checks artifact 18344426148](https://github.com/sanderlingbrowser/sanderling/actions/runs/52992312966/artifacts/18344426148), ZIP SHA-256 `d173d1992fd75f77bc0537da825575504766d370945b9cf546fedf3656b82c22`. The builds were released Preview 25 (R), [PR 9](https://github.com/sanderlingbrowser/sanderling/commit/5ad306456edb9e5407ea2d3be5456102018d737c) (W) and [combined build 3e0cca8](https://github.com/sanderlingbrowser/sanderling/commit/3e0cca81d0b10fc64ab45a5eb7a82d5377e8585c) (V).

**Only 292 of 1,152,000 pixels changed in stage 1.** They lie on “layer” in “top layer”, in columns 531–566 and 569–576, rows 67–81 inclusive. Both controls match exactly. The geometry JSON matches across all three builds at every stage. Stage 0 and stage 2 frames match, too. The [fixture](https://github.com/sanderlingbrowser/sanderling/blob/06c427ca151181f4cd5a279391f74d7b97d743b5/tools/bench_targeted.py#L43-L56) [opens the dialog only at stage 1](https://github.com/sanderlingbrowser/sanderling/blob/06c427ca151181f4cd5a279391f74d7b97d743b5/tools/bench_targeted.py#L92-L96).

## RGB evidence

The popup spans x = 489–632, y = 59–88 inclusive. Its background is `#90e1ba` and its text is `#15304c`. For each non-background pixel, compute coverage separately for each RGB channel as `(pixel − background) / (text − background)`. The spread is the largest channel coverage minus the smallest. A single alpha value gives near-zero spread after rounding. Independent subpixel coverage can give much larger differences.

| Word | Build | Ink pixels | Spread > 0.04 | Max spread |
|---|---|---:|---:|---:|
| top | R, W and V | 145 | 0 | 0.0126 |
| layer | R and W | 302 | 242 | 0.6451 |
| layer | V | 226 | 0 | 0.0126 |

Nine pixels changed from `#196893` to `#3b676e`, another nine from `#8ba470` to `#65a494`, and twelve from `#8fe1ba` to the background. “top” was already rendered with single-channel coverage. “layer” switched from subpixel to single-channel coverage. A backdrop color change would affect the surrounding pixels as well.

## Likely mechanism and isolation

[5ad86c8](https://github.com/sanderlingbrowser/sanderling/commit/5ad86c833e38f3c0b087899be28eb764d523e050) introduced text coalescing. At a [soft wrap opportunity](https://github.com/sanderlingbrowser/sanderling/blob/3e0cca81d0b10fc64ab45a5eb7a82d5377e8585c/engine/servo-layout/flow/inline/mod.rs#L2130-L2145), layout commits an unbreakable segment to a line. W [appends the existing items](https://github.com/sanderlingbrowser/sanderling/blob/5ad306456edb9e5407ea2d3be5456102018d737c/engine/servo-layout/flow/inline/mod.rs#L2229-L2234). V [merges adjacent segments](https://github.com/sanderlingbrowser/sanderling/blob/3e0cca81d0b10fc64ab45a5eb7a82d5377e8585c/engine/servo-layout/flow/inline/mod.rs#L2250-L2257) if [font, script and text ranges agree](https://github.com/sanderlingbrowser/sanderling/blob/3e0cca81d0b10fc64ab45a5eb7a82d5377e8585c/engine/servo-layout/flow/inline/line.rs#L841-L866). This can turn two independently painted words into one text primitive.

Layout [inflates each fragment’s horizontal bounds by twice the largest glyph advance](https://github.com/sanderlingbrowser/sanderling/blob/3e0cca81d0b10fc64ab45a5eb7a82d5377e8585c/engine/servo-layout/display_list/mod.rs#L2244-L2251) and [passes those bounds to WebRender](https://github.com/sanderlingbrowser/sanderling/blob/3e0cca81d0b10fc64ab45a5eb7a82d5377e8585c/engine/servo-layout/display_list/mod.rs#L2346-L2353). With the observed 9 px monospace spacing, a fragment beginning at x = 495 extends left to about 477, outside the green rectangle. A separate second word beginning at x = 531 extends only to about 513. WebRender [derives conditional antialiasing from opaque coverage](https://github.com/sanderlingbrowser/sanderling/blob/3e0cca81d0b10fc64ab45a5eb7a82d5377e8585c/engine/webrender/src/tile_cache/mod.rs#L2891-L2945), [checks the entire primitive](https://github.com/sanderlingbrowser/sanderling/blob/3e0cca81d0b10fc64ab45a5eb7a82d5377e8585c/engine/webrender/src/prepare.rs#L754-L776) and [can disable subpixel AA for that run](https://github.com/sanderlingbrowser/sanderling/blob/3e0cca81d0b10fc64ab45a5eb7a82d5377e8585c/engine/webrender/src/prim_store/text_run.rs#L407-L410).

The archive contains no primitive trace or exact allowed rectangle. The color evidence establishes the rendering difference. To isolate the inferred cause, restore the original segment boundaries and require all three full RGB frames and geometry records to match both controls. Keep the existing antialiasing checks and exact pixel comparison.

| Stage 1 data | SHA-256 |
|---|---|
| R and W, uncompressed RGB | `91ef27106f8be59ea3a40f308bdc6c40e602f8847d12bd7c81976b25dfc2ec56` |
| V, uncompressed RGB | `5882c989d7b60b7a4c228742673e52baf160dc112575a090da873f6647f3b758` |
| Shared geometry JSON | `ba436bdede078e2ab8921a7d952857af7f23ea50b8b8c3d3746aecdba89b6b24` |
