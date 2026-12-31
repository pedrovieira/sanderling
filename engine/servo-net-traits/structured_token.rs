/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Sanderling: headers whose value is a structured field with one token in it, such as
//! `Cross-Origin-Embedder-Policy: require-corp; report-to="a"`.

use http::HeaderMap;

/// The token in the header `name`. `None` if there is no such header, or if it is anything else than
/// one token with parameters. A header that comes twice is a list, so it is no token either.
///
/// <https://httpwg.org/specs/rfc9651.html#parse-item>
pub fn token_in_header<'a>(headers: &'a HeaderMap, name: &str) -> Option<&'a str> {
    let mut values = headers.get_all(name).iter();
    let value = values.next()?;
    if values.next().is_some() {
        return None;
    }
    parse(value.to_str().ok()?)
}

fn parse(value: &str) -> Option<&str> {
    let value = value.trim_matches(' ');
    let (token, mut rest) = split_token(value)?;
    while !rest.is_empty() {
        rest = rest.strip_prefix(';')?.trim_start_matches(' ');
        let end = rest.find(|c: char| !is_in_key(c)).unwrap_or(rest.len());
        let key;
        (key, rest) = rest.split_at(end);
        if !key.starts_with(|c: char| c.is_ascii_lowercase() || c == '*') {
            return None;
        }
        if let Some(value) = rest.strip_prefix('=') {
            rest = skip_bare_item(value)?;
        }
    }
    Some(token)
}

fn is_in_key(c: char) -> bool {
    c.is_ascii_lowercase() || c.is_ascii_digit() || matches!(c, '_' | '-' | '.' | '*')
}

/// A token and what comes after it.
fn split_token(value: &str) -> Option<(&str, &str)> {
    if !value.starts_with(|c: char| c.is_ascii_alphabetic() || c == '*') {
        return None;
    }
    let is_in_token =
        |c: char| c.is_ascii_alphanumeric() || "!#$%&'*+-.^_`|~:/".contains(c);
    let end = value.find(|c| !is_in_token(c)).unwrap_or(value.len());
    Some(value.split_at(end))
}

/// What comes after the value of a parameter.
fn skip_bare_item(value: &str) -> Option<&str> {
    let first = value.chars().next()?;
    match first {
        '"' => {
            let mut characters = value.char_indices().skip(1);
            while let Some((at, c)) = characters.next() {
                match c {
                    '"' => return Some(&value[at + 1..]),
                    '\\' if !matches!(characters.next(), Some((_, '"' | '\\'))) => return None,
                    _ => {},
                }
            }
            None
        },
        '?' => value.strip_prefix("?0").or_else(|| value.strip_prefix("?1")),
        ':' => {
            let bytes = &value[1..];
            let end = bytes.find(':')?;
            let is_base64 = |c: char| c.is_ascii_alphanumeric() || matches!(c, '+' | '/' | '=');
            bytes[..end].chars().all(is_base64).then(|| &bytes[end + 1..])
        },
        '-' | '0'..='9' => {
            let digits = value.strip_prefix('-').unwrap_or(value);
            let end = digits
                .find(|c: char| !c.is_ascii_digit() && c != '.')
                .unwrap_or(digits.len());
            digits.starts_with(|c: char| c.is_ascii_digit()).then(|| &digits[end..])
        },
        _ => split_token(value).map(|(_, rest)| rest),
    }
}
