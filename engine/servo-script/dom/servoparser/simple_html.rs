/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Sanderling: reads the plain HTML that scripts usually assign to `innerHTML`.
//!
//! The full parser needs a document of its own for every fragment, which costs far more than
//! the fragment itself when a script sets `innerHTML` thousands of times. This reader handles
//! markup for which the full parser does nothing surprising: known elements, properly nested
//! and closed. For anything else it gives up before a single node has been created, and the
//! full parser does the work. It must never accept markup that the full parser would turn
//! into a different tree, so when in doubt it gives up.

use std::borrow::Cow;
use std::ops::Range;

use html5ever::{LocalName, local_name};

/// Deeper markup than this is left to the full parser.
const MAX_DEPTH: usize = 128;

#[derive(Debug, PartialEq)]
pub(crate) enum Step<'a> {
    /// Create an element in the current one and move into it.
    Open {
        name: LocalName,
        /// Where its attributes are in [`SimpleHtml::attributes`].
        attributes: Range<usize>,
    },
    /// Move back out of the current element.
    Close,
    /// Create a text node in the current element.
    Text(Cow<'a, str>),
}

#[derive(Debug, Default, PartialEq)]
pub(crate) struct SimpleHtml<'a> {
    pub(crate) steps: Vec<Step<'a>>,
    pub(crate) attributes: Vec<(&'a str, Cow<'a, str>)>,
}

/// What the "in body" insertion mode does with an element.
#[derive(Clone, Copy, PartialEq)]
enum Kind {
    /// No effect on the elements around it.
    Phrasing,
    /// Closes an open `p`, and is "special" when looking for an `li` to close.
    Block,
    /// Like `Block`, but the search for an open `li` continues past it.
    TransparentBlock,
    Paragraph,
    Heading,
    ListItem,
    /// Special, but does not close a `p`. May not be nested.
    Button,
    /// Closes an open link.
    Link,
    /// Has no content and no end tag.
    Void,
    /// `Void`, and closes an open `p`.
    VoidBlock,
}

/// Sanderling: returns both the insertion-mode [`Kind`] and the pre-interned static [`LocalName`]
/// so callers avoid per-tag `LocalName::from` string-cache lookups.
fn kind_of(name: &str) -> Option<(Kind, LocalName)> {
    Some(match name {
        "abbr" => (Kind::Phrasing, local_name!("abbr")),
        "b" => (Kind::Phrasing, local_name!("b")),
        "bdi" => (Kind::Phrasing, local_name!("bdi")),
        "bdo" => (Kind::Phrasing, local_name!("bdo")),
        "cite" => (Kind::Phrasing, local_name!("cite")),
        "code" => (Kind::Phrasing, local_name!("code")),
        "data" => (Kind::Phrasing, local_name!("data")),
        "del" => (Kind::Phrasing, local_name!("del")),
        "dfn" => (Kind::Phrasing, local_name!("dfn")),
        "em" => (Kind::Phrasing, local_name!("em")),
        "i" => (Kind::Phrasing, local_name!("i")),
        "ins" => (Kind::Phrasing, local_name!("ins")),
        "kbd" => (Kind::Phrasing, local_name!("kbd")),
        "label" => (Kind::Phrasing, local_name!("label")),
        "mark" => (Kind::Phrasing, local_name!("mark")),
        "q" => (Kind::Phrasing, local_name!("q")),
        "s" => (Kind::Phrasing, local_name!("s")),
        "samp" => (Kind::Phrasing, local_name!("samp")),
        "small" => (Kind::Phrasing, local_name!("small")),
        "span" => (Kind::Phrasing, local_name!("span")),
        "strong" => (Kind::Phrasing, local_name!("strong")),
        "sub" => (Kind::Phrasing, local_name!("sub")),
        "sup" => (Kind::Phrasing, local_name!("sup")),
        "time" => (Kind::Phrasing, local_name!("time")),
        "u" => (Kind::Phrasing, local_name!("u")),
        "var" => (Kind::Phrasing, local_name!("var")),
        "article" => (Kind::Block, local_name!("article")),
        "aside" => (Kind::Block, local_name!("aside")),
        "blockquote" => (Kind::Block, local_name!("blockquote")),
        "figcaption" => (Kind::Block, local_name!("figcaption")),
        "figure" => (Kind::Block, local_name!("figure")),
        "footer" => (Kind::Block, local_name!("footer")),
        "header" => (Kind::Block, local_name!("header")),
        "main" => (Kind::Block, local_name!("main")),
        "nav" => (Kind::Block, local_name!("nav")),
        "ol" => (Kind::Block, local_name!("ol")),
        "section" => (Kind::Block, local_name!("section")),
        "ul" => (Kind::Block, local_name!("ul")),
        "address" => (Kind::TransparentBlock, local_name!("address")),
        "div" => (Kind::TransparentBlock, local_name!("div")),
        "p" => (Kind::Paragraph, local_name!("p")),
        "h1" => (Kind::Heading, local_name!("h1")),
        "h2" => (Kind::Heading, local_name!("h2")),
        "h3" => (Kind::Heading, local_name!("h3")),
        "h4" => (Kind::Heading, local_name!("h4")),
        "h5" => (Kind::Heading, local_name!("h5")),
        "h6" => (Kind::Heading, local_name!("h6")),
        "li" => (Kind::ListItem, local_name!("li")),
        "button" => (Kind::Button, local_name!("button")),
        "a" => (Kind::Link, local_name!("a")),
        "br" => (Kind::Void, local_name!("br")),
        "img" => (Kind::Void, local_name!("img")),
        "input" => (Kind::Void, local_name!("input")),
        "wbr" => (Kind::Void, local_name!("wbr")),
        "hr" => (Kind::VoidBlock, local_name!("hr")),
        _ => return None,
    })
}

