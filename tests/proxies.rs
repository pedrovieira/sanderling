//! Checks that requests go through the proxies that an extension chooses, fixed or by a script, and
//! that names and passwords go only to the proxy. All in one test, because a process can have only
//! one Servo.

use std::cell::RefCell;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::Path;
use std::rc::Rc;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use net::proxy::{Choice, Chooser, Route, Rules};
use sanderling::extensions::{Extension, Extensions, PROXY_FILE, Tabs};
use sanderling::proxy::{Proxies, Runner};
use servo::{
    AuthenticationRequest, EventLoopWaker, JSValue, LoadStatus, Preferences, RenderingContext,
    Servo, ServoBuilder, SoftwareRenderingContext, StringRequest, UserContentManager, WebView,
    WebViewBuilder, WebViewDelegate, WebViewId, WorldDocumentId, WorldMessage,
};
use url::Url;
use winit::dpi::PhysicalSize;

const TIMEOUT: Duration = Duration::from_secs(30);

/// `wren` with the password `a:b`.
const KNOWN: &str = "Basic d3JlbjphOmI=";
/// `heron` with the password `c`.
const TYPED: &str = "Basic aGVyb246Yw==";

type Log = Arc<Mutex<Vec<String>>>;

/// A server that speaks HTTP and SOCKS, as a proxy or as a site. Every page that it gives says how
/// it was asked for. `password` is a name for what it wants to know, and the right answer.
fn serve(name: &'static str, password: Option<(&'static str, &'static str)>, log: &Log) -> u16 {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    let log = log.clone();
    thread::spawn(move || {
        for stream in listener.incoming() {
            let log = log.clone();
            // It fails when the browser goes away.
            thread::spawn(move || answer(stream.unwrap(), name, password, &log).ok());
        }
    });
    port
}

fn answer(
    mut stream: TcpStream,
    name: &str,
    password: Option<(&str, &str)>,
    log: &Log,
) -> std::io::Result<()> {
    let mut reader = BufReader::new(stream.try_clone()?);
    let mut way = String::new();
    match reader.fill_buf()?.first() {
        Some(4) => {
            let mut start = [0; 8];
            reader.read_exact(&mut start)?;
            assert_eq!(start[4..], [0, 0, 0, 1], "the proxy has to look up the name");
            let mut parts = [vec![], vec![]];
            for part in &mut parts {
                reader.read_until(0, part)?;
                part.pop();
            }
            way = format!("socks4 {} ", String::from_utf8_lossy(&parts[1]));
            stream.write_all(&[0, 90, 0, 0, 0, 0, 0, 0])?;
        }
        Some(5) => {
            let mut start = [0; 2];
            reader.read_exact(&mut start)?;
            reader.read_exact(&mut vec![0; start[1].into()])?;
            stream.write_all(&[5, 0])?;
            let mut start = [0; 5];
            reader.read_exact(&mut start)?;
            assert_eq!(start[3], 3, "the proxy has to look up the name");
            let mut host = vec![0; start[4].into()];
            reader.read_exact(&mut host)?;
            reader.read_exact(&mut [0; 2])?;
            way = format!("socks5 {} ", String::from_utf8_lossy(&host));
            stream.write_all(&[5, 0, 0, 1, 0, 0, 0, 0, 0, 0])?;
        }
        _ => {}
    }
    loop {
        let mut line = String::new();
        if reader.read_line(&mut line)? == 0 {
            return Ok(());
        }
        let line = line.trim_end_matches(" HTTP/1.1\r\n").to_owned();
        let mut authorization = String::new();
        loop {
            let mut header = String::new();
            reader.read_line(&mut header)?;
            let Some((key, value)) = header.trim().split_once(": ") else {
                break;
            };
            if key.eq_ignore_ascii_case("proxy-authorization") {
                authorization = value.to_owned();
            }
        }
        let target = line.strip_prefix("GET ").unwrap_or(&line);
        log.lock().unwrap().push(format!("{name} {way}{target} {authorization}"));
        let refuses = target.contains("/pretends");
        if password.is_some_and(|(_, right)| authorization != right) || refuses {
            let realm = password.map_or("site", |(realm, _)| realm);
            write!(
                stream,
                "HTTP/1.1 407 No\r\nProxy-Authenticate: Basic realm=\"{realm}\"\r\n\
                 Content-Type: text/html\r\nContent-Length: 7\r\n\r\nrefused"
            )?;
            continue;
        }
        if let Some(site) = line.strip_prefix("CONNECT ") {
            stream.write_all(b"HTTP/1.1 200 Fine\r\n\r\n")?;
            way = format!("tunnel {site} ");
            continue;
        }
        let page = if target.contains("script.pac") {
            "const FindProxyForURL = (url, host) => dnsResolve('localhost') === '127.0.0.1' && \
             isInNet(host, '10.0.0.0', '255.0.0.0') ? 'PROXY PLACE' : 'DIRECT';"
                .replace("PLACE", &format!("127.0.0.1:{}", stream.local_addr()?.port()))
        } else {
            format!("{name} {way}{target}")
        };
        write!(
            stream,
            "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nCache-Control: no-store\r\n\
             Content-Length: {}\r\n\r\n{page}",
            page.len()
        )?;
    }
}

