//! Checks `Cross-Origin-Embedder-Policy`: what a page that asks for it still gets from others, in
//! images, frames and workers, and that `credentialless` leaves out cookies.

use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::Path;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use sanderling::bench;

/// How long the server waits for all to come.
const MOST: Duration = Duration::from_secs(20);

/// Loads everything, and has what came in its title. The browser looks at the title 2 seconds after
/// the page has loaded. A refused frame shows an error, and the first text of a process can take most
/// of that time on Windows. So an image that the server keeps back holds up the end of loading.
const PAGE: &str = r#"<!DOCTYPE html><title>loading</title><script>
const other = "http://127.0.0.1:OTHER";
const image = (address) => new Promise((done) => {
    const image = new Image();
    image.onload = () => done(true);
    image.onerror = () => done(false);
    image.src = address;
});
// A frame that may not be shown is an error page, which says nothing.
const frame = (address) => new Promise((done) => {
    const frame = document.createElement("iframe");
    addEventListener("message", (event) => event.source == frame.contentWindow && done(true));
    frame.onload = () => setTimeout(done, 500, false);
    frame.src = address;
    document.body.append(frame);
});
const worker = (address, options) => new Promise((done) => {
    const worker = new Worker(address, options);
    worker.onmessage = () => done(true);
    worker.onerror = () => done(false);
});
const text = (script) => URL.createObjectURL(new Blob([script], { type: "text/javascript" }));
addEventListener("DOMContentLoaded", async () => {
    const all = {
        image: image(other + "/image"),
        openImage: image(other + "/image?corp"),
        ownImage: image("/image?own"),
        frame: frame("/frame"),
        frameWithPolicy: frame("/frame?coep"),
        otherFrameWithPolicy: frame(other + "/frame?coep"),
        otherOpenFrameWithPolicy: frame(other + "/frame?coep&corp"),
        dataFrame: frame("data:text/html,<script>parent.postMessage(1, '*')<\/script>"),
        worker: worker("/worker"),
        workerWithPolicy: worker("/worker?coep"),
        module: worker("/worker?module", { type: "module" }),
        moduleWithPolicy: worker("/worker?module&coep", { type: "module" }),
        blobWorker: worker(text("postMessage(1)")),
    };
    const came = [];
    for (const [name, result] of Object.entries(all)) {
        if (await result) came.push(name);
    }
    document.title = "came: " + came.join(" ");
    fetch("/done");
});
</script><body><img src="/wait">"#;

const FRAME: &str = "<!DOCTYPE html><script>parent.postMessage(1, '*')</script>";

/// One pixel.
const IMAGE: &[u8] = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff\x21\xf9\x04\x01\x00\x00\x00\x00\x2c\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02\x44\x01\x00\x3b";

const ALWAYS: &str = "openImage ownImage frameWithPolicy otherOpenFrameWithPolicy dataFrame \
    workerWithPolicy moduleWithPolicy blobWorker";

#[test]
fn pages_only_get_what_agrees() {
    let all = "image openImage ownImage frame frameWithPolicy otherFrameWithPolicy \
        otherOpenFrameWithPolicy dataFrame worker workerWithPolicy module moduleWithPolicy \
        blobWorker";
    assert_eq!(came("unsafe-none", PAGE).0, sorted(all));
    assert_eq!(came("require-corp", PAGE).0, sorted(ALWAYS));

    let (came, requests) = came("credentialless", PAGE);
    assert_eq!(came, sorted(&format!("{ALWAYS} image")));
    let cookies = |path: &str| requests.iter().find(|request| request.0 == path).unwrap().1;
    assert!(!cookies("/image"), "a cookie went to another site");
    assert!(cookies("/worker"), "the page's own site gets cookies");
}

