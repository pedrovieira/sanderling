//! What extensions may do with the clipboard, with and without the permissions for it. All in one
//! test, because a process can have only one Servo. The clipboard is the test's own.

use std::cell::{Cell, RefCell};
use std::fs;
use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::Path;
use std::rc::Rc;
use std::thread;
use std::time::{Duration, Instant};

use sanderling::extensions::{Extension, Extensions, Tabs};
use serde_json::{Value, json};
use servo::{
    ClipboardDelegate, Code, InputEvent, JSValue, Key, KeyState, KeyboardEvent, LoadStatus,
    Location, Modifiers, MouseButton, MouseButtonAction, MouseButtonEvent, Opts, Preferences,
    Servo, ServoBuilder, SoftwareRenderingContext, StringRequest, UserContentManager, WebView,
    WebViewBuilder, WebViewDelegate, WebViewId, WorldDocumentId, WorldMessage,
};
use url::Url;
use winit::dpi::PhysicalSize;

const TIMEOUT: Duration = Duration::from_secs(20);

const PAGE: &str = "<!DOCTYPE html><style>textarea { width: 200px; height: 200px }</style>
    <textarea autofocus>own text</textarea><script src=page.js></script>";

const SCRIPT: &str = "
    async function attempt(action) {
        try {
            return `${await action()}`;
        } catch (error) {
            return error.name;
        }
    }
    const read = () => attempt(() => navigator.clipboard.readText());
    const write = (text) => attempt(() => navigator.clipboard.writeText(text));
    window.answer = undefined;
    const box = document.querySelector('textarea');
    const say = async (promise) => { window.answer = undefined; window.answer = await promise; };
    // For the web page around it.
    onmessage = async ({ data, source }) => {
        source.postMessage(await (data === 'read' ? read() : write('from the frame')), '*');
    };
";

/// Puts what it may do into its title, for the page around it.
const SANDBOXED: &str = "<!DOCTYPE html><script>
    const name = (error) => error.name;
    navigator.clipboard.writeText('sandboxed').then(() => 'wrote', name).then(async (write) => {
        const read = await navigator.clipboard.readText().then(() => 'read', name);
        parent.postMessage(`${write} ${read}`, '*');
    });
</script>";

/// A web page with a frame of an extension. Gives its address.
fn serve(frame: &str) -> String {
    let body = format!(
        "<!DOCTYPE html><textarea style='width: 90%; height: 100px'></textarea>
        <iframe src='{frame}'></iframe><script>
            const frame = document.querySelector('iframe');
            const say = async (promise) => {{ window.answer = undefined; window.answer = await promise; }};
            const ask = (what) => new Promise((done) => {{
                onmessage = ({{ data }}) => done(data);
                frame.contentWindow.postMessage(what, '*');
            }});
        </script>"
    );
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!("http://{}/", listener.local_addr().unwrap());
    thread::spawn(move || {
        for stream in listener.incoming() {
            let mut stream = stream.unwrap();
            let _ = stream.read(&mut [0; 4096]);
            let length = body.len();
            let _ = write!(
                stream,
                "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {length}\r\nConnection: close\r\n\r\n{body}"
            );
        }
    });
    url
}

#[derive(Default)]
struct Clipboard(RefCell<String>);

impl ClipboardDelegate for Clipboard {
    fn get_text(&self, _: WebView, request: StringRequest) {
        request.success(self.0.borrow().clone());
    }

    fn set_text(&self, _: WebView, text: String) {
        *self.0.borrow_mut() = text;
    }

    fn clear(&self, _: WebView) {
        self.0.borrow_mut().clear();
    }
}

struct Page {
    extensions: Rc<Extensions>,
    loaded: Cell<bool>,
}

impl WebViewDelegate for Page {
    fn notify_load_status_changed(&self, webview: WebView, status: LoadStatus) {
        self.extensions.tab_load_status(&webview, status);
        self.loaded.set(status == LoadStatus::Complete);
    }

    fn notify_new_frame_ready(&self, webview: WebView) {
        webview.paint();
    }

    fn handle_world_message(
        &self,
        webview: WebView,
        message: WorldMessage,
        request: StringRequest,
    ) {
        self.extensions.handle(&webview, message, request);
    }

    fn handle_world_document_closed(&self, _: WebView, document: WorldDocumentId) {
        self.extensions.document_closed(document);
    }
}

struct OneTab(WebView);

impl Tabs for OneTab {
    fn all(&self) -> Vec<WebView> {
        vec![self.0.clone()]
    }

    fn active(&self) -> Option<WebViewId> {
        Some(self.0.id())
    }

    fn open(&self, _: Url, _: bool) -> Result<WebView, String> {
        Err("not in this test".into())
    }

    fn activate(&self, _: WebViewId) -> Result<(), String> {
        Ok(())
    }

    fn close(&self, _: WebViewId) -> Result<(), String> {
        Err("not in this test".into())
    }

    fn open_popup(&self, _: &str) -> Result<(), String> {
        Err("not in this test".into())
    }
}

