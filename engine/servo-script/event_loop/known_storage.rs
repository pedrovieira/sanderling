/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Sanderling: what pages have read from `localStorage` and `sessionStorage`. The browser process
//! has it, and a page waits for each answer. Many read the same things again and again, so what is
//! known stays for the rest of the task, as with cookies (`known_cookies`). A page can't see that
//! it was kept: what it writes itself is kept as well, and the changes of others reach it with an
//! event, which is another task.

use std::cell::RefCell;
use std::time::{Duration, Instant};

use rustc_hash::FxHashMap;
use servo_base::id::WebViewId;
use servo_url::ImmutableOrigin;
use storage_traits::webstorage_thread::WebStorageType;

/// Sanderling: safety TTL fallback in case a storage mutation did not emit `DispatchStorageEvent`
/// (e.g. out-of-band clear); local writes update in place and cross-tab/process mutations
/// invalidate immediately on `DispatchStorageEvent`.
const LONGEST: Duration = Duration::from_millis(1000);

/// What a page may read: its own storage, and which one of the two.
#[derive(Clone, PartialEq)]
pub(crate) struct Area {
    pub(crate) storage_type: WebStorageType,
    pub(crate) webview_id: WebViewId,
    pub(crate) origin: ImmutableOrigin,
}

struct Known {
    area: Area,
    since: Instant,
    /// Without a value: there is no such item.
    items: FxHashMap<String, Option<String>>,
    /// The names of all items in the order of the browser process, which sorts them.
    names: Option<Vec<String>>,
}

thread_local! {
    static KNOWN: RefCell<Vec<Known>> = const { RefCell::new(Vec::new()) };
}

fn with<R>(area: &Area, get: impl FnOnce(&Known) -> Option<R>) -> Option<R> {
    KNOWN.with_borrow(|known| {
        known
            .iter()
            .find(|known| known.area == *area && known.since.elapsed() < LONGEST)
            .and_then(get)
    })
}

fn change(area: &Area, change: impl FnOnce(&mut Known)) {
    KNOWN.with_borrow_mut(|known| {
        known.retain(|known| known.since.elapsed() < LONGEST);
        let index = known
            .iter()
            .position(|known| known.area == *area)
            .unwrap_or_else(|| {
                known.push(Known {
                    area: area.clone(),
                    since: Instant::now(),
                    items: FxHashMap::default(),
                    names: None,
                });
                known.len() - 1
            });
        change(&mut known[index]);
    });
}

/// The item, if it is known whether there is one.
pub(crate) fn item(area: &Area, name: &str) -> Option<Option<String>> {
    with(area, |known| {
        if let Some(value) = known.items.get(name) {
            return Some(value.clone());
        }
        let names = known.names.as_ref()?;
        names
            .binary_search_by(|other| other.as_str().cmp(name))
            .is_err()
            .then_some(None)
    })
}

pub(crate) fn has(area: &Area, name: &str, value: &str) -> bool {
    with(area, |known| {
        Some(known.items.get(name)?.as_deref() == Some(value))
    })
    .unwrap_or(false)
}

pub(crate) fn names<R>(area: &Area, get: impl FnOnce(&[String]) -> R) -> Option<R> {
    with(area, |known| known.names.as_deref().map(get))
}

/// Sanderling: true when `area` is known in the cache to have zero items.
pub(crate) fn is_empty(area: &Area) -> bool {
    with(area, |known| {
        Some(known.names.as_deref().is_some_and(<[String]>::is_empty))
    })
    .unwrap_or(false)
}

pub(crate) fn keep_item(area: &Area, name: String, value: Option<String>) {
    change(area, |known| {
        known.items.insert(name, value);
    });
}

pub(crate) fn keep_names(area: &Area, names: Vec<String>) {
    change(area, |known| known.names = Some(names));
}

/// Call this when a script has written an item or, without a value, removed it.
pub(crate) fn note_change(area: &Area, name: String, value: Option<String>) {
    forget_others(area);
    change(area, |known| {
        if let Some(names) = &mut known.names {
            match (names.binary_search(&name), &value) {
                (Err(place), Some(_)) => names.insert(place, name.clone()),
                (Ok(place), None) => {
                    names.remove(place);
                },
                _ => {},
            }
        }
        known.items.insert(name, value);
    });
}

pub(crate) fn note_clear(area: &Area) {
    forget_others(area);
    change(area, |known| {
        known.items.clear();
        known.names = Some(Vec::new());
    });
}

/// The same storage can be known by the name of another tab, where a script of this task opened it.
fn forget_others(area: &Area) {
    KNOWN.with_borrow_mut(|known| known.retain(|known| known.area == *area));
}

pub(crate) fn forget() {
    KNOWN.with_borrow_mut(Vec::clear);
}
