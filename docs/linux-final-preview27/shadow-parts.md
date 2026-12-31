# Selector matching and the shadow part mutation

[The initial Preview 27 comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/53026742072) stopped in the released Preview 25 browser before scoring. The part name changed from `tile` to `other`, yet layout reported the old width. [Chrome passed the original fixture](https://github.com/sanderlingbrowser/sanderling/actions/runs/53026679901). There are no Speedometer scores or confidence intervals from this run.

[The observation run](https://github.com/sanderlingbrowser/sanderling/actions/runs/53030044434) reused the same five executables. [The recorder](https://github.com/sanderlingbrowser/sanderling/blob/449317c7fd75e42cc29d2b579de9bd92fc069994/tools/observe_stylo.py) retained every read after the first discrepancy. Each Sanderling browser matched the other four on all 115 original checks. Chrome 158.0.8127.88 differed on the renamed part's bounding width and computed width. The other 113 checks agreed.

Four separate captures painted the part blue and replayed each mutation sequence through the specified step. Each cell shows the box size in CSS pixels and the number of blue pixels in the full frame at device scale 1.

| Last operation | Chrome | All five Sanderling builds |
|---|---|---|
| Assign `part="tile"` | 59 × 13, 767 | 59 × 13, 767 |
| Rename to `other` | 61 × 13, 793 | 59 × 13, 767 |
| Replace the shadow stylesheet and set the height to 15px | 61 × 15, 915 | 61 × 15, 915 |
| Restore `tile` | 59 × 15, 885 | 61 × 15, 915 |

The change in width took effect after a stylesheet update. Restoring the name left the previous width in place again. This behavior predates the candidate. Across the original fixture and the four staged replays, the five Sanderling browsers produced byte-identical JSON, JPEGs and lossless 1280 × 900 RGB frames for each stage. The 555 reads per browser include repeated prefixes.

| Browser | Source | Executable SHA-256 |
|---|---|---|
| R | [Released Preview 25](https://github.com/sanderlingbrowser/sanderling/releases/tag/v0.1.0-preview.25) | `2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79` |
| W | [PR 9 on Preview 25](https://github.com/sanderlingbrowser/sanderling/commit/5ad306456edb9e5407ea2d3be5456102018d737c) | `3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6` |
| Y | [Initial Preview 27](https://github.com/sanderlingbrowser/sanderling/commit/0ec50c8dbf697ed7217f7ac93bbfc2d237360130) | `89445ba024e19e334d598265b0f10dfae26e6a68c0885f7120d101c12c0517dd` |
| M | [PR 9 on initial Preview 27](https://github.com/sanderlingbrowser/sanderling/commit/8453966391d52a7aafa4d0ebf46041f6ee1e96cd) | `1e5f66a2672a4d20c78640e2f82dce31c45e7439089ba93a4fcd71f0980c482d` |
| H | [Stylo changes on M](https://github.com/sanderlingbrowser/sanderling/commit/c25b272b27225e622302891c704461ec8df175fd) | `93d56b748e8641bd2b576103c72b4d33c21614fde05d2dde1238885703a69785` |

The matching work adapts rmmomintous's [selector changes](https://github.com/sanderlingbrowser/sanderling/commit/4b52242654b09bb5826e7fbbf2891908e68a944b) and [ancestor filter](https://github.com/sanderlingbrowser/sanderling/commit/560ef87fe0ada5dca1417ee3ed42485f7f828ad0). The [final Preview 27 merge](https://github.com/sanderlingbrowser/sanderling/commit/106361c387ee038aa06339f42010da6879d7ff9a) kept M's original five matching files while changing traversal scheduling and relative selector invalidation. [The final-base candidate](https://github.com/sanderlingbrowser/sanderling/commit/ccbc3310fec76f4492c25bbbd65f2717c1bc7b1f) applies H's identical five Rust files and [fixture](https://github.com/sanderlingbrowser/sanderling/blob/ccbc3310fec76f4492c25bbbd65f2717c1bc7b1f/engine/stylo/tests/selector-mutations.js) on [the new PR integration](https://github.com/sanderlingbrowser/sanderling/commit/dd8edb8c20e4f30c2d035167d7db294645b5600c). These observations cover the original five binaries only.

The [archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/53030044434/artifacts/18355953664) has SHA-256 `c22fadd993d60a76895fd253d23eb2ef5550ec12f6df15dcb367f729f0fab9ed`. It includes Chrome PNGs, the full Sanderling images, values and the generated fixture at each stage.
