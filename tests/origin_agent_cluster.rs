//! Checks that `document.domain` joins two hosts of one site, but not if they ask for a cluster of
//! their own with `Origin-Agent-Cluster: ?1`.

use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::Path;
use std::thread;

use sanderling::bench;

const OUTER: &str = r#"<!DOCTYPE html><title>loading</title><script>
document.domain = "sub.localhost";
function look() {
    try {
        document.title = "read " + frames[0].document.body.id;
    } catch (error) {
        document.title = error.name;
    }
}
</script><iframe onload="look()" src="http://foo.sub.localhost:PORT/inner"></iframe>"#;

const INNER: &str =
    r#"<!DOCTYPE html><body id="inside"><script>document.domain = "sub.localhost";</script>"#;

#[test]
fn hosts_that_want_to_be_alone_are_not_joined() {
    // Not every system knows names below `localhost`.
    let hosts = std::env::temp_dir().join(format!("cluster-hosts-{}", std::process::id()));
    let names = "127.0.0.1 bar.sub.localhost\n127.0.0.1 foo.sub.localhost\n";
    std::fs::write(&hosts, names).unwrap();
    // SAFETY: Nothing else runs yet.
    #[expect(unsafe_code)]
    unsafe {
        std::env::set_var("HOST_FILE", &hosts);
    }
    assert_eq!(title("").as_deref(), Some("read inside"));
    assert_eq!(
        title("Origin-Agent-Cluster: ?1\r\n").as_deref(),
        Some("SecurityError")
    );
    std::fs::remove_file(&hosts).unwrap();
}

/// The title of the outer page when both pages come with the `header`.
fn title(header: &'static str) -> Option<String> {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    thread::spawn(move || {
        for stream in listener.incoming() {
            let mut stream = stream.unwrap();
            thread::spawn(move || {
                let mut request = [0; 4096];
                let length = stream.read(&mut request).unwrap_or(0);
                let page = if request[..length].starts_with(b"GET /inner ") {
                    INNER
                } else {
                    OUTER
                };
                let body = page.replace("PORT", &port.to_string());
                let _ = write!(
                    stream,
                    "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n{header}Content-Length: {}\r\nConnection: close\r\n\r\n{body}",
                    body.len()
                );
            });
        }
    });

    let browser = Path::new(env!("CARGO_BIN_EXE_sanderling"));
    bench::measure(browser, &format!("http://bar.sub.localhost:{port}/"))
        .unwrap()
        .title
}
