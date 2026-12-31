# Ad blocking

Sanderling blocks ads and trackers by default, without an extension. This page is about how it stays fast with 140,000 rules, and about the harder question of what sites do in return.

## Why built in

An extension can do it well, and [uBlock Origin runs in Sanderling](Extensions.md). Building it in has three advantages. Requests can be checked on the network threads without asking a script anywhere. Hiding rules can be applied where styles are computed. And it is there from the first page on, when an extension would still be reading its lists.

The rules are [EasyList and EasyPrivacy](https://easylist.to/), the most widely used public lists. They are shipped unchanged under their Creative Commons licence, and refreshed from their home every four days. A short list of our own, [own.txt](https://github.com/sanderlingbrowser/sanderling/blob/main/src/ad_block/own.txt), fixes what these break or don't cover. The code of uBlock Origin is under the GPL, and we didn't use any of it.

## Checking a request

Each address must be checked against all rules, a few microseconds at a time, as large pages make several hundred requests.

The trick is old and good. Nearly every rule contains some word that must occur in the address, such as `adserver`. Each rule is filed under its rarest word. An address is cut into words, and only the rules filed under these are tried, usually none or a few. What we added is mostly about memory: rules that consist of just a domain, more than half of them, are kept as a set of 8 byte hashes. A check takes 2 to 3 µs, and all of it needs about 6 MB.

This happens on the thread that is about to make the request. In stock Servo, somebody who wants to look at requests gets asked on the browser's main thread, and the request waits until that thread has time, which means until it has finished drawing the window. For one page with 300 pictures that was most of the loading time.

## Hiding what is left

Lists also have some 13,000 general selectors for boxes that would be left empty, like `.ad-banner-top` or `#sponsored`. Putting them all into a stylesheet of every page is the simple solution, and slow, in an unexpected way. Matching isn't the problem. Style engines save most of their work by *sharing*: a hundred list items with the same classes get one computed style. If any rule tests an attribute, sharing has to stop for elements where it might matter. General lists test attributes a lot.

So the page's process tells the blocker which classes, ids, link addresses and attributes occur in the page, and gets only the selectors that could match them. On most pages that is a handful. On pages without anything that looks like an ad it is nothing at all. In an early version such pages still received about a hundred, which made changes of a class a quarter slower.

With that, Speedometer gives the same score with and without the blocker, in four pairs of runs taken in turns. The first measurement had said 5.4 against 6.3. It was one run of each, and wrong. [Measuring](Measuring.md) has more of these.

## When blocking breaks things

A blocked request isn't free of consequences. In order of how much trouble it made:

**Checks for robots.** Some companies offer both tracking and protection against bots. Blocking their scripts means that the site never gets an answer, and takes you for a bot. For some days we locked our own users out of such sites and thought the fault was in the engine. Those scripts pass now.

**Pages that wait for their ads.** A weather site showed grey boxes for three seconds. Its script waits for the ads or for three seconds, whichever is first. With the ads blocked it is always three seconds. One rule that removes a class name brought that to one second. A page that is slow with every blocker may be faster in ours, and that is a pleasant kind of work.

**Walls.** "Please turn off your ad blocker." Some of these come from two or three companies whose scripts the lists know. Large sites have their own, and these change whenever they like. We try to answer the technical test that a script makes. We don't try to win a race against one site, so sometimes there will be a wall, and there is a button to allow ads on that site.

**Placeholders of scripts.** If a page calls a function of a blocked script, it stops with an error. For the most common ones, the blocker puts an empty stand-in there.

## Ads inside videos

These come from the same servers as the film, so no address gives them away. The page's own player gets a list of ads with the description of the film. We tried, on the real site and with other browsers as a comparison:

| Method | Result |
|---|---|
| Removing the ad data before the player sees it | Most films start 4 to 5 s late, and some not at all |
| Hiding the whole description | "An error occurred" |
| Playing the ad at 16 times the speed | 15 to 23 s until the film |
| Asking for the film again after an ad | New ads each time |
| **Jumping to the end of the ad, unseen and unheard** | 9 to 10 s with two ads, no delay without any |

So we jump. The rest is the server's doing: it holds the film back for about as long as the ad would have lasted. A line in the player explains the black picture. The README states the delay, 5 to 15 s when we measured it. Some days there is a cleverer trick that works. They don't last long, and when one stops working, no videos play. We prefer the method that fails gently.

## Pop-ups

See [the browser's own parts](Browser-Shell.md#pop-ups). The lists' rules about advertising windows are used there.

## What is left

- **Ads that the server joins into the film itself** can't be told apart.
- **Procedural rules**, such as "the box that contains the word Sponsored". They need a script or an engine extension, and they are slow in every blocker.
- **Rules that add a content policy** to a page.
- **Frames without an address**: requests from them are checked, but hiding doesn't reach them.
- **More lists**: other languages, cookie notices, one's own rules.
- **A list of what was blocked** on a page, for finding out which rule broke it.
