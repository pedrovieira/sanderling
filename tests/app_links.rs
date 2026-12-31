//! Checks that addresses for other apps leave the page as it is and only reach the browser, however
//! a page gets to them. All in one test, because a process can have only one Servo.

use std::cell::{Cell, RefCell};
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::rc::Rc;
use std::thread;
use std::time::{Duration, Instant};

use servo::{
    CreateNewWebViewRequest, JSValue, LoadStatus, OutsideLink, Preferences, Servo, ServoBuilder,
    SoftwareRenderingContext, WebView, WebViewBuilder, WebViewDelegate,
};
use url::Url;
use winit::dpi::PhysicalSize;

const TIMEOUT: Duration = Duration::from_secs(20);

/// The page has loaded only if its frame lets it.
const PAGE: &str = r#"<!DOCTYPE html><title>here</title>
<a id="link" href="some-app:link">a</a>
<a id="blank" href="some-app:blank" target="_blank">a</a>
<form id="form" action="some-app:form"><input name="a" value="b"></form>
<form id="mail" action="mailto:a@b.test"><input name="subject" value="a b+c"></form>
<iframe id="first" src="some-app:first"></iframe>
<script>
window.isSame = true;
const frame = (src, sandbox) => {
    const frame = document.createElement("iframe");
    if (sandbox !== undefined) frame.sandbox = sandbox;
    frame.src = src;
    document.body.append(frame);
};
const refresh = () => {
    const meta = document.createElement("meta");
    meta.httpEquiv = "refresh";
    meta.content = "0; url=some-app:refresh";
    document.head.append(meta);
};
</script>"#;

#[derive(Default)]
struct Page {
    is_loaded: Cell<bool>,
    /// The address, who leads there, whether that is in a frame and whether it needs a click.
    links: RefCell<Vec<(String, String, bool, bool)>>,
    windows: Cell<usize>,
}

impl WebViewDelegate for Page {
    fn notify_load_status_changed(&self, _: WebView, status: LoadStatus) {
        self.is_loaded.set(status == LoadStatus::Complete);
    }

    fn request_outside_link(&self, _: WebView, link: OutsideLink) {
        self.links.borrow_mut().push((
            link.url.as_str().to_owned(),
            link.from.ascii_serialization().into_owned(),
            link.is_in_frame,
            link.needs_press,
        ));
    }

    fn request_create_new(&self, _: WebView, _: CreateNewWebViewRequest) {
        self.windows.set(self.windows.get() + 1);
    }
}

/// `/to/X` leads to `some-app:X`, `/far/X` does so by way of another site, and `/harm` to what
/// nobody may open.
fn answer(mut stream: TcpStream, other: &str) -> std::io::Result<()> {
    let mut lines = BufReader::new(stream.try_clone()?).lines();
    let first = lines.next().unwrap_or(Ok(String::new()))?;
    let path = first.split(' ').nth(1).unwrap_or_default();
    let to = if let Some(app) = path.strip_prefix("/to/") {
        format!("some-app:{app}")
    } else if let Some(app) = path.strip_prefix("/far/") {
        format!("{other}/to/{app}")
    } else if path == "/harm" {
        "search-ms:query=a".into()
    } else if path == "/frame" {
        let page = "<!DOCTYPE html><script>location = 'some-app:in-frame'</script>";
        return write_page(&mut stream, page);
    } else {
        return write_page(&mut stream, if path == "/" { PAGE } else { "" });
    };
    write!(
        stream,
        "HTTP/1.1 302 Found\r\nConnection: close\r\nLocation: {to}\r\nContent-Length: 3\r\n\r\nabc"
    )
}

fn write_page(stream: &mut TcpStream, page: &str) -> std::io::Result<()> {
    write!(
        stream,
        "HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Type: text/html\r\nContent-Length: {}\r\n\r\n{page}",
        page.len()
    )
}

struct Browser {
    servo: Servo,
    webview: WebView,
    page: Rc<Page>,
}

impl Browser {
    fn wait_until(&self, what: &str, is_done: impl Fn() -> bool) {
        let deadline = Instant::now() + TIMEOUT;
        while !is_done() {
            assert!(
                Instant::now() < deadline,
                "waiting for {what}: {:?}",
                self.page.links
            );
            self.servo.spin_event_loop();
            thread::sleep(Duration::from_millis(1));
        }
    }

    fn evaluate(&self, script: &str) -> JSValue {
        let result = Rc::new(RefCell::new(None));
        let setter = result.clone();
        self.webview
            .evaluate_javascript(script, move |value| _ = setter.replace(Some(value)));
        self.wait_until("a script", || result.borrow().is_some());
        result.take().unwrap().unwrap()
    }

