/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Pages whose address leads to one that is for another app on the computer, such as when a
//! sign-in goes back to the app that has asked for it. The embedder is told, and the page that was
//! there stays. This is where all of these come by except links and scripts of a whole tab, which
//! the constellation stops earlier.

use std::sync::atomic::Ordering;

use http::StatusCode;
use net_traits::page_policies::{self, AppLinks};
use net_traits::request::{Origin, Request, RequestMode};
use net_traits::response::Response;
use net_traits::{NetworkError, ResourceFetchTiming};
use servo_base::id::WebViewId;
use servo_url::ImmutableOrigin;
use servo_url::outside::{OutsideLink, leads_outside};

use crate::embedder::NetToEmbedderMsg;
use crate::fetch::methods::{FetchContext, Target, redirect_of_page};
use crate::http_cache::is_early_page;

/// The link, if this is what a page got for its address. Policies may have refused it before.
pub(crate) fn find(request: &Request, response: &Response) -> Option<(WebViewId, OutsideLink)> {
    // Nobody has opened an early page yet.
    if request.mode != RequestMode::Navigate || is_early_page(request) {
        return None;
    }
    let url = request.current_url();
    let (url, from) = match redirect_of_page(request, response) {
        Some(to) => (to.clone(), url.origin()),
        None if response.get_network_error() == Some(&NetworkError::UnsupportedScheme) => {
            let from = match &request.origin {
                Origin::Origin(origin) => origin.clone(),
                Origin::Client => ImmutableOrigin::new_opaque(),
            };
            (url, from)
        }
        None => return None,
    };
    if !leads_outside(url.as_url()) {
        return None;
    }
    let page = request.pipeline_id?;
    let link = OutsideLink {
        url,
        from,
        is_in_frame: page_policies::is_in_frame(page),
        needs_press: page_policies::app_links(page) == AppLinks::AfterPress,
    };
    Some((request.target_webview_id?, link))
}

/// Tells the page that there is nothing to see, which leaves the one before it as it was, and
/// gives the link to the embedder.
pub(crate) fn leave(
    webview: WebViewId,
    link: OutsideLink,
    request: &Request,
    response: Response,
    target: Target<'_>,
    context: &FetchContext,
) -> Response {
    // The rest of a redirect is of no use.
    context.cancellation_listener.detach();
    context.cancellation_listener.cancel_detached();
    response.aborted.store(true, Ordering::Release);

    let mut empty = Response::new(
        request.current_url(),
        ResourceFetchTiming::new(request.timing_type()),
    );
    empty.status = StatusCode::NO_CONTENT.into();
    target.process_response(request, &empty);
    target.process_response_eof(request, &empty);

    let is_allowed =
        (request.pipeline_id).is_none_or(|page| page_policies::app_links(page) != AppLinks::Never);
    if is_allowed {
        context
            .state
            .embedder_proxy
            .send(NetToEmbedderMsg::OutsideLink(webview, link));
    }
    empty
}
