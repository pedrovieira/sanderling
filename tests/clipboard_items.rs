//! `navigator.clipboard.write()`: text, HTML and pictures, also when they come long after the
//! click. All in one test, because a process can have only one Servo. The clipboard is the test's
//! own.

use std::cell::{Cell, RefCell};
use std::io::{Read, Write};
use std::net::TcpListener;
use std::rc::Rc;
use std::thread;
use std::time::{Duration, Instant};

use servo::{
    ClipboardDelegate, ClipboardWriteRequest, InputEvent, JSValue, LoadStatus, MouseButton,
    MouseButtonAction, MouseButtonEvent, Opts, Preferences, RenderingContext, Servo, ServoBuilder,
    SoftwareRenderingContext, WebView, WebViewBuilder, WebViewDelegate,
};
use url::Url;
use winit::dpi::PhysicalSize;

const TIMEOUT: Duration = Duration::from_secs(20);

const PAGE: &str = "<!DOCTYPE html><body style='height: 200px'><script>
    window.answer = undefined;
    const say = async (make) => {
        window.answer = undefined;
        try {
            window.answer = String(await make());
        } catch (error) {
            window.answer = error.name;
        }
    };
    const write = (parts) => navigator.clipboard.write([new ClipboardItem(parts)]);
    const later = (value, time) => new Promise((done) => setTimeout(() => done(value), time));
    const blob = (type, ...parts) => new Blob(parts, { type });
    const picture = () => {
        const canvas = document.createElement('canvas');
        canvas.width = 3;
        canvas.height = 2;
        const context = canvas.getContext('2d');
        context.fillStyle = '#ff0000';
        context.fillRect(0, 0, 3, 2);
        context.clearRect(2, 1, 1, 1);
        return new Promise((done) => canvas.toBlob(done));
    };
</script>";

fn serve() -> Url {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!("http://{}/folder/", listener.local_addr().unwrap());
    thread::spawn(move || {
        for stream in listener.incoming() {
            let mut stream = stream.unwrap();
            let _ = stream.read(&mut [0; 4096]);
            let length = PAGE.len();
            let _ = write!(
                stream,
                "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {length}\r\nConnection: close\r\n\r\n{PAGE}"
            );
        }
    });
    Url::parse(&url).unwrap()
}

/// Width, height and pixels.
type Picture = (u32, u32, Vec<u8>);

#[derive(Clone, Debug, Default, PartialEq)]
struct Copied {
    text: Option<String>,
    html: Option<String>,
    picture: Option<Picture>,
}

#[derive(Default)]
struct Clipboard {
    copied: RefCell<Copied>,
    is_broken: Cell<bool>,
}

impl ClipboardDelegate for Clipboard {
    fn set_contents(&self, _: WebView, request: ClipboardWriteRequest) {
        if self.is_broken.get() {
            return;
        }
        *self.copied.borrow_mut() = Copied {
            text: request.text().map(str::to_owned),
            html: request.html().map(str::to_owned),
            picture: request
                .picture()
                .map(|it| (it.width(), it.height(), it.into_raw())),
        };
        request.done();
    }
}

#[derive(Default)]
struct Page(Cell<bool>);

impl WebViewDelegate for Page {
    fn notify_load_status_changed(&self, _: WebView, status: LoadStatus) {
        self.0.set(status == LoadStatus::Complete);
    }

    fn notify_new_frame_ready(&self, webview: WebView) {
        webview.paint();
    }
}

struct Browser {
    servo: Servo,
    webview: WebView,
    clipboard: Rc<Clipboard>,
}

impl Browser {
    fn wait_until(&self, what: &str, done: impl Fn() -> bool) {
        let deadline = Instant::now() + TIMEOUT;
        while !done() {
            assert!(Instant::now() < deadline, "timed out: {what}");
            self.servo.spin_event_loop();
            thread::sleep(Duration::from_millis(1));
        }
    }

    fn evaluate(&self, script: &str) -> JSValue {
        let result = Rc::new(RefCell::new(None));
        let result_in_callback = result.clone();
        self.webview.evaluate_javascript(script, move |value| {
            *result_in_callback.borrow_mut() = Some(value);
        });
        self.wait_until(script, || result.borrow().is_some());
        let result = result.borrow_mut().take().unwrap();
        result.unwrap_or_else(|error| panic!("{script}: {error:?}"))
    }

