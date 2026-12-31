#!/usr/bin/env python3
"""GitHub-hosted Linux only. Run from a checkout containing both pinned Git objects.

    python3 tools/check_kept_compat.py

Only a private temporary export gets a Rust unit test and test dependencies.
No cache bytes are accepted as input or saved as artifacts.
"""
import os
from pathlib import Path
import platform
import subprocess
import tempfile


C = "79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d"
P = "66b876e86339bd0698edd9c191e66dc3234b14f6"
CRATE = "js/crates/j8cranelift"
KEPT = CRATE + "/src/kept.rs"
TEST = "kept::hosted_compat::roundtrip"

RUST = r"""
#[cfg(test)]
mod hosted_compat {
    use super::*;
    use crate::Cranelift;
    use j8executor::{EventLoopSet, Executor, Tier};
    use sha2::Digest as _;
    use std::process::Command;

    const PORTABLE: bool = @PORTABLE@;
    const URL: &str = "https://example.invalid/kept-compat.js";
    const LIMIT: usize = 4 << 20;
    fn mask(_f: &Function) -> u16 { @MASK@ }
    fn root() -> PathBuf { std::env::var_os("KEPT_TEST_DIR").unwrap().into() }
    fn script() -> String {
        let mut text = String::from(r#"
            function add(x) { return x + 1; }
            function applyTwice(f, x) { return f(x) + f(x + 1); }
            function viaMethod(o, x) { return o.step(x); }
            var obj = {step: add}, total = 0;
            for (var i = 0; i < 256; ++i) {
                total += applyTwice(add, i) + viaMethod(obj, i);
            }
            if (total !== 98944) throw "incorrect script result";
        "#);
        text.push_str(&" ".repeat(1200));
        text
    }

    // Compute the expected record stream independently of Functions::write.
    // 'packed' checks the allocation reconstructed by the parser, including
    // its final alignment. The source allocation may contain unrelated code.
    fn expected(all: &HashMap<Digest, Function>, ipc: bool, packed: bool) -> Vec<u8> {
        let mut items: Vec<_> = all.iter().collect();
        items.sort_by_key(|&(d, f)| (f.age, *d));
        assert!(items.len() >= 2);
        let mut bytes = Vec::new();
        let mut off = 0;
        let mut owner = None;
        for (digest, f) in items {
            assert!(!f.entries.is_empty() && f.entries.is_sorted() && f.size > 0);
            let mem = f.memory.get().unwrap();
            assert!(f.at + f.size <= mem.bytes().len());
            if packed {
                assert_eq!(f.at, off);
                assert_eq!(*owner.get_or_insert(mem.base()), mem.base());
                off += f.size.next_multiple_of(64);
            }
            bytes.extend_from_slice(digest);
            bytes.push(f.age + u8::from(!packed));
            if ipc && PORTABLE {
                bytes.extend_from_slice(&mask(f).to_le_bytes());
            } else {
                assert_eq!(mask(f), 0);
            }
            for n in [f.entries.len(), f.merged.len(), f.size] {
                bytes.extend_from_slice(&u32::try_from(n).unwrap().to_le_bytes());
            }
            for n in &f.entries { bytes.extend_from_slice(&n.to_le_bytes()); }
            for (pc, d) in &f.merged {
                bytes.extend_from_slice(&pc.to_le_bytes());
                bytes.extend_from_slice(d);
            }
            bytes.extend_from_slice(&mem.bytes()[f.at..f.at + f.size]);
        }
        if packed {
            assert_eq!(all.values().next().unwrap().memory.get().unwrap().bytes().len(), off);
        }
        bytes
    }

    fn disk() {
        // Local inert records straddle the alignment boundary. No lookup,
        // Machine construction, or execution is performed with this fixture.
        let file = root().join(if PORTABLE { "P.code" } else { "C.code" });
        let shelf = Kept::new(file.clone());
        let mem = Arc::new(Executable::new(&[&[1; 63], &[2; 64], &[3; 65]]).unwrap());
        let mut all = HashMap::new();
        for (age, size) in [(0u8, 63usize), (1, 64), (2, 65)] {
            all.insert([age + 1; 32], Function {
                memory: Held::Kept(Arc::clone(&mem)), at: usize::from(age) * 64,
                age, size, entries: Box::new([0, 7]), merged: Box::new([(3, [age + 9; 32])]),
                @MASK_FIELD@
            });
        }
        let bytes = expected(&all, false, false);
        *shelf.functions() = Functions { all: Some(all), new: true, ..Functions::default() };
        shelf.save().unwrap();
        let saved = fs::read(&file).unwrap();
        assert_eq!(saved[..32], mark(&bytes).unwrap());
        assert_eq!(saved[32..], bytes);
        assert_eq!(expected(&Kept::read(&file).unwrap(), false, true), bytes);
        if PORTABLE {
            let control = fs::read(root().join("C.code")).unwrap();
            assert_eq!(saved[32..], control[32..]);
            let supported = saved[..32] == control[..32];
            assert_eq!(Kept::read(&root().join("C.code")).is_some(), supported);
            println!("disk payload identical, {} bytes, mask zero, prior file marker accepted={supported}", bytes.len());
        }
    }

    fn page(text: &str) -> Arc<Kept> {
        Cranelift::after(16).shelf(URL, &ScriptText::from(text)).expect("page shelf")
            .as_any().downcast::<Kept>().ok().unwrap()
    }

    // Only run via the consumer's private stdout pipe, in the same executable.
    #[test]
    #[ignore]
    fn producer() {
        build().unwrap();
        let text = script();
        assert!(Cranelift::after(16).shelf(URL, &ScriptText::from(text.as_str())).is_none());
        EventLoopSet::scope(&j8platform::DefaultPlatform::default(), std::num::NonZeroUsize::MIN, |set| {
            let engine = Executor::default().with_wasm_tier(Cranelift::after(16));
            let js = set.spawn(engine, &j8builtins::Builtins);
            js.eval(&j8framework::Source { text: &text, file: URL }, j8framework::ScriptKind::Classic)
                .expect("trusted local JS fixture");
        });
        let kept = page(&text);
        let payload = {
            let fs = kept.functions();
            let all = fs.all.as_ref().unwrap();
            let expected = expected(all, true, false);
            assert_eq!(all.values().any(|f| mask(f) != 0), PORTABLE);
            assert!(all.values().any(|f| mask(f) == 0));
            let bound = expected.len() - 1;
            let partial = fs.write(bound@TRANSFER@);
            assert!(!partial.is_empty() && partial.len() <= bound && expected.starts_with(&partial));
            expected
        };
        let frame = crate::give(32 + 20 + payload.len()).expect("public give");
        assert_eq!(&frame[..32], build().unwrap());
        assert_eq!(u64::from_le_bytes(frame[40..48].try_into().unwrap()), text.len() as u64);
        assert_eq!(u32::from_le_bytes(frame[48..52].try_into().unwrap()) as usize, payload.len());
        assert_eq!(frame[52..], payload);
        assert!(crate::give(LIMIT).is_none());
        println!("\nKEPT_FRAME={}", frame.iter().map(|b| format!("{b:02x}")).collect::<String>());
    }

    @OLD_BUILD@

    #[test]
    fn roundtrip() {
        let marker = build().unwrap();
        assert_eq!(marker != prior_build().unwrap(), PORTABLE);
        if PORTABLE {
            let old = fs::read(root().join("C.ipc")).unwrap();
            assert_ne!(&old[..32], marker);
            assert!(Given::new(Box::new(old)).scripts.is_empty());
            println!("earlier IPC rejected at the build marker");
        }
        disk();
        let child = Command::new(std::env::current_exe().unwrap())
            .args(["--exact", "kept::hosted_compat::producer", "--ignored", "--nocapture", "--test-threads=1"])
            .output().unwrap();
        assert!(child.status.success(), "producer failed: {}", String::from_utf8_lossy(&child.stderr));
        let out = String::from_utf8(child.stdout).unwrap();
        let mut frames = out.lines().filter_map(|s| s.strip_prefix("KEPT_FRAME="));
        let hex = frames.next().expect("producer must have run");
        assert!(frames.next().is_none() && hex.len() % 2 == 0 && hex.len() <= 2 * LIMIT);
        let bytes: Vec<u8> = (0..hex.len()).step_by(2)
            .map(|i| u8::from_str_radix(&hex[i..i+2], 16).unwrap()).collect();
        assert_eq!(&bytes[..32], marker);
        assert_eq!(Given::new(Box::new(bytes.clone())).scripts.len(), 1);
        if !PORTABLE { fs::write(root().join("C.ipc"), &bytes).unwrap(); }
        let frame = bytes.clone();
        // SAFETY: the identical executable just returned its own public give
        // over our private pipe. The bytes stay owned, immutable and local.
        // No prior build or file bytes enter take_later.
        unsafe { crate::take_later(Box::new(move || Some(Box::new(frame)))) };
        let kept = page(&script());
        let fs = kept.functions();
        assert!(!fs.loose && !fs.new && fs.memories.len() == 1);
        let all = fs.all.as_ref().unwrap();
        assert_eq!(fs.size, all.values().map(|f| f.size).sum::<usize>());
        assert_eq!(bytes[52..], expected(all, true, true));
        let mut rows: Vec<_> = all.values().map(|f| (f.at, f.size, mask(f))).collect();
        rows.sort();
        assert_eq!(rows.iter().any(|r| r.2 != 0), PORTABLE);
        println!("IPC matched, bytes={}, (offset, size, mask)={rows:?}", bytes.len());
        fs::write(root().join(if PORTABLE { "P.ok" } else { "C.ok" }), b"ok").unwrap();
    }
}
"""