    /// The only link that the script leads to, and that the page is still there.
    fn led_to(&self, script: &str) -> (String, String, bool, bool) {
        self.page.links.take();
        self.evaluate(script);
        self.wait_until(script, || !self.page.links.borrow().is_empty());
        self.pause();
        let mut links = self.page.links.take();
        assert_eq!(links.len(), 1, "{script}: {links:?}");
        assert_eq!(self.evaluate("isSame"), JSValue::Boolean(true), "{script}");
        links.remove(0)
    }

    /// For what should not come.
    fn pause(&self) {
        let end = Instant::now() + Duration::from_millis(300);
        self.wait_until("a moment", || Instant::now() > end);
    }
}

#[test]
fn pages_stay_when_they_lead_to_other_apps() {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    let here = format!("http://127.0.0.1:{port}");
    // Another site by its name.
    let other = format!("http://localhost:{port}");
    let far = other.clone();
    thread::spawn(move || {
        for stream in listener.incoming() {
            let far = far.clone();
            thread::spawn(move || answer(stream.unwrap(), &far));
        }
    });
    let context = Rc::new(SoftwareRenderingContext::new(PhysicalSize::new(400, 500)).unwrap());
    let servo = ServoBuilder::default()
        .preferences(Preferences {
            // The proxies of some computers do not reach this one.
            network_http_proxy_uri: String::new(),
            ..Preferences::default()
        })
        .build();
    let page = Rc::new(Page::default());
    let webview = WebViewBuilder::new(&servo, context)
        .delegate(page.clone())
        .url(Url::parse(&here).unwrap())
        .build();
    let browser = Browser {
        servo,
        webview,
        page,
    };
    browser.wait_until("page load", || browser.page.is_loaded.get());
    let is = |url: &str, from: &str, is_in_frame, needs_press| {
        let url = format!("some-app:{url}");
        (url, from.to_owned(), is_in_frame, needs_press)
    };
    // The news comes another way.
    browser.wait_until("the first frame", || {
        !browser.page.links.borrow().is_empty()
    });
    assert_eq!(browser.page.links.take(), [is("first", &here, true, false)]);

    for (script, name) in [
        ("link.click()", "link"),
        ("blank.click()", "blank"),
        ("form.submit()", "form?a=b"),
        ("form.method = 'post'; form.submit()", "form"),
        ("location = 'some-app:script'", "script"),
        ("location.replace('SOME-APP:script')", "script"),
        ("refresh()", "refresh"),
        ("isSame = open('some-app:window') === null", "window"),
        // How sign-ins go back to the app that has asked for them.
        ("location = '/to/redirect'", "redirect"),
    ] {
        assert_eq!(browser.led_to(script), is(name, &here, false, false));
    }
    assert_eq!(browser.page.windows.get(), 0);
    let (mail, ..) = browser.led_to("mail.submit()");
    assert_eq!(mail, "mailto:a@b.test?subject=a%20b%2Bc");
    // The one that says so is named, not the one that led there.
    assert_eq!(
        browser.led_to("location = '/far/redirect'"),
        is("redirect", &other, false, false)
    );

    let framed = |frame: String| browser.led_to(&format!("frame({frame})"));
    assert_eq!(
        framed("'some-app:frame'".into()),
        is("frame", &here, true, false)
    );
    assert_eq!(
        framed("'/to/frame'".into()),
        is("frame", &here, true, false)
    );
    assert_eq!(
        framed(format!("'{other}/frame'")),
        is("in-frame", &other, true, false)
    );
    assert_eq!(
        framed("'/frame', 'allow-scripts allow-popups'".into()),
        is("in-frame", "null", true, false)
    );
    let after_click = "allow-scripts allow-top-navigation-by-user-activation";
    assert_eq!(
        framed(format!("'/frame', '{after_click}'")),
        is("in-frame", "null", true, true)
    );
    for src in ["/frame", "some-app:frame", "/to/frame"] {
        browser.evaluate(&format!(
            "frame('{src}', 'allow-scripts allow-same-origin')"
        ));
    }
    browser.pause();
    assert_eq!(browser.page.links.take(), []);

    // What only loads in a page is no reason to open an app.
    browser.evaluate("fetch('some-app:fetch').catch(() => {}); new Image().src = '/to/image'; 1");
    browser.pause();
    assert_eq!(browser.page.links.take(), []);

    // These show an error.
    let title = || browser.webview.page_title().unwrap_or_default();
    browser.evaluate("location = '/harm'; 1");
    browser.wait_until("the error", || title() == "Error loading page");
    assert_eq!(browser.page.links.take(), []);
}
