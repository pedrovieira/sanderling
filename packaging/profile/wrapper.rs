//! Builds the browser with a record of what runs often (profile-guided optimization): see README.md. Cargo starts this
//! in the place of the compiler, with the compiler as its first argument (`RUSTC_WRAPPER`).
//!
//! The record knows functions by their names, and those hold what Cargo gives each crate as `metadata`. That is another
//! number on each system and with each set of flags, and the record would fit nothing, without any message. So each crate
//! gets a number that only depends on its name and version.
//!
//! - `PROFILE_RECORD=folder`: the programs write a record into the folder when they end.
//! - `PROFILE_USE=file`: the record is used.
//! - `PROFILE_EXECUTOR_USE=file`: use this record for j8executor when consuming a profile.
//!
//! Cargo asks the compiler for its version, and builds everything anew if that is another one. The answer gets a line
//! with the record's sum, as Cargo wouldn't notice another record otherwise.

use std::env::{args_os, var, var_os};
use std::ffi::OsString;
use std::fs;
use std::process::{Command, exit};

fn main() {
    let mut args = args_os().skip(1);
    let compiler = args.next().expect("the compiler, from Cargo");
    let mut args: Vec<OsString> = args.collect();
    // On Windows a long list of arguments comes in a file, one on each line.
    let list = match &args[..] {
        [one] => one
            .to_str()
            .and_then(|a| a.strip_prefix('@'))
            .map(str::to_owned),
        _ => None,
    };
    if let Some(list) = &list {
        let all = fs::read_to_string(list).unwrap_or_else(|e| panic!("{list}: {e}"));
        args = all.lines().map(OsString::from).collect();
    }
    let value = |name: &str| {
        args.iter()
            .position(|a| a == name)
            .and_then(|i| args.get(i + 1))
            .and_then(|v| v.to_str())
    };
    let name = value("--crate-name").unwrap_or_default().to_owned();
    // What only runs during the build stays as it is, and so do questions about the compiler.
    let own = name.is_empty()
        || name == "___"
        || name.starts_with("build_script_")
        || value("--crate-type") == Some("proc-macro");
    // With `--target`, what the build runs itself has none.
    let host = var_os("PROFILE_RECORD").is_some() && !args.iter().any(|a| a == "--target");
    if !own && !host {
        let version = var("CARGO_PKG_VERSION").unwrap_or_default();
        let package = var("CARGO_PKG_NAME").unwrap_or_default();
        let test = if args.iter().any(|a| a == "--test") {
            "test"
        } else {
            ""
        };
        let number = format!(
            "metadata={:016x}",
            number(&[&package, &name, &version, test])
        );
        for a in &mut args {
            if a.to_str().is_some_and(|a| a.starts_with("metadata=")) {
                *a = number.clone().into();
            }
        }
        for (from, flag) in [
            ("PROFILE_RECORD", "-Cprofile-generate="),
            ("PROFILE_USE", "-Cprofile-use="),
        ] {
            if let Some(mut place) = var_os(from) {
                if from == "PROFILE_USE" && name == "j8executor" {
                    place = var_os("PROFILE_EXECUTOR_USE").unwrap_or(place);
                }
                let mut flag = OsString::from(flag);
                flag.push(place);
                args.push(flag);
            }
        }
    }
    let version = args.iter().any(|a| a == "-vV");
    let list = list.map(|list| {
        let own = format!("{list}.record");
        let all: Vec<&str> = args
            .iter()
            .map(|a| a.to_str().expect("from a text file"))
            .collect();
        fs::write(&own, all.join("\n")).unwrap_or_else(|e| panic!("{own}: {e}"));
        args = vec![format!("@{own}").into()];
        own
    });
    let status = Command::new(&compiler).args(&args).status();
    if let Some(list) = list {
        _ = fs::remove_file(list);
    }
    match status {
        Ok(status) if version && status.success() => {
            if let Some(place) = var_os("PROFILE_USE") {
                let record =
                    fs::read(&place).unwrap_or_else(|e| panic!("{}: {e}", place.display()));
                println!("record: {:016x}", sum(record));
                if let Some(executor) = var_os("PROFILE_EXECUTOR_USE") {
                    let record = fs::read(&executor)
                        .unwrap_or_else(|e| panic!("{}: {e}", executor.display()));
                    println!("executor record: {:016x}", sum(record));
                }
            } else if var_os("PROFILE_RECORD").is_some() {
                println!("record: made");
            }
        }
        Ok(status) => exit(status.code().unwrap_or(101)),
        Err(e) => panic!("{}: {e}", compiler.display()),
    }
}

/// FNV-1a, the same everywhere.
fn number(parts: &[&str]) -> u64 {
    sum(parts.iter().flat_map(|p| p.bytes().chain([0])))
}

fn sum(bytes: impl IntoIterator<Item = u8>) -> u64 {
    bytes.into_iter().fold(0xcbf2_9ce4_8422_2325, |n, b| {
        (n ^ u64::from(b)).wrapping_mul(0x100_0000_01b3)
    })
}
