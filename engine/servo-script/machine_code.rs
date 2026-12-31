/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Sanderling: hands the machine code of a site's or extension's scripts on to the next process
//! that has pages of it, by way of the browser (`code_store.rs` in the constellation).

use std::sync::{Mutex, Once};
use std::time::{Duration, Instant};

use js::{give_machine_code, take_machine_code_later};
use servo_base::generic_channel::{self, GenericSharedMemory};
use servo_base::id::{PipelineId, WebViewId};
use servo_config::opts;
use servo_constellation_traits::{ScriptToConstellationMessage, ScriptToConstellationSender};
use servo_url::ServoUrl;
use servo_url::origin::EXTENSION_SCHEME;

/// How much the browser takes.
// Sanderling: raised from 4 MiB to 16 MiB to match `code_store::MOST_FOR_A_SITE`.
const MOST: usize = 16 << 20;

/// Minimum interval before the background flusher sends another update if `store()` just ran.
const MIN_BACKGROUND_GAP: Duration = Duration::from_secs(1);

static LAST_STORED: Mutex<Option<Instant>> = Mutex::new(None);

/// To be called for each page before it loads. The first one asks the browser what there is, so that
/// the answer is there when the first script comes.
pub(crate) fn ask(
    browser: &ScriptToConstellationSender,
    webview: WebViewId,
    page: PipelineId,
    url: &ServoUrl,
) {
    static ASKED: Once = Once::new();
    // Sanderling: enable IPC machine-code caching for both web origins and sandboxed extension
    // processes (`chrome-extension://`).
    if !opts::get().multiprocess
        || !matches!(url.scheme(), "http" | "https" | EXTENSION_SCHEME)
    {
        return;
    }
    ASKED.call_once(|| {
        let Some((sender, receiver)) = generic_channel::channel::<Option<GenericSharedMemory>>()
        else {
            return;
        };
        let question = ScriptToConstellationMessage::GetMachineCode(sender);
        if browser.send((webview, page, question)).is_err() {
            return;
        }
        // SAFETY: the browser gives only what a process of the same program gave for this site or
        // extension, and nobody else has this copy.
        unsafe {
            take_machine_code_later(Box::new(move || {
                let code = receiver.recv().ok()??;
                Some(Box::new(Code(code)))
            }))
        };
        // Sanderling: flush compiled machine code shortly after initial load settles (~2.5s) and
        // periodically thereafter whenever new functions compile, so short sessions and quiet
        // long-lived extension processes persist code reliably without interfering with boot.
        let browser = browser.clone();
        let _ = std::thread::Builder::new()
            .name("MachineCodeStore".to_owned())
            .spawn(move || {
                let mut delays = [
                    Duration::from_millis(2500),
                    Duration::from_secs(6),
                    Duration::from_secs(15),
                ]
                .into_iter();
                loop {
                    let wait = delays.next().unwrap_or(Duration::from_secs(30));
                    std::thread::sleep(wait);
                    if !store_inner(&browser, webview, page, false) {
                        break;
                    }
                }
            });
    });
}

/// Gives what is new to the browser. The pages that ran the scripts have to be there still.
pub(crate) fn store(browser: &ScriptToConstellationSender, webview: WebViewId, page: PipelineId) {
    _ = store_inner(browser, webview, page, true);
}

fn store_inner(
    browser: &ScriptToConstellationSender,
    webview: WebViewId,
    page: PipelineId,
    force: bool,
) -> bool {
    if !opts::get().multiprocess {
        return false;
    }
    if !force
        && let Ok(last) = LAST_STORED.lock()
        && last.is_some_and(|at| at.elapsed() < MIN_BACKGROUND_GAP)
    {
        return true;
    }
    let Some(code) = give_machine_code(MOST) else {
        return true;
    };
    if let Ok(mut last) = LAST_STORED.lock() {
        *last = Some(Instant::now());
    }
    let code = GenericSharedMemory::from_vec(code);
    let message = ScriptToConstellationMessage::StoreMachineCode(code);
    browser.send((webview, page, message)).is_ok()
}

struct Code(GenericSharedMemory);

impl AsRef<[u8]> for Code {
    fn as_ref(&self) -> &[u8] {
        &self.0
    }
}