struct Page {
    extensions: Rc<Extensions>,
    /// What the user was asked, and what they answer.
    questions: RefCell<Vec<String>>,
}

impl WebViewDelegate for Page {
    fn handle_world_message(&self, view: WebView, message: WorldMessage, request: StringRequest) {
        self.extensions.handle(&view, message, request);
    }

    fn handle_world_document_closed(&self, _: WebView, document: WorldDocumentId) {
        self.extensions.document_closed(document);
    }

    fn request_authentication(&self, _: WebView, request: AuthenticationRequest) {
        let mut questions = self.questions.borrow_mut();
        questions.push(format!("{} {}", request.for_proxy(), request.url()));
        // The first time with a wrong password.
        let password = if questions.len() == 1 { "wrong" } else { "c" };
        request.authenticate("heron".into(), password.into());
    }
}

struct NoTabs;

impl Tabs for NoTabs {
    fn all(&self) -> Vec<WebView> {
        Vec::new()
    }

    fn active(&self) -> Option<WebViewId> {
        None
    }

    fn open(&self, _: Url, _: bool) -> Result<WebView, String> {
        Err("not in this test".into())
    }

    fn activate(&self, _: WebViewId) -> Result<(), String> {
        Ok(())
    }

    fn close(&self, _: WebViewId) -> Result<(), String> {
        Ok(())
    }

    fn open_popup(&self, _: &str) -> Result<(), String> {
        Err("not in this test".into())
    }
}

/// The test looks all the time.
#[derive(Clone)]
struct Waker;

impl EventLoopWaker for Waker {
    fn clone_box(&self) -> Box<dyn EventLoopWaker> {
        Box::new(Self)
    }

    fn wake(&self) {}
}

struct Browser {
    servo: Servo,
    context: Rc<dyn RenderingContext>,
    content: Rc<UserContentManager>,
    page: Rc<Page>,
    proxies: Proxies,
    runner: RefCell<Runner>,
    log: Log,
}

impl Browser {
    fn wait_until(&self, what: &str, is_done: impl Fn() -> bool) {
        let deadline = Instant::now() + TIMEOUT;
        while !is_done() {
            assert!(
                Instant::now() < deadline,
                "waiting for {what}: {:#?}",
                self.log.lock().unwrap()
            );
            self.servo.spin_event_loop();
            self.page.extensions.tick();
            self.runner.borrow_mut().tick(&self.proxies);
            thread::sleep(Duration::from_millis(1));
        }
    }

    fn open(&self, address: &str) -> WebView {
        let view = WebViewBuilder::new(&self.servo, self.context.clone())
            .delegate(self.page.clone())
            .user_content_manager(self.content.clone())
            .url(Url::parse(address).unwrap())
            .build();
        self.wait_until(address, || view.load_status() == LoadStatus::Complete);
        view
    }