def git(*args):
    return subprocess.check_output(["git", *args])


def main():
    if (os.getenv("GITHUB_ACTIONS") != "true" or os.getenv("RUNNER_ENVIRONMENT") != "github-hosted"
            or platform.system() != "Linux" or platform.machine() not in {"x86_64", "aarch64"}):
        raise SystemExit("Requires a GitHub-hosted Linux x86_64 or arm64 runner")
    for rev in (C, P):
        if git("rev-parse", "--verify", rev + "^{commit}").decode().strip() != rev:
            raise SystemExit("Check out the full history to resolve both pinned revisions")
    changed = git("diff", "--name-only", C, P, "--", "js", "memory").decode().splitlines()
    if set(changed) != {KEPT, CRATE + "/src/lib.rs", CRATE + "/src/script.rs",
                       "js/crates/j8executor/src/lib.rs", "js/crates/j8executor/src/machine.rs"}:
        raise SystemExit("Unexpected engine diff")
    original = git("show", C + ":" + KEPT).decode()
    old = original[original.index("fn build()"):original.index("\n/// The digest that a file")]
    old = old.replace("fn build()", "fn prior_build()", 1)
    with tempfile.TemporaryDirectory(prefix="kept-", dir=os.environ["RUNNER_TEMP"]) as folder:
        root = Path(folder)
        src = root / "source"
        src.mkdir()
        archive = root / "source.tar"
        subprocess.run(["git", "archive", "-o", archive, C, "js", "memory", "rust-toolchain.toml"], check=True)
        subprocess.run(["tar", "-xf", archive, "-C", src], check=True)
        # Resolve the temporary test workspace from the browser's existing release versions.
        (src / "js/Cargo.lock").write_bytes(git("show", C + ":Cargo.lock"))
        manifest = src / CRATE / "Cargo.toml"
        with manifest.open("a") as f:
            f.write('\n[dev-dependencies]\nj8platform.workspace = true\nj8builtins.workspace = true\n')
            f.write('hashbrown = { workspace = true, features = ["default-hasher"] }\n')
        env = dict(os.environ, KEPT_TEST_DIR=folder, CARGO_INCREMENTAL="0", RUST_MIN_STACK="16777216",
                   CARGO_TARGET_DIR=str(root / "target"), CARGO_PROFILE_TEST_DEBUG="0")
        for rev, label in ((C, "C"), (P, "P")):
            print(f"Checking {label} {rev}", flush=True)
            candidate = rev == P
            if candidate:
                for name in changed:
                    (src / name).write_bytes(git("show", rev + ":" + name))
            rust = (RUST.replace("@PORTABLE@", str(candidate).lower())
                    .replace("@MASK@", "_f.portable_mask" if candidate else "0")
                    .replace("@MASK_FIELD@", "portable_mask: 0," if candidate else "")
                    .replace("@TRANSFER@", ", true" if candidate else "")
                    .replace("@OLD_BUILD@", old))
            with (src / KEPT).open("a") as f:
                f.write(rust)
            subprocess.run(["cargo", "test", "--manifest-path", str(manifest), "-p", "j8cranelift",
                            "--features", "j8framework/whole", "--lib", "--", "--exact", TEST,
                            "--nocapture", "--test-threads=1"], cwd=src, env=env, check=True)
            if (root / f"{label}.ok").read_bytes() != b"ok":
                raise SystemExit("Missing completion marker")


if __name__ == "__main__":
    main()
