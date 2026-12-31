//! Checks that a frame finds the other frames of a page from another site by their names, as the
//! two frames of reCAPTCHA find each other, and nothing else of that page.

use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::Path;
use std::thread;
use std::time::Duration;

use sanderling::bench;

/// How long the page takes to load at least: longer than its scripts take.
const LATE: Duration = Duration::from_secs(4);

/// The page. Its frames are from another site, as the host has another name.
const PAGE: &str = r#"<!DOCTYPE html><title>nothing heard</title><img src="late">
<form name="a-form"></form>
<script>
onmessage = (event) => document.title = event.data;
const add = (name, path) => {
    const frame = document.createElement('iframe');
    frame.name = name;
    frame.src = `http://127.0.0.1:${location.port}/${path}`;
    document.body.append(frame);
    return frame;
};
add('', 'first');
add('first one', 'first').onload = () => add('second one', 'second');
</script>"#;

const FIRST: &str = "<script>window.mark = 'mark of ' + window.name;</script>";

const SECOND: &str = r#"<script>
const attempt = (work) => {
    try {
        return String(work());
    } catch (error) {
        return error.name;
    }
};
parent.postMessage([
    attempt(() => parent.frames['first one'].mark),
    attempt(() => parent.frames['first one'] === parent[1]),
    attempt(() => 'first one' in parent),
    attempt(() => parent['second one'] === window),
    attempt(() => parent['a-form']),
    attempt(() => parent['nobody']),
    attempt(() => parent.document),
].join(', '), '*');
</script>"#;

#[test]
fn frames_find_each_other_by_name() {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!(
        "http://localhost:{}/",
        listener.local_addr().unwrap().port()
    );
    thread::spawn(move || {
        for stream in listener.incoming() {
            let mut stream = stream.unwrap();
            thread::spawn(move || {
                let mut request = [0; 4096];
                let length = stream.read(&mut request).unwrap_or(0);
                let request = String::from_utf8_lossy(&request[..length]);
                let body = match request.split(' ').nth(1) {
                    Some("/") => PAGE,
                    Some("/first") => FIRST,
                    Some("/second") => SECOND,
                    Some("/late") => {
                        thread::sleep(LATE);
                        ""
                    }
                    _ => "",
                };
                let _ = write!(
                    stream,
                    "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                    body.len()
                );
            });
        }
    });

    let browser = Path::new(env!("CARGO_BIN_EXE_sanderling"));
    assert_eq!(
        bench::measure(browser, &url).unwrap().title.as_deref(),
        Some("mark of first one, true, true, true, SecurityError, SecurityError, SecurityError")
    );
}
