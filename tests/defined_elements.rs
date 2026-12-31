//! Checks which elements are upgraded, and in what order, when a page defines their name later, and
//! that searches by an id find those of several elements in the order of the document.

use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::Path;
use std::thread;

use sanderling::bench;

const PAGE: &str = include_str!("pages/defined_elements.html");

/// What Chromium gives.
const EXPECTED: &str = "none: light:one+two+three is:button shadow:after+inner+outer \
    only shadow:only moved:moved later:outside u+b+i u+b+i u+b+i u+b+i u+b+i b+u+b+i b i b s s";

#[test]
fn upgrades_and_finds_elements_in_the_order_of_the_document() {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!("http://{}/", listener.local_addr().unwrap());
    thread::spawn(move || {
        for stream in listener.incoming() {
            let mut stream = stream.unwrap();
            let _ = stream.read(&mut [0; 4096]);
            let _ = write!(
                stream,
                "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {}\r\n\
                 Connection: close\r\n\r\n{PAGE}",
                PAGE.len()
            );
        }
    });
    let browser = Path::new(env!("CARGO_BIN_EXE_sanderling"));
    let title = bench::measure(browser, &url).unwrap().title;
    assert_eq!(title.as_deref(), Some(EXPECTED));
}
