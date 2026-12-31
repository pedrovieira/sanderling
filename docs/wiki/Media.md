# Video and sound

Servo's media support is a set of interfaces with GStreamer behind them, a large C framework, or with nothing. Our first builds had the nothing. "YouTube doesn't play videos at all" was one of the first remarks we got. This page is about what took its place.

## Whose decoder

Video formats are covered by patents. H.264, HEVC and AAC need licences if you ship a decoder. VP9, AV1 and Opus don't, but decoding them on the processor empties batteries. The system has decoders for all of them, licensed, and using the graphics card.

So we ship none of the patented ones and use what is there:

| | Video | Sound | Output |
|---|---|---|---|
| Windows | Media Foundation | Media Foundation | WASAPI |
| macOS | VideoToolbox | AudioToolbox | CoreAudio |
| Linux | The installed FFmpeg, versions 4.4 to 9 | FFmpeg | PulseAudio or PipeWire, else ALSA |
| Everywhere | | MP3, Vorbis, FLAC and WAV with [Symphonia](https://github.com/pdeljanov/Symphonia), in Rust | |

Consequences:

- **Everything is looked up while running.** Windows has editions without Media Foundation ("N"). A program that lists its DLL as required doesn't even start there. On Linux the function tables of six FFmpeg versions differ, and the code knows each.
- **Formats differ by computer.** The page is told what this one can do, so that sites choose well.
- **On Linux without FFmpeg**, only the last row plays. The `.deb` asks for it, and Fedora has a version without H.264.

The code is in [media/](https://github.com/sanderlingbrowser/sanderling/tree/main/media), about as large as a small player.

## A clock and two queues

Playing a film means keeping sound and pictures together while both arrive when they like. Sound leads. The ear hears a gap of a few milliseconds, and the eye doesn't notice a picture that is 10 ms late. So the sound card's clock is the time, and pictures are shown when that clock gets to them. Late ones are dropped.

Ordinary threads aren't punctual enough. Windows wakes them on a grid of 15.6 ms unless you ask for better. A virtual Mac made 26 to 34 ms of 10. So sound threads ask for special treatment on each system.

At other speeds the pitch should stay. The method, WSOLA, cuts sound into short overlapping pieces, looks for the place where the next one fits best, and moves them together. It is simple and good for speech.

**Films without sound that can't keep up.** On pages with several background videos on a weak machine, each decoder produced pictures that were all too late and all dropped, so nothing ever showed. If that happens, only a third of the pictures is decoded, and they are shown. Silent films far outside the visible part aren't decoded at all, and in a hidden tab no film's pictures are after ten seconds. Its sound goes on, so music from a video site costs what music costs.

## Films in pieces

Larger sites use MediaSource. A script downloads pieces of a film in the quality that it prefers and puts them into a buffer. The browser has to cut the pieces into samples, sort them by time, and replace samples when a better quality arrives in the middle.

We store them as groups that begin at a full picture, since that is where decoding can start. Jumping goes to the group before the target and decodes forward without showing.

Things that went wrong:

- A page calls `play()` again while the film jumps. Servo paused it for that, so every jump got stuck.
- Reading ahead was asleep when the film needed it, so 0.6 s of pictures went missing every ten seconds. All our test films were shorter than ten seconds.
- If a decoding error came before the first picture, the film waited forever.
- Clips with offsets counted from the start of the file were refused without an error. The page then waited, and one news site never finished loading.

One is left: when a page replaces the piece that is *playing* with one of better quality, we stop until enough of the new one is there. Chromium plays on from the old one.

[Memory of films](Memory-Across-the-Browser.md#films) has its own section.

## The page doesn't decode

Film files come from strangers, and decoders are where many of the worst holes in browsers were. The page's process takes the *files* apart, in Rust, where a mistake stays inside the [sandbox](Processes-and-Sandbox.md). What goes on to a decoder are single samples with checked sizes. The decoders themselves run in [a locked-in process of their own](Processes-and-Sandbox.md#helpers-that-know-one-thing), one for each page process, since preview.27. Before that they were in the browser's.

[hostile.rs](https://github.com/sanderlingbrowser/sanderling/blob/main/media/src/hostile.rs) damages the test films in all kinds of ways, over and over. Each has to end in an error or in ugly pictures, and never in a crash.

## When sound may start

A page may only make sound after you have clicked or typed in it. Without that rule, the web is unbearable. But if you open the address of a video, you want it to play. A short list has the video sites where that is the point of the page, for their own pages and not for their players embedded elsewhere ([playback_sites.rs](https://github.com/sanderlingbrowser/sanderling/blob/main/engine/servo-net-traits/playback_sites.rs)). Browsers with many users learn such a list from behaviour. Ours is written by hand, and debatable.

## No protected video

Netflix and others need a DRM module. Those are closed programs, which their makers license to browsers they approve. We have none, and it would be the only part of the browser that we couldn't read. For such pages the menu can open a plain window of Edge or Chrome, if there is one.

## Web Audio

Servo's implementation, with fixes. One panic there ended all sound of a page if an echo effect received silence.

## What is left

1. **Decoding on the graphics card on Linux** (VA-API). Now it's the processor's work, which is noticeable at 4K.
2. **Subtitles** (`<track>`).
3. **Fewer copies.** Decoded pictures travel through main memory on some systems. They could stay on the card.
4. **Changing quality** in the middle of a piece without a stop.
5. **Recording** from camera and microphone, `MediaRecorder`, WebCodecs, picture in picture.
6. **Video calls** (WebRTC), a project of its own.
