# Roadmap

What we want to do, and in what order. [Open problems](Open-Problems.md) goes into the technical side of the same things. Nothing here has a date, and the order changes when users find something worse.

This page describes plans. Where work has begun but isn't in a public version, it is still a plan.

## Three steps

| Version | Means | Done when |
|---|---|---|
| **0.2** | A second browser for anyone, that needs neither a folder nor a settings file | The broken sites that we can fix are fixed, and it has been tried on a real Mac and a real Linux computer |
| **1.0 RC1** | Everything that 1.0 will have. After that, only repairs | The list below is done |
| **1.0** | The warning "not for banking" goes away | A candidate has held up for two weeks |

## Goals in numbers

| | Now | RC1 | 1.0 |
|---|---|---|---|
| Speedometer 3.1, on the PC of our [README's number](https://github.com/sanderlingbrowser/sanderling/blob/main/README.md) | 7.8 (preview.11) | 10 | 15 |
| Of the 100 most visited sites, right on their first screens | 50, and 30 with flaws (preview.22) | 80 | 95 |
| Memory with one playing video | about 720 MB (preview.11), more on some computers | below 1,000 MB everywhere we measure | below 900 MB |

For comparison, Brave gets 26 in Speedometer. We don't plan to reach that with 1.0. The goals are what we believe is needed for a browser that doesn't feel slow.

## First: what stands between this and a daily browser

### 1. Complete the isolation
Drawing, video decoding and the network happen in the browser's process, as the README says. Each should get a process of its own with as few rights as a page has. [Background](Processes-and-Sandbox.md)

### 2. Security that others have looked at
A review from outside. Continuous fuzzing of everything that reads foreign data. A clear process for reports, and quick updates on all systems. Without this, nobody should do their banking here, however good the rest is.

### 3. Web compatibility
Service workers, columns, snapping, transitions, SVG's own animations, and a long list of small things. [What is missing](Web-Compatibility.md#what-is-missing)

### 4. Sites that break
Not features, but single sites, one after the other, from the rounds over 100 sites and from reports.

### 5. Memory
Tabs and films close to what established browsers need. [Where it goes](Memory-Across-the-Browser.md#what-is-left)

### 6. Stored secrets
Cookies encrypted on every system, and a place for passwords.

## Then: what a full browser needs

- **Extensions**: updates, sign-in, history, recording, and another round over the 200 most popular. [More](Extensions.md#what-is-left)
- **Developer tools**: network, elements, a debugger later. WebDriver, so that sites can be tested automatically.
- **Media**: decoding on the graphics card on Linux, subtitles, camera and microphone, video calls.
- **Updates on macOS and Linux** as on Windows.
- **Accessibility**: screen readers for pages and for the browser itself. This should have been earlier, and it is a condition for RC1.

## The list for RC1

Besides the above:

- Notifications, location, and permissions for each site in one place
- A PDF viewer
- Saving and filling in passwords, passkeys on macOS
- Spell checking
- Portable mode, with all data in the program's folder
- Warnings about known phishing sites, without telling anyone where you go
- A limit on memory for each page
- Crash reports that you can read before you send them
- Taking in a newer Servo

## After 1.0

Profiles, sync, translation, WebGPU, hardware video on Linux, Flatpak, Intel Macs, ARM on Windows and Linux, phones, a JavaScript debugger, and perhaps protected video, if there is a way that we can stand behind.

## What isn't planned

- **Our own search engine, wallet, or news feed.**
- **Going around robot checks.** We try to be a correct browser, and hope that this is enough.
- **A Chromium mode** for sites that don't work.

## How you can help

The most useful thing is a site that breaks, with a short description of what you see and what another browser shows. [CONTRIBUTING.md](https://github.com/sanderlingbrowser/sanderling/blob/main/CONTRIBUTING.md) says what to put in. The next is a measurement on a computer that we don't have: a Mac, a laptop with a weak processor, Linux with a real graphics card.

If you want to write code, [Open problems](Open-Problems.md) is sorted by size.
