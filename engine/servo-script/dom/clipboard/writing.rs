/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Sanderling: `navigator.clipboard.write()`, which Servo lacks. Pages give promises for what they
//! write, because they may only call it right after a click, and a picture is often not there yet.

use std::cell::{Cell, RefCell};
use std::rc::Rc;
use std::thread;
use std::time::Instant;

use embedder_traits::{ClipboardContents, ClipboardPicture, ClipboardWriteResult, EmbedderMsg};
use js::context::JSContext;
use js::realm::CurrentRealm;
use js::rust::HandleValue as SafeHandleValue;
use servo_base::generic_channel::GenericSharedMemory;

use super::clean_html::clean_html;
use super::clipboard::Clipboard;
use super::clipboarditem::ClipboardItem;
use crate::dom::bindings::conversions::{
    ConversionResult, FromJSValConvertible, StringificationBehavior,
};
use crate::dom::bindings::error::Error;
use crate::dom::bindings::reflector::DomGlobal;
use crate::dom::bindings::root::{Dom, DomRoot};
use crate::dom::bindings::str::DOMString;
use crate::dom::blob::Blob;
use crate::dom::promise::{RootedPromise, TracedPromise};
use crate::dom::promisenativehandler::{Callback, PromiseNativeHandler};
use crate::routed_promise::{RoutedPromiseListener, callback_promise};

#[derive(Clone, Copy, JSTraceable, MallocSizeOf)]
enum Kind {
    Text,
    Html,
    Picture,
}

/// A write whose parts have not all arrived.
#[derive(JSTraceable, MallocSizeOf)]
#[cfg_attr(crown, crown::unrooted_must_root_lint::must_root)]
struct Write {
    clipboard: Dom<Clipboard>,
    promise: TracedPromise,
    begun: Instant,
    missing: Cell<usize>,
    text: RefCell<Option<String>>,
    html: RefCell<Option<String>>,
    /// A PNG file, as far as the page says.
    picture: RefCell<Option<Vec<u8>>>,
}

/// Waits for one part of a write.
#[derive(JSTraceable, MallocSizeOf)]
#[cfg_attr(crown, crown::unrooted_must_root_lint::must_root)]
struct PartArrived {
    #[conditional_malloc_size_of]
    write: Rc<Write>,
    kind: Kind,
}

#[derive(JSTraceable, MallocSizeOf)]
#[cfg_attr(crown, crown::unrooted_must_root_lint::must_root)]
struct PartFailed {
    #[conditional_malloc_size_of]
    write: Rc<Write>,
}

/// Writes `items`, and tells `promise` what came of it. The page may write to the clipboard now.
#[cfg_attr(crown, expect(crown::unrooted_must_root))]
pub(super) fn write(
    cx: &mut CurrentRealm,
    clipboard: &Clipboard,
    items: &[DomRoot<ClipboardItem>],
    promise: &RootedPromise,
) {
    let item = match items {
        [] => return promise.resolve_native(cx, &()),
        [item] => item,
        _ => {
            let message = "Only one ClipboardItem can be written at a time.";
            return promise.reject_error(cx, Error::NotAllowed(Some(message.into())));
        },
    };
    let mut parts = Vec::new();
    for representation in item.representations().iter() {
        // Other programs do not know these, so the page always gives something else, too.
        if representation.is_custom {
            continue;
        }
        let kind = match (
            &*representation.mime_type.type_,
            &*representation.mime_type.subtype,
        ) {
            ("text", "plain") => Kind::Text,
            ("text", "html") => Kind::Html,
            ("image", "png") => Kind::Picture,
            _ => {
                let message = format!("{} cannot be written.", representation.mime_type);
                return promise.reject_error(cx, Error::NotAllowed(Some(message)));
            },
        };
        parts.push((kind, representation.data.root(cx)));
    }
    if parts.is_empty() {
        let message = "There is nothing that other programs know.";
        return promise.reject_error(cx, Error::NotAllowed(Some(message.into())));
    }

    let global = clipboard.global();
    let window = global.as_window();
    // From now on it does not matter when the user has clicked.
    window.send_to_embedder(EmbedderMsg::BeginClipboardWrite(window.webview_id()));
    let write = Rc::new(Write {
        clipboard: Dom::from_ref(clipboard),
        promise: promise.to_traced(),
        begun: Instant::now(),
        missing: Cell::new(parts.len()),
        text: Default::default(),
        html: Default::default(),
        picture: Default::default(),
    });
    for (kind, data) in parts {
        let handler = PromiseNativeHandler::new(
            cx,
            &global,
            Some(Box::new(PartArrived {
                write: write.clone(),
                kind,
            })),
            Some(Box::new(PartFailed {
                write: write.clone(),
            })),
        );
        data.append_native_handler(cx, &handler);
    }
}

