# Origins, and why Servo

Work on Sanderling began on 22 December 2026. The first public preview came out on 26 December, the first version without any C or C++ compiled in on 28 December, and some twenty previews had followed by the end of the year. Most of the code was written by Claude, Anthropic's AI, under the direction of one person. That pace explains a lot of what you will find in the code, both good and bad, so it is better said at the start.

The goal was stated in one sentence: a browser in pure Rust, fast, that fully works with Chromium extensions. Page loading and memory came first when goals were in conflict.

## The options

There were four ways to get there, and they were weighed on the first day.

| Way | For it | Against it |
|---|---|---|
| Take Chromium or Brave and change it | Everything works from the first hour, including extensions | Tens of millions of lines of C++. It would be another Chromium browser, and Rust would only ever be decoration |
| Take Chromium and replace parts with Rust | Works all the time, gets better in steps | The parts worth replacing are the most entangled. Decades of work before "pure Rust" would be true |
| Write an engine from nothing | Full control, nobody else's design | HTML, CSS, layout, fonts, networking and a JavaScript engine, before the first real page appears |
| Build on Servo | A real engine in Rust, with more than ten years of work in it and a parallel design | Not complete. Many sites break. Written to be embedded, not to be a browser. JavaScript was SpiderMonkey, in C++ |

[Servo](https://servo.org/) was the only one of these that could show a real page on day one *and* end up as what we wanted. The gaps in it are known quantities: a missing CSS feature can be added. The gaps in the other three weren't like that.

## What Servo gives us

- **Stylo**, the style engine that Firefox also uses. It is parallel, fast, and very complete at parsing and cascading.
- **WebRender**, the painter that Firefox uses, which draws pages on the graphics card from a list of what is on them.
- **A layout engine** that lays out independent parts of a page on several threads.
- **The DOM**, some hundred thousand lines, with bindings generated from the standards' interface definitions.
- **Networking**, on hyper and rustls.
- **An architecture of threads and messages**, in which each page could be a process. That last part mattered more than we knew at first, as it made the [sandbox](Processes-and-Sandbox.md) possible within days.

## What it doesn't

Servo's own site calls it an embeddable engine, not a browser, and that is accurate. There was no history, no downloads that reach a disk, no printing, no extension support, no working IndexedDB, no video on Windows without GStreamer, no cookies by today's rules for `SameSite`, and no protection between sites that a user could rely on. Where a page did nothing unusual it looked right. Where it did, it often looked wrong. [Web compatibility](Web-Compatibility.md) has that story.

There was also speed. Servo is designed for speed, but nobody had done the thousand small things a browser needs to feel quick, such as not flashing white between two pages.

## What replaced what

```mermaid
timeline
  title From Servo with C and C++ parts to all Rust
  22 Dec : Servo 0.9 with SpiderMonkey : Isolated worlds for extensions
  23 Dec : Request blocking for uBlock Origin : Tabs, history, bookmarks
  24 Dec : Ad blocker : WebGL on wgpu : Video without GStreamer : Agent mode
  25 Dec : Our JavaScript engine takes over from SpiderMonkey : Windows sandbox
  26 Dec : First public preview
  27 Dec : Sandbox on Linux and macOS too
  28 Dec : preview.9, no C or C++ compiled in
  29 Dec : preview.19 passes 54,110 of 54,111 tests of test262
```

The largest decision after Servo was to give up SpiderMonkey, a mature engine by experts, for one that we would have to grow ourselves. [One hundred percent Rust](One-Hundred-Percent-Rust.md) explains why. In short: with SpiderMonkey, the largest and most exposed part of a "Rust browser" would have been C++.

It cost a great deal. With SpiderMonkey, some heavy pages would run faster today, and Speedometer would be higher. In exchange, there is one language, one build, one debugger, and an engine whose object model we can bend to what the browser needs. The way in which [extensions' worlds](Hosting-the-Engine-in-Servo.md#isolated-worlds) share a page's DOM is an example.

## What we don't claim

There are other browsers and engines written in Rust, some of which have a JavaScript engine too. We aren't the first, and we don't say so. We also don't say that Rust made anything faster or smaller, because we measured it: replacing the last C and C++ parts changed neither. And we don't say that it is all ours. Servo is the larger part of what you see, and j8 was a real engine before we touched it.

## Servo and AI

The Servo project doesn't accept contributions made with AI tools. That is its decision to make, and nearly all of our changes were made that way. So nothing goes upstream, neither code nor reports, and the changes stay in this repository under Servo's own license, the MPL 2.0. The same applies to the other projects whose crates we carry changed copies of.

This has a price that will grow. Each new Servo release brings improvements that we have to merge by hand into changed crates. [Working on the Servo fork](Working-on-the-Servo-Fork.md) says how the fork is laid out to keep that possible.