/// Whether the full parser reads the content of this HTML element as ordinary markup. It does
/// not for elements such as `textarea`, `style` and `table`.
pub(crate) fn is_simple_context(name: &str) -> bool {
    match kind_of(name) {
        Some((kind, _)) => !matches!(kind, Kind::Void | Kind::VoidBlock),
        None => matches!(
            name,
            "body" | "dd" | "details" | "dl" | "dt" | "fieldset" | "form" | "legend" | "pre" |
                "summary" | "td" | "th"
        ),
    }
}

/// Reads `html`, or returns `None` if it needs the full parser. Only for the content of an
/// element for which [`is_simple_context`] is true.
pub(crate) fn read(html: &str) -> Option<SimpleHtml<'_>> {
    // Sanderling: pre-size output buffers from input length to avoid repeated Vec reallocations.
    let mut reader = Reader {
        rest: html,
        open: Vec::new(),
        output: SimpleHtml {
            steps: Vec::with_capacity((html.len() / 12).clamp(2, 4096)),
            attributes: Vec::with_capacity((html.len() / 32).min(1024)),
        },
    };
    while !reader.rest.is_empty() {
        if let Some(rest) = reader.rest.strip_prefix("</") {
            reader.rest = rest;
            reader.end_tag()?;
        } else if let Some(rest) = reader.rest.strip_prefix('<') {
            reader.rest = rest;
            reader.start_tag()?;
        } else {
            let end = reader.rest.find('<').unwrap_or(reader.rest.len());
            let text = decode(reader.take(end))?;
            reader.output.steps.push(Step::Text(text));
        }
    }
    reader.open.is_empty().then_some(reader.output)
}

struct Reader<'a> {
    rest: &'a str,
    open: Vec<(&'a str, Kind)>,
    output: SimpleHtml<'a>,
}