    /// Clicks until the page hears of it: a click does not count before the page is painted.
    fn click(&self) {
        self.evaluate("window.clicks = 0; onclick = () => clicks += 1; 0");
        let place = servo::DevicePoint::new(50., 50.).into();
        let deadline = Instant::now() + TIMEOUT;
        while self.evaluate("clicks") == JSValue::Number(0.) {
            assert!(Instant::now() < deadline, "no click");
            for action in [MouseButtonAction::Down, MouseButtonAction::Up] {
                self.webview
                    .notify_input_event(InputEvent::MouseButton(MouseButtonEvent::new(
                        action,
                        MouseButton::Primary,
                        place,
                    )));
            }
            self.evaluate("new Promise((done) => setTimeout(done, 100))");
        }
    }

    /// What the page hears, and what is in the clipboard then. That was empty before.
    fn write(&self, script: &str) -> (String, Copied) {
        self.clipboard.copied.take();
        self.evaluate(&format!("say(() => {script}); 0"));
        let deadline = Instant::now() + TIMEOUT;
        loop {
            if let JSValue::String(answer) = self.evaluate("window.answer") {
                return (answer, self.clipboard.copied.borrow().clone());
            }
            assert!(Instant::now() < deadline, "no answer: {script}");
            thread::sleep(Duration::from_millis(10));
        }
    }

    fn clicked_write(&self, script: &str) -> (String, Copied) {
        self.click();
        self.write(script)
    }

    fn refuses(&self, script: &str, error: &str) {
        let nothing = (error.to_owned(), Copied::default());
        assert_eq!(self.clicked_write(script), nothing, "{script}");
    }

    /// What becomes of HTML.
    fn cleaned(&self, html: &str) -> String {
        let html = serde_json::to_string(html).unwrap();
        let (answer, copied) = self.clicked_write(&format!("write({{ 'text/html': {html} }})"));
        assert_eq!(answer, "undefined", "{html}");
        copied.html.unwrap()
    }
}

fn text(text: &str) -> Copied {
    Copied {
        text: Some(text.into()),
        ..Copied::default()
    }
}

