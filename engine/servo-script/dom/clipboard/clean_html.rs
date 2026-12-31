/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Sanderling: HTML that a page writes to the clipboard, without scripts and all else that could do
//! something where the user pastes it. Other browsers do the same.
//!
//! The HTML is parsed as a page without scripts, and only what is known to be harmless is written
//! again. Nothing is taken over as text, so it does not matter if another program reads broken HTML
//! differently.

use html5ever::{Namespace, local_name, ns};
use js::context::JSContext;
use servo_url::ServoUrl;

use crate::dom::bindings::codegen::Bindings::NodeBinding::NodeMethods;
use crate::dom::bindings::codegen::Bindings::WindowBinding::WindowMethods;
use crate::dom::bindings::inheritance::Castable;
use crate::dom::bindings::root::DomRoot;
use crate::dom::bindings::str::DOMString;
use crate::dom::characterdata::CharacterData;
use crate::dom::document::{Document, HasBrowsingContext, IsHTMLDocument};
use crate::dom::element::Element;
use crate::dom::node::Node;
use crate::dom::servoparser::ServoParser;
use crate::dom::text::Text;
use crate::dom::window::Window;
use crate::event_loop::document_loader::DocumentLoader;

/// Elements that are taken over. Of others only the content is, but see [`GONE`].
#[rustfmt::skip]
const KNOWN: &[&str] = &[
    "a", "abbr", "acronym", "address", "article", "aside", "b", "bdi", "bdo", "big", "blockquote",
    "br", "caption", "center", "cite", "code", "col", "colgroup", "data", "dd", "del", "details",
    "dfn", "dir", "div", "dl", "dt", "em", "figcaption", "figure", "font", "footer", "h1", "h2",
    "h3", "h4", "h5", "h6", "header", "hgroup", "hr", "i", "img", "ins", "kbd", "li", "main",
    "mark", "menu", "nav", "ol", "p", "pre", "q", "rp", "rt", "ruby", "s", "samp", "section",
    "small", "span", "strike", "strong", "sub", "summary", "sup", "table", "tbody", "td", "tfoot",
    "th", "thead", "time", "tr", "tt", "u", "ul", "var", "wbr",
];

/// Elements that are left out with all that is in them.
#[rustfmt::skip]
const GONE: &[&str] = &[
    "applet", "audio", "canvas", "embed", "frame", "frameset", "iframe", "math", "noembed",
    "noframes", "noscript", "object", "plaintext", "script", "select", "style", "svg", "template",
    "textarea", "title", "video", "xmp",
];

/// Elements of formulas that are taken over. There are no others that show anything, and some can
/// have HTML in them.
#[rustfmt::skip]
const KNOWN_IN_FORMULAS: &[&str] = &[
    "math", "menclose", "merror", "mfenced", "mfrac", "mi", "mmultiscripts", "mn", "mo", "mover",
    "mpadded", "mphantom", "mprescripts", "mroot", "mrow", "ms", "mspace", "msqrt", "mstyle",
    "msub", "msubsup", "msup", "mtable", "mtd", "mtext", "mtr", "munder", "munderover", "none",
    "semantics",
];

const EMPTY: &[&str] = &["br", "col", "hr", "img", "wbr"];

/// Attributes that are taken over, besides all that begin with `data-` or `aria-`.
#[rustfmt::skip]
const KNOWN_ATTRIBUTES: &[&str] = &[
    "abbr", "align", "alt", "bgcolor", "border", "cellpadding", "cellspacing", "char", "charoff",
    "class", "clear", "color", "cols", "colspan", "compact", "datetime", "dir", "display", "face",
    "frame", "headers", "height", "hreflang", "hspace", "id", "lang", "mathbackground",
    "mathcolor", "mathsize", "mathvariant", "noshade", "nowrap", "open", "rel", "reversed", "role",
    "rows", "rowspan", "rules", "scope", "size", "span", "start", "stretchy", "style", "summary",
    "title", "type", "valign", "value", "vspace", "width", "xmlns",
];

enum Part {
    /// The element with its attributes, and all that is left of its content.
    Whole,
    /// Only the content.
    Content,
    Nothing,
}

/// Returns `html` without what could do something, and with whole addresses.
pub(super) fn clean_html(cx: &mut JSContext, window: &Window, html: String) -> String {
    let base = window.Document().base_url();
    let document = parse(cx, window, html);
    let mut clean = String::new();
    let root = document.upcast::<Node>();
    let mut node = root.GetFirstChild();
    while let Some(now) = node {
        let child = begin(&now, &base, &mut clean).then(|| now.GetFirstChild());
        if let Some(Some(child)) = child {
            node = Some(child);
            continue;
        }
        // On to what comes after this one, or after one around it.
        let mut done = now;
        node = loop {
            end(&done, &mut clean);
            if let Some(next) = done.GetNextSibling() {
                break Some(next);
            }
            match done.GetParentNode() {
                Some(parent) if &*parent != root => done = parent,
                _ => break None,
            }
        };
    }
    clean
}

