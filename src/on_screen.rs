//! Where the window is on the screen, for pages that ask.

use euclid::{Box2D, Point2D, Size2D};
use servo::{DevicePoint, ScreenGeometry, ScreenPoint};
use winit::dpi::PhysicalPosition;

use crate::window::Window;

/// Returns None if the system does not say which screen it is.
pub fn geometry(window: &Window) -> Option<ScreenGeometry> {
    let monitor = window
        .current_monitor()
        .or_else(|| window.primary_monitor())?;
    let size = monitor.size();
    let size = Size2D::new(size.width as i32, size.height as i32);
    // Wayland does not tell where windows are.
    let position = window.outer_position().unwrap_or_default();
    let outer = window.outer_size();
    Some(ScreenGeometry {
        size,
        available_size: available(window).unwrap_or(size),
        window_rect: Box2D::from_origin_and_size(
            Point2D::new(position.x, position.y),
            Size2D::new(outer.width as i32, outer.height as i32),
        ),
    })
}

/// The point on the screen for one on the window, in the pixels that pages count in.
pub fn point(window: &Window, on_window: DevicePoint) -> Option<ScreenPoint> {
    let corner = window.inner_position().ok()?;
    let scale = window.page_scale() as f32;
    Some(ScreenPoint::new(
        (corner.x as f32 + on_window.x) / scale,
        (corner.y as f32 + on_window.y) / scale,
    ))
}

/// Where the mouse is on the window, also while something is dragged from another program, when no
/// events say so. Returns None if the system does not tell.
#[cfg(windows)]
pub fn mouse(window: &Window) -> Option<DevicePoint> {
    use windows_sys::Win32::Foundation::POINT;
    use windows_sys::Win32::Graphics::Gdi::ScreenToClient;
    use windows_sys::Win32::UI::WindowsAndMessaging::GetCursorPos;
    use winit::raw_window_handle::{HasWindowHandle, RawWindowHandle};

    let RawWindowHandle::Win32(handle) = window.window_handle().ok()?.as_raw() else {
        return None;
    };
    let mut point = POINT { x: 0, y: 0 };
    // SAFETY: the window exists as long as `window`, and `point` is a place of the right type.
    let is_known = unsafe {
        GetCursorPos(&mut point) != 0 && ScreenToClient(handle.hwnd.get() as _, &mut point) != 0
    };
    is_known.then(|| DevicePoint::new(point.x as f32, point.y as f32))
}

#[cfg(target_os = "macos")]
pub fn mouse(window: &Window) -> Option<DevicePoint> {
    use objc2_app_kit::NSView;
    use winit::raw_window_handle::{HasWindowHandle, RawWindowHandle};

    let RawWindowHandle::AppKit(handle) = window.window_handle().ok()?.as_raw() else {
        return None;
    };
    // SAFETY: the view exists as long as `window`, which only gives its handle to the main thread.
    let view: &NSView = unsafe { handle.ns_view.cast().as_ref() };
    let system_window = view.window()?;
    // SAFETY: only reads where the mouse is, on the main thread.
    let point = unsafe { system_window.mouseLocationOutsideOfEventStream() };
    // The view counts from the top.
    let point = view.convertPoint_fromView(point, None);
    let scale = system_window.backingScaleFactor();
    Some(DevicePoint::new(
        (point.x * scale) as f32,
        (point.y * scale) as f32,
    ))
}

/// Only on X11. On Wayland no files can be dropped, and tabs cannot go to another window with the
/// mouse, which is all that this is for.
#[cfg(not(any(windows, target_os = "macos")))]
pub fn mouse(window: &Window) -> Option<DevicePoint> {
    let pointer = x11::pointer(x11::id(window)?)?;
    Some(DevicePoint::new(
        f32::from(pointer.win_x),
        f32::from(pointer.win_y),
    ))
}

#[cfg(not(any(windows, target_os = "macos")))]
mod x11 {
    use winit::raw_window_handle::{HasWindowHandle, RawWindowHandle};
    use x11rb::connection::Connection;
    use x11rb::protocol::xproto::{AtomEnum, ConnectionExt, QueryPointerReply};
    use x11rb::rust_connection::RustConnection;

    use crate::window::Window;

