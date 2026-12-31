# Preview 27 Linux profile inputs

The [candidate B](https://github.com/sanderlingbrowser/sanderling/commit/408d052aad60d2ec8a91c783dad8cebb9dd78bc9) changes one file relative to [its parent M](https://github.com/sanderlingbrowser/sanderling/commit/8453966391d52a7aafa4d0ebf46041f6ee1e96cd), `packaging/profile/linux.profdata.xz`. Their Cargo lock, shared profile and browser source are identical. [Upstream Y](https://github.com/sanderlingbrowser/sanderling/commit/0ec50c8dbf697ed7217f7ac93bbfc2d237360130) has the same lock and shared profile. The B/M comparison measures the complete builds with different Linux feedback. The B/Y comparison includes all PR changes.

[Training on M](https://github.com/sanderlingbrowser/sanderling/actions/runs/53017413135) used five separate pages. Navigation covered article, mail and application pages. Interactive runs checked 16 rail connections and 24 journal searches twice each. The candidate uses a sparse merge of the shared Preview 27 profile with the new navigation and interaction data. Neither the Speedometer workload nor the pricing and reports fixtures supplied training inputs. Its compressed SHA-256 is `7741b2b067aace3b37c0a7dce47a2547fc9b09268fa41e634acd530814a0b361`, matching the original hosted training artifact and the committed profile. The parent’s previous Linux profile begins `3dc26160`.

| Browser | Executable SHA-256 |
|---|---|
| B, new Linux profile | `959415ab5650e63c5b7cbbc152fb73ecb651f179fd342f617f06f43adece2c80` |
| M, PR parent | `1e5f66a2672a4d20c78640e2f82dce31c45e7439089ba93a4fcd71f0980c482d` |
| Y, upstream | `89445ba024e19e334d598265b0f10dfae26e6a68c0885f7120d101c12c0517dd` |
| W, earlier PR on Preview 25 | `3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6` |
| R, Preview 25 | `2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79` |

The [candidate build](https://github.com/sanderlingbrowser/sanderling/actions/runs/53020134580) passed 41 unit tests with two ignored, plus 17 agent tests and two layout integrations. The [measurement workflow](https://github.com/sanderlingbrowser/sanderling/actions/runs/53020223864) kept browser compatibility checks within release groups. B and M each matched Y on all 22 artifacts, including the answers to 25 JavaScript cases, geometry and raw RGB frames. W matched R. Comparing Y with R showed changes in three targeted frames (648, 644 and 636 raw pixels) and their JPEG encodings. These cross-version references serve as historical context.

The [receipt list](receipts.csv) records GitHub artifact IDs and SHA-256 digests for the 16 original ZIPs used in the review. The [measurement revision](https://github.com/sanderlingbrowser/sanderling/tree/fff12cba777b272897b8a23fd4fad42b2474471c/tools) supplies the frozen browser, page and score checks. The [test job](https://github.com/sanderlingbrowser/sanderling/actions/runs/53020134580/job/164171026864) supplies the unit test summaries. The separate 310 MB staging bundle was unnecessary for the replay.
