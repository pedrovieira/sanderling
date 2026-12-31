//! What the menu of a right click offers for pictures and videos, also for those that a site has laid
//! something over, and that what is saved from there is the file itself. All in one test, because a
//! process can have only one Servo.

use std::cell::RefCell;
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::rc::Rc;
use std::thread;
use std::time::{Duration, Instant};

use servo::{
    ContextMenuElementInformation, ContextMenuElementInformationFlags as Flags, DevicePoint,
    EmbedderControl, FilePart, InputEvent, Modifiers, MouseButton, MouseButtonAction,
    MouseButtonEvent, Preferences, RenderingContext, ServoBuilder, SoftwareRenderingContext,
    WebView, WebViewBuilder, WebViewDelegate,
};
use url::Url;
use winit::dpi::PhysicalSize;

const TIMEOUT: Duration = Duration::from_secs(30);
const PICTURE: &[u8] = include_bytes!("images/gray.jpg");
const VIDEO: &[u8] = include_bytes!("../media/tests/files/index-first.mp4");

/// Each `<p>` is a row of 50 pixels.
const PAGE: &str = r#"<!DOCTYPE html><title>loading</title><style>
    body { margin: 0; background: url(/body.jpg) }
    p { position: relative; height: 50px; margin: 0; overflow: hidden; background: white }
    p > * { position: absolute; left: 0; top: 0; width: 100px; height: 50px }
</style>
<p><img src=/a.jpg>
<p><img src=/a.jpg><a href=/there></a>
<p><img src=/a.jpg style="pointer-events: none">
<p><img src=/a.jpg><span style="background: linear-gradient(transparent, black)">words</span>
<p><span style="background: url(/a.jpg)"></span>
<p><img src=/a.jpg><img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7">
<p><img src=/a.jpg><span style="background: white">a message</span>
<p><img src=/a.jpg><input style="background: transparent">
<p oncontextmenu="return false"><img src=/a.jpg>
<p><video src=/a.mp4 muted></video><span></span>
<p><video id=kept muted></video>
<p><video id=stream muted></video><span></span>
<p style="background: none"><b>only the page</b>
<script>
    const source = new MediaSource();
    stream.src = URL.createObjectURL(source);
    const loaded = [...document.images].map(image => image.decode());
    loaded.push(new Promise(done => document.querySelector("video").onloadeddata = done));
    loaded.push(new Promise(done => kept.onloadeddata = done));
    loaded.push(new Promise(done => source.onsourceopen = done));
    fetch("/a.mp4").then(answer => answer.blob()).then(file => kept.src = URL.createObjectURL(file));
    const late = new Promise(done => setTimeout(done, 8000));
    Promise.race([Promise.allSettled(loaded), late]).then(() => document.title = "ready");
</script>"#;

#[derive(Default)]
struct Page {
    menu: RefCell<Option<ContextMenuElementInformation>>,
}

impl WebViewDelegate for Page {
    fn notify_new_frame_ready(&self, webview: WebView) {
        webview.paint();
    }

    fn show_embedder_control(&self, _: WebView, control: EmbedderControl) {
        if let EmbedderControl::ContextMenu(menu) = control {
            *self.menu.borrow_mut() = Some(menu.element_info().clone());
            menu.dismiss();
        }
    }
}

fn serve() -> Url {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!("http://{}/", listener.local_addr().unwrap());
    thread::spawn(move || {
        for stream in listener.incoming() {
            thread::spawn(move || answer(stream.unwrap()));
        }
    });
    Url::parse(&url).unwrap()
}

/// Gives parts of files, as servers with videos do. Fails when the browser has closed the connection.
fn answer(mut stream: TcpStream) -> std::io::Result<()> {
    let mut path = String::new();
    let mut start = None;
    for line in BufReader::new(stream.try_clone()?).lines() {
        let line = line?.to_ascii_lowercase();
        if line.is_empty() {
            break;
        }
        if path.is_empty() {
            path = line.split(' ').nth(1).unwrap_or_default().to_owned();
        }
        if let Some(range) = line.strip_prefix("range: bytes=") {
            start = range.split('-').next().and_then(|start| start.parse::<usize>().ok());
        }
    }
    let (kind, body) = match path.as_str() {
        "/" => ("text/html", PAGE.as_bytes()),
        "/a.jpg" | "/body.jpg" => ("image/jpeg", PICTURE),
        "/a.mp4" => ("video/mp4", VIDEO),
        _ => ("text/plain", &b""[..]),
    };
    let from = start.unwrap_or(0).min(body.len());
    let (status, range) = match start {
        Some(_) => {
            let range = format!("bytes {from}-{}/{}", body.len() - 1, body.len());
            ("206 Partial Content", format!("Content-Range: {range}\r\n"))
        }
        None => ("200 OK", String::new()),
    };
    write!(
        stream,
        "HTTP/1.1 {status}\r\nConnection: close\r\nCache-Control: max-age=1000\r\n\
         Content-Type: {kind}\r\n{range}Content-Length: {}\r\n\r\n",
        body.len() - from
    )?;
    stream.write_all(&body[from..])
}

