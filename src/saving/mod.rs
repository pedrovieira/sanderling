//! Keeps a page as one HTML file, with its pictures, styles and fonts in it and without its scripts.
//!
//! What to fetch comes from the page, which may be up to something. So everything is fetched the way
//! the page itself could have, and the file starts with rules that let it do nothing at all: neither
//! run a script nor ask for anything.

mod css;

use std::collections::{HashMap, HashSet};
use std::sync::Mutex;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::thread;
use std::time::{Duration, Instant};

use base64::Engine as _;
use base64::prelude::BASE64_STANDARD;
use percent_encoding::percent_decode_str;
use serde::Deserialize;
use servo::{Downloader, FilePart, WebViewId};
use url::Url;

use self::css::Files;

/// Writes the page down, see there.
pub const COPY: &str = include_str!("copy.js");

/// What the file starts with. A comment before the document type would make old browsers lay it out
/// differently.
const RULES: &str = "<meta charset=\"utf-8\"><meta http-equiv=\"Content-Security-Policy\" \
    content=\"default-src 'none'; img-src data:; media-src data:; font-src data:; \
    style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'\">";

/// How many files are fetched at once.
const AT_ONCE: usize = 8;
/// How many a page can have. The rest is left out.
const MOST_FILES: usize = 3000;
/// How many bytes all of them can have, and one.
const MOST_BYTES: usize = 200 * 1024 * 1024;
const LARGEST_FILE: usize = 50 * 1024 * 1024;
/// How many bytes the page can have in the end. A picture can be in it many times.
const LARGEST_PAGE: usize = 400 * 1024 * 1024;
/// How long to wait for a file that nothing comes from.
const LONGEST_SILENCE: Duration = Duration::from_secs(15);
/// How long the whole takes at most.
const LONGEST: Duration = Duration::from_secs(120);
/// Style sheets lead to others, and these to pictures.
const MOST_ROUNDS: usize = 12;

/// What the page has said about itself.
#[derive(Deserialize)]
pub struct Copy {
    html: String,
    wanted: Vec<Wanted>,
}

#[derive(Deserialize)]
struct Wanted {
    kind: Kind,
    #[serde(default)]
    url: String,
    #[serde(default)]
    text: String,
}

#[derive(Clone, Copy, Deserialize, PartialEq)]
#[serde(rename_all = "snake_case")]
enum Kind {
    /// The address of a picture and such.
    File,
    /// The text of a `<style>`.
    Css,
    /// The same, from an address.
    Sheet,
    /// The value of a `style` attribute.
    Style,
    /// The document in a frame.
    Page,
}

pub struct File {
    /// After redirects.
    url: Url,
    mime_type: String,
    charset: Option<String>,
    bytes: Vec<u8>,
}

impl File {
    pub fn bytes(&self) -> &[u8] {
        &self.bytes
    }
}

/// Everything that has been fetched, by the address that was asked for. None is not there.
type Fetched = HashMap<Url, Option<File>>;

/// Returns the content of the file. `is_wanted` says whether the user still waits for it.
pub fn whole_page(
    copy: &Copy,
    mark: &str,
    page: &Url,
    fetch: impl Fn(&Url) -> Option<File> + Sync,
    is_wanted: impl Fn() -> bool + Sync,
) -> Option<String> {
    let started = Instant::now();
    let letters: HashSet<char> = copy.html.chars().chain(copy.wanted.iter().filter(|item| item.kind == Kind::Page).flat_map(|item| item.text.chars())).collect();
    let mut fetched = Fetched::new();
    let mut bytes = 0;
    for _ in 0..MOST_ROUNDS {
        let mut writer = Writer::new(copy, mark, page, &letters, &fetched, false);
        writer.page(&copy.html, 0);
        let room = MOST_FILES.saturating_sub(fetched.len());
        let missing: Vec<Url> = writer.missing.into_iter().take(room).collect();
        if missing.is_empty() || started.elapsed() > LONGEST || bytes > MOST_BYTES {
            break;
        }
        let total = AtomicUsize::new(bytes);
        let next = AtomicUsize::new(0);
        let found = Mutex::new(Vec::new());
        thread::scope(|scope| {
            for _ in 0..AT_ONCE.min(missing.len()) {
                scope.spawn(|| {
                    while let Some(url) = missing.get(next.fetch_add(1, Ordering::Relaxed)) {
                        let has_room = total.load(Ordering::Relaxed) < MOST_BYTES
                            && started.elapsed() < LONGEST
                            && is_wanted();
                        let file = if has_room { fetch(url) } else { None };
                        let length = file.as_ref().map_or(0, |file| file.bytes.len());
                        total.fetch_add(length, Ordering::Relaxed);
                        let mut found = found.lock().unwrap_or_else(|error| error.into_inner());
                        found.push((url.clone(), file));
                    }
                });
            }
        });
        if !is_wanted() {
            return None;
        }
        bytes = total.into_inner();
        fetched.extend(found.into_inner().unwrap_or_else(|error| error.into_inner()));
    }
    let mut writer = Writer::new(copy, mark, page, &letters, &fetched, true);
    let html = writer.page(&copy.html, 0);
    Some(html)
}

