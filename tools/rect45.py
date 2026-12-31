"""Run the checked-in snap tests against both WebRender revisions in temporary CI copies."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import tomllib

OLD = "652bc317edb39212366f77f78dc70539a3dd4e21"
FIX = "917018f13ad091d392bc3feb6d37a32346d9e33c"
SPACE = "engine/webrender/src/space.rs"
LIB = "engine/webrender/src/lib.rs"
CASES = ("identity", "translation", "scaled_and_reflected")
source, out = [Path(arg).resolve() for arg in sys.argv[1:]]
out.mkdir(parents=True, exist_ok=True)


def git(*args):
    return sp.check_output(["git", "-C", source, *args])


if not __debug__ or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
    raise SystemExit("Requires GitHub-hosted CI and Python assertions")
assert git("rev-parse", "HEAD", "HEAD^").decode().split() == [FIX, OLD]
assert git("diff", "--name-only", OLD, FIX).decode().splitlines() == [SPACE]
assert not git("status", "--porcelain")
lock = git("show", FIX + ":Cargo.lock")
packages = tomllib.loads(lock.decode())["package"]
external = {(p["name"], p["version"], p["source"]) for p in packages if "source" in p}
assert all(name != "rand" or not version.startswith("0.4.") for name, version, _ in external)
marker = "#[cfg(test)]\nmod snap_tests {"
fixed_body, test_body = git("show", FIX + ":" + SPACE).decode().split(marker)
assert test_body.count("    #[test]\n    fn ") == len(CASES)
exposed = "pub mod snap_tests {" + test_body.replace("    #[test]\n    fn ", "    pub fn ")
export = b"\n#[doc(hidden)]\npub use crate::space::snap_tests as rect45;\n"
(out / "fixture.rs").write_text(exposed)
(out / "correction.diff").write_bytes(git("diff", OLD, FIX, "--", SPACE))
results = {}
anchor = b'[[package]]\nname = "redb"\n'
extra = b'[[package]]\nname = "rect45"\nversion = "0.0.0"\ndependencies = [\n "webrender",\n]\n\n'
assert lock.count(anchor) == 1
driver_lock = lock.replace(anchor, extra + anchor)

with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
    target = Path(tmp) / "target"
    for label, rev in [("original", OLD), ("corrected", FIX)]:
        root = Path(tmp) / label
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".git"))
        if rev == OLD:
            # The only online Cargo command runs with pristine manifests and lock.
            sp.run(["cargo", "fetch", "--locked", "--target=x86_64-unknown-linux-gnu"], cwd=root, check=True)
            assert (root / "Cargo.lock").read_bytes() == lock
        engine = git("show", rev + ":" + SPACE).decode() if rev == OLD else fixed_body
        assert marker not in engine and engine.endswith("\n")
        code = engine + exposed
        line = code[:code.index("assert_eq!(snapper.snap_rect(")].count("\n") + 1
        (root / SPACE).write_text(code)
        lib = git("show", rev + ":" + LIB)
        (root / LIB).write_bytes(lib + export)

        # Keep WebRender a normal patched dependency, outside the test workspace members.
        manifest = root / "Cargo.toml"
        text = manifest.read_text()
        assert text.count("members = [\n") == 1
        manifest.write_text(text.replace("members = [\n", 'members = [\n    "rect45",\n'))
        (root / "rect45/src").mkdir(parents=True)
        (root / "rect45/Cargo.toml").write_text("""[package]
name = "rect45"
version = "0.0.0"
edition = "2021"
[dependencies]
webrender = { version = "=0.70.1", features = ["serde"] }
""")
        arms = "".join(f'"{case}" => webrender::rect45::{case}(),\n' for case in CASES)
        (root / "rect45/src/main.rs").write_text(
            'fn main() { match std::env::args().nth(1).unwrap().as_str() {\n'
            + arms + '_ => panic!("unknown case"), } }\n')
        # The only lock entry added is this local caller. Cargo cannot re-resolve any package.
        (root / "Cargo.lock").write_bytes(driver_lock)
        meta = json.loads(sp.check_output(["cargo", "metadata", "--frozen", "--format-version=1",
            "--filter-platform=x86_64-unknown-linux-gnu"], cwd=root))
        resolved = {(p["name"], p["version"], p["source"]) for p in meta["packages"] if p["source"]}
        assert resolved and resolved <= external, sorted(resolved - external)
        assert [p["manifest_path"] for p in meta["packages"] if p["name"] == "webrender"] == [
            str(root / "engine/webrender/Cargo.toml")]
        (out / f"{label}-packages.json").write_text(json.dumps(sorted(resolved), indent=2))
        sp.run(["cargo", "build", "--release", "--frozen", "-p", "rect45",
                "--target-dir", target], cwd=root, check=True)
        assert (root / "Cargo.lock").read_bytes() == driver_lock
        assert (root / SPACE).read_bytes() == engine.encode() + exposed.encode()
        assert (root / LIB).read_bytes() == lib + export
        binary = target / "release/rect45"
        record = results[label] = {"source": rev, "engine_sha256": hashlib.sha256(engine.encode()).hexdigest(),
                                  "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                                  "locked_external_packages": len(resolved), "cases": {}}
        for case in CASES:
            run = sp.run([binary, case], cwd=root, stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
            (out / f"{label}-{case}.log").write_text(run.stdout)
            valid = (run.returncode == 0 if rev == FIX else
                     run.returncode == 101 and f"space.rs:{line}:" in run.stdout and "left == right" in run.stdout)
            record["cases"][case] = {"exit": run.returncode, "expected": valid}
            print(label, case, run.returncode, run.stdout, flush=True)
        (out / "summary.json").write_text(json.dumps(results, indent=2))

assert all(case["expected"] for row in results.values() for case in row["cases"].values())
assert results["original"]["binary_sha256"] != results["corrected"]["binary_sha256"]
assert not git("status", "--porcelain")
