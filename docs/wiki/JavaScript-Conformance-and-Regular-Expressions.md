# JavaScript conformance and regular expressions

## test262

[test262](https://github.com/tc39/test262) is the official test suite of the JavaScript standard. Our engine passes 54,110 of 54,111 tests at revision 3bdf15a. None is skipped, and each runs in sloppy and strict mode where it asks for it. The number is our own and hasn't been checked by anyone else.

When we took over j8, and after the first round of our own changes, it was 84.9 %. Most of what was missing was `Temporal`, the new date library. The rest were hundreds of small things. It is worth saying why we went for all of it, since the last few percent consist of cases that no website will ever hit.

- **A complete list is a working alarm.** With 8,000 known failures, one more goes unnoticed. With none, any failure is yours, and you know within seven minutes.
- **It keeps optimizations honest.** The suite is run in the interpreter, with all functions compiled before their first call, with a tiny collection threshold, and with syntax trees thrown away. Those runs have found more faults in our own work than in the standard's corners.

### The one that fails

In strict mode, assigning to a global variable that doesn't exist is an error. The standard says that whether it exists is decided *before* the right side is evaluated. So this throws:

```js
"use strict";
a = window.a || (window.a = []);
```

By the time of the assignment `a` does exist, but the standard doesn't look again. V8 does look again, at the write. preview.19 followed the standard, passed 54,111 of 54,111, and broke the video player of a large news site, whose code contains exactly this line. We went back to what Chrome does. When a standard and the web differ, users are on the side of the web. That test fails on purpose, and its number isn't rounded away.

### What else to know

- `ShadowRealm` and `AbstractModuleSource` are in the engine, and tests for them pass, but web pages don't get them.
- Strict functions make real tail calls, as the standard demands, Safari does, and Chrome doesn't. A strict function that endlessly returns a call of itself therefore runs forever and doesn't overflow the stack. Calls are only given up when the stack is nearly full, so stack traces look as people expect ([tails.rs](https://github.com/sanderlingbrowser/sanderling/blob/main/js/crates/j8executor/src/tails.rs)).
- Numbers, dates, units and plurals in other languages come from Unicode's CLDR data, which is packed into a file of 0.8 MB.
- WebAssembly is tested with its own specification's suite.

## The regular expression engine

We use the [regress](https://github.com/ridiculousfish/regress) crate, in a changed copy ([js/vendor/regress](https://github.com/sanderlingbrowser/sanderling/tree/main/js/vendor/regress)). JavaScript's regular expressions have backreferences and lookbehind, so the fast automata of Rust's own `regex` crate don't suit them. A backtracking engine is what the language more or less prescribes.

For speed there is a second matcher ([fast.rs](https://github.com/sanderlingbrowser/sanderling/blob/main/js/vendor/regress/src/fast.rs)) for the common case, text in which each unit is one character. It computes in advance, for each point in the pattern, which characters can come next. Where only one way can go on, it notes nothing to go back to. A search first skips to where a match could begin at all, choosing the rarest byte of the pattern by a table of how often characters occur in the text of web pages.

## Patterns that never end

`/^(a+)+$/` on thirty letters `a` followed by a `b` takes exponential time in a backtracking engine. This is well known, and other browsers have it too: Chromium doubled its time with every letter when we measured, and Node needed 33 seconds at thirty. A page can only do this to itself. Still, it is an ugly way for a page to hang, and extensions run patterns on text that pages choose.

An automaton isn't possible, and a limit on steps would change results. What works is remembering. After 65,536 steps, plus 8 for each unit of the text, a search starts writing down which combinations of place in the pattern and place in the text it has already tried, together with the loop counters and with the content of groups that the pattern refers back to. A combination that failed once is never tried again. This makes it polynomial without changing any result. The notes are limited to 24 MB.

Why not from the first step? Because taking notes costs more than an ordinary match does. Nearly all searches end long before the limit and never pay.

The first version of this made ordinary patterns about 5 % slower and was taken out of a release again. The code hardly did more than before, but two unused fields in a small structure in the innermost loop were enough for up to 15 % in some patterns. The version that is in costs 1 to 3 %. The lesson went into a comment there: keep that structure small.

Testing was by generated patterns, 12,452 of them, against Node. There was one difference, in which Node finds a match inside a surrogate pair, and we believe that ours is right.

## What is left

- Time still grows with the square of the text's length or faster in bad cases, so 3,000 letters can take 0.1 seconds, or a few seconds with a counted loop.
- Patterns that compile to more than 16,384 instructions use the general matcher, which takes no notes.
- The default values of parameters can see variables of the function body in a rare case.
- Property names that consist of half a character pair (`"\ud800"`) are not told apart from each other.