impl Callback for PartArrived {
    fn callback(&self, cx: &mut CurrentRealm, value: SafeHandleValue) {
        let write = &self.write;
        let Some(bytes) = bytes(cx, value) else {
            let message = "This is neither a text nor a readable Blob.";
            return (write.promise).reject_error(cx, Error::NotAllowed(Some(message.into())));
        };
        match self.kind {
            Kind::Text => *write.text.borrow_mut() = Some(into_text(bytes)),
            Kind::Html => {
                let html = into_text(bytes);
                // Parsing makes more of it, but never this much less.
                if html.len() > ClipboardContents::MOST_TEXT {
                    return write.fail(cx, "This is too much.");
                }
                let global = write.clipboard.global();
                let html = clean_html(cx, global.as_window(), html);
                *write.html.borrow_mut() = Some(html);
            },
            Kind::Picture => *write.picture.borrow_mut() = Some(bytes),
        }
        write.missing.set(write.missing.get() - 1);
        if write.missing.get() == 0 {
            write.finish(cx);
        }
    }
}

impl Callback for PartFailed {
    fn callback(&self, cx: &mut CurrentRealm, _: SafeHandleValue) {
        self.write
            .fail(cx, "What was to be written did not arrive.");
    }
}

impl Write {
    /// Does nothing if the promise has an answer already.
    fn fail(&self, cx: &mut CurrentRealm, message: &str) {
        let error = Error::NotAllowed(Some(message.into()));
        self.promise.reject_error(cx, error);
    }

    fn finish(&self, cx: &mut CurrentRealm) {
        // By now the user has forgotten the click, and may have copied something else.
        if self.begun.elapsed() > ClipboardContents::TIME {
            return self.fail(cx, "This took too long.");
        }
        let mut contents = ClipboardContents {
            text: self.text.take(),
            html: self.html.take(),
            picture: None,
        };
        // The systems take either a picture or the others from us. A page that has both means the
        // picture, unless there is HTML, which says more.
        let picture = (self.picture.take()).filter(|_| contents.html.is_none());
        if picture.is_some() {
            contents.text = None;
        } else if !contents.is_fine() {
            return self.fail(cx, "This is too much.");
        }

        let global = self.clipboard.global();
        let window = global.as_window();
        let webview = window.webview_id();
        let embedder = global.script_to_embedder_chan().clone();
        let result = callback_promise(
            &self.promise.root(cx),
            &*self.clipboard,
            global.task_manager().clipboard_task_source(),
        );
        let send = move || {
            if let Some(file) = picture {
                let Some((width, height, pixels)) =
                    pixels::decode_png(&file, ClipboardContents::MOST_PIXELS)
                else {
                    let _ = result.send(ClipboardWriteResult::BadPicture);
                    return;
                };
                contents.picture = Some(ClipboardPicture {
                    width,
                    height,
                    pixels: GenericSharedMemory::from_vec(pixels),
                });
            }
            let _ = embedder.send(EmbedderMsg::SetClipboard(webview, contents, result));
        };
        // A picture of the whole screen takes a moment.
        let _ = thread::Builder::new().name("Clipboard".into()).spawn(send);
    }
}

impl RoutedPromiseListener<crate::DomTypeHolder, ClipboardWriteResult> for Clipboard {
    fn handle_response(
        &self,
        cx: &mut JSContext,
        response: ClipboardWriteResult,
        promise: &RootedPromise,
    ) {
        match response {
            ClipboardWriteResult::Written => promise.resolve_native(cx, &()),
            ClipboardWriteResult::BadPicture => {
                let message = "This is no PNG file, or its picture is too large.";
                promise.reject_error(cx, Error::Data(Some(message.into())));
            },
            ClipboardWriteResult::Failed => {
                let message = "The system did not take it.";
                promise.reject_error(cx, Error::NotAllowed(Some(message.into())));
            },
        }
    }
}

/// What the page has given for one type. None if it is neither a text nor a Blob.
fn bytes(cx: &mut CurrentRealm, value: SafeHandleValue) -> Option<Vec<u8>> {
    if value.get().is_string() {
        return match DOMString::from_jsval(cx, value, StringificationBehavior::Default) {
            Ok(ConversionResult::Success(text)) => Some(Vec::from(text)),
            _ => None,
        };
    }
    let blob = DomRoot::<Blob>::from_jsval(cx, value, ()).ok()?;
    blob.get_success_value()?.get_bytes().ok()
}

fn into_text(bytes: Vec<u8>) -> String {
    String::from_utf8(bytes)
        .unwrap_or_else(|error| String::from_utf8_lossy(error.as_bytes()).into_owned())
}