/// Fetches a file of the page as the page would.
pub fn fetch(
    downloader: &Downloader,
    url: &Url,
    page: &Url,
    webview: WebViewId,
    is_wanted: impl Fn() -> bool,
) -> Option<File> {
    let mut stream = downloader.stream(url.clone(), Some(page), Some(webview));
    let mut bytes = Vec::new();
    let head = stream.head(LONGEST_SILENCE).ok()?;
    let mut heard_at = Instant::now();
    loop {
        match stream.next(Duration::from_millis(500)) {
            FilePart::Bytes(part) => {
                heard_at = Instant::now();
                bytes.extend(part);
                if bytes.len() > LARGEST_FILE {
                    return None;
                }
            }
            FilePart::End(result) => {
                result.ok()?;
                break;
            }
            FilePart::Nothing if heard_at.elapsed() < LONGEST_SILENCE && is_wanted() => {}
            FilePart::Nothing => return None,
        }
    }
    Some(File {
        url: head.url,
        mime_type: head.mime_type.unwrap_or_default(),
        charset: head.charset,
        bytes,
    })
}

struct Writer<'a> {
    copy: &'a Copy,
    mark: &'a str,
    page: &'a Url,
    letters: &'a HashSet<char>,
    fetched: &'a Fetched,
    /// Whether this is not only for finding out what is missing.
    is_final: bool,
    missing: Vec<Url>,
    seen: HashSet<Url>,
    length: usize,
}

impl<'a> Writer<'a> {
    fn new(
        copy: &'a Copy,
        mark: &'a str,
        page: &'a Url,
        letters: &'a HashSet<char>,
        fetched: &'a Fetched,
        is_final: bool,
    ) -> Self {
        Self {
            copy,
            mark,
            page,
            letters,
            fetched,
            is_final,
            missing: Vec::new(),
            seen: HashSet::new(),
            length: 0,
        }
    }

    fn page(&mut self, html: &str, depth: usize) -> String {
        /// How deep frames can be in each other.
        const DEEPEST: usize = 6;

        let copy = self.copy;
        let mut parts = html.split(self.mark);
        let first = parts.next().unwrap_or_default();
        let (start, first) = match first.strip_prefix("<!DOCTYPE html>") {
            Some(first) => ("<!DOCTYPE html>", first),
            None => ("", first),
        };
        let mut out = format!("{start}{RULES}{first}");
        for part in parts {
            let Some((number, rest)) = part.split_once('_') else {
                continue;
            };
            let item = number.parse().ok().and_then(|number: usize| copy.wanted.get(number));
            if let Some(item) = item {
                let base = Url::parse(&item.url).ok();
                let base = base.as_ref();
                match item.kind {
                    Kind::File => {
                        let address = base.map_or_else(String::new, |url| self.file(url));
                        // Empty would be the page itself.
                        let address = if address.is_empty() { "data:,".into() } else { address };
                        out.push_str(&escaped(&address));
                    }
                    Kind::Css => {
                        let css = self.css(&item.text, base.unwrap_or(self.page));
                        out.push_str(&in_style(&css));
                    }
                    Kind::Sheet => {
                        if let Some((css, base)) = base.and_then(|url| self.sheet(url)) {
                            out.push_str(&in_style(&self.css(&css, &base)));
                        }
                    }
                    Kind::Style => {
                        let css = self.css(&item.text, base.unwrap_or(self.page));
                        out.push_str(&escaped(&css));
                    }
                    Kind::Page if depth < DEEPEST => {
                        out.push_str(&escaped(&self.page(&item.text, depth + 1)));
                    }
                    Kind::Page => {}
                }
            }
            out.push_str(rest);
        }
        out
    }

    fn css(&mut self, css: &str, base: &Url) -> String {
        let letters = self.letters;
        css::put_together(css, base, letters, self)
    }

    fn get(&mut self, url: &Url) -> Option<&'a File> {
        // The page could name anything. These are the ones that it can load itself.
        let is_open = matches!(url.scheme(), "http" | "https" | "blob" | "data")
            || (url.scheme() == "file" && self.page.scheme() == "file");
        if !is_open {
            return None;
        }
        let mut url = url.clone();
        url.set_fragment(None);
        match self.fetched.get(&url) {
            Some(file) => file.as_ref(),
            None => {
                if self.seen.insert(url.clone()) {
                    self.missing.push(url);
                }
                None
            }
        }
    }
}

impl Files for Writer<'_> {
    fn sheet(&mut self, url: &Url) -> Option<(String, Url)> {
        let file = self.get(url)?;
        // The page has only used it if the server says that it is one, or nothing.
        let is_css = matches!(file.mime_type.as_str(), "text/css" | "" | "text/plain");
        is_css.then(|| (text(file), file.url.clone()))
    }

    fn file(&mut self, url: &Url) -> String {
        let fragment = url.fragment().map(|fragment| format!("#{fragment}"));
        let Some(file) = self.get(url) else {
            return String::new();
        };
        if !self.is_final {
            return "data:found".into();
        }
        let mime_type = match file.mime_type.as_str() {
            "" | "application/octet-stream" | "text/plain" => mime_guess::from_path(file.url.path())
                .first()
                .map_or(file.mime_type.clone(), |kind| kind.essence_str().to_owned()),
            known => known.to_owned(),
        };
        let content = BASE64_STANDARD.encode(&file.bytes);
        self.length += content.len();
        if self.length > LARGEST_PAGE {
            return String::new();
        }
        // An SVG can be used in part.
        format!("data:{mime_type};base64,{content}{}", fragment.unwrap_or_default())
    }
}

