/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Sanderling: links that are not for a browser but for another app on the computer, such as
//! `mailto:` or `zoommtg:`. The engine never opens them. It leaves the page as it is and tells the
//! embedder, which asks the user.

use url::Url;

use crate::ServoUrl;
use crate::origin::{BROWSER_SCHEME, EXTENSION_SCHEME, ImmutableOrigin};

/// What a browser opens itself, or refuses. These never go to another app, whatever the system
/// has registered for them.
const OWN: &[&str] = &[
    "about",
    "blob",
    "chrome",
    "data",
    "filesystem",
    "http",
    "https",
    "javascript",
    "resource",
    "view-source",
    "ws",
    "wss",
    BROWSER_SCHEME,
    EXTENSION_SCHEME,
];

/// What no web page may ever hand to the system: files and folders, also those of other computers,
/// which gets them the password of the user, scripts, and parts of the system that were made to do
/// what an address says. Most of them are on the lists of other browsers too.
const HARMFUL: &[&str] = &[
    "afp",
    "applescript",
    "cifs",
    "dav",
    "davs",
    "disk",
    "disks",
    "file",
    "hcp",
    "help",
    "ie.http",
    "its",
    "jar",
    "jscript",
    "knownfolder",
    "ldap",
    "ldaps",
    "local",
    "mhtml",
    "mk",
    "ms-appinstaller",
    "ms-cxh",
    "ms-cxh-full",
    "ms-help",
    "ms-its",
    "ms-itss",
    "ms-msdt",
    "ms-officecmd",
    "ms-search",
    "nfs",
    "nntp",
    "res",
    "rlogin",
    "search",
    "search-ms",
    "shell",
    "shellfolder",
    "smb",
    "ssh",
    "telnet",
    "tn3270",
    "vbscript",
    "vnd.ms.radio",
    "vscode-webview",
    "vscode-webview-resource",
    "webdav",
    "wscript",
    "x-man-page",
];

/// Whether an address is for another app, and harmless enough to ask the user about it.
pub fn leads_outside(url: &Url) -> bool {
    let scheme = url.scheme();
    // One letter is a drive on Windows.
    scheme.len() > 1 && !OWN.contains(&scheme) && !HARMFUL.contains(&scheme)
}

/// A page wants to go to an address that is for another app.
#[derive(Clone)]
pub struct OutsideLink {
    pub url: ServoUrl,
    /// Who sends the user there: the page, or the server that has redirected to it.
    pub from: ImmutableOrigin,
    pub is_in_frame: bool,
    /// Whether the page around the frame allows this only after a click or a key.
    pub needs_press: bool,
}

/// It must not get into a log, as the address often has a code for signing in.
impl std::fmt::Debug for OutsideLink {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(formatter, "OutsideLink({}:)", self.url.scheme())
    }
}

#[test]
fn what_leads_outside() {
    let leads = |url: &str| leads_outside(&Url::parse(url).unwrap());
    for url in [
        "mailto:a@example.com",
        "tel:+15550100",
        "SLACK://open",
        "vscode://file/a",
        "com.example.app:/signed-in?code=1",
        "ms-word:ofe|u|https://example.com/a.docx",
    ] {
        assert!(leads(url), "{url}");
    }
    for url in [
        "https://example.com/",
        "JavaScript:alert(1)",
        "file:///C:/Windows/System32/calc.exe",
        "c:/Windows/System32/calc.exe",
        "MS-MSDT:/id",
        "search-ms:query=a",
        "smb://example.com/a",
        "ssh://-oProxyCommand=a@example.com",
        "chrome-extension://abc/a.html",
        "sanderling://settings/",
    ] {
        assert!(!leads(url), "{url}");
    }
}
