/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Sanderling: what extensions may do with the clipboard of the system.
//!
//! The embedder knows the permissions of each extension. It is asked each time, because the user can
//! give and take some of them while the extension runs. All of this is in the browser's process.
//! Pages of extensions ask with [`crate::EmbedderMsg::GetClipboardAccess`].

use std::sync::{Arc, PoisonError, RwLock};

use serde::{Deserialize, Serialize};

/// What an extension may do with the clipboard at any time. Without these it has the rights of a web
/// page: it gets what the user pastes, and can write right after a click or a key.
#[derive(Clone, Copy, Debug, Default, Deserialize, PartialEq, Serialize)]
pub struct ClipboardAccess {
    pub can_read: bool,
    pub can_write: bool,
}

type Decide = Arc<dyn Fn(&str) -> ClipboardAccess + Send + Sync>;

static DECIDE: RwLock<Option<Decide>> = RwLock::new(None);

/// `decide` gets the id of an extension. It is called on several threads.
pub fn set_clipboard_access(decide: impl Fn(&str) -> ClipboardAccess + Send + Sync + 'static) {
    *DECIDE.write().unwrap_or_else(PoisonError::into_inner) = Some(Arc::new(decide));
}

/// What the extension with this id may do. Nothing, if the embedder has not said anything.
pub fn clipboard_access(extension: &str) -> ClipboardAccess {
    let decide = DECIDE
        .read()
        .unwrap_or_else(PoisonError::into_inner)
        .clone();
    decide.map_or_else(ClipboardAccess::default, |decide| decide(extension))
}
