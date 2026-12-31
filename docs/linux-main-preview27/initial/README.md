# Why the original cross-version gate stopped

[Run 53015656763](https://github.com/sanderlingbrowser/sanderling/actions/runs/53015656763/job/164156070872) checked the published Preview 25 (R), PR 9 (W), the combined build (V) and a clean [Preview 27 upstream build](https://github.com/sanderlingbrowser/sanderling/commit/0ec50c8dbf697ed7217f7ac93bbfc2d237360130) (Y). It stopped at the first targeted JPEG, before scoring. W and V matched R across all 11 available file comparisons each. Y matched R on the detached CSS declarations, complete canvas frame and all three targeted geometry records. The six changed files were the JPEG and raw frame at each stage.

**Only the two new overlay scrollbars changed the raw pixels.** The [upstream change](https://github.com/sanderlingbrowser/sanderling/blob/0ec50c8dbf697ed7217f7ac93bbfc2d237360130/engine/servo-layout/display_list/scroll_bars.rs#L37-L48) paints a 4 CSS pixel resting thumb with a 2 pixel gap. Each end is [one pixel narrower on both sides](https://github.com/sanderlingbrowser/sanderling/blob/0ec50c8dbf697ed7217f7ac93bbfc2d237360130/engine/servo-layout/display_list/scroll_bars.rs#L298-L330). The fixture [scrolls the element in both axes](https://github.com/sanderlingbrowser/sanderling/blob/de124a7755a668b8cc756b0a552412752030985e/tools/bench_targeted.py#L91-L125). Every changed pixel belongs to one of the following strips in the 1280 × 900 frame. Bounds are inclusive.

| Stage | Vertical x, y | Pixels | Horizontal x, y | Pixels | Total |
|---|---|---:|---|---:|---:|
| 0 | 255–258, 231–260 | 116 | 25–158, 311–314 | 532 | 648 |
| 1 | 250–253, 282–311 | 116 | 41–173, 349–352 | 528 | 644 |
| 2 | 257–260, 236–263 | 108 | 37–169, 297–300 | 528 | 636 |

The [resting color](https://github.com/sanderlingbrowser/sanderling/blob/0ec50c8dbf697ed7217f7ac93bbfc2d237360130/engine/servo-layout/display_list/scroll_bars.rs#L144-L150) is 50% gray at 60% opacity. Stage 0 changed 426 cream pixels from `#f7efd6` to `#afaca2` and 222 red pixels from `#c7575d` to `#9c6f71`. Under the modal backdrop, all 644 pixels changed from `#bebbac` to `#868683`. Stage 2 changed 636 cream pixels as in stage 0.

A PR 9 candidate on Preview 27 has to match Y across the complete frames including the scrollbars. No masking, pixel tolerance or geometry exception is justified.

[Run 53016131563](https://github.com/sanderlingbrowser/sanderling/actions/runs/53016131563/job/164157656612) independently reproduced the identical R/Y file hashes and pixel locations. It stopped before the M targeted frames. The two recorded M outputs, detached declarations and the canvas frame, matched Y. Its [checks archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/53016131563/artifacts/18352177872) has SHA-256 `eafa9f458c195a52db84db32f227458b4aae8be6fb670e80aab3f60a5aecb952`. The [second comparison](linux-pr9-preview27-checks.diff.json) reports available files only.

[First check archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/53015656763/artifacts/18351073544) SHA-256 `044c47f682056db8375c852571a79978cd4ef77742b372b91355ad0c2dd10676`. [Full row spans and file hashes](linux-main-preview27-checks.diff.json) were derived with [the offline reader](../review_failed27.py).
