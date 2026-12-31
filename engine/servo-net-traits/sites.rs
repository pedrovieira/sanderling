/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Sanderling: whose data the user deletes.

use crate::pub_domains::registered_domain_name;
use serde::{Deserialize, Serialize};
use servo_url::ServoUrl;

#[derive(Clone, Debug, Deserialize, Serialize)]
pub enum Sites {
    /// All of the web. Never extensions: they keep things that the user cannot get back, such as the
    /// keys of a wallet.
    All,
    /// Those with these names, see [`site_of`].
    Named(Vec<String>),
    /// One that is removed, by its id.
    Extension(String),
    /// Sanderling: exactly these origins, matched by their ASCII serialization (e.g.
    /// `https://www.example.com`). Unlike [`Sites::Named`], a sibling subdomain is NOT included.
    /// Used by the `Clear-Site-Data: "storage"` directive, which the spec scopes per origin.
    Origins(Vec<String>),
}

impl Sites {
    /// Whether an origin, such as `https://www.example.com`, is part of them.
    pub fn contain(&self, origin: &str) -> bool {
        match self {
            Self::All => site_of(origin).is_some(),
            Self::Named(names) => site_of(origin).is_some_and(|site| names.contains(&site)),
            Self::Extension(id) => origin.strip_prefix("chrome-extension://") == Some(id),
            Self::Origins(origins) => origins.iter().any(|o| o == origin),
        }
    }
}

/// The name of the site that an origin belongs to: `example.com` for `https://www.example.com`, or
/// an address such as `127.0.0.1`. None if it is not part of the web.
pub fn site_of(origin: &str) -> Option<String> {
    let url = ServoUrl::parse(origin).ok()?;
    if !matches!(url.scheme(), "http" | "https") {
        return None;
    }
    registered_domain_name(&url).map(|name| name.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sites_of_origins() {
        assert_eq!(
            site_of("https://www.example.co.uk").unwrap(),
            "example.co.uk"
        );
        assert_eq!(site_of("http://127.0.0.1:8000").unwrap(), "127.0.0.1");
        assert_eq!(site_of("http://localhost:8000").unwrap(), "localhost");
        assert_eq!(site_of("chrome-extension://abc"), None);
        assert_eq!(site_of("null"), None);
    }

    #[test]
    fn extensions_are_no_sites() {
        assert!(Sites::All.contain("https://a.example.com"));
        assert!(!Sites::All.contain("chrome-extension://abc"));
        assert!(!Sites::Named(vec!["abc".into()]).contain("chrome-extension://abc"));
        let removed = Sites::Extension("abc".into());
        assert!(removed.contain("chrome-extension://abc"));
        assert!(!removed.contain("chrome-extension://abcd") && !removed.contain("https://abc"));
        let one = Sites::Named(vec!["example.com".into()]);
        assert!(one.contain("https://a.example.com") && !one.contain("https://example.org"));
    }
}
