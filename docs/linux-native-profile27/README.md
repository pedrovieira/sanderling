# Preview 27 Linux compiler profile

These measurements use the [initial Preview 27 main](https://github.com/sanderlingbrowser/sanderling/commit/0ec50c8dbf697ed7217f7ac93bbfc2d237360130). The [final Preview 27 integration](../linux-final-preview27/integration.md) includes a later upstream renderer and compiler profile.

In the [five-build comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/53020223864), the refreshed PR build **B beat upstream Y by 2.30%** on Speedometer 3.1. B led on all five hosts and in nine of ten paired rounds. Warm pricing calls took 8.32% less time and report aggregation took 16.43% less.

The incremental effect of refreshing the profile remains uncertain. B differs from its parent M only in the Linux compiler profile. B gained 1.54% on the score, with a 95% interval from −0.48% to +3.61%. It led in six of ten rounds. All five B/M page intervals include zero. M already improved warm pricing and report aggregation over Y.

| Build | Median score |
|---|---:|
| B · refreshed profile | 7.790 |
| M · PR parent | 7.498 |
| Y · upstream Preview 27 | 7.565 |

| Measure | B/M | B/Y | M/Y |
|---|---:|---:|---:|
| Speedometer 3.1 ↑ | +1.54% [−0.48, +3.61] | +2.30% [+0.89, +3.73] | +0.74% [−0.89, +2.41] |
| Pricing load ↓ | −0.82% [−4.78, +3.32] | −1.22% [−5.06, +2.77] | −0.41% [−3.74, +3.03] |
| Pricing first calls ↓ | −3.69% [−14.20, +8.11] | −0.31% [−7.15, +7.03] | +3.50% [−8.13, +16.60] |
| Pricing warm calls ↓ | +0.43% [−2.96, +3.94] | −8.32% [−13.10, −3.27] | −8.71% [−13.91, −3.18] |
| Reports load ↓ | −4.32% [−14.42, +6.96] | −7.29% [−9.61, −4.91] | −3.10% [−11.28, +5.84] |
| Reports aggregation ↓ | −2.67% [−5.76, +0.52] | −16.43% [−20.02, −12.69] | −14.14% [−16.39, −11.83] |

## How to read the measurements

Five independent Linux runners each completed a balanced order and its reverse. Each of the 50 official sessions covered 580 timed actions for a total of 29,000. Pricing and reports ran on separate sets of three runners each, with 900 and 600 fresh navigations respectively. All answers passed.

Each percentage compares the left build with the right. Positive scores and negative times favor the left build. We averaged paired log ratios within each runner and gave each runner equal weight. Brackets show unadjusted 95% Student t intervals across runners. The raw medians describe these sessions and can differ from the paired effects. Only one build of each source was measured, so the B/M interval omits any variation from rebuilding the same source.

## Earlier Linux controls

The earlier Preview 25 PR W scored 7.852 and stock R scored 7.477 by the same median measure. B trailed W in all ten rounds and took longer on both page loads. R and W used an earlier renderer. Three targeted raw RGB frames differed across versions, so these rows describe the complete packages across releases. B and M each matched Y on all 22 checked files, and W matched R.

| Measure | B/W | B/R |
|---|---:|---:|
| Speedometer 3.1 ↑ | −1.31% [−1.93, −0.69] | +2.90% [+0.67, +5.19] |
| Pricing load ↓ | +10.33% [+1.80, +19.57] | +4.35% [−1.61, +10.67] |
| Pricing first calls ↓ | +11.97% [+2.93, +21.80] | +7.94% [−1.79, +18.64] |
| Pricing warm calls ↓ | +2.25% [−5.39, +10.52] | −13.64% [−23.27, −2.80] |
| Reports load ↓ | +12.02% [+7.53, +16.69] | +3.69% [+1.84, +5.57] |
| Reports aggregation ↓ | +19.38% [+14.37, +24.61] | −3.61% [−4.92, −2.28] |

## Evidence

[Training](https://github.com/sanderlingbrowser/sanderling/actions/runs/53017413135) used five separate pages. The [candidate build](https://github.com/sanderlingbrowser/sanderling/actions/runs/53020134580) passed 41 unit tests with two ignored, plus 19 browser integration tests. [Inputs and binary digests](inputs.md) include source links and the profile hash.

Offline replay verified all 12 measurement receipts, reconstructed each official score and reproduced the [hosted summary](https://github.com/sanderlingbrowser/sanderling/actions/runs/53020223864/artifacts/18355901646). See [effects](effects.csv), [per-runner comparisons](hosts.csv), [sessions](sessions.csv) and [artifact IDs and SHA-256 digests](receipts.csv).
