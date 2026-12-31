//! Checks that a document's Content-Security-Policy `form-action` directive blocks a form
//! submission to a disallowed action, while a page without the directive submits normally.

use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::Path;
use std::thread;

use sanderling::bench;

// The parent submits a GET form to `/submitted`. If `form-action` blocks it, `submit()` returns
// without navigating and the synchronous title stays "blocked"; otherwise the queued navigation
// replaces the document with `/submitted`, whose title is "arrived".
const PARENT: &str = r#"<!DOCTYPE html><title>loading</title>
<form action="/submitted" method="get"><input name="canary" value="sent"></form>
<script>document.forms[0].submit(); document.title = "blocked";</script>"#;

const SUBMITTED: &str = r#"<!DOCTYPE html><title>arrived</title>"#;

#[test]
fn form_action_none_blocks_a_submission() {
    // No directive: the submission goes through and the page lands on `/submitted`.
    assert_eq!(title("").as_deref(), Some("arrived"));
    // `form-action 'none'`: the submission is blocked and the page stays put.
    assert_eq!(
        title("Content-Security-Policy: form-action 'none'\r\n").as_deref(),
        Some("blocked")
    );
}

/// The final title of the page after the form submission, with the parent served with `header`.
fn title(header: &'static str) -> Option<String> {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    thread::spawn(move || {
        for stream in listener.incoming() {
            let mut stream = stream.unwrap();
            let header = header.to_owned();
            thread::spawn(move || {
                let mut request = [0; 4096];
                let length = stream.read(&mut request).unwrap_or(0);
                let (page, extra) = if request[..length].starts_with(b"GET /submitted") {
                    (SUBMITTED, "")
                } else {
                    (PARENT, header.as_str())
                };
                let _ = write!(
                    stream,
                    "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n{extra}Content-Length: {}\r\nConnection: close\r\n\r\n{page}",
                    page.len()
                );
            });
        }
    });

    let browser = Path::new(env!("CARGO_BIN_EXE_sanderling"));
    bench::measure(browser, &format!("http://127.0.0.1:{port}/"))
        .unwrap()
        .title
}
