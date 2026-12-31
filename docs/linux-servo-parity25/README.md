# Compatibility checks for the Servo performance branch

The published Preview 25 browser and [PR #9 at 5ad3064](https://github.com/sanderlingbrowser/sanderling/commit/5ad306456edb9e5407ea2d3be5456102018d737c) agreed on both document modes, every pixel of the fractional canvas and all three mixed-image states. [PR #20 at 652bc31](https://github.com/sanderlingbrowser/sanderling/commit/652bc317edb39212366f77f78dc70539a3dd4e21) differed on all three checks. The same differences appeared when its Servo changes were combined with PR #9’s JavaScript engine and Linux profile.

| Check | Preview 25 and PR #9 | Original PR #20 | Repaired build |
|---|---|---|---|
| Unitless width and height on an element parsed into a quirks document from a standards-mode page | Both declarations empty | `12px` and `13px` | Both empty |
| First blue pixel in a half-pixel-offset canvas at scale 1 | Column 25 | Column 24, changing 20 pixels | Column 25, complete frame matched |
| Mixed bitmap and inline SVG page across three updates | Completed all three | Page thread stopped on the first frame | Completed all three, image bytes and state matched |

The [fractional paint and DOM capture](https://github.com/sanderlingbrowser/sanderling/actions/runs/52987357863) used stable, lossless 1280 × 900 RGB frames. The [two-fix run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52987686986) matched both controls on the CSS and canvas checks before reaching the mixed-image failure. The [corrected image run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52992254667) independently exercised the same mixed page and saved its three JSON snapshots and rendered frames.

## Changes

- [Rectangle snapping](https://github.com/sanderlingbrowser/sanderling/commit/917018f13ad091d392bc3feb6d37a32346d9e33c) uses Preview 25’s Euclid rounding rule for rectangle boundaries and preserves the separate point rule. Three hosted tests compared identity, translation and scaled or reflected geometry with the baseline. Each caught the old difference and passed on the correction. Both builds used the same 780 external packages from the lockfile. [Unit results](https://github.com/sanderlingbrowser/sanderling/actions/runs/52987986558)
- [Detached CSS declarations](https://github.com/sanderlingbrowser/sanderling/commit/a7400663d2822fb279a544a39db3355c047eb4c8) use the owning window’s active document mode when parsing CSSOM writes. Tests cover both host document modes, both detached document modes, and writes through `setProperty` and `cssText`.
- [SVG uploads](https://github.com/sanderlingbrowser/sanderling/commit/920a9e566487ced8b9f5475640e824b8bbdfdc02) preserve the update sequence while sending at most 63 pixel uploads in one IPC message. The Unix transport can need a descriptor for fragmentation. Deletions travel in their original order. [Original browser checks](https://github.com/sanderlingbrowser/sanderling/actions/runs/52986031232) · [Combined browser checks](https://github.com/sanderlingbrowser/sanderling/actions/runs/52986031220)

The combined experiment includes all three corrections at [3e0cca8](https://github.com/sanderlingbrowser/sanderling/commit/3e0cca81d0b10fc64ab45a5eb7a82d5377e8585c). Its dependency lock is identical to Preview 25’s. The [benchmark run](https://github.com/sanderlingbrowser/sanderling/actions/runs/52992312966) verifies geometry, hit tests and complete frames before collecting scores.

## Dialog text

The three-fix build then passed the mixed-image page but changed 292 pixels on the word “layer” in an open dialog. The original word used subpixel antialiasing. After the layout change merged adjacent text items, it used single-channel coverage. Layout coordinates and the other two complete frames matched. [Lossless frame analysis](dialog-text.md)

[Restoring the text item boundaries](https://github.com/sanderlingbrowser/sanderling/commit/bc814c5513e34ce88f1eb15756bf1b88374352f0) restored pixel parity in the combined build. The candidate passed the full JavaScript, geometry, hit-testing and frame checks. [Conformance run](https://github.com/sanderlingbrowser/sanderling/actions/runs/53000167711) · [Four corrections on the original Servo branch](https://github.com/sanderlingbrowser/sanderling/compare/652bc317edb39212366f77f78dc70539a3dd4e21...aee47761bcb45a25969b41827e1bca2f07a56dc9)
