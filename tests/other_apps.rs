//! Hands addresses to another app, which is this file too: the system starts it with the address.
//! So there is no harness, which would take the address for the name of a test.

use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use sanderling::other_apps;
use url::Url;

const SCHEME: &str = "sanderling-test-app";
/// Has a program, but does not say that it is for addresses.
const FILES: &str = "sanderling-test-files";
/// What the app that is this file gets before the address.
const GOT: &str = "--got";

fn main() {
    let mut arguments = std::env::args().skip(1);
    match arguments.next().as_deref() {
        Some(GOT) => {
            let file = arguments.next().unwrap();
            let rest: Vec<_> = arguments.collect();
            // All at once, for the one that waits for it.
            let unfinished = format!("{file}.new");
            std::fs::write(&unfinished, rest.join("\n")).unwrap();
            std::fs::rename(unfinished, file).unwrap();
        }
        Some("--list") => println!("addresses_reach_their_app: test"),
        _ => {
            addresses_reach_their_app();
            println!("test addresses_reach_their_app ... ok");
        }
    }
}

fn addresses_reach_their_app() {
    let folder = std::env::temp_dir().join(format!("sanderling-apps-{}", std::process::id()));
    std::fs::create_dir_all(&folder).unwrap();
    let got = folder.join("got.txt");
    let registered = Registered::new(&folder, &got);
    let app = |scheme: &str| other_apps::app_for(&Url::parse(&format!("{scheme}:a")).unwrap());

    assert_eq!(app("sanderling-test-missing"), None);
    assert!(!other_apps::open(&Url::parse("file:///etc/hosts").unwrap()));
    if registered.is_some() {
        let found = app(SCHEME).expect("the app is registered");
        assert!(found.name.is_some());
        if cfg!(windows) {
            assert_eq!(app(FILES), None);
        }
        let address = format!(r#"{SCHEME}://sign/in?code=a%20b&c=d" --evil "$(e) `f`"#);
        if can_open() {
            assert!(other_apps::open(&Url::parse(&address).unwrap()));
            let deadline = Instant::now() + Duration::from_secs(20);
            while !got.exists() {
                assert!(Instant::now() < deadline, "the app did not start");
                std::thread::sleep(Duration::from_millis(20));
            }
            assert_eq!(
                std::fs::read_to_string(&got).unwrap(),
                format!("{SCHEME}://sign/in?code=a%20b&c=d%22%20--evil%20%22$(e)%20%60f%60")
            );
        }
    }
    drop(registered);
    let _ = std::fs::remove_dir_all(&folder);
}

/// Without a screen there is nothing that opens apps on Linux.
fn can_open() -> bool {
    !cfg!(target_os = "linux") || std::env::var_os("DISPLAY").is_some()
}

/// The app is registered for as long as this is there.
struct Registered;

#[cfg(windows)]
impl Registered {
    fn new(_: &Path, got: &Path) -> Option<Self> {
        let program: PathBuf = std::env::current_exe().unwrap();
        let command = format!(
            "\"{}\" {GOT} \"{}\" \"%1\"",
            program.display(),
            got.display()
        );
        reg("add", SCHEME, &["/v", "URL Protocol", "/d", "", "/f"]);
        for name in [SCHEME, FILES] {
            let key = format!(r"{name}\shell\open\command");
            reg("add", &key, &["/ve", "/d", &command, "/f"]);
        }
        Some(Self)
    }
}

#[cfg(windows)]
impl Drop for Registered {
    fn drop(&mut self) {
        for name in [SCHEME, FILES] {
            reg("delete", name, &["/f"]);
        }
    }
}

#[cfg(windows)]
fn reg(what: &str, name: &str, more: &[&str]) {
    let status = std::process::Command::new("reg")
        .args([what, &format!(r"HKCU\Software\Classes\{name}")])
        .args(more)
        .stdout(std::process::Stdio::null())
        .status();
    assert!(status.unwrap().success());
}

#[cfg(target_os = "linux")]
impl Registered {
    fn new(folder: &Path, got: &Path) -> Option<Self> {
        if !Path::new("/usr/bin/xdg-mime").exists() {
            println!("skipped: this system has no xdg-utils");
            return None;
        }
        let program: PathBuf = std::env::current_exe().unwrap();
        let apps = folder.join("applications");
        std::fs::create_dir_all(&apps).unwrap();
        let entry = format!(
            "[Desktop Entry]\nType=Application\nName=Test App\nExec={} {GOT} {} %u\n\
             MimeType=x-scheme-handler/{SCHEME};\n",
            program.display(),
            got.display()
        );
        std::fs::write(apps.join("sanderling-test.desktop"), entry).unwrap();
        let lists =
            format!("[Default Applications]\nx-scheme-handler/{SCHEME}=sanderling-test.desktop\n");
        std::fs::write(apps.join("mimeapps.list"), &lists).unwrap();
        std::fs::write(folder.join("mimeapps.list"), &lists).unwrap();
        // SAFETY: nothing else runs in this process yet.
        unsafe {
            std::env::set_var("XDG_DATA_HOME", folder);
            std::env::set_var("XDG_CONFIG_HOME", folder);
        }
        Some(Self)
    }
}

/// Only whole apps can be registered there.
#[cfg(target_os = "macos")]
impl Registered {
    fn new(_: &Path, _: &Path) -> Option<Self> {
        let mail = Url::parse("mailto:a@example.com").unwrap();
        let mail = other_apps::app_for(&mail).expect("every Mac has an app for mails");
        assert!(mail.name.is_some());
        None
    }
}
