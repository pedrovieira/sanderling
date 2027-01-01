//! Checks `line-clamp` with blocks inside the element against Chrome.

use std::path::Path;

use sanderling::bench;
use url::Url;

#[test]
fn line_clamp_counts_the_lines_of_blocks_inside() {
    let page = Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/pages/line_clamp.html");
    let url = Url::from_file_path(page).unwrap();
    let browser = Path::new(env!("CARGO_BIN_EXE_sanderling"));
    let result = bench::measure(browser, url.as_str()).unwrap();
    assert_eq!(result.title.as_deref(), Some("lines ready"));
}

#[test]
fn ordinary_text_preserves_wraps_and_character_geometry() {
    let page = Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/pages/inline_plain_text.html");
    let url = Url::from_file_path(page).unwrap();
    let browser = Path::new(env!("CARGO_BIN_EXE_sanderling"));
    let result = bench::measure(browser, url.as_str()).unwrap();
    assert_eq!(result.title.as_deref(), Some("inline text ready"));
}