struct Browser {
    servo: Servo,
    webview: WebView,
    page: Rc<Page>,
    clipboard: Rc<Clipboard>,
}

impl Browser {
    fn wait_until(&self, what: &str, done: impl Fn() -> bool) {
        let deadline = Instant::now() + TIMEOUT;
        while !done() {
            assert!(Instant::now() < deadline, "timed out: {what}");
            self.servo.spin_event_loop();
            self.page.extensions.tick();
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

    fn open(&self, id: &str) {
        self.open_url(&format!("chrome-extension://{id}/page.html"));
    }

    fn open_url(&self, url: &str) {
        self.page.loaded.set(false);
        self.webview.load(Url::parse(url).unwrap());
        self.wait_until("page load", || self.page.loaded.get());
        *self.clipboard.0.borrow_mut() = "secret".into();
    }

    /// What becomes of a promise in the page.
    fn text(&self, promise: &str) -> String {
        self.evaluate(&format!("say({promise}); 0"));
        self.answer()
    }

    fn answer(&self) -> String {
        let deadline = Instant::now() + TIMEOUT;
        loop {
            match self.evaluate("window.answer") {
                JSValue::String(text) => return text,
                _ => assert!(Instant::now() < deadline, "no answer"),
            }
        }
    }

    /// Answers the only question there is, which is about reading the clipboard.
    fn decide(&self, is_allowed: bool) {
        let extensions = &self.page.extensions;
        self.wait_until("a question", || !extensions.questions().is_empty());
        let mut questions = extensions.questions();
        assert_eq!(questions.len(), 1, "{questions:?}");
        let (id, _, text) = questions.remove(0);
        assert_eq!(text, "It wants to read what you copy.");
        extensions.answer_question(id, is_allowed);
    }

    fn copied(&self) -> String {
        self.clipboard.0.borrow().clone()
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

    fn press(&self, key: &str) {
        let command = match cfg!(target_os = "macos") {
            true => Modifiers::META,
            false => Modifiers::CONTROL,
        };
        for state in [KeyState::Down, KeyState::Up] {
            self.webview.notify_input_event(InputEvent::Keyboard(
                KeyboardEvent::new_without_event(
                    state,
                    Key::Character(key.into()),
                    Code::Unidentified,
                    Location::Standard,
                    command,
                    false,
                    false,
                ),
            ));
        }
    }
}

fn add(extensions: &Extensions, storage: &Path, name: &str, manifest: Value) -> String {
    let folder = storage.join(name);
    fs::create_dir_all(&folder).unwrap();
    let mut all = json!({
        "manifest_version": 3, "name": name, "version": "1.0",
        "sandbox": { "pages": ["sandboxed.html"] },
    });
    all.as_object_mut()
        .unwrap()
        .extend(manifest.as_object().unwrap().clone());
    fs::write(folder.join("manifest.json"), all.to_string()).unwrap();
    fs::write(folder.join("page.html"), PAGE).unwrap();
    fs::write(folder.join("page.js"), SCRIPT).unwrap();
    fs::write(folder.join("sandboxed.html"), SANDBOXED).unwrap();
    let extension = Extension::load(&folder, "en-US").unwrap();
    assert_eq!(extension.unsupported, Vec::<String>::new());
    let id = extension.id.clone();
    extensions.add(extension).unwrap();
    id
}

#[test]
fn extensions_need_permission_for_the_clipboard() {
    // As in the browser, pages are in another process, which gets only what it may have.
    // SAFETY: no other thread is running yet that reads it.
    unsafe {
        std::env::set_var(
            "SANDERLING_CONTENT_PROGRAM",
            env!("CARGO_BIN_EXE_sanderling"),
        );
    }
    sanderling_crypto::provider().install_default().unwrap();
    let storage = std::env::temp_dir().join(format!("sanderling-clipboard-{}", std::process::id()));
    let extensions = Rc::new(Extensions::new(storage.join("data"), "en-US".into()));
    let add = |name, manifest| add(&extensions, &storage, name, manifest);
    let neither = add("neither", json!({}));
    let reads = add("reads", json!({ "permissions": ["clipboardRead"] }));
    let writes = add("writes", json!({ "permissions": ["clipboardWrite"] }));
    let both = json!({ "permissions": ["clipboardRead", "clipboardWrite"] });
    let both = add("both", both);
    let asks = json!({ "optional_permissions": ["clipboardRead", "clipboardWrite"] });
    let asks = add("asks", asks);
    let framed = json!({
        "web_accessible_resources": [{ "resources": ["page.html"], "matches": ["http://127.0.0.1/*"] }],
    });
    let framed = add("framed", framed);

    let context = Rc::new(SoftwareRenderingContext::new(PhysicalSize::new(300, 300)).unwrap());
    let preferences = Preferences {
        dom_async_clipboard_enabled: true,
        network_http_proxy_uri: String::new(),
        ..Preferences::default()
    };
    let servo = ServoBuilder::default()
        .opts(Opts {
            multiprocess: true,
            ..Opts::default()
        })
        .preferences(preferences)
        .protocol_registry(extensions.protocols())
        .build();
    let content = Rc::new(UserContentManager::new(&servo));
    extensions.install(&content).unwrap();
    let page = Rc::new(Page {
        extensions: extensions.clone(),
        loaded: Cell::new(false),
    });
    let clipboard = Rc::new(Clipboard::default());
    let webview = WebViewBuilder::new(&servo, context.clone())
        .user_content_manager(content.clone())
        .delegate(page.clone())
        .clipboard_delegate(clipboard.clone())
        .url(Url::parse("about:blank").unwrap())
        .build();
    webview.show();
    let tabs = Rc::new(OneTab(webview.clone()));
    extensions.start(&servo, context, content, tabs);
    let browser = Browser {
        servo,
        webview,
        page,
        clipboard,
    };
    browser.wait_until("first page", || browser.page.loaded.get());

    // Before any click or key.
    let extensions_and_rights = [
        (&neither, false, false),
        (&reads, true, false),
        (&writes, false, true),
        (&both, true, true),
        (&asks, false, false),
    ];
    for (id, can_read, can_write) in extensions_and_rights {
        browser.open(id);
        let write = if can_write {
            "undefined"
        } else {
            "NotAllowedError"
        };
        assert_eq!(browser.text("write('new')"), write);
        let copied = if can_write { "new" } else { "secret" };
        browser.wait_until("the text", || browser.copied() == copied);
        if can_read {
            assert_eq!(browser.text("read()"), copied);
        } else {
            // The user is asked once.
            browser.evaluate("say(read()); 0");
            browser.decide(false);
            assert_eq!(browser.answer(), "NotAllowedError");
            assert_eq!(browser.text("read()"), "NotAllowedError");
        }
        assert!(extensions.questions().is_empty());
    }

    // Sandboxed pages have none of the extension's rights.
    browser.open(&both);
    let sandboxed = browser.text(
        "new Promise((done) => {
             onmessage = ({ data }) => done(data);
             const frame = document.createElement('iframe');
             frame.src = 'sandboxed.html';
             document.body.append(frame);
         })",
    );
    assert_eq!(sandboxed, "NotAllowedError NotAllowedError");
    assert_eq!(browser.copied(), "secret");

    // Permissions count from when the user gives them until the extension gives them back.
    browser.open(&asks);
    browser.evaluate(
        "say(attempt(() => chrome.permissions.request({ permissions: ['clipboardRead'] }))); 0",
    );
    browser.decide(true);
    assert_eq!(browser.answer(), "true");
    assert_eq!(browser.text("read()"), "secret");
    assert_eq!(browser.text("write('new')"), "NotAllowedError");
    let gone = "chrome.permissions.remove({ permissions: ['clipboardRead'] }).then(String)";
    assert_eq!(browser.text(gone), "true");
    assert_eq!(browser.text("read()"), "NotAllowedError");

    // As Vimium does it: a frame in a web page, for keys that are pressed in the page around it.
    let site = serve(&format!("chrome-extension://{framed}/page.html"));
    browser.open_url(&site);
    assert_eq!(browser.text("ask('write')"), "NotAllowedError");
    browser.evaluate("window.answer = undefined; say(ask('read')); 0");
    browser.decide(true);
    assert_eq!(browser.answer(), "secret");
    browser.click();
    assert_eq!(browser.text("ask('write')"), "undefined");
    browser.wait_until("the text", || browser.copied() == "from the frame");
    // The answer counts from now on.
    browser.open(&framed);
    assert_eq!(browser.text("read()"), "secret");
    assert!(extensions.questions().is_empty());
    // The web page itself gets nothing.
    browser.open_url(&site);
    let read = "navigator.clipboard.readText().catch((error) => error.name)";
    assert_eq!(browser.text(read), "NotAllowedError");

    // Like every page, they can write after a click. That does not let them read.
    for (id, can_read, _) in extensions_and_rights {
        browser.open(id);
        browser.click();
        assert_eq!(browser.text("write('clicked')"), "undefined");
        browser.wait_until("the text", || browser.copied() == "clicked");
        let read = if can_read {
            "clicked"
        } else {
            "NotAllowedError"
        };
        assert_eq!(browser.text("read()"), read);
    }

    // What the user does works in every extension.
    browser.open(&neither);
    browser.click();
    browser.evaluate("box.select(); 0");
    browser.press("c");
    browser.wait_until("copying", || browser.copied() == "own text");
    *browser.clipboard.0.borrow_mut() = "pasted".into();
    browser.press("v");
    let deadline = Instant::now() + TIMEOUT;
    while browser.evaluate("box.value") != JSValue::String("pasted".into()) {
        assert!(Instant::now() < deadline, "nothing was pasted");
    }

    extensions.stop();
    drop(browser);
    fs::remove_dir_all(storage).unwrap();
}