/// Nothing runs or loads in this document.
fn parse(cx: &mut JSContext, window: &Window, html: String) -> DomRoot<Document> {
    let around = window.Document();
    let url = window.get_url();
    let document = Document::new(
        cx,
        window,
        HasBrowsingContext::No,
        Some(url.clone()),
        None,
        around.origin().clone(),
        IsHTMLDocument::HTMLDocument,
        Some("text/html".parse().unwrap()),
        None,
        script_traits::DocumentActivity::Inactive,
        DocumentLoader::new(&around.loader()),
        None,
        None,
        false,
        false,
        Some(around.insecure_requests_policy()),
        around.has_trustworthy_ancestor_or_current_origin(),
        around.custom_element_reaction_stack(),
        around.creation_sandboxing_flag_set(),
        around.pipeline_id(),
        around.image_cache(),
    );
    let html = Some(DOMString::from(html));
    ServoParser::parse_html_document(cx, &document, html, url, None, None);
    document
}

fn part(element: &Element) -> Part {
    let name = &**element.local_name();
    let is_html = |namespace: &Namespace| *namespace == ns!(html);
    if is_html(element.namespace()) {
        // HTML inside of formulas is what makes programs disagree about where a formula ends.
        let parent = element.upcast::<Node>().GetParentNode();
        let is_in_formula = parent
            .and_then(|parent| {
                parent
                    .downcast::<Element>()
                    .map(|it| !is_html(it.namespace()))
            })
            .unwrap_or_default();
        if is_in_formula || GONE.contains(&name) {
            Part::Nothing
        } else if KNOWN.contains(&name) {
            Part::Whole
        } else {
            Part::Content
        }
    } else if *element.namespace() == ns!(mathml) && KNOWN_IN_FORMULAS.contains(&name) {
        Part::Whole
    } else {
        Part::Nothing
    }
}

/// Writes the beginning of a node. Returns whether its children come next.
fn begin(node: &Node, base: &ServoUrl, clean: &mut String) -> bool {
    if node.is::<Text>() {
        if let Some(text) = node.downcast::<CharacterData>() {
            escape(&text.data(), false, clean);
        }
        return false;
    }
    // Comments and the like have nothing for anyone.
    let Some(element) = node.downcast::<Element>() else {
        return false;
    };
    match part(element) {
        Part::Nothing => return false,
        Part::Content => return true,
        Part::Whole => {},
    }
    let name = element.local_name();
    clean.push('<');
    clean.push_str(name);
    for attribute in element.attrs().borrow().iter() {
        if *attribute.namespace() != ns!() && &**attribute.local_name() != "xmlns" {
            continue;
        }
        let value = attribute.value();
        let address;
        let value = match &**attribute.local_name() {
            "href" if *name == local_name!("a") => {
                address = whole_address(&value, base, &["http", "https", "mailto", "tel", "sms"]);
                address.as_deref()
            },
            "src" if *name == local_name!("img") => {
                address = whole_address(&value, base, &["http", "https", "data"])
                    .filter(|address| !address.starts_with("data:") || is_picture(address));
                address.as_deref()
            },
            "cite" => {
                address = whole_address(&value, base, &["http", "https"]);
                address.as_deref()
            },
            other => {
                let is_known = KNOWN_ATTRIBUTES.contains(&other) ||
                    (other.starts_with("data-") || other.starts_with("aria-")) &&
                        other.chars().all(is_plain);
                is_known.then_some(&**value)
            },
        };
        if let Some(value) = value {
            clean.push(' ');
            clean.push_str(attribute.local_name());
            clean.push_str("=\"");
            escape(value, true, clean);
            clean.push('"');
        }
    }
    clean.push('>');
    // A parser leaves out the first empty line here.
    if *name == local_name!("pre") {
        clean.push('\n');
    }
    true
}

fn end(node: &Node, clean: &mut String) {
    let Some(element) = node.downcast::<Element>() else {
        return;
    };
    let name = &**element.local_name();
    if matches!(part(element), Part::Whole) && !EMPTY.contains(&name) {
        clean.push_str("</");
        clean.push_str(name);
        clean.push('>');
    }
}

/// Whether a character in the name of an attribute means nothing else in HTML.
fn is_plain(character: char) -> bool {
    character.is_ascii_alphanumeric() || matches!(character, '-' | '_' | '.' | ':')
}

fn is_picture(address: &str) -> bool {
    ["png", "jpeg", "gif", "webp"]
        .iter()
        .any(|kind| address.starts_with(&format!("data:image/{kind}")))
}

/// The address as it is anywhere else, if it begins with one of `schemes`.
fn whole_address(address: &str, base: &ServoUrl, schemes: &[&str]) -> Option<String> {
    let url = ServoUrl::parse_with_base(Some(base), address).ok()?;
    schemes.contains(&url.scheme()).then(|| url.into_string())
}

fn escape(text: &str, is_attribute: bool, clean: &mut String) {
    for character in text.chars() {
        match character {
            '&' => clean.push_str("&amp;"),
            '<' => clean.push_str("&lt;"),
            '>' => clean.push_str("&gt;"),
            '\u{a0}' => clean.push_str("&nbsp;"),
            '"' if is_attribute => clean.push_str("&quot;"),
            _ => clean.push(character),
        }
    }
}