#[test]
fn pictures_and_videos() {
    let site = serve();
    let rendering_context =
        Rc::new(SoftwareRenderingContext::new(PhysicalSize::new(400, 800)).unwrap());
    rendering_context.make_current().unwrap();
    let servo = ServoBuilder::default()
        .preferences(Preferences {
            network_http_proxy_uri: String::new(),
            network_https_proxy_uri: String::new(),
            ..Preferences::default()
        })
        .build();
    let page = Rc::new(Page::default());
    let webview = WebViewBuilder::new(&servo, rendering_context)
        .delegate(page.clone())
        .url(site.clone())
        .build();
    let wait_until = |what: &str, done: &dyn Fn() -> bool| {
        let deadline = Instant::now() + TIMEOUT;
        while !done() {
            assert!(Instant::now() < deadline, "timed out: {what}");
            servo.spin_event_loop();
            thread::sleep(Duration::from_millis(1));
        }
    };
    let is_ready = || webview.page_title().as_deref() == Some("ready");
    wait_until("the page", &is_ready);

    let click = |row: usize| {
        let point = DevicePoint::new(60.0, row as f32 * 50.0 + 25.0).into();
        for action in [MouseButtonAction::Down, MouseButtonAction::Up] {
            let event = MouseButtonEvent::new(action, MouseButton::Secondary, point);
            webview.notify_input_event(InputEvent::MouseButton(event));
        }
    };
    // A click before the page is painted is lost.
    wait_until("the first menu", &|| {
        click(0);
        thread::sleep(Duration::from_millis(100));
        page.menu.borrow().is_some()
    });
    webview.evaluate_javascript("document.title = 'painted'", |_| {});
    wait_until("the last of those clicks", &|| webview.page_title().as_deref() == Some("painted"));
    page.menu.take();
    let menu = |row: usize| {
        click(row);
        wait_until(&format!("the menu of row {row}"), &|| page.menu.borrow().is_some());
        page.menu.take().unwrap()
    };

    let picture = site.join("a.jpg").unwrap();
    for row in 0..6 {
        let info = menu(row);
        assert_eq!(info.image_url.as_ref(), Some(&picture), "row {row}");
        assert!(info.flags.contains(Flags::Image), "row {row}");
        let link = (row == 1).then(|| site.join("there").unwrap());
        assert_eq!(info.link_url, link, "row {row}");
    }
    // Behind a message, or where the user writes.
    for row in [6, 7, 12] {
        let info = menu(row);
        assert_eq!((info.image_url, info.video_url), (None, None), "row {row}");
    }

    // This site wants no menu, but the user has the last word.
    click(8);
    let info = menu(0);
    assert_eq!(info.image_url.as_ref(), Some(&picture));
    assert!(page.menu.borrow().is_none());
    servo.set_held_modifiers(Modifiers::SHIFT);
    assert_eq!(menu(8).image_url.as_ref(), Some(&picture));
    servo.set_held_modifiers(Modifiers::empty());

    let video = site.join("a.mp4").unwrap();
    let info = menu(9);
    assert_eq!(info.video_url.as_ref(), Some(&video));
    assert!(!info.flags.contains(Flags::Stream));
    let kept = menu(10);
    assert!(!kept.flags.contains(Flags::Stream));
    let kept = kept.video_url.unwrap();
    assert_eq!(kept.scheme(), "blob");
    let info = menu(11);
    assert!(info.flags.contains(Flags::Stream) && info.video_url.is_some());

    // The page has these already, a video perhaps only in part.
    let downloader = servo.network_manager().downloader();
    for (url, whole) in [(picture, PICTURE), (video, VIDEO), (kept, VIDEO)] {
        let mut file = downloader.stream(url.clone(), Some(&site), Some(webview.id()));
        file.head(TIMEOUT).unwrap_or_else(|error| panic!("{url}: {error:?}"));
        let mut bytes = Vec::new();
        loop {
            match file.next(TIMEOUT) {
                FilePart::Bytes(part) => bytes.extend(part),
                FilePart::End(result) => break result.unwrap(),
                FilePart::Nothing => panic!("{url} takes too long"),
            }
        }
        assert!(bytes == whole, "{url}: {} of {} bytes", bytes.len(), whole.len());
    }
}
