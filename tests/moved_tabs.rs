//! Checks that a page goes on when its tab goes to another window: scripts, what was typed,
//! canvases, pictures and fonts, also once the first window has closed. All in one test, because a
//! process can have only one Servo.

use std::cell::{Cell, RefCell};
use std::rc::Rc;
use std::thread;
use std::time::{Duration, Instant};

use servo::{
    DeviceIntRect, JSValue, LoadStatus, Preferences, RenderingContext, Servo, ServoBuilder,
    SoftwareRenderingContext, WebView, WebViewBuilder, WebViewDelegate,
};
use url::Url;
use winit::dpi::PhysicalSize;

const TIMEOUT: Duration = Duration::from_secs(30);

/// A row of squares, each 50 pixels wide: a picture, two canvases that change all the time, a box,
/// and text that fills its square.
const PAGE: &str = r#"<!DOCTYPE html><meta charset=utf-8><style>
body { margin: 0; background: white; height: 3000px }
body > * { position: absolute; top: 0; width: 50px; height: 50px }
#text { left: 200px; font: 80px/50px monospace; overflow: hidden; color: rgb(200, 0, 200) }
</style>
<img id=picture style="left: 0">
<canvas id=plain style="left: 50px" width=50 height=50></canvas>
<canvas id=webgl style="left: 100px" width=50 height=50></canvas>
<div style="left: 150px; background: rgb(0, 0, 200)"></div>
<div id=text>███</div>
<input id=field style="top: 100px">
<script>
window.made = Math.random();
window.sizes = 0;
window.color = [200, 100, 0];
onresize = () => sizes++;
function paint(color) {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 50;
    const context = canvas.getContext("2d");
    context.fillStyle = `rgb(${color})`;
    context.fillRect(0, 0, 50, 50);
    return canvas.toDataURL();
}
picture.src = paint([0, 200, 0]);
const context = plain.getContext("2d");
const gl = webgl.getContext("webgl");
(function draw() {
    window.frames_drawn = (window.frames_drawn ?? 0) + 1;
    context.fillStyle = `rgb(${color})`;
    context.fillRect(0, 0, 50, 50);
    gl.clearColor(...color.map((part) => part / 255), 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    requestAnimationFrame(draw);
})();
</script>"#;

#[derive(Default)]
struct Window {
    has_loaded: Cell<bool>,
    pictures: Cell<usize>,
}

impl WebViewDelegate for Window {
    fn notify_load_status_changed(&self, _: WebView, status: LoadStatus) {
        self.has_loaded.set(status == LoadStatus::Complete);
    }

    fn notify_new_frame_ready(&self, view: WebView) {
        self.pictures.set(self.pictures.get() + 1);
        view.paint();
    }
}

fn context() -> Rc<SoftwareRenderingContext> {
    let size = PhysicalSize::new(400, 300);
    Rc::new(SoftwareRenderingContext::new(size).unwrap())
}

fn wait_until(servo: &Servo, what: &str, mut is_done: impl FnMut() -> bool) {
    let deadline = Instant::now() + TIMEOUT;
    while !is_done() {
        assert!(Instant::now() < deadline, "timed out: {what}");
        servo.spin_event_loop();
        thread::sleep(Duration::from_millis(1));
    }
}

fn ask(servo: &Servo, view: &WebView, script: &str) -> JSValue {
    let answer = Rc::new(RefCell::new(None));
    let place = answer.clone();
    view.evaluate_javascript(script, move |value| *place.borrow_mut() = Some(value));
    wait_until(servo, script, || answer.borrow().is_some());
    answer.take().unwrap().unwrap()
}

/// The colours in the middle of the five squares.
fn colors(context: &SoftwareRenderingContext) -> Option<Vec<[u8; 3]>> {
    context.make_current().ok()?;
    let size = context.size2d().to_i32();
    let image = context.read_to_image(DeviceIntRect::from_size(size))?;
    let squares = (0..5).map(|square| {
        let pixel = image.get_pixel(square * 50 + 25, 25);
        [pixel[0], pixel[1], pixel[2]]
    });
    Some(squares.collect())
}

fn wait_for_colors(
    servo: &Servo,
    view: &WebView,
    context: &SoftwareRenderingContext,
    what: &str,
    expected: [[u8; 3]; 5],
) {
    let deadline = Instant::now() + TIMEOUT;
    loop {
        servo.spin_event_loop();
        view.paint();
        let found = colors(context);
        let is_right = found.as_ref().is_some_and(|found| {
            let parts = found.iter().flatten().zip(expected.iter().flatten());
            parts.into_iter().all(|(a, b)| a.abs_diff(*b) < 4)
        });
        if is_right {
            return;
        }
        assert!(Instant::now() < deadline, "{what}: {found:?}");
        thread::sleep(Duration::from_millis(5));
    }
}

#[test]
fn pages_go_on_in_another_window() {
    let preferences = Preferences {
        dom_webgl2_enabled: true,
        ..Preferences::default()
    };
    let servo = ServoBuilder::default().preferences(preferences).build();
    let (first, second) = (context(), context());
    let (window, other_window) = (Rc::new(Window::default()), Rc::new(Window::default()));
    let encoded: String = url::form_urlencoded::byte_serialize(PAGE.as_bytes()).collect();
    let page = format!("data:text/html,{}", encoded.replace('+', "%20"));
    let open = |context: &Rc<SoftwareRenderingContext>, window: &Rc<Window>, page: &str| {
        WebViewBuilder::new(&servo, context.clone())
            .delegate(window.clone())
            .url(Url::parse(page).unwrap())
            .build()
    };
    let view = open(&first, &window, &page);
    let neighbour = open(&first, &window, "data:text/html,<body style='background:red'>");
    neighbour.hide();
    view.show();
    wait_until(&servo, "loading", || window.has_loaded.get());
    let (green, blue, pink) = ([0, 200, 0], [0, 0, 200], [200, 0, 200]);
    let orange = [200, 100, 0];
    let expected = [green, orange, orange, blue, pink];
    wait_for_colors(&servo, &view, &first, "at first", expected);
    ask(&servo, &view, "field.value = 'typed'; 1");
    let made = ask(&servo, &view, "made");

    // Everything is there without the page doing anything, and it goes on.
    let move_to = |context: &Rc<SoftwareRenderingContext>, window: &Rc<Window>| {
        // Without hiding it, which would slow down its timers.
        view.move_to(context.clone(), window.clone());
    };
    move_to(&second, &other_window);
    wait_for_colors(&servo, &view, &second, "moved", expected);
    assert_eq!(ask(&servo, &view, "made"), made);
    assert_eq!(ask(&servo, &view, "field.value"), JSValue::String("typed".into()));
    assert_eq!(ask(&servo, &view, "sizes"), JSValue::Number(0.0));
    let before = ask(&servo, &view, "frames_drawn");
    wait_until(&servo, "new pictures", || other_window.pictures.get() > 5);
    assert_ne!(ask(&servo, &view, "frames_drawn"), before);
    // The page that has stayed is where it was.
    neighbour.show();
    wait_for_colors(&servo, &neighbour, &first, "the neighbour", [[255, 0, 0]; 5]);

    // There and back, with something new each time.
    for round in 1..=4_u8 {
        let color = [round * 40, 0, 100];
        let script = format!("color = {color:?}; picture.src = paint(color); 1");
        let (context, window) = match round % 2 {
            1 => (&first, &window),
            _ => (&second, &other_window),
        };
        ask(&servo, &view, &script);
        neighbour.hide();
        move_to(context, window);
        let expected = [color, color, color, blue, pink];
        wait_for_colors(&servo, &view, context, "there and back", expected);
    }

    // The window that it started in closes. New pictures and letters need keys from there.
    drop(neighbour);
    servo.forget_rendering_context(first.clone());
    drop(first);
    let color = [10, 180, 180];
    let script = format!(
        "color = {color:?}; picture.src = paint(color); text.style.font = '90px/50px serif'; 1"
    );
    ask(&servo, &view, &script);
    let expected = [color, color, color, blue, pink];
    wait_for_colors(&servo, &view, &second, "after the first window", expected);
    // Also a page that starts now.
    let late = open(&second, &other_window, "data:text/html,<body style='background:lime'>");
    view.hide();
    late.show();
    wait_for_colors(&servo, &late, &second, "a new page", [[0, 255, 0]; 5]);
}
