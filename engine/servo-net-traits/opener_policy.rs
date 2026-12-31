/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Sanderling: `Cross-Origin-Opener-Policy`, with which a page keeps away from the windows that have
//! opened it and those that it opens.
//!
//! Such a page gets a process that it shares with none of them. When its answer comes, a process has
//! been waiting for it already, which may have other pages of the same site. Then the page goes on in
//! a new one, and the network code hands the answer over ([`expect`], [`take_place`]), so that the
//! server is asked only once.

use std::any::Any;
use std::collections::HashMap;
use std::fmt;
use std::sync::{Arc, LazyLock};

use crossbeam_channel::Sender;
use http::HeaderMap;
use parking_lot::Mutex;
use servo_base::id::PipelineId;
use servo_url::{ImmutableOrigin, ServoUrl};
use tokio::sync::oneshot;

use crate::FetchTaskTarget;
use crate::policy_container::EmbedderPolicyValue;
use crate::request::RequestId;
use crate::structured_token::token_in_header;

/// <https://html.spec.whatwg.org/multipage/#cross-origin-opener-policy-value>
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum OpenerPolicy {
    #[default]
    UnsafeNone,
    SameOriginAllowPopups,
    SameOrigin,
    /// `same-origin`, on a page with a `Cross-Origin-Embedder-Policy`.
    SameOriginPlusCoep,
    NoopenerAllowPopups,
}

impl OpenerPolicy {
    /// <https://html.spec.whatwg.org/multipage/#obtain-coop>
    ///
    /// Reports are not sent, and `Cross-Origin-Opener-Policy-Report-Only` is ignored.
    pub fn from_response(
        url: &ServoUrl,
        headers: &HeaderMap,
        embedder: EmbedderPolicyValue,
    ) -> Self {
        if !url.is_potentially_trustworthy() {
            return Self::UnsafeNone;
        }
        match token_in_header(headers, "cross-origin-opener-policy") {
            Some("same-origin") if embedder.is_compatible_with_isolation() => {
                Self::SameOriginPlusCoep
            },
            Some("same-origin") => Self::SameOrigin,
            Some("same-origin-allow-popups") => Self::SameOriginAllowPopups,
            Some("noopener-allow-popups") => Self::NoopenerAllowPopups,
            _ => Self::UnsafeNone,
        }
    }
}

/// The page that a tab shows, when the answer for another one comes.
#[derive(Clone, Debug)]
pub struct Before {
    pub origin: ImmutableOrigin,
    pub opener: OpenerPolicy,
    /// Whether it is the empty page of a window that a script has just opened.
    pub is_initial_blank: bool,
}

/// <https://html.spec.whatwg.org/multipage/#check-browsing-context-group-switch-coop-value>
///
/// Nothing `before` counts as a page without a policy.
pub fn needs_new_group(
    before: Option<&Before>,
    origin: &ImmutableOrigin,
    opener: OpenerPolicy,
) -> bool {
    use OpenerPolicy::*;
    let policy_before = before.map(|before| before.opener).unwrap_or_default();
    if opener == NoopenerAllowPopups {
        return true;
    }
    // <https://html.spec.whatwg.org/multipage/#matching-coop>
    let is_match = match (policy_before, opener) {
        (UnsafeNone, UnsafeNone) => true,
        (UnsafeNone, _) | (_, UnsafeNone) => false,
        _ => {
            policy_before == opener &&
                before.is_some_and(|before| before.origin == *origin)
        },
    };
    let is_allowed_popup = before.is_some_and(|before| before.is_initial_blank) &&
        matches!(policy_before, SameOriginAllowPopups | NoopenerAllowPopups) &&
        opener == UnsafeNone;
    !is_match && !is_allowed_popup
}

/// An answer has come for a page that needs a group of its own.
#[derive(Debug)]
pub struct Question {
    pub page: PipelineId,
    /// Where the page is.
    pub url: ServoUrl,
    /// Whether that address was asked with `GET`, without a body.
    pub is_plain: bool,
    /// Dropped without an answer if nobody wants the page any longer.
    pub answer: oneshot::Sender<Decision>,
}

pub enum Decision {
    /// The page's process is only for this page and its group.
    Stay,
    /// This page goes on in its place.
    Move(NewPlace),
}

/// The page that takes over an answer.
pub struct NewPlace {
    pub page: PipelineId,
    pub request: RequestId,
    pub target: Box<dyn FetchTaskTarget + Send>,
    /// Ends the request when that page is closed. Only the network code knows what it is.
    pub cancellation: Arc<dyn Any + Send + Sync>,
}

impl fmt::Debug for Decision {
    fn fmt(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        match self {
            Self::Stay => formatter.write_str("Stay"),
            Self::Move(place) => write!(formatter, "Move({})", place.page),
        }
    }
}

/// The constellation, which decides.
static ASKED: Mutex<Option<Sender<Question>>> = Mutex::new(None);

/// The pages that are to take over an answer, and where that waits.
static EXPECTED: LazyLock<Mutex<HashMap<PipelineId, oneshot::Sender<Decision>>>> =
    LazyLock::new(Default::default);

/// Has the questions sent there.
pub fn answer_with(asked: Sender<Question>) {
    *ASKED.lock() = Some(asked);
}

/// Returns false if nobody answers.
pub fn ask(question: Question) -> bool {
    (ASKED.lock().as_ref()).is_some_and(|asked| asked.send(question).is_ok())
}

/// The answer is for this new page. Call this before the page can load.
pub fn expect(page: PipelineId, answer: oneshot::Sender<Decision>) {
    EXPECTED.lock().insert(page, answer);
}

/// Whether an answer waits for this page.
pub fn is_expected(page: PipelineId) -> bool {
    EXPECTED.lock().contains_key(&page)
}

/// Hands the answer that waits for a page over to it. Returns false if it does not wait any longer.
pub fn take_place(place: NewPlace) -> bool {
    let answer = EXPECTED.lock().remove(&place.page);
    answer.is_some_and(|answer| answer.send(Decision::Move(place)).is_ok())
}

/// Call this when the page is gone.
pub fn forget(page: PipelineId) {
    EXPECTED.lock().remove(&page);
}