    /// The text of the page there.
    fn read(&self, address: &str) -> String {
        self.run(&self.open(address), "document.body.innerText")
    }

    fn run(&self, view: &WebView, script: &str) -> String {
        let result = Rc::new(RefCell::new(None));
        let setter = result.clone();
        view.evaluate_javascript(script, move |value| *setter.borrow_mut() = Some(value));
        self.wait_until(script, || result.borrow().is_some());
        match result.take().unwrap() {
            Ok(JSValue::String(text)) => text,
            Ok(JSValue::Undefined) => String::new(),
            other => panic!("{script}: {other:?}"),
        }
    }

    /// Has the extension do something, and returns what came of it.
    fn ask(&self, options: &WebView, script: &str) -> String {
        self.run(options, &format!("{script}; undefined"));
        loop {
            let last = self.run(options, "last");
            if !last.is_empty() {
                return last;
            }
        }
    }
}

fn routes(proxies: &Proxies, url: &str) -> Vec<String> {
    match proxies.choose(&Url::parse(url).unwrap()) {
        Choice::Now(routes) => (routes.iter())
            .map(|route| match route {
                Route::Direct => "direct".into(),
                Route::Through(server) => server.to_string(),
            })
            .collect(),
        Choice::Later(_) => panic!("a script chooses"),
    }
}

