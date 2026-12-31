/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use std::cell::RefCell;
use std::collections::hash_map::Entry;
use std::hash::Hasher;
use std::rc::Rc;

use rustc_hash::{FxHashMap, FxHasher};
use servo_arc::Arc as ServoArc;
use style::context::QuirksMode;
use style::shared_lock::SharedRwLock;
use style::stylesheets::{AllowImportRules, CssRule, Origin, StylesheetContents, UrlExtraData};

use crate::css::stylesheet_loader::ElementStylesheetLoader;
use crate::dom::element::Element;
use crate::dom::node::NodeTraits;

const UNIQUE_OWNED: usize = 2;

/// Sanderling: computes two orthogonal 64-bit hashes plus exact byte length for `text` without
/// allocating `String`s or interning into the global `Atom` table. The primary lane uses
/// `FxHasher` and the secondary lane uses a word-wise 64-bit FNV-1a mixer with Murmur3 `fmix64`
/// avalanche, giving ~128-bit collision resistance at memory-bandwidth speed.
fn hash_str_pair(text: &str) -> (u64, u64, usize) {
    let bytes = text.as_bytes();
    let mut primary = FxHasher::default();
    primary.write(bytes);

    const FNV_OFFSET: u64 = 0xcbf2_9ce4_8422_2325;
    const FNV_PRIME: u64 = 0x0100_0000_01b3;
    let mut secondary = FNV_OFFSET ^ (bytes.len() as u64);
    let mut chunks = bytes.chunks_exact(8);
    for chunk in &mut chunks {
        let word = u64::from_le_bytes(chunk.try_into().unwrap());
        secondary ^= word;
        secondary = secondary.wrapping_mul(FNV_PRIME).rotate_left(13);
    }
    for &byte in chunks.remainder() {
        secondary ^= u64::from(byte);
        secondary = secondary.wrapping_mul(FNV_PRIME);
    }
    secondary ^= secondary >> 33;
    secondary = secondary.wrapping_mul(0xff51_afd7_ed55_8ccd);
    secondary ^= secondary >> 33;
    secondary = secondary.wrapping_mul(0xc4ce_b9fe_1a85_ec53);
    secondary ^= secondary >> 33;

    (primary.finish(), secondary, bytes.len())
}

/// Sanderling: allocation-free lookup identity for [`StylesheetContentsCache`], replacing
/// `DefaultHasher` (SipHash), decimal `String` formatting, `Atom` table interning, and temporary
/// `Rc` allocations on every `<style>` cache probe.
#[derive(Clone, Copy, Eq, Hash, MallocSizeOf, PartialEq)]
struct StylesheetContentsCacheId {
    text_hash_primary: u64,
    text_hash_secondary: u64,
    text_len: usize,
    url_hash_primary: u64,
    url_hash_secondary: u64,
    url_len: usize,
    #[ignore_malloc_size_of = "defined in style crate"]
    quirks_mode: QuirksMode,
}

impl StylesheetContentsCacheId {
    fn new(stylesheet_text: &str, base_url: &str, quirks_mode: QuirksMode) -> Self {
        let (text_hash_primary, text_hash_secondary, text_len) = hash_str_pair(stylesheet_text);
        let (url_hash_primary, url_hash_secondary, url_len) = hash_str_pair(base_url);
        Self {
            text_hash_primary,
            text_hash_secondary,
            text_len,
            url_hash_primary,
            url_hash_secondary,
            url_len,
            quirks_mode,
        }
    }
}

/// Tracks how many [`style::stylesheets::Stylesheet`]s of style elements are sharing the same
/// [`StylesheetContents`] via [`Rc::strong_count`], while keeping cache lookups allocation-free.
#[derive(Clone, Eq, Hash, MallocSizeOf, PartialEq)]
pub(crate) struct StylesheetContentsCacheKey {
    #[conditional_malloc_size_of]
    id: Rc<StylesheetContentsCacheId>,
}

impl StylesheetContentsCacheKey {
    fn new(id: StylesheetContentsCacheId) -> Self {
        Self { id: Rc::new(id) }
    }

    pub(crate) fn is_uniquely_owned(&self) -> bool {
        // The cache itself already holds one reference.
        Rc::strong_count(&self.id) <= UNIQUE_OWNED
    }
}

thread_local! {
    static STYLESHEETCONTENTS_CACHE: RefCell<
        FxHashMap<
            StylesheetContentsCacheId,
            (StylesheetContentsCacheKey, ServoArc<StylesheetContents>),
        >,
    > = RefCell::default();
}

pub(crate) struct StylesheetContentsCache;

impl StylesheetContentsCache {
    fn contents_can_be_cached(contents: &StylesheetContents, shared_lock: &SharedRwLock) -> bool {
        let guard = shared_lock.read();
        let rules = contents.rules(&guard);
        // The copy-on-write can not be performed when the modification happens on the
        // imported stylesheet, because it containing cssom has no owner dom node.
        !(rules.is_empty() || rules.iter().any(|rule| matches!(rule, CssRule::Import(_))))
    }

    pub(crate) fn get_or_insert_with(
        stylesheet_text: &str,
        shared_lock: &SharedRwLock,
        url_data: UrlExtraData,
        quirks_mode: QuirksMode,
        element: &Element,
    ) -> (
        Option<StylesheetContentsCacheKey>,
        ServoArc<StylesheetContents>,
    ) {
        let cache_id =
            StylesheetContentsCacheId::new(stylesheet_text, url_data.as_str(), quirks_mode);
        STYLESHEETCONTENTS_CACHE.with_borrow_mut(|stylesheetcontents_cache| {
            match stylesheetcontents_cache.entry(cache_id) {
                Entry::Occupied(occupied_entry) => {
                    // Use a copy of the cache key from `Entry` to track the owner count of
                    // `StylesheetContents` without allocating a new `Rc`.
                    let (owner_key, contents) = occupied_entry.get();
                    (Some(owner_key.clone()), contents.clone())
                },
                Entry::Vacant(vacant_entry) => {
                    let contents = {
                        let _span = profile_traits::trace_span!("ParseStylesheet").entered();
                        StylesheetContents::from_str(
                            stylesheet_text,
                            url_data,
                            Origin::Author,
                            shared_lock,
                            Some(&ElementStylesheetLoader::new(element)),
                            Some(element.owner_window().css_error_reporter()),
                            quirks_mode,
                            AllowImportRules::Yes,
                            /* sanitized_output = */ None,
                        )
                    };
                    if Self::contents_can_be_cached(&contents, shared_lock) {
                        let cache_key = StylesheetContentsCacheKey::new(cache_id);
                        vacant_entry.insert((cache_key.clone(), contents.clone()));
                        (Some(cache_key), contents)
                    } else {
                        (None, contents)
                    }
                },
            }
        })
    }

    pub(crate) fn remove(cache_key: StylesheetContentsCacheKey) {
        STYLESHEETCONTENTS_CACHE.with_borrow_mut(|stylesheetcontents_cache| {
            stylesheetcontents_cache.remove(&*cache_key.id);
        });
    }
}