/// The text of a style sheet.
fn text(file: &File) -> String {
    let named = || {
        // Only its start can say so.
        let start = file.bytes.strip_prefix(b"@charset \"")?;
        let end = start.iter().take(40).position(|byte| *byte == b'"')?;
        String::from_utf8(start[..end].to_vec()).ok()
    };
    let name = file.charset.clone().or_else(named);
    let encoding = name.and_then(|name| encoding_rs::Encoding::for_label(name.as_bytes()));
    let encoding = encoding.unwrap_or(encoding_rs::UTF_8);
    encoding.decode(&file.bytes).0.into_owned()
}

/// For the value of an attribute.
fn escaped(text: &str) -> String {
    if !text.contains(['&', '"']) {
        return text.to_owned();
    }
    text.replace('&', "&amp;").replace('"', "&quot;")
}

/// So that nothing in it ends the `<style>`. In strings, which are the only place for it, this means
/// the same.
fn in_style(css: &str) -> String {
    css.replace("</", "<\\/")
}

/// The name for a picture at a `data:` address or for a page without one.
pub fn name_for(title: &str, url: &Url) -> String {
    let title = title.split_whitespace().collect::<Vec<_>>().join(" ");
    if !title.is_empty() {
        // The ending is added to it, and dots in it are none.
        return title.chars().take(100).collect();
    }
    let last = url.path_segments().and_then(|mut parts| parts.rfind(|part| !part.is_empty()));
    let last = last.map(|part| percent_decode_str(part).decode_utf8_lossy().into_owned());
    last.or_else(|| url.host_str().map(str::to_owned)).unwrap_or_else(|| "Page".into())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn file(mime_type: &str, content: &str) -> Option<File> {
        Some(File {
            url: Url::parse("https://b.example/x/y").unwrap(),
            mime_type: mime_type.into(),
            charset: None,
            bytes: content.into(),
        })
    }

    #[test]
    fn puts_everything_in() {
        let copy: Copy = serde_json::from_str(
            r##"{"html": "<!DOCTYPE html><html><img src=\"M0_\"><style>M1_</style><p style=\"M2_\"></p><iframe srcdoc=\"M3_\"></iframe><img src=\"M4_\"><img src=\"M9_\"></html>",
            "wanted": [
                {"kind": "file", "url": "https://a.example/a.png#part"},
                {"kind": "sheet", "url": "https://a.example/a.css"},
                {"kind": "style", "text": "a: url(b.png)", "url": "https://a.example/dir/"},
                {"kind": "page", "text": "<b title=\"&amp;\"><img src=\"M0_\">"},
                {"kind": "file", "url": "file:///etc/passwd"}
            ]}"##,
        )
        .unwrap();
        let page = Url::parse("https://a.example/").unwrap();
        let asked = Mutex::new(Vec::new());
        let html = whole_page(
            &copy,
            "M",
            &page,
            |url| {
                asked.lock().unwrap().push(url.to_string());
                match url.path() {
                    "/a.png" => file("image/png", "A"),
                    "/a.css" => file("text/css", "a{b:url(z.png)} c{content:'</style>'}"),
                    "/dir/b.png" => None,
                    _ => file("image/gif", "Z"),
                }
            },
            || true,
        )
        .unwrap();
        let mut asked = asked.into_inner().unwrap();
        asked.sort();
        assert_eq!(
            asked,
            [
                "https://a.example/a.css",
                "https://a.example/a.png",
                "https://a.example/dir/b.png",
                "https://b.example/x/z.png",
            ]
        );
        let picture = "data:image/png;base64,QQ==";
        let rules = escaped(RULES);
        assert_eq!(
            html,
            format!(
                "<!DOCTYPE html>{RULES}<html><img src=\"{picture}#part\"><style>a{{b:url(\"data:image/gif;base64,Wg==\")}} c{{content:'<\\/style>'}}</style><p style=\"a: url(&quot;data:,&quot;)\"></p><iframe srcdoc=\"{rules}<b title=&quot;&amp;amp;&quot;><img src=&quot;{picture}#part&quot;>\"></iframe><img src=\"data:,\"><img src=\"\"></html>"
            )
        );
        assert!(whole_page(&copy, "M", &page, |_| None, || false).is_none());
    }

    #[test]
    fn names() {
        let url = Url::parse("https://a.example/some/caf%C3%A9/").unwrap();
        assert_eq!(name_for(" A \n page ", &url), "A page");
        assert_eq!(name_for("", &url), "café");
        assert_eq!(name_for("", &url.join("/").unwrap()), "a.example");
    }
}