#[test]
fn requests_go_through_proxies() {
    let log = Log::default();
    let [first, second, site] = ["first", "second", "site"].map(|name| serve(name, None, &log));
    let known = serve("known", Some(("known", KNOWN)), &log);
    let typed = serve("typed", Some(("typed", TYPED)), &log);
    // Nobody listens there.
    let gone = TcpListener::bind("127.0.0.1:0").and_then(|gone| gone.local_addr());
    let gone = gone.unwrap().port();

    let folder = std::env::temp_dir().join(format!("sanderling-proxies-{}", std::process::id()));
    let extensions = Rc::new(Extensions::new(folder.clone(), "en-US".into()));
    let proxies = Proxies::new(Rules::default(), false, extensions.local_host_allower());
    proxies.set_waker(Box::new(Waker));
    proxies.use_for_all();
    extensions.set_proxies(proxies.clone());
    extensions.set_waker(Arc::new(Waker));
    extensions.set_local_network(&[]);
    let sample = Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/proxier");
    let sample = Extension::load(&sample, "en-US").unwrap();
    let id = sample.id.clone();
    let options_page = sample.url("options.html").unwrap();
    extensions.add(sample).unwrap();

    let context: Rc<dyn RenderingContext> =
        Rc::new(SoftwareRenderingContext::new(PhysicalSize::new(300, 200)).unwrap());
    let servo = ServoBuilder::default()
        .preferences(Preferences {
            network_http_proxy_uri: String::new(),
            network_https_proxy_uri: String::new(),
            ..Preferences::default()
        })
        .protocol_registry(extensions.protocols())
        .build();
    proxies.set_downloader(servo.network_manager().downloader());
    let content = Rc::new(UserContentManager::new(&servo));
    extensions.install(&content).unwrap();
    extensions.start(&servo, context.clone(), content.clone(), Rc::new(NoTabs));
    let browser = Browser {
        runner: RefCell::new(Runner::new(&servo, context.clone())),
        page: Rc::new(Page {
            extensions: extensions.clone(),
            questions: RefCell::default(),
        }),
        proxies: proxies.clone(),
        log: log.clone(),
        servo,
        context,
        content,
    };
    let options = browser.open(options_page.as_str());
    let ask = |script: &str| browser.ask(&options, script);
    let single = |scheme: &str, port: u16| {
        let script = format!(
            "set({{ mode: 'fixed_servers', rules: {{ singleProxy: \
             {{ scheme: '{scheme}', host: '127.0.0.1', port: {port} }}, \
             bypassList: ['<local>', 'direct.example'] }} }})"
        );
        assert_eq!(ask(&script), "done");
    };
    let by_script = |script: &str| {
        let script = serde_json::json!(script);
        let set = format!("set({{ mode: 'pac_script', pacScript: {{ data: {script} }} }})");
        assert_eq!(ask(&set), "done");
    };

    // Nothing has been chosen.
    assert_eq!(ask("get()"), "{\"mode\":\"system\"} controllable_by_this_extension");
    let local = format!("http://127.0.0.1:{site}/a");
    assert_eq!(browser.read(&local), "site /a");

    // Fixed ones. No name here exists, so only a proxy can lead there.
    single("http", first);
    assert_eq!(browser.read("http://bird.example/b?c"), "first http://bird.example/b?c");
    // This computer needs no proxy.
    assert_eq!(browser.read(&local), "site /a");
    assert!(ask("get()").ends_with(" controlled_by_this_extension"));
    assert_eq!(browser.run(&options, "seen.changes.join()"), "fixed_servers controlled_by_this_extension");
    assert_eq!(routes(&proxies, "http://direct.example"), ["direct"]);
    // The next request is on the new way, also to the same site.
    single("socks5", second);
    assert_eq!(browser.read("http://bird.example/d"), "second socks5 bird.example /d");
    single("socks4", second);
    assert_eq!(browser.read("http://bird.example/e"), "second socks4 bird.example /e");
    let failed = ask("set({ mode: 'fixed_servers' })");
    assert!(failed.contains("requires a 'rules' field"), "{failed}");

    // WebSockets go through a tunnel.
    single("http", first);
    let view = browser.open("http://bird.example/f");
    browser.run(&view, "void new WebSocket('ws://socket.example/g')");
    let socket = "first tunnel socket.example:80 /g ";
    browser.wait_until("the WebSocket", || log.lock().unwrap().iter().any(|line| line == socket));

    // Private windows and the next start do the same.
    let file = folder.join(PROXY_FILE);
    let private = Proxies::new(Rules::default(), false, |_| {});
    private.choose_from(file);
    let through_first = [format!("http://127.0.0.1:{first}")];
    assert_eq!(routes(&private, "https://bird.example"), through_first);

    // A script.
    by_script(&format!(
        "function FindProxyForURL(url, host) {{
            if (shExpMatch(host, '*.first.example')) return 'PROXY 127.0.0.1:{first}';
            if (dnsDomainIs(host, '.second.example')) return 'SOCKS5 127.0.0.1:{second}; DIRECT';
            if (host === 'gone.example') return 'PROXY 127.0.0.1:{gone}; PROXY 127.0.0.1:{first}';
            if (url.includes('secret') || url.includes('fault')) throw new Error('a fault');
            return 'PROXY 127.0.0.1:{gone}';
        }}"
    ));
    assert_eq!(browser.read("http://a.first.example/"), "first http://a.first.example/");
    assert_eq!(browser.read("http://b.second.example/x"), "second socks5 b.second.example /x");
    // The next one in the list.
    assert_eq!(browser.read("http://gone.example/"), "first http://gone.example/");
    // Nothing is opened without the proxy, and the page says why.
    let text = browser.read("http://other.example/");
    assert!(text.contains(&format!("The proxy 127.0.0.1:{gone} does not answer")), "{text}");
    let error = format!("net::ERR_PROXY_CONNECTION_FAILED http://127.0.0.1:{gone}");
    browser.wait_until("the error", || {
        browser.run(&options, "seen.errors.join()").contains(&error)
    });

    // One from an address, which needs addresses itself.
    let url = format!("http://127.0.0.1:{site}/script.pac");
    assert_eq!(ask(&format!("set({{ mode: 'pac_script', pacScript: {{ url: '{url}', mandatory: true }} }})")), "done");
    assert_eq!(browser.read("http://10.1.2.3/h"), "site http://10.1.2.3/h");
    // One that is not there.
    let url = format!("http://127.0.0.1:{gone}/none.pac");
    assert_eq!(ask(&format!("set({{ mode: 'pac_script', pacScript: {{ url: '{url}', mandatory: true }} }})")), "done");
    assert!(!browser.read("http://10.1.2.3/i").contains("10.1.2.3/i"));
    assert!(!log.lock().unwrap().iter().any(|line| line.contains("/i ")));

    // The extension knows this password, and the user the other one.
    single("http", known);
    assert_eq!(browser.read("http://bird.example/j"), "known http://bird.example/j");
    assert!(browser.page.questions.borrow().is_empty());
    single("http", typed);
    assert_eq!(browser.read("http://bird.example/k"), "typed http://bird.example/k");
    let question = format!("true http://127.0.0.1:{typed}/");
    assert_eq!(*browser.page.questions.borrow(), [question.clone(), question]);
    // Neither is asked again, also not for a tunnel.
    let view = browser.open("http://bird.example/l");
    browser.run(&view, "void new WebSocket('ws://socket.example/m')");
    let socket = "typed tunnel socket.example:80 /m";
    browser.wait_until("the second WebSocket", || {
        log.lock().unwrap().iter().any(|line| line.starts_with("typed CONNECT") && line.ends_with(TYPED))
            || log.lock().unwrap().iter().any(|line| line.starts_with(socket))
    });
    // Nor do sites get at a password by saying that they are a proxy.
    assert_eq!(ask("set({ mode: 'direct' })"), "done");
    assert_eq!(browser.read(&format!("http://127.0.0.1:{site}/pretends")), "refused");
    assert_eq!(browser.page.questions.borrow().len(), 2);
    let log = log.lock().unwrap();
    let leaked = |line: &&String| line.contains("Basic") && !line.starts_with("known") && !line.starts_with("typed");
    assert_eq!(log.iter().find(leaked), None);
    drop(log);

    // Without the extension, the system's settings count again.
    single("http", first);
    assert_eq!(routes(&proxies, "https://bird.example"), through_first);
    extensions.turn_off(&id).unwrap();
    extensions.tick();
    assert_eq!(routes(&proxies, "https://bird.example"), ["direct"]);
    private.refresh();
    assert_eq!(routes(&private, "https://bird.example"), ["direct"]);

    // From variables such as ALL_PROXY, which is for what has no proxy of its own.
    let through = |http: &str, https: &str, all: &str, url: &str| {
        let rules = Rules::from_variables(http, https, all, "direct.example");
        routes(&Proxies::new(rules, false, |_| {}), url).join(" ")
    };
    for (http, https, all, ways) in [
        ("", "", "socks5h://all:1", ["socks5://all:1"; 4]),
        ("http://a:1", "", "all:1", ["http://a:1", "http://all:1", "http://all:1", "http://all:1"]),
        ("", "b:1", "socks4://all:1", ["socks4://all:1", "http://b:1", "http://b:1", "http://b:1"]),
        ("a:1", "b:1", "all:1", ["http://a:1", "http://b:1", "http://b:1", "http://b:1"]),
        ("a:1", "", "", ["http://a:1", "direct", "http://a:1", "http://a:1"]),
    ] {
        for (scheme, way) in ["http", "https", "ws", "wss"].into_iter().zip(ways) {
            assert_eq!(through(http, https, all, &format!("{scheme}://bird.example")), way, "{scheme}");
            assert_eq!(through(http, https, all, &format!("{scheme}://direct.example")), "direct");
        }
    }
    let all = format!("socks5h://127.0.0.1:{second}");
    Proxies::new(Rules::from_variables("", "", &all, ""), false, |_| {}).use_for_all();
    assert_eq!(browser.read("http://all.example/n"), "second socks5 all.example /n");
    proxies.use_for_all();

    extensions.stop();
    proxies.choose(&Url::parse("http://a.example").unwrap());
    let _ = std::fs::remove_dir_all(folder);
}