impl<'a> Reader<'a> {
    fn take(&mut self, length: usize) -> &'a str {
        let (taken, rest) = self.rest.split_at(length);
        self.rest = rest;
        taken
    }

    /// Takes the longest start of the input whose bytes are all `accepted`, which must
    /// only accept ASCII.
    fn take_while(&mut self, accepted: impl Fn(u8) -> bool) -> &'a str {
        let length = self
            .rest
            .bytes()
            .position(|byte| !accepted(byte))
            .unwrap_or(self.rest.len());
        self.take(length)
    }

    fn skip(&mut self, expected: char) -> Option<()> {
        self.rest = self.rest.strip_prefix(expected)?;
        Some(())
    }

    fn tag_name(&mut self) -> &'a str {
        self.take_while(|byte| byte.is_ascii_lowercase() || byte.is_ascii_digit())
    }

    fn end_tag(&mut self) -> Option<()> {
        let name = self.tag_name();
        self.skip('>')?;
        let (open, _) = self.open.pop()?;
        if open != name {
            return None;
        }
        self.output.steps.push(Step::Close);
        Some(())
    }

    fn start_tag(&mut self) -> Option<()> {
        let raw_name = self.tag_name();
        let (kind, name) = kind_of(raw_name)?;
        if !self.fits_here(kind) || self.open.len() == MAX_DEPTH {
            return None;
        }

        let first = self.output.attributes.len();
        let is_void = matches!(kind, Kind::Void | Kind::VoidBlock);
        loop {
            let space = self.take_while(is_space);
            if self.skip('>').is_some() {
                break;
            }
            if is_void && self.rest.starts_with("/>") {
                self.take(2);
                break;
            }
            if space.is_empty() {
                return None;
            }
            self.attribute(first)?;
        }

        let attributes = first..self.output.attributes.len();
        self.output.steps.push(Step::Open { name, attributes });
        if is_void {
            self.output.steps.push(Step::Close);
        } else {
            self.open.push((raw_name, kind));
        }
        Some(())
    }

    /// Whether the full parser would put this element in the current one without closing
    /// anything first.
    fn fits_here(&self, kind: Kind) -> bool {
        let is_open = |wanted| self.open.iter().any(|(_, kind)| *kind == wanted);
        match kind {
            Kind::Phrasing | Kind::Void => true,
            Kind::Block | Kind::TransparentBlock | Kind::Paragraph | Kind::VoidBlock => {
                !is_open(Kind::Paragraph)
            },
            Kind::Heading => {
                !is_open(Kind::Paragraph) &&
                    !matches!(self.open.last(), Some((_, Kind::Heading)))
            },
            Kind::ListItem => {
                !is_open(Kind::Paragraph) &&
                    !self
                        .open
                        .iter()
                        .rev()
                        .take_while(|(_, kind)| {
                            matches!(
                                kind,
                                Kind::Phrasing |
                                    Kind::Link |
                                    Kind::TransparentBlock |
                                    Kind::Paragraph |
                                    Kind::ListItem
                            )
                        })
                        .any(|(_, kind)| *kind == Kind::ListItem)
            },
            Kind::Button => !is_open(Kind::Button),
            Kind::Link => !is_open(Kind::Link),
        }
    }

    /// Reads one attribute of the element whose attributes start at `first`.
    fn attribute(&mut self, first: usize) -> Option<()> {
        let name = self.take_while(|byte| {
            byte.is_ascii_lowercase() || byte.is_ascii_digit() || matches!(byte, b'-' | b'_')
        });
        // Event handlers, custom elements and nonces have rules of their own.
        if name.is_empty() || name.starts_with("on") || matches!(name, "is" | "nonce") {
            return None;
        }
        if self.output.attributes[first..].iter().any(|(other, _)| *other == name) {
            return None;
        }

        let mut value = Cow::Borrowed("");
        if self.skip('=').is_some() {
            let quote = self.rest.chars().next()?;
            if matches!(quote, '"' | '\'') {
                self.take(1);
                let end = self.rest.find(quote)?;
                value = decode(self.take(end))?;
                self.take(1);
            } else {
                let text = self.take_while(|byte| {
                    byte.is_ascii_alphanumeric() || matches!(byte, b'-' | b'_' | b'.' | b'#' | b'%')
                });
                // The value goes on until a space or `>`, whatever is in between.
                if text.is_empty() || !self.rest.starts_with([' ', '\t', '\n', '\x0c', '\r', '>']) {
                    return None;
                }
                value = Cow::Borrowed(text);
            }
        } else if !self.rest.starts_with([' ', '\t', '\n', '\x0c', '\r', '>', '/']) {
            return None;
        } else if self
            .rest
            .trim_start_matches([' ', '\t', '\n', '\x0c', '\r'])
            .starts_with('=')
        {
            // `name = value` is allowed, but rare.
            return None;
        }
        self.output.attributes.push((name, value));
        Some(())
    }
}

fn is_space(byte: u8) -> bool {
    matches!(byte, b' ' | b'\t' | b'\n' | b'\x0c' | b'\r')
}

/// Replaces the most common character references and normalizes CR/CRLF newlines per HTML5
/// input stream preprocessing. Gives up on other references and on NUL.
fn decode(text: &str) -> Option<Cow<'_, str>> {
    if !text.bytes().any(|byte| matches!(byte, b'&' | b'\0' | b'\r')) {
        return Some(Cow::Borrowed(text));
    }
    if text.as_bytes().contains(&b'\0') {
        return None;
    }
    // Sanderling: single-pass CR/CRLF -> LF normalization + common character reference decoding.
    let mut decoded = String::with_capacity(text.len());
    let bytes = text.as_bytes();
    let mut i = 0;
    let mut segment_start = 0;
    while i < bytes.len() {
        match bytes[i] {
            b'\r' => {
                decoded.push_str(&text[segment_start..i]);
                decoded.push('\n');
                i += 1;
                if i < bytes.len() && bytes[i] == b'\n' {
                    i += 1;
                }
                segment_start = i;
            },
            b'&' => {
                decoded.push_str(&text[segment_start..i]);
                let rest = &text[i + 1..];
                let end = rest.find(';')?;
                let ch = match &rest[..end] {
                    "amp" => '&',
                    "lt" => '<',
                    "gt" => '>',
                    "quot" => '"',
                    "apos" | "#39" | "#039" | "#x27" => '\'',
                    "nbsp" => '\u{a0}',
                    _ => return None,
                };
                decoded.push(ch);
                i += 1 + end + 1;
                segment_start = i;
            },
            _ => {
                i += 1;
            },
        }
    }
    decoded.push_str(&text[segment_start..]);
    Some(Cow::Owned(decoded))
}
