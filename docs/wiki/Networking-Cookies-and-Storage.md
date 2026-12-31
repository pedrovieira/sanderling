# Networking, cookies and storage

The parts that talk to servers and to the disk. They decide who sees which data, so most of what we changed in Servo here is about rules and not about speed. Speed has [its own page](Page-Loading.md).

## Connections

HTTP/1 and HTTP/2 come from hyper, TLS from rustls. Encryption itself is [Graviola](https://github.com/ctz/graviola), Rust with assembly that was proven correct, or RustCrypto on processors that Graviola doesn't support. [Why](One-Hundred-Percent-Rust.md) is told elsewhere. Neither the combination nor our glue between them has been audited.

There is no HTTP/3.

### Files that were cut off

If a connection breaks in the middle of a script, what has arrived so far isn't the script. Servo stored it as complete, and the site stayed broken until the cache was emptied. An answer now counts as whole only if its length or its end was confirmed by the protocol.

### The local network

A page on the internet has no business with your router. Browsers are only beginning to enforce that. Pages from public addresses can't reach private ones here. Checking the address in the URL isn't enough, since anyone can point a name at `192.168.1.1`, or at a public address for the first request and a private one for the second. So the check comes *after* the name was looked up, for the very address that is about to be connected to ([local_network.rs](https://github.com/sanderlingbrowser/sanderling/blob/main/src/local_network.rs)).

### Proxies

The system's proxy settings are followed on all systems, with exceptions, `ALL_PROXY` and SOCKS5, while they change. Proxy scripts (PAC) are JavaScript from the network, and run in a hidden, locked-in page like any other. Sign-in methods of Windows company networks (NTLM, Kerberos) are missing.

This came late, in preview.14. No test had shown that it was missing, since no test machine had a proxy.

## Cookies

The rules follow Chromium, in detail, because sign-ins depend on the detail.

- **A cookie without `SameSite`** counts as `Lax`, with an exception for the first two minutes that some payment pages rely on. Servo had ignored `SameSite` altogether.
- **`Partitioned`** cookies are kept for each site around them.
- **180 cookies for each site.** That is Chromium's number too. When there are more, old ones go.
- **Cookies of others.** Cookies with `SameSite=None` are allowed in frames of other sites, as in Chrome. Blocking them would be better for privacy and breaks sign-ins. The ad blocker stops the known trackers, which is a compromise.
- **Cookies without an end** go when you close the browser, unless you have it restore your tabs.

To apply this, a request has to know where it comes from: the address in the tab, whether it is in a frame of another site, and whether there is anyone in between. The page's process states it, and [the gateway checks it](Processes-and-Sandbox.md#the-guard-at-the-door).

A page's `document.cookie` has to wait for the browser. The answer is remembered for the rest of a task, because [some pages ask 174 times](Processes-and-Sandbox.md#what-it-costs).

## Storage

### One database

Cookies, history, `localStorage`, IndexedDB and the network cache were SQLite files in Servo. SQLite is excellent, and written in C. We moved to [redb](https://github.com/cberner/redb), a key-value store in Rust, for all of them. What had been a query became a key with the right order of its parts. For history that made things simpler. [One Hundred Percent Rust](One-Hundred-Percent-Rust.md) tells what we considered and what we lost.

Things that matter when you touch this:

- **Waiting for the disk.** redb makes sure of each commit, which means an `fsync`. That can take tens of milliseconds. Writes are therefore collected, for 200 ms and at most 2 s ([store/](https://github.com/sanderlingbrowser/sanderling/tree/main/store)), except where a page was promised that something is safe.
- **Files grow.** Space inside is reused, but the file shrinks only when it is compacted, which is done if that wins 64 MB or more.
- **Several programs.** An open database belongs to one process. A second start of the browser therefore hands its link over to the first.
- **Old files** of versions before preview.9 are converted at the first start and kept for 14 days, so that one can go back.

### IndexedDB

One transaction of a page is one transaction of redb, which gives the guarantees for free. The keys of IndexedDB have an order of their own (numbers before dates before text before arrays), so they are encoded such that comparing bytes gives that order.

Cursors were the interesting part. The simple way is to read the whole range and hand it out, which is what many pages with a hundred thousand records can't afford. Ours reads one record at a time, as the page asks for it.

Known gaps are in [engine/README.md](https://github.com/sanderlingbrowser/sanderling/blob/main/engine/README.md).

### Private windows

A private window is a process of its own that isn't told where the profile is. We preferred that to a flag that each feature has to check: whoever forgets to think of private windows in new code gets an error, and not a trace on the disk. All storage is in memory there.

## Signing in

Sign-in windows ("Continue with …") need a surprising number of things to be exactly right at the same time: the window has to open from a click, know who opened it, send a message back, have its cookies, and close itself. Each of these has a rule that restricts it. Passkeys work on Windows through the system.

## What is left

- **HTTP/3.**
- **Encrypting cookies on Linux.** On Windows they are encrypted with the user's account, and on a Mac with a key in the keychain, if Apple's certificate signed the app.
- **A password manager**, and passkeys on macOS.
- **Permissions** that belong to a site and can be looked at and taken back in one place.
- **Service workers and their cache**, for sites that work offline.
- **Quotas** for how much a site may store.
