# The browser's own parts

Tabs, the address bar, history, windows, printing, settings: everything that isn't the engine. About all of it is in [src/](https://github.com/sanderlingbrowser/sanderling/tree/main/src).

## No toolkit, no HTML

Most new browsers draw their interface as a web page in their own engine. That is quick to write. It also means that the interface is as slow as the engine's start, takes memory like a page, and has a page's attack surface with a browser's rights. The other way is a toolkit, which brings its own look and size.

We draw the strip at the top, the lists and the menus ourselves, with [vello's CPU renderer](https://github.com/linebender/vello) and harfrust for text, both in Rust. [canvas.rs](https://github.com/sanderlingbrowser/sanderling/blob/main/src/canvas.rs) paints a part *only when it changes*, and from then on it is a finished picture on the graphics card. While you read, the interface costs nothing. The page draws directly into the window below, without a copy in between.

What we gave up is everything a toolkit does for free: screen readers, spell checking in our text fields, input methods in all their variety. The first of these is the most serious, and it is on the list below.

The settings page is an exception. It is a page, with an address of its own that only the browser itself can open, because forms with forty switches are what HTML is good at.

## Tabs

An empty tab has no page behind it and costs nothing. All tabs of a window share one drawing context.

**Dragging a tab to another window** without loading it again needed changes in the engine. In Servo, each page belongs to the painter of its window for life, and the keys of all of its images and fonts contain the painter's number. Now a page can [move to another painter](https://github.com/sanderlingbrowser/sanderling/blob/main/engine/servo-paint/moving.rs), and takes its things along. Films keep playing. The number inside the keys stays that of the first painter, so nobody may conclude from a key which window a page is in. That was the source of most faults here.

On Wayland a program doesn't know where its windows are. So tabs can be moved by menu there, but not dragged into another window.

## The address bar

It searches every page you have visited, by any part of title, address or description, while you type. The slowest search takes 0.8 ms with 10,000 pages, and 1.8 ms with 100,000. [history/index.rs](https://github.com/sanderlingbrowser/sanderling/blob/main/src/history/index.rs) works like this:

- Pages are sorted by how much you use them. A visit counts half as much after 30 days. If every page's rank had to fade daily, the order would have to be computed again all the time. Instead, nothing fades, and *newer visits count more*, which gives the same order. So the list stays sorted.
- For groups of three letters, there is a table with one bit per page. For the words that you type, a few `AND` operations tell, for 64 pages at once, which ones can contain them. Only those are read.
- The search stops as soon as no page further down could beat what was found.

At 100,000 pages it takes about 48 MB, which is why there is a limit.

A completed address comes before a web search for the same letters. The search engine is Brave Search, set in one place and changeable.

## Several windows, one browser

Normal windows are one process. What they share is in one place, and changes reach each window through one channel. If you start the browser a second time, the new process hands its link to the first and ends, since [the database belongs to one](Networking-Cookies-and-Storage.md#one-database).

**Private windows** are another process that doesn't know where the profile is. See [there](Networking-Cookies-and-Storage.md#private-windows).

## The window's frame

Tabs belong in the title bar, and each system has its own opinion on that.

- **Windows**: the window keeps its normal style, so that shadows, snapping and animations stay those of the system. We take only the area of the title bar, and tell Windows where our maximize button is, so that Windows 11 can offer its layouts there. The blur behind the tabs is the system's.
- **macOS**: a transparent title bar with an empty toolbar, whose only purpose is to make it higher. This toolbar swallowed clicks and drags, which nobody noticed until somebody tried to move a tab on a Mac.
- **Linux**: no system frame at all, with our own edges for resizing. A switch in the settings brings the system's frame back, on every system.

## Pop-ups

A page may open one window for each click or key, within five seconds. The clicked link itself always opens. The important part is who counts. The page's process could claim any number of clicks, so the *browser* counts those that it has passed on to the page. What the page says can only lead to a refusal. The ad lists know addresses of advertising windows, which are blocked even after a click.

The hard case is sign-in windows. They look just like pop-ups and often open a second late, when a server has answered. That is where the five seconds come from.

## Links for other apps

`mailto:`, meeting links, and sign-ins that return to a program on your computer all use addresses that aren't for a browser. Since preview.25 the browser hands them to the app that the system has registered.

This is a door from any web page to any program on the computer, so most of the code is about when it stays shut:

- **Some kinds never pass** ([outside.rs](https://github.com/sanderlingbrowser/sanderling/blob/main/engine/servo-url/outside.rs)): what a browser handles itself, and what other browsers refuse as well, such as files, folders of other computers and script engines.
- **The user is asked each time.** The question names the site that asks, and the app if the system knows it. An "always allow" is left out on purpose for now.
- **The answer counts only after half a second of calm.** A page could otherwise make you click quickly in one place, and put the question there at the right moment.
- **A tab may ask once by itself**, and then once for each click or key, so that a page can't pester you. Frames of other sites always need a click.
- **The address never becomes part of a command line.** On each system it goes to the function meant for it, with every letter escaped that could end a quoted text ([other_apps.rs](https://github.com/sanderlingbrowser/sanderling/blob/main/src/other_apps.rs)).
- **An agent never opens apps.**

The page stays where it is. In the network code, a redirect to such an address is answered with "no content", which a browser treats as "stay on the old page".

## Printing and PDF

Servo can't print. Writing a real print path, where layout breaks pages and the painter writes PDF commands, is a large project. What we have is a shortcut, and an instructive one:

1. The page is written out as HTML without scripts.
2. A hidden page opens the copy with the width of the paper and the styles for `print`.
3. It is cut into sheets where no line is cut through.
4. Each sheet is drawn at 300 dpi as a picture.
5. The PDF has these pictures, with *invisible* text and links in the right places. So one can search, copy and click.

It looks right since it is the same painter. The price is 0.7 MB per sheet, no real vector text, and neither `@page` nor headers. It will do until layout can break pages.

Never test this with a printer connected. A hidden test of ours once printed a blank page on a real one. `--pdf FILE URL` doesn't look for printers.

## Developer tools

F12 opens a console with commands for elements, network requests, storage and so on. It can show what covers a click or makes a page too wide. It is drawn by the browser and not a page. There is an optional chat with a language model that runs on your own computer, and only on that.

It isn't a full set of developer tools. There is no debugger, no profiler, no network waterfall. Servo has a server for Firefox's tools, which we build without so far. It may be a shorter way than writing our own.

## Counting users without knowing them

Someone who builds a browser wants to know whether anyone uses it. The usual way is to give each copy an id. [Ours](https://github.com/sanderlingbrowser/sanderling/blob/main/metrics/README.md) follows an idea of Brave's: the *copy* remembers whether it has reported today and this month, and sends only "first today", "first this month", "back after 7 days". The server adds these up, and can't link two reports. A note says so before the first one, with a button to turn it off.

It isn't anonymous in every sense. The company that runs our server sees network addresses as with any request, and the README there explains it.

## Crashes

If a page's process dies, the tab says so and offers to load it again. If the browser dies, the next start offers the tabs. A note about the crash stays on the computer. Nothing is sent, which is good for privacy and bad for finding faults. We depend on people telling us.

## What is left

- **Screen readers.** AccessKit is the obvious way. Both the interface and Servo's pages need it.
- **A page for history**, profiles, tab groups, search in open tabs.
- **Translations** of the interface. It is English only.
- **Passwords**: saving and filling in.
- **Spell checking.**
- **Portable mode**: all data in the program's folder.
- **Crash reports** that someone can send after having read them.
- **Real printing.**
