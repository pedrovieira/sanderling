//! Checks that films which were played do not stay in memory. The decoders on Linux use the C
//! library's allocator, which kept the pictures of each film for the threads it had. See
//! `servo_allocator::save_memory`.
#![cfg(target_os = "linux")]

use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::rc::Rc;
use std::thread;
use std::time::{Duration, Instant};

use servo::{
    Preferences, RenderingContext, ServoBuilder, SoftwareRenderingContext, WebView, WebViewBuilder,
    WebViewDelegate,
};
use url::Url;
use winit::dpi::PhysicalSize;

const TIMEOUT: Duration = Duration::from_secs(60);
const FILMS: usize = 14;
const FILM: &[u8] = include_bytes!("../media/tests/files/large.frag.mp4");
/// Each film with a source of its own in the same element, as on YouTube. The title counts them.
const PAGE: &str = r#"<!DOCTYPE html><video id=v muted></video><script>
  (async () => {
    const film = await (await fetch('film')).arrayBuffer();
    for (let i = 1; i <= FILMS; i++) {
      const source = new MediaSource();
      v.src = URL.createObjectURL(source);
      await new Promise(next => source.onsourceopen = next);
      const buffer = source.addSourceBuffer('video/mp4; codecs="avc1.64001e"');
      buffer.appendBuffer(film);
      await new Promise(next => buffer.onupdateend = next);
      await v.play();
      while (v.currentTime < 0.7) await new Promise(next => setTimeout(next, 20));
      document.title = i;
    }
  })().catch(error => document.title = error);
</script>"#;

struct Page;

impl WebViewDelegate for Page {
    fn notify_new_frame_ready(&self, webview: WebView) {
        webview.paint();
    }
}

fn answer(mut stream: TcpStream) -> std::io::Result<()> {
    let mut lines = BufReader::new(stream.try_clone()?).lines();
    let first = lines.next().unwrap_or(Ok(String::new()))?;
    let (kind, body) = if first.contains("/film") {
        ("video/mp4", FILM.to_vec())
    } else {
        ("text/html", PAGE.replace("FILMS", &FILMS.to_string()).into_bytes())
    };
    write!(
        stream,
        "HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Type: {kind}\r\nContent-Length: {}\r\n\r\n",
        body.len()
    )?;
    stream.write_all(&body)
}

#[test]
fn films_leave_the_memory() {
    // As the browser does when it starts.
    servo_allocator::save_memory();
    if !sanderling_media::Type::parse("video/mp4; codecs=avc1.64001e").can_append() {
        println!("There are no codecs here");
        return;
    }
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = Url::parse(&format!("http://{}/", listener.local_addr().unwrap())).unwrap();
    thread::spawn(move || {
        for stream in listener.incoming().flatten() {
            thread::spawn(|| answer(stream));
        }
    });
    let context = Rc::new(SoftwareRenderingContext::new(PhysicalSize::new(700, 400)).unwrap());
    let _ = context.make_current();
    let servo = ServoBuilder::default()
        .preferences(Preferences {
            network_http_proxy_uri: String::new(),
            network_https_proxy_uri: String::new(),
            ..Preferences::default()
        })
        .build();
    let webview = WebViewBuilder::new(&servo, context).delegate(Rc::new(Page)).url(url).build();
    let deadline = Instant::now() + TIMEOUT;
    let mut memory = vec![0; FILMS + 1];
    loop {
        assert!(Instant::now() < deadline, "timed out: {memory:?} MiB");
        servo.spin_event_loop();
        if let Some(title) = webview.page_title().filter(|title| !title.is_empty()) {
            let film: usize = title.parse().unwrap_or_else(|_| panic!("{title}"));
            if memory[film] == 0 {
                memory[film] = sanderling::memory::current().unwrap().private_bytes >> 20;
            }
            if film == FILMS {
                break;
            }
        }
        thread::sleep(Duration::from_millis(1));
    }
    println!("{memory:?} MiB");
    // The first ones make what all of them use.
    let least = |films: &[u64]| films.iter().copied().filter(|size| *size > 0).min().unwrap();
    let (early, late) = (least(&memory[3..6]), least(&memory[FILMS - 3..]));
    assert!(late < early + 25, "{early} MiB grew to {late}: {memory:?}");
}