#[test]
fn pages_write_text_html_and_pictures() {
    let _ = sanderling_crypto::provider().install_default();
    let context = Rc::new(SoftwareRenderingContext::new(PhysicalSize::new(300, 300)).unwrap());
    context.make_current().unwrap();
    let servo = ServoBuilder::default()
        .opts(Opts {
            multiprocess: std::env::var_os("SANDERLING_PROCESSES").is_some(),
            ..Opts::default()
        })
        .preferences(Preferences {
            dom_async_clipboard_enabled: true,
            network_http_proxy_uri: String::new(),
            ..Preferences::default()
        })
        .build();
    let page = Rc::new(Page::default());
    let clipboard = Rc::new(Clipboard::default());
    let url = serve();
    let webview = WebViewBuilder::new(&servo, context)
        .delegate(page.clone())
        .clipboard_delegate(clipboard.clone())
        .url(url.clone())
        .build();
    webview.show();
    let browser = Browser {
        servo,
        webview,
        clipboard,
    };
    browser.wait_until("the page", || page.0.get());

    // Not without a click.
    let nothing = ("NotAllowedError".to_owned(), Copied::default());
    assert_eq!(browser.write("write({ 'text/plain': 'a' })"), nothing);

    let (answer, copied) = browser.clicked_write("write({ 'text/plain': 'päge' })");
    assert_eq!((&*answer, copied), ("undefined", text("päge")));
    let both = "write({
        'text/plain': blob('text/plain', 'bold'),
        'text/html': Promise.resolve(blob('text/html', '<b>bold</b>')),
        'web text/own': 'left out',
    })";
    let (answer, copied) = browser.clicked_write(both);
    assert_eq!(answer, "undefined");
    assert_eq!(copied.html.as_deref(), Some("<b>bold</b>"));
    assert_eq!(copied.text.as_deref(), Some("bold"));

    // Red, but for the last pixel, which is not there.
    let mut pixels = [255, 0, 0, 255].repeat(5);
    pixels.extend([0; 4]);
    let red = Copied {
        picture: Some((3, 2, pixels)),
        ..Copied::default()
    };
    // The promise itself, as Safari wants it.
    let (answer, copied) = browser.clicked_write("write({ 'image/png': picture() })");
    assert_eq!((&*answer, &copied), ("undefined", &red));

    // Long after the click, when a new write would be refused.
    let (answer, copied) =
        browser.clicked_write("write({ 'image/png': later(null, 7000).then(picture) })");
    assert_eq!((&*answer, &copied), ("undefined", &red));
    assert_eq!(browser.write("write({ 'text/plain': 'a' })"), nothing);

    browser.refuses(
        "write({ 'image/png': blob('image/png', 'none') })",
        "DataError",
    );
    let half = "picture().then((it) => write({ 'image/png': it.slice(0, 50, 'image/png') }))";
    browser.refuses(half, "DataError");
    browser.refuses("write({ 'image/svg+xml': '<svg/>' })", "NotAllowedError");
    browser.refuses("write({ 'web text/own': 'a' })", "NotAllowedError");
    browser.refuses(
        "write({ 'text/plain': 'a', 'text/html': Promise.reject(1) })",
        "NotAllowedError",
    );
    browser.refuses(
        "write({ 'text/plain': Promise.resolve(5) })",
        "NotAllowedError",
    );
    browser.refuses(
        "navigator.clipboard.write([1, 2].map(() => new ClipboardItem({ 'text/plain': 'a' })))",
        "NotAllowedError",
    );
    browser.refuses("navigator.clipboard.write([])", "undefined");
    browser.refuses("navigator.clipboard.write(['a'])", "TypeError");
    let supports = "Promise.resolve(['text/plain', 'text/html', 'image/png', 'image/jpeg']
        .map((type) => ClipboardItem.supports(type)))";
    assert_eq!(browser.write(supports).0, "true,true,true,false");
    // The page hears of it when the system does not take it.
    browser.clipboard.is_broken.set(true);
    browser.refuses("write({ 'text/plain': 'a' })", "NotAllowedError");
    browser.clipboard.is_broken.set(false);

    let picture = "data:image/png;base64,AA==";
    let host = url.join("/").unwrap();
    let mut wrong = Vec::new();
    for (html, cleaned) in [
        // What people see stays.
        (
            "a &amp; b&nbsp;&lt;i&gt;",
            "a &amp; b&nbsp;&lt;i&gt;".to_owned(),
        ),
        (
            "<p class=a style='color: red' data-x='\"&'>1<br>2</p>",
            "<p class=\"a\" style=\"color: red\" data-x=\"&quot;&amp;\">1<br>2</p>".into(),
        ),
        (
            "<table><tr><td colspan=2>1</table>",
            "<table><tbody><tr><td colspan=\"2\">1</td></tr></tbody></table>".into(),
        ),
        ("<pre>\n\n1</pre>", "<pre>\n\n1</pre>".into()),
        (
            "<html><head><title>no</title></head><body bgcolor=red><own-one>1</own-one>",
            "1".into(),
        ),
        (
            "<math><mfrac><mn>1</mn><mn>2</mn></mfrac></math>",
            "<math><mfrac><mn>1</mn><mn>2</mn></mfrac></math>".into(),
        ),
        // Addresses are whole, and harmless.
        (
            "<a href='b?c&d'>1</a><img src=/e.png>",
            format!("<a href=\"{url}b?c&amp;d\">1</a><img src=\"{host}e.png\">"),
        ),
        (
            &format!("<img src='{picture}'>"),
            format!("<img src=\"{picture}\">"),
        ),
        (
            "<a href=' java\nscript:alert(1)'>1</a><a href='data:text/html,1'>2</a>",
            "<a>1</a><a>2</a>".into(),
        ),
        ("<img src='data:image/svg+xml,<svg/>'>", "<img>".into()),
        // All that does something is gone.
        (
            "1<script>2</script><style>3</style><!--4--><iframe srcdoc=5>6</iframe><svg><a>7</a></svg>8",
            "18".into(),
        ),
        (
            "<b onclick=a() onpointerdown=b() formaction=c id=d>1</b>",
            "<b id=\"d\">1</b>".into(),
        ),
        ("<img src=x: onerror=a()>", "<img>".into()),
        (
            "<form action=a><input value=2>1<button>3</button></form>",
            "13".into(),
        ),
        // Broken on purpose.
        (
            "1<noscript><i title='</noscript><img src=x onerror=a()>'></i></noscript>2",
            "12".into(),
        ),
        ("<template><script>1</script></template>2", "2".into()),
        (
            "<math><mtext><table><mglyph><style><img title='</style><img onerror=a()>'>",
            "<math><mtext></mtext></math>".into(),
        ),
        (
            "<math><annotation-xml encoding='text/html'><b>1</b></annotation-xml></math>",
            "<math></math>".into(),
        ),
    ] {
        let result = browser.cleaned(html);
        if result != cleaned {
            wrong.push((html.to_owned(), result, cleaned));
        }
    }
    assert_eq!(wrong, [], "HTML, what became of it, and what should");
    // Deep ones do not end the page.
    let deep = browser.cleaned(&"<b><i>".repeat(5000));
    assert!(deep.starts_with("<b><i><b>") && deep.ends_with("</i></b>"));
}