/// A file that the server has made for the user must not come from the cache either.
#[test]
fn credentialless_pages_have_their_own_cache() {
    let page = r#"<!DOCTYPE html><title>loading</title><script>
        const load = (address) => new Promise((done) => {
            const image = new Image();
            image.onload = image.onerror = done;
            image.src = address;
        });
        const address = "http://127.0.0.1:OTHER/image?kept";
        load(address).then(() => {
            if (location.search) document.title = "came: end";
            else location = "/?second";
        });
    </script>"#;
    let (_, requests) = came("second", page);
    let images: Vec<_> = requests
        .iter()
        .filter(|request| request.0 == "/image?kept")
        .collect();
    assert_eq!(images.len(), 2, "{requests:?}");
    assert!(images[0].1 && !images[1].1, "{requests:?}");
}

fn sorted(names: &str) -> Vec<String> {
    let mut names: Vec<_> = names.split_whitespace().map(str::to_owned).collect();
    names.sort();
    names
}

/// The path of a request, and whether there were cookies in it.
type Requests = Vec<(String, bool)>;

/// What came to the page with this policy, and what was asked of the servers.
fn came(policy: &'static str, page: &'static str) -> (Vec<String>, Requests) {
    let requests = Arc::new(Mutex::new(Requests::new()));
    let other = serve(policy, page, 0, requests.clone());
    let port = serve(policy, page, other, requests.clone());
    let browser = Path::new(env!("CARGO_BIN_EXE_sanderling"));
    let title = bench::measure(browser, &format!("http://127.0.0.1:{port}/"))
        .unwrap()
        .title
        .unwrap();
    let came = title.strip_prefix("came: ").expect(&title);
    let requests = requests.lock().unwrap().clone();
    (sorted(came), requests)
}

/// Another port of the same address is another origin, but cookies go there too.
fn serve(
    policy: &'static str,
    page: &'static str,
    other: u16,
    requests: Arc<Mutex<Requests>>,
) -> u16 {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    thread::spawn(move || {
        for stream in listener.incoming() {
            let mut stream = stream.unwrap();
            let requests = requests.clone();
            thread::spawn(move || {
                let mut request = [0; 4096];
                let length = stream.read(&mut request).unwrap_or(0);
                let request = String::from_utf8_lossy(&request[..length]).to_lowercase();
                let path = request.split(' ').nth(1).unwrap_or_default();
                let has_cookies = request.contains("\r\ncookie:");
                requests
                    .lock()
                    .unwrap()
                    .push((path.to_owned(), has_cookies));

                let is_done = || requests.lock().unwrap().iter().any(|it| it.0 == "/done");
                let asked = Instant::now();
                while path == "/wait" && !is_done() && asked.elapsed() < MOST {
                    thread::sleep(Duration::from_millis(20));
                }

                let mut headers = String::new();
                if path.contains("coep") {
                    headers += "Cross-Origin-Embedder-Policy: require-corp\r\n";
                }
                if path.contains("corp") {
                    headers += "Cross-Origin-Resource-Policy: cross-origin\r\n";
                }
                if path.contains("kept") {
                    headers += "Cache-Control: max-age=1000\r\n";
                }
                let (kind, body) = if path.starts_with("/image") || path == "/wait" {
                    ("image/gif", IMAGE.to_vec())
                } else if path.starts_with("/frame") {
                    ("text/html", FRAME.into())
                } else if path.starts_with("/worker") {
                    ("text/javascript", "postMessage(1)".into())
                } else if path == "/done" {
                    ("text/plain", Vec::new())
                } else {
                    let policy = match policy {
                        "second" if path.contains("second") => "credentialless",
                        "second" => "unsafe-none",
                        policy => policy,
                    };
                    headers += "Set-Cookie: a=b\r\n";
                    headers += &format!("Cross-Origin-Embedder-Policy: {policy}\r\n");
                    (
                        "text/html",
                        page.replace("OTHER", &other.to_string()).into(),
                    )
                };
                let _ = write!(
                    stream,
                    "HTTP/1.1 200 OK\r\nContent-Type: {kind}\r\n{headers}Content-Length: {}\r\nConnection: close\r\n\r\n",
                    body.len()
                );
                let _ = stream.write_all(&body);
            });
        }
    });
    port
}
