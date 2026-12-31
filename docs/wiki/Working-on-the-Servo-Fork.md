# Working on the Servo fork

`engine/` holds about forty changed crates: some twenty-five of Servo 0.9.0, plus Stylo, WebRender, taffy, resvg, tiny-skia and a few small ones. [engine/README.md](https://github.com/sanderlingbrowser/sanderling/blob/main/engine/README.md) lists what was changed in each crate, and it is the most detailed document in the repository. This page is about how the fork works and how to change it without making the next merge harder.

## Patches at the level of crates

Servo is published on crates.io as about eighty crates. We don't carry a fork of its repository. `[patch.crates-io]` in [Cargo.toml](https://github.com/sanderlingbrowser/sanderling/blob/main/Cargo.toml) replaces single crates with the copies in `engine/`, and all others come from crates.io untouched.

This has good consequences. A crate that we don't touch costs nothing, and the list of patched crates says at a glance where we differ. It has one bad one: changing a trait in a small shared crate means carrying that crate too, and then everything has to agree on the changed version. That is why some crates in `engine/` have only a few lines of change.

The first commit of each crate has it exactly as published, and changes come after it. Comments on changes usually start with "Sanderling:" or "Added for Sanderling:", so `grep` finds them.

## A map of Servo's threads

```mermaid
flowchart TB
  subgraph browser["Browser process"]
    ui["Window, tabs, extensions<br>src/"]
    const["Constellation<br>who shows what, navigation, history"]
    net["Network threads<br>servo-net"]
    paint["Painter, WebRender<br>servo-paint"]
    gl["WebGL thread<br>servo-webgl"]
    gate["Gateway<br>checks what pages ask"]
  end
  subgraph page["Page process, one per site"]
    script["Script thread<br>DOM, JavaScript, event loop"]
    layout["Layout<br>runs on the script thread and helpers"]
    workers["Workers"]
  end
  script <--> gate
  gate <--> const
  gate <--> net
  layout -- "display lists" --> gate
  gate --> paint
  script -- "WebGL commands" --> gate
  gate --> gl
  gl --> paint
  ui <--> const
  ui <--> paint
```

- **The constellation** knows all tabs, frames and their histories, and decides which process a page goes to. It never blocks on a page.
- **The script thread** has a page's DOM and runs its scripts. All same-site pages in one process share it.
- **Layout** reads the DOM while the script thread waits, builds boxes and fragments in parallel, and sends a display list to the painter.
- **The painter** scrolls, animates and composites without asking the page.

If you come from Chromium: the constellation is roughly the browser process's frame tree and navigation code, the painter is viz and cc in one, and the gateway is ours, see [processes](Processes-and-Sandbox.md).

## Where our changes are

| Area | Crates | Pages here |
|---|---|---|
| Isolated worlds, content scripts | `servo-script-bindings`, `servo-script` | [Hosting](Hosting-the-Engine-in-Servo.md), [Extensions](Extensions.md) |
| Request rules, cookies, cache, proxies | `servo-net`, `servo-net-traits` | [Networking](Networking-Cookies-and-Storage.md) |
| Early fetching | `servo-net`, `servo-script` | [Page loading](Page-Loading.md) |
| Showing pages in one piece, animations | `servo-paint`, `servo-layout` | [Painting](Painting-and-Frame-Pacing.md) |
| Processes | `servo-constellation`, `ipc-channel` | [Processes](Processes-and-Sandbox.md) |
| CSS features | `stylo`, `servo-layout`, `taffy` | [Compatibility](Web-Compatibility.md) |
| Drawing shapes and text | `webrender`, `resvg`, `tiny-skia`, `servo-canvas`, `servo-fonts` | [Painting](Painting-and-Frame-Pacing.md) |
| WebGL | `servo-webgl`, `servo-canvas-traits` | [WebGL](WebGL-on-wgpu.md) |

## Habits that keep a merge possible

- **New files rather than long insertions.** Most of our larger additions are files of their own with one call from the original code: `link_guesses.rs`, `fades.rs`, `gateway.rs`, `isolated_world.rs`. A merge conflict in one line is easy.
- **No reformatting.** Plain `cargo fmt` changes about a hundred files in this tree and buries the real change. Format only the files you touched, with `rustfmt --edition 2024 --config skip_children=true FILE`.
- **Explain at the change.** The comment should say what a page did that made it necessary. Upstream may have solved the same thing in another way, and whoever merges has to know what to test.
- **Update the table in engine/README.md** in the same commit.

## Traps

- **A feature can be switched off in three places.** The browser's preferences, Servo's own preferences, which overwrite some of Stylo's, and `cfg!(feature = "gecko")` in Stylo's property parsers. A CSS property that parses in a unit test may be off in the program. Always try it in the real one.
- **New messages between a page and the browser** must be allowed in [gateway.rs](https://github.com/sanderlingbrowser/sanderling/blob/main/engine/servo-constellation/gateway.rs). Without that they work in a build with the sandbox off and are lost with it on. Run the tests both ways.
- **`cargo test --workspace` leaves out the engine crates' own tests**, since they aren't workspace members. To run them, add the crate to `members` for a moment.
- **Two worktrees with one target folder** overwrite each other's builds.
- **Compiling `servo-script` takes 4 to 5 GB of memory.** Two at once can end a build on a machine with 16.
- **Attributes that Servo keeps as atoms**, such as `name`, must be set with the function for atoms from Rust code too.

## Moving to a newer Servo

This has not been done yet. The plan is to copy the new crates over the old ones in one commit, so that the difference between that commit and the previous import is exactly what Servo changed, and then to apply our changes again from the history, crate by crate.

It is one of the larger pieces of [work ahead](Roadmap.md), and it gets larger with every week. Servo is moving quickly, in particular in layout and in the standards that we also added ourselves. For each of our own additions, the first question in the merge should be whether upstream has it now. Where it does, theirs should win unless ours is measurably better, as each patch that we drop is one that we needn't carry.
