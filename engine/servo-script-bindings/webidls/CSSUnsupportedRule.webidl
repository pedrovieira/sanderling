/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

// Sanderling: a stand-in for a CSS rule whose own CSSOM interface is not
// implemented yet (for example @counter-style). It carries only what every
// rule has, through CSSRule, so that reading `cssRules` never reaches a panic.
// It has no interface object of its own, so it adds no global name.
[Exposed=Window, LegacyNoInterfaceObject]
interface CSSUnsupportedRule : CSSRule {
};