    fn with<T>(ask: impl FnOnce(&RustConnection) -> Option<T>) -> Option<T> {
        thread_local! {
            static CONNECTION: Option<RustConnection> =
                x11rb::connect(None).ok().map(|(connection, _)| connection);
        }
        CONNECTION.with(|connection| ask(connection.as_ref()?))
    }

    /// None on Wayland.
    pub fn id(window: &Window) -> Option<u32> {
        match window.window_handle().ok()?.as_raw() {
            RawWindowHandle::Xlib(handle) => Some(handle.window as u32),
            RawWindowHandle::Xcb(handle) => Some(handle.window.get()),
            _ => None,
        }
    }

    pub fn pointer(window: u32) -> Option<QueryPointerReply> {
        with(|connection| {
            let pointer = connection.query_pointer(window).ok()?.reply().ok()?;
            pointer.same_screen.then_some(pointer)
        })
    }

    /// The windows of programs, the lowest first. None if the desktop does not say.
    pub fn stack() -> Option<Vec<u32>> {
        with(|connection| {
            let name = b"_NET_CLIENT_LIST_STACKING";
            let atom = connection.intern_atom(true, name).ok()?.reply().ok()?.atom;
            let mut roots = connection.setup().roots.iter();
            roots.find_map(|screen| {
                let kind = AtomEnum::WINDOW;
                let list = connection.get_property(false, screen.root, atom, kind, 0, 4096);
                let list: Vec<_> = list.ok()?.reply().ok()?.value32()?.collect();
                (!list.is_empty()).then_some(list)
            })
        })
    }

    /// Whether the mouse is on a window that shows, whatever else is there.
    pub fn is_under_mouse(window: u32) -> Option<bool> {
        use x11rb::protocol::xproto::MapState;

        let pointer = pointer(window)?;
        with(|connection| {
            let state = connection.get_window_attributes(window).ok()?;
            let area = connection.get_geometry(window).ok()?.reply().ok()?;
            let is_shown = state.reply().ok()?.map_state == MapState::VIEWABLE;
            let is_inside = (0..i32::from(area.width)).contains(&i32::from(pointer.win_x))
                && (0..i32::from(area.height)).contains(&i32::from(pointer.win_y));
            Some(is_shown && is_inside)
        })
    }
}

/// Where the mouse is on the screen, in the pixels that the place of this window counts in, and
/// whether its left button is down. Returns None if the system does not tell.
#[cfg(windows)]
pub fn pointer(_: &Window) -> Option<(PhysicalPosition<i32>, bool)> {
    use windows_sys::Win32::Foundation::POINT;
    use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
        GetAsyncKeyState, VK_LBUTTON, VK_RBUTTON,
    };
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        GetCursorPos, GetSystemMetrics, SM_SWAPBUTTON,
    };

    let mut point = POINT { x: 0, y: 0 };
    // SAFETY: `point` is a place of the right type.
    if unsafe { GetCursorPos(&mut point) } == 0 {
        return None;
    }
    // SAFETY: these only read. The keys are the real buttons, which the user can have swapped.
    let is_down = unsafe {
        let is_swapped = GetSystemMetrics(SM_SWAPBUTTON) != 0;
        let button = if is_swapped { VK_RBUTTON } else { VK_LBUTTON };
        GetAsyncKeyState(button.into()) < 0
    };
    Some((PhysicalPosition::new(point.x, point.y), is_down))
}

/// Whether Escape is down, or has been since this was last asked. Unlike an event, it also says so
/// while another program or none has the keyboard. False if the system does not tell.
pub fn is_escape_pressed() -> bool {
    #[cfg(windows)]
    {
        use windows_sys::Win32::UI::Input::KeyboardAndMouse::{GetAsyncKeyState, VK_ESCAPE};

        // SAFETY: only reads the state of a key.
        unsafe { GetAsyncKeyState(VK_ESCAPE.into()) != 0 }
    }
    #[cfg(not(windows))]
    false
}

#[cfg(target_os = "macos")]
pub fn pointer(window: &Window) -> Option<(PhysicalPosition<i32>, bool)> {
    use objc2_app_kit::NSEvent;

    let on_window = mouse(window)?;
    let corner = window.inner_position().ok()?;
    let position = PhysicalPosition::new(
        corner.x + on_window.x.round() as i32,
        corner.y + on_window.y.round() as i32,
    );
    // SAFETY: only reads which buttons are down.
    let is_down = unsafe { NSEvent::pressedMouseButtons() } & 1 != 0;
    Some((position, is_down))
}

