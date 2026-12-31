# Preview 27 and the published Linux browser

These measurements use the [initial Preview 27 main](https://github.com/sanderlingbrowser/sanderling/commit/0ec50c8dbf697ed7217f7ac93bbfc2d237360130). The [final Preview 27 integration](../linux-final-preview27/integration.md) includes a later upstream renderer and compiler profile.

The [Preview 27 PR 9 integration](https://github.com/sanderlingbrowser/sanderling/commit/8453966391d52a7aafa4d0ebf46041f6ee1e96cd) lowered report calculation time by **16.21%** against [its stock base](https://github.com/sanderlingbrowser/sanderling/commit/0ec50c8dbf697ed7217f7ac93bbfc2d237360130). Each of the three page workers improved, by 14.97%, 15.36% and 18.27%. The Speedometer score estimate was +1.24%, with a 95% interval from −2.10% to +4.70%. One of the four score workers saw a decline.

## Matched estimates

Changes are candidate divided by reference, minus one. A higher Speedometer score is better. Negative values for page durations mean less elapsed time. Each row uses only jobs where both versions ran on the same worker. Brackets show 95% Student intervals using independent worker means of paired log ratios.

| Comparison | Speedometer 3.1 | Pricing load | First call | Repeated calls | Reports load | Calculation |
|---|---:|---:|---:|---:|---:|---:|
| M/Y within Preview 27 | +1.24 [−2.10,+4.70] | −1.94 [−6.31,+2.63] | +1.94 [−13.68,+20.39] | −5.84 [−16.84,+6.61] | −5.62 [−12.02,+1.23] | −16.21 [−20.60,−11.58] |
| W/R within Preview 25 | +3.23 [+2.08,+4.40] | −4.99 [−6.08,−3.90] | −2.97 [−4.02,−1.91] | −14.33 [−17.47,−11.06] | −6.86 [−9.52,−4.13] | −18.83 [−21.06,−16.54] |
| Y/R across stock versions | −0.56 [−1.89,+0.80] | +6.76 [+4.40,+9.18] | +10.99 [+7.36,+14.75] | −5.63 [−8.09,−3.11] | +10.16 [+8.33,+12.01] | +16.24 [+13.57,+18.96] |
| M/W across PR builds | −2.58 [−5.86,+0.81] | +10.75 [+6.20,+15.50] | +16.07 [+10.68,+21.73] | +4.30 [−5.67,+15.33] | +12.31 [+7.43,+17.41] | +19.89 [+14.82,+25.19] |

The cross-version rows include all upstream changes and are descriptive. The published [Preview 25 release](https://github.com/sanderlingbrowser/sanderling/releases/tag/v0.1.0-preview.25) is R. [W](https://github.com/sanderlingbrowser/sanderling/commit/5ad306456edb9e5407ea2d3be5456102018d737c) is PR 9 on Preview 25. [V](https://github.com/sanderlingbrowser/sanderling/commit/bc814c5513e34ce88f1eb15756bf1b88374352f0) combines the earlier Servo work with W. [Y](https://github.com/sanderlingbrowser/sanderling/actions/runs/53015555436) and [M](https://github.com/sanderlingbrowser/sanderling/actions/runs/53016022445) are hosted source builds.

On the workers that ran M and Y, median scores were 7.493 for M, 7.448 for Y, 7.849 for W and 7.502 for R. The PR branch still points to W. Its Preview 27 integration remains available for evaluation on [a separate branch](https://github.com/sanderlingbrowser/sanderling/tree/bench/pr9-on-preview27).

## Verification

- [R/W/V/Y](https://github.com/sanderlingbrowser/sanderling/actions/runs/53019849631) used GitHub runner IDs 1000000802–1000000811. [Summary archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/53019849631/artifacts/18354241285) SHA-256 `ff1a898c20d83e3b0784394be57904c8f9a61c4b128866fd7af3b8abe3089bfd`.
- [R/W/Y/M](https://github.com/sanderlingbrowser/sanderling/actions/runs/53019849482) used GitHub runner IDs 1000000812–1000000821. [Summary archive](https://github.com/sanderlingbrowser/sanderling/actions/runs/53019849482/artifacts/18354037459) SHA-256 `a0c8e1bf1c698ab44336f31ef64052ce50a8e59d4f79b7e54c089936053bf38c`.
- Each run used four counterbalanced score workers, three pricing workers and three reports workers. The combined replay verified 64 distinct sessions with 37,120 official actions, 1,440 pricing navigations and 960 reports navigations. It reproduced both hosted summaries and checked the GitHub and internal receipt digests. The W/R and Y/R estimates pool these two runs only. M/Y uses the second run.
- The [first](https://github.com/sanderlingbrowser/sanderling/actions/runs/53019849631/artifacts/18351904550) and [second](https://github.com/sanderlingbrowser/sanderling/actions/runs/53019849482/artifacts/18352777350) gates froze references before candidate capture. All 22 files per build matched within each release, including exact JPEG bytes, raw frames and absolute JS outcomes. R and Y differed only on three targeted frames and their JPEG encodings. [Raw pixel maps](initial/README.md) locate these differences in Preview 27's new overlay scrollbars.
- [All paired estimates](paired-main-pr9.csv) include per-suite Sync and Async times. These average timing observations within sessions and are exploratory. Official scores were reconstructed from each iteration's suite totals. The [hosted replay](../../tools/review_release_variants.py) reads saved data only.

The [Preview 27 debugger, recording and stylesheet tests](https://github.com/sanderlingbrowser/sanderling/actions/runs/53018220482) also passed with the measured M and Y executables.
