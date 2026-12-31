//! Checks that a file whose connection ended too early is neither run nor kept: a script that was cut
//! off once would break its site for as long as the server allows to keep it. Each opening is a process
//! of its own, because a process can have only one Servo.

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::process::Command;
use std::rc::Rc;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use servo::{Preferences, ServoBuilder, SoftwareRenderingContext, WebViewBuilder};
use url::Url;
use winit::dpi::PhysicalSize;

const TIMEOUT: Duration = Duration::from_secs(20);
const PAGE: &str = "SANDERLING_TEST_PAGE";
const TITLE: &str = "SANDERLING_TEST_TITLE";
const CACHE: &str = "SANDERLING_TEST_CACHE";

type Times = Arc<Mutex<HashMap<String, usize>>>;

/// Each page loads a script and says in its title what came of it. `again` loads it a second time once
/// that has failed, `both` in two frames at once. The other pages have no script before it: with one,
/// as in `early`, the browser looks ahead and asks early.
fn page(name: &str) -> String {
    let wanted = if matches!(name, "again" | "frame") {
        2
    } else {
        1
    };
    let say = format!(
        "(top.said ||= []).push(what); if (top.said.length == {wanted}) top.document.title = top.said.sort()"
    );
    let script = |file: &str, then: &str| {
        format!(
            "<script src=/{file}.js onload=\"const what = window.last ? 'whole' : 'broken'; {say}\" \
             onerror=\"const what = 'failed'; {say}; {then}\"></script>"
        )
    };
    match name {
        "again" => script(
            name,
            "const next = document.createElement('script'); next.src = this.src; next.onload = this.onload; \
             document.head.append(next)",
        ),
        "both" => "<iframe src=/frame></iframe><iframe src=/frame></iframe>".to_owned(),
        "frame" => script("both", ""),
        // Both ask twice, and get what is cut off first.
        "fetch" => "<script>const ask = () => fetch('/fetch.js').then(answer => answer.text()) \
             .then(() => 'whole', () => 'failed'); \
             ask().then(first => ask().then(then => document.title = [first, then]))</script>"
            .to_owned(),
        "style" => "<script>const ask = () => new Promise(done => { \
             const link = document.createElement('link'); link.rel = 'stylesheet'; \
             link.href = '/style.js'; link.onload = () => done('whole'); \
             link.onerror = () => done('failed'); document.head.append(link) }); \
             ask().then(first => ask().then(then => document.title = [first, then]))</script>"
            .to_owned(),
        "early" => format!("<script>window.before = 1</script>{}", script(name, "")),
        name => script(name, ""),
    }
}

fn answer(mut stream: TcpStream, times: &Times) -> std::io::Result<()> {
    let mut lines = BufReader::new(stream.try_clone()?).lines();
    let first = lines.next().unwrap_or(Ok(String::new()))?;
    while lines
        .next()
        .is_some_and(|line| line.is_ok_and(|line| !line.is_empty()))
    {}
    let Some(name) = first.split(' ').nth(1).map(|path| &path[1..]) else {
        return Ok(());
    };
    let start = "HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Type:";
    let Some(kind) = name.strip_suffix(".js") else {
        let body = page(name);
        return write!(
            stream,
            "{start} text/html\r\nContent-Length: {}\r\n\r\n{body}",
            body.len()
        );
    };
    let type_ = if kind == "style" { "css" } else { "javascript" };
    let start = format!("{start} text/{type_}\r\nCache-Control: max-age=31536000, immutable\r\n");
    let count = {
        let mut times = times.lock().unwrap();
        let count = times.entry(name.to_owned()).or_default();
        *count += 1;
        *count
    };
    let body = format!(
        "globalThis.first = 1; /*{}*/ globalThis.last = 1;",
        "x".repeat(200_000)
    );
    let sent = if count == 1 { &body[..100_000] } else { &body };
    match kind {
        // Its length is unknown, so this is all there is.
        "unknown" => write!(stream, "{start}\r\n{body}"),
        "length" => write!(
            stream,
            "{start}Content-Length: {}\r\n\r\n{sent}",
            body.len()
        ),
        _ => {
            write!(
                stream,
                "{start}Transfer-Encoding: chunked\r\n\r\n{:x}\r\n{sent}\r\n",
                sent.len()
            )?;
            if count == 1 {
                stream.flush()?;
                // Time for the other frame to ask for the same.
                thread::sleep(Duration::from_millis(700));
                return Ok(());
            }
            write!(stream, "0\r\n\r\n")
        }
    }
}

/// What the other processes do: open the page and close the browser.
fn open_page(page: &str, title: &str, cache: &str) {
    let context = Rc::new(SoftwareRenderingContext::new(PhysicalSize::new(100, 100)).unwrap());
    let servo = ServoBuilder::default()
        .preferences(Preferences {
            network_http_proxy_uri: String::new(),
            network_https_proxy_uri: String::new(),
            network_http_disk_cache: cache.to_owned(),
            network_http_disk_cache_size: 1 << 24,
            ..Preferences::default()
        })
        .build();
    let webview = WebViewBuilder::new(&servo, context)
        .url(Url::parse(page).unwrap())
        .build();
    let deadline = Instant::now() + TIMEOUT;
    while webview.page_title().as_deref() != Some(title) {
        assert!(
            Instant::now() < deadline,
            "{page}: {:?}, not {title}",
            webview.page_title()
        );
        servo.spin_event_loop();
        thread::sleep(Duration::from_millis(1));
    }
    // As the browser does before it closes.
    servo.network_manager().store_http_cache_to_disk();
}

#[test]
fn cut_off_files_are_not_used() {
    let variable = |name| std::env::var(name).ok();
    if let (Some(page), Some(title), Some(cache)) =
        (variable(PAGE), variable(TITLE), variable(CACHE))
    {
        return open_page(&page, &title, &cache);
    }
    let times = Times::default();
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let address = listener.local_addr().unwrap();
    let server_times = times.clone();
    thread::spawn(move || {
        for stream in listener.incoming() {
            let times = server_times.clone();
            thread::spawn(move || answer(stream.unwrap(), &times));
        }
    });
    let folder = std::env::temp_dir().join(format!("sanderling-cut-off-{}", std::process::id()));
    std::fs::create_dir_all(&folder).unwrap();
    let cache = folder.join("cache.redb");
    // The page, what its scripts are to say, and how often the server has been asked by then.
    for (page, title, count) in [
        ("chunked", "failed", 1),
        // After a restart.
        ("chunked", "whole", 2),
        // What is whole is kept.
        ("chunked", "whole", 2),
        ("length", "failed", 1),
        ("length", "whole", 2),
        ("unknown", "whole", 1),
        // On the same page.
        ("again", "failed,whole", 2),
        ("fetch", "failed,whole", 2),
        ("style", "failed,whole", 2),
        // Fetched early, cut off, and fetched again for the page itself.
        ("early", "whole", 2),
        // The second frame waits for what the first one gets, and then asks itself.
        ("both", "failed,whole", 2),
    ] {
        let status = Command::new(std::env::current_exe().unwrap())
            .args(["cut_off_files_are_not_used", "--exact"])
            .env(PAGE, format!("http://{address}/{page}"))
            .env(TITLE, title)
            .env(CACHE, &cache)
            .status()
            .unwrap();
        assert!(status.success(), "{page} {title}: {status}");
        assert_eq!(
            times.lock().unwrap()[&format!("{page}.js")],
            count,
            "{page} {title}"
        );
    }
    std::fs::remove_dir_all(&folder).unwrap();
}