/// Only on X11. Wayland tells no program where its windows are.
#[cfg(not(any(windows, target_os = "macos")))]
pub fn pointer(window: &Window) -> Option<(PhysicalPosition<i32>, bool)> {
    use x11rb::protocol::xproto::KeyButMask;

    let pointer = x11::pointer(x11::id(window)?)?;
    let position = PhysicalPosition::new(pointer.root_x.into(), pointer.root_y.into());
    Some((position, pointer.mask.contains(KeyButMask::BUTTON1)))
}

/// Whether no other window is between this one and the mouse, apart from `held`, which the mouse
/// takes along.
#[cfg(windows)]
pub fn is_uppermost(window: &Window, held: &Window) -> bool {
    use windows_sys::Win32::Foundation::{POINT, RECT};
    use windows_sys::Win32::Graphics::Dwm::{DWMWA_CLOAKED, DwmGetWindowAttribute};
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        GW_HWNDNEXT, GWL_EXSTYLE, GetCursorPos, GetTopWindow, GetWindow, GetWindowLongW,
        GetWindowRect, IsWindowVisible, WS_EX_TRANSPARENT,
    };
    use winit::raw_window_handle::{HasWindowHandle, RawWindowHandle};

    let handle = |window: &Window| match window.window_handle().ok()?.as_raw() {
        RawWindowHandle::Win32(handle) => Some(handle.hwnd.get()),
        _ => None,
    };
    let (Some(window), Some(held)) = (handle(window), handle(held)) else {
        return false;
    };
    let mut point = POINT { x: 0, y: 0 };
    // SAFETY: all of these only read, and the places are of the right types and sizes. Windows can
    // close meanwhile, which the functions notice.
    unsafe {
        if GetCursorPos(&mut point) == 0 {
            return false;
        }
        let mut next = GetTopWindow(std::ptr::null_mut());
        while !next.is_null() {
            let other = next;
            next = GetWindow(other, GW_HWNDNEXT);
            if other as isize == held || IsWindowVisible(other) == 0 {
                continue;
            }
            // Clicks go through these.
            if GetWindowLongW(other, GWL_EXSTYLE) as u32 & WS_EX_TRANSPARENT != 0 {
                continue;
            }
            // Windows keeps some that nobody sees, such as those of other desktops.
            let mut cloaked = 0_u32;
            let size = size_of::<u32>() as u32;
            let place = (&raw mut cloaked).cast();
            DwmGetWindowAttribute(other, DWMWA_CLOAKED as u32, place, size);
            let mut area: RECT = std::mem::zeroed();
            if cloaked != 0 || GetWindowRect(other, &mut area) == 0 {
                continue;
            }
            let is_there = (area.left..area.right).contains(&point.x)
                && (area.top..area.bottom).contains(&point.y);
            if is_there {
                return other as isize == window;
            }
        }
    }
    false
}

#[cfg(target_os = "macos")]
pub fn is_uppermost(window: &Window, held: &Window) -> bool {
    use objc2::rc::Retained;
    use objc2_app_kit::{NSEvent, NSView, NSWindow};
    use objc2_foundation::MainThreadMarker;
    use winit::raw_window_handle::{HasWindowHandle, RawWindowHandle};

    let system_window = |window: &Window| -> Option<Retained<NSWindow>> {
        let RawWindowHandle::AppKit(handle) = window.window_handle().ok()?.as_raw() else {
            return None;
        };
        // SAFETY: the view exists as long as `window`, which only gives its handle to the main
        // thread.
        let view: &NSView = unsafe { handle.ns_view.cast().as_ref() };
        view.window()
    };
    let (Some(window), Some(held), Some(main)) =
        (system_window(window), system_window(held), MainThreadMarker::new())
    else {
        return false;
    };
    // SAFETY: these only read, on the main thread.
    unsafe {
        let point = NSEvent::mouseLocation();
        let below = held.windowNumber();
        let found = NSWindow::windowNumberAtPoint_belowWindowWithWindowNumber(point, below, main);
        found == window.windowNumber()
    }
}

