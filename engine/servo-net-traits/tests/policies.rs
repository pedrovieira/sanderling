/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use http::{HeaderMap, HeaderName, HeaderValue};
use net_traits::opener_policy::{Before, OpenerPolicy, needs_new_group};
use net_traits::policy_container::{EmbedderPolicy, EmbedderPolicyValue};
use servo_url::ServoUrl;

fn embedder_policy(url: &str, values: &[&str]) -> EmbedderPolicyValue {
    let mut headers = HeaderMap::new();
    for value in values {
        headers.append(
            HeaderName::from_static("cross-origin-embedder-policy"),
            HeaderValue::from_str(value).unwrap(),
        );
    }
    EmbedderPolicy::from_response(&ServoUrl::parse(url).unwrap(), &headers).value
}

#[test]
fn embedder_policies() {
    use EmbedderPolicyValue::{Credentialless, RequireCorp, UnsafeNone};
    let of = |value: &str| embedder_policy("https://a.com/", &[value]);

    assert_eq!(of("require-corp"), RequireCorp);
    assert_eq!(of(" require-corp "), RequireCorp);
    assert_eq!(of("credentialless"), Credentialless);
    assert_eq!(of("require-corp; report-to=\"a;b\\\"\""), RequireCorp);
    assert_eq!(of("require-corp;a;b=1.5;c=?1;d=x;e=:YQ==:;f=-3"), RequireCorp);
    for wrong in [
        "",
        "unsafe-none",
        "Require-Corp",
        "\"require-corp\"",
        "require-corp, require-corp",
        "require-corp require-corp",
        "require-corp ;",
        "require-corp;",
        "require-corp; report-to=\"a",
        "require-corp; report-to=",
        "require-corp;A",
        "?1",
    ] {
        assert_eq!(of(wrong), UnsafeNone, "{wrong}");
    }

    let twice = &["require-corp", "require-corp"];
    assert_eq!(embedder_policy("https://a.com/", twice), UnsafeNone);
    assert_eq!(embedder_policy("https://a.com/", &[]), UnsafeNone);
}

#[test]
fn only_safe_connections_have_an_embedder_policy() {
    let of = |url: &str| embedder_policy(url, &["require-corp"]);
    assert_eq!(of("http://a.com/"), EmbedderPolicyValue::UnsafeNone);
    assert_eq!(of("http://127.0.0.1:8000/"), EmbedderPolicyValue::RequireCorp);
    assert_eq!(of("http://localhost/"), EmbedderPolicyValue::RequireCorp);
}

fn opener_policy(url: &str, value: &str, embedder: EmbedderPolicyValue) -> OpenerPolicy {
    let mut headers = HeaderMap::new();
    headers.insert(
        HeaderName::from_static("cross-origin-opener-policy"),
        HeaderValue::from_str(value).unwrap(),
    );
    OpenerPolicy::from_response(&ServoUrl::parse(url).unwrap(), &headers, embedder)
}

#[test]
fn opener_policies() {
    use EmbedderPolicyValue::{Credentialless, RequireCorp, UnsafeNone};
    let of = |value: &str, embedder| opener_policy("https://a.com/", value, embedder);

    assert_eq!(of("same-origin", UnsafeNone), OpenerPolicy::SameOrigin);
    for embedder in [RequireCorp, Credentialless] {
        assert_eq!(of("same-origin", embedder), OpenerPolicy::SameOriginPlusCoep);
    }
    assert_eq!(
        of("same-origin-allow-popups; report-to=\"a\"", RequireCorp),
        OpenerPolicy::SameOriginAllowPopups
    );
    assert_eq!(
        of("noopener-allow-popups", UnsafeNone),
        OpenerPolicy::NoopenerAllowPopups
    );
    for wrong in ["", "Same-Origin", "same-origin, same-origin", "unsafe-none", "1"] {
        assert_eq!(of(wrong, UnsafeNone), OpenerPolicy::UnsafeNone, "{wrong}");
    }
    assert_eq!(
        opener_policy("http://a.com/", "same-origin", UnsafeNone),
        OpenerPolicy::UnsafeNone
    );
}

#[test]
fn when_a_page_needs_a_new_group() {
    use OpenerPolicy::*;
    let origin = |url: &str| ServoUrl::parse(url).unwrap().origin();
    let (here, there) = (origin("https://a.com/"), origin("https://b.a.com/"));
    let needs = |policy_before, is_initial_blank, policy, origin_after| {
        let before = Before {
            origin: here.clone(),
            opener: policy_before,
            is_initial_blank,
        };
        needs_new_group(Some(&before), origin_after, policy)
    };
    for (before, after, is_needed_here, is_needed_there) in [
        (UnsafeNone, UnsafeNone, false, false),
        (UnsafeNone, SameOrigin, true, true),
        (SameOrigin, UnsafeNone, true, true),
        (SameOrigin, SameOrigin, false, true),
        (SameOrigin, SameOriginPlusCoep, true, true),
        (SameOriginPlusCoep, SameOriginPlusCoep, false, true),
        (SameOriginAllowPopups, SameOriginAllowPopups, false, true),
        (SameOriginAllowPopups, UnsafeNone, true, true),
        (NoopenerAllowPopups, NoopenerAllowPopups, true, true),
    ] {
        assert_eq!(needs(before, false, after, &here), is_needed_here, "{before:?} {after:?}");
        assert_eq!(needs(before, false, after, &there), is_needed_there, "{before:?} {after:?}");
    }
    // Windows that a page has just opened.
    assert!(!needs(SameOriginAllowPopups, true, UnsafeNone, &there));
    assert!(!needs(NoopenerAllowPopups, true, UnsafeNone, &there));
    assert!(needs(SameOrigin, true, UnsafeNone, &there));
    assert!(needs(SameOriginAllowPopups, true, SameOrigin, &here));
    // The first page of a tab.
    assert!(!needs_new_group(None, &here, UnsafeNone));
    assert!(needs_new_group(None, &here, SameOriginPlusCoep));
}
