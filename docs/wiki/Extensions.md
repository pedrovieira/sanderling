# Extensions

Being able to run Chromium's extensions was among the first requirements. It is also the largest interface in the project, with hundreds of functions that Chromium documents only by example. This is how it works, how far it is, and what we would do again.

## State

On 28 December 2026 we tried the 200 most popular extensions of the Chrome Web Store on Linux with an earlier build. 30 worked, 17 worked in part, 51 didn't, 35 needed a program that wasn't there, and 67 couldn't be judged, mostly because they want an account. Some of the 51 have been repaired since. The next section but two has the reasons, which are more useful than the number.

Extensions are installed from a folder, a `.zip` or a `.crx`. The store itself can't be used for installing yet.

## Content scripts and their own world

An extension's script in a page sees the same document as the page but not the page's variables, and the page mustn't see the script's. This is an *isolated world*. Servo had none, so [we added them to the engine](Hosting-the-Engine-in-Servo.md#isolated-worlds): a second global object, and for each DOM object that such a script touches, a second JavaScript object for the same element.

**Compile once.** uBlock Origin Lite brings 1 MB of scripts for every page. Compiling them took 50 ms, running them 3. They are now compiled once per process, ahead of the first page and on other threads, which leaves about 12 ms per page. This was the largest cost of having an extension at all.

## Blocking requests, twice

Chromium has two ways, and both have to work.

**Rules** (`declarativeNetRequest`). The extension hands over a list, and the browser applies it. [rules.rs](https://github.com/sanderlingbrowser/sanderling/blob/main/src/extensions/rules.rs) compiles it to sorted arrays, stores these on disk, and network threads search them. It is the same idea as in [the ad blocker](Ad-Blocking.md#checking-a-request).

**Listeners** (`webRequest`). The extension's script is asked about each request and may refuse it. Chrome has given this up for normal extensions, partly since it is slow. The original uBlock Origin needs it, and runs here unmodified. How slow it is depends on who waits. Each listener comes with a filter, which network threads check natively, so most requests never reach the script. The rest go to the extension in batches. Only the request itself waits for the answer, for 30 s at most, and no thread does. With 300 images on a page, the first page after a start took 280 ms with uBlock Origin, against 205 without.

## The background page

An extension's central script is a service worker in today's format. We don't have service workers for pages yet. The script runs in a hidden page that looks to it like a worker. That was much quicker to build. As in Chrome, it closes after 30 seconds with nothing to do and opens again for the next event, so extensions can't keep things in variables. While it is open, it costs some megabytes, about 15 for uBlock Origin Lite.

## Why extensions fail

Of the 51 failures in December:

| Reason | How many |
|---|---|
| Settings for a proxy | 12 |
| One small function that was missing | 11 |
| Recording the screen or sound | 7 |
| A side panel | 6 |
| Signing in through `chrome.identity` | 5 |
| `window` or `localStorage` couldn't be replaced by the script | 5 |
| Not found out | 3 |

The second row was the lesson. An extension calls `chrome.something.onChanged.addListener()` at its start, for a feature that most users never touch. If `something` is undefined, the script ends there and nothing works. So, for every interface that we don't support, there should at least be an object that takes listeners and never calls them, and functions that refuse politely. Proxies and side panels are done since.

## Files, and where they come from

A `.crx` is signed. We check the signature, so the id of an extension is the true one, and also limit the size of what is unpacked. A signature from the store says that it came from there, not that it is harmless. Before installing, a window says in words what the extension may do.

**No code from elsewhere.** Pages of extensions in the newer format (manifest version 3) run only scripts from the extension's own files, and no code from strings, whatever the extension asks for. Unlike Chrome, we still install one that asks for more. It just doesn't get it.

**Companion programs** (native messaging) let an extension talk to a program on your computer, as password managers do. That program runs outside of any sandbox. So the user is asked the first time, by the browser, for this pair of extension and program.

## Moving in from another browser

You can bring extensions with their data from Chrome or Brave. This was unexpectedly deep. Settings are in LevelDB, a database format of Google's. IndexedDB's data is LevelDB as well, with keys in an encoding of its own, and values in V8's format for structured data, wrapped in Blink's. We read both databases with readers written in Rust ([store/](https://github.com/sanderlingbrowser/sanderling/tree/main/store)). For the values, we don't trust our knowledge of every type, so a small script in a hidden page of that extension puts them together, with the real constructors.

It copies and never changes the other browser's files. If it's interrupted, it goes on where it stopped.

## User styles

Stylesheets from an extension are "user stylesheets" in CSS terms. They have their place in the cascade, reach into shadow trees, and don't show up in `document.styleSheets`. Servo had no such thing per page. Dark Reader, which was the first extension to work, and every ad blocker need it.

## What is left

In the order in which we would do it:

1. **`chrome.identity`**, for signing in.
2. **Automatic updates** of extensions. Without them, an extension with a hole keeps it. Whether the store's own install button should work is undecided.
3. **`chrome.history`** and other data of the browser. Its functions are there, so that extensions start, but do nothing.
4. **Recording** a tab, the screen or sound.
5. **Request bodies** in `webRequest`, and changing request headers by rules.
6. **More events for tabs and windows.** `chrome.windows.create` opens a tab and no window.
7. **In content scripts:** `onclick` set by a script should belong to its world, and custom elements don't work there.
8. **Real service workers**, together with those for pages.
9. **A new round of the top 200**, on all three systems, with accounts for test purposes.