#[cfg(not(any(windows, target_os = "macos")))]
pub fn is_uppermost(window: &Window, held: &Window) -> bool {
    let (Some(window), Some(held)) = (x11::id(window), x11::id(held)) else {
        return false;
    };
    let Some(stack) = x11::stack() else {
        return true;
    };
    let mut others = stack.into_iter().rev().filter(|other| *other != held);
    others.find(|other| x11::is_under_mouse(*other) == Some(true)) == Some(window)
}

/// Whether the mouse is above the window although Windows has just said that it left, which happens
/// when something else was in between for a moment. The next move makes it watch the mouse again.
#[cfg(windows)]
pub fn is_mouse_above(window: &Window) -> bool {
    use windows_sys::Win32::Foundation::POINT;
    use windows_sys::Win32::Graphics::Gdi::ScreenToClient;
    use windows_sys::Win32::UI::WindowsAndMessaging::{GetClientRect, GetCursorPos, WindowFromPoint};
    use winit::raw_window_handle::{HasWindowHandle, RawWindowHandle};

    let Ok(handle) = window.window_handle() else {
        return false;
    };
    let RawWindowHandle::Win32(handle) = handle.as_raw() else {
        return false;
    };
    let window = handle.hwnd.get() as _;
    let mut point = POINT { x: 0, y: 0 };
    // SAFETY: RECT is plain numbers, for which zero is fine.
    let mut area = unsafe { std::mem::zeroed() };
    // SAFETY: the window exists as long as `handle`, and the others are places of the right type.
    let is_in_window = unsafe {
        GetCursorPos(&mut point) != 0
            && WindowFromPoint(point) == window
            && ScreenToClient(window, &mut point) != 0
            && GetClientRect(window, &mut area) != 0
    };
    is_in_window && (0..area.right).contains(&point.x) && (0..area.bottom).contains(&point.y)
}

/// Only Windows says wrongly that the mouse has left.
#[cfg(not(windows))]
pub fn is_mouse_above(_: &Window) -> bool {
    false
}

/// The size of the screen without the taskbar.
#[cfg(windows)]
fn available(window: &Window) -> Option<Size2D<i32, servo::DevicePixel>> {
    use windows_sys::Win32::Graphics::Gdi::{
        GetMonitorInfoW, MONITOR_DEFAULTTONEAREST, MONITORINFO, MonitorFromWindow,
    };
    use winit::raw_window_handle::{HasWindowHandle, RawWindowHandle};

    let RawWindowHandle::Win32(handle) = window.window_handle().ok()?.as_raw() else {
        return None;
    };
    // SAFETY: MONITORINFO is plain numbers, for which zero is fine.
    let mut info: MONITORINFO = unsafe { std::mem::zeroed() };
    info.cbSize = size_of::<MONITORINFO>() as u32;
    // SAFETY: the window exists as long as `window`, and `info` has the size it says.
    let is_known = unsafe {
        let monitor = MonitorFromWindow(handle.hwnd.get() as _, MONITOR_DEFAULTTONEAREST);
        GetMonitorInfoW(monitor, &mut info)
    };
    let area = info.rcWork;
    (is_known != 0).then(|| Size2D::new(area.right - area.left, area.bottom - area.top))
}

/// The size of the screen without the menu bar and the Dock.
#[cfg(target_os = "macos")]
fn available(window: &Window) -> Option<Size2D<i32, servo::DevicePixel>> {
    use objc2_app_kit::NSView;
    use winit::raw_window_handle::{HasWindowHandle, RawWindowHandle};

    let RawWindowHandle::AppKit(handle) = window.window_handle().ok()?.as_raw() else {
        return None;
    };
    // SAFETY: the view exists as long as `window`, which only gives its handle to the main thread.
    let view: &NSView = unsafe { handle.ns_view.cast().as_ref() };
    let screen = view.window()?.screen()?;
    let (size, scale) = (screen.visibleFrame().size, screen.backingScaleFactor());
    Some(Size2D::new(
        (size.width * scale) as i32,
        (size.height * scale) as i32,
    ))
}

#[cfg(not(any(windows, target_os = "macos")))]
fn available(_: &Window) -> Option<Size2D<i32, servo::DevicePixel>> {
    None
}
