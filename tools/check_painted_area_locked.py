"""Test a pinned Servo layout module with its production Cargo dependency artifacts."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

temp = Path(os.environ["RUNNER_TEMP"])
if sys.argv[1:] == ["inline"]:
    source = Path("engine/servo-layout/flow/inline/line_breaker.rs").resolve()
    expected = "2b7bcc1dfed81ac109348ba757201f8da0ab454bb5ea6e94da08e3e94842e96c"
    needed = {"icu_segmenter", "servo_base", "smallvec"}
    test_name = "line_breaker::tests::ascii_breaks_match_icu"
else:
    assert len(sys.argv) == 1
    source = Path("engine/servo-layout/display_list/scrolled_away.rs").resolve()
    expected = "8e793be3235cf0de57e7b412d7a9306de0d3678a17fd5569fad4fd69ea2de709"
    needed = {"euclid", "paint_api", "rustc_hash", "style", "webrender_api"}
    test_name = "scrolled_away::tests::only_measure_areas_that_can_be_left_out"
digest = sha256(source.read_bytes()).hexdigest()
assert digest == expected
print(source.name, digest, flush=True)
libraries, search = {}, set()
for filename in sorted(temp.glob("servo-layout-*.args")):
    cwd, compiler, *args = filename.read_bytes().decode().rstrip("\0").split("\0")
    if "--crate-name" not in args or args[args.index("--crate-name")+1] != "layout":
        continue
    for flag, value in zip(args, args[1:]):
        if flag == "-L":
            kind, sep, path = value.rpartition("=")
            search.add(kind + sep + str((Path(cwd) / path).resolve()))
        if flag != "--extern":
            continue
        key, _, path = value.partition("=")
        key = key.split(":")[-1]
        if key not in needed:
            continue
        lib = (Path(cwd) / path).resolve()
        print(key, lib, flush=True)
        # A split-metadata build requires both --extern entries for a final link.
        # See rust-lang/rust tests/run-make/embed-metadata/rmake.rs.
        assert lib.suffix in (".rmeta", ".rlib")
        pair = (lib.with_suffix(".rlib"), lib.with_suffix(".rmeta"))
        assert all(p.is_file() for p in pair) and pair == libraries.setdefault(key, pair), (key, pair)
        search.add("dependency="+str(lib.parent))
assert set(libraries)==needed, (needed - libraries.keys(), sorted(temp.glob("servo-layout-*.args")))
for line in (temp/"test-builds.jsonl").read_bytes().splitlines():
    record = json.loads(line)
    if record["reason"]=="build-script-executed":
        search.update(record["linked_paths"])

harness = temp / "layout_module.rs"
harness.write_text(f'#[path = {json.dumps(str(source))}]\nmod {source.stem};\n')
exe = temp / "layout-module-test"
cmd = ["rustc", "--test", "--edition=2024", "-Copt-level=2", "-Clto=thin", "-Ccodegen-units=1",
       "-Cembed-bitcode=yes", "-o", str(exe), str(harness)]
for path in sorted(search):
    cmd.extend(["-L",path])
for name, pair in sorted(libraries.items()):
    for lib in pair:
        cmd.extend(["--extern", f"{name}={lib}"])
subprocess.run(cmd,check=True)
subprocess.run([exe, "--exact", test_name, "--nocapture"],check=True)
