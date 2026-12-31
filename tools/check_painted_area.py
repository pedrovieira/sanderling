"""Run the actual scrolled_away.rs tests using rlibs from the locked preview build."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

temp = Path(os.environ["RUNNER_TEMP"])
records = [json.loads(line) for line in Path(sys.argv[1]).read_bytes().splitlines()]
source = Path("engine/servo-layout/display_list/scrolled_away.rs").resolve()
assert sha256(source.read_bytes()).hexdigest() == "8e793be3235cf0de57e7b412d7a9306de0d3678a17fd5569fad4fd69ea2de709"
# Cargo won't run a non-member's tests with dev dependencies. Only this module
# is compiled here. It uses five ordinary dependencies from the main build.
deps = Path("target/preview/deps").resolve()
versions = {"euclid":"0.22.14", "paint_api":"0.9.0", "rustc_hash":"2.1.5",
            "style":"0.25.0", "webrender_api":"0.70.0"}
externs = {name:set() for name in versions}
search = set()
for record in records:
    if record["reason"] == "build-script-executed":
        search.update(record["linked_paths"])
    if record["reason"] != "compiler-artifact":
        continue
    name = record["target"]["name"]
    if name not in versions or record["profile"]["opt_level"] not in ("2","3","s"):
        continue
    version = record["package_id"].split("#")[-1].split("@")[-1]
    if version != versions[name]:
        continue
    for filename in record["filenames"]:
        lib = Path(filename).resolve()
        if lib.parent == deps and lib.suffix == ".rlib":
            externs[name].add(lib)

harness = temp / "paint_area.rs"
harness.write_text(f'#[path = {json.dumps(str(source))}]\nmod scrolled_away;\n')
exe = temp / "paint-area-test"
cmd = ["rustc", "--test", "--edition=2024", "-Copt-level=2", "-Clto=thin", "-Ccodegen-units=1",
       "-Cembed-bitcode=yes", "-L", f"dependency={deps}", "-o", str(exe), str(harness)]
for path in sorted(search):
    cmd.extend(["-L",path])
for key, paths in externs.items():
    assert len(paths)==1, (key, paths)
    (lib,) = paths
    print(key, versions[key], lib.name, flush=True)
    cmd.extend(["--extern", f"{key}={lib}"])
subprocess.run(cmd,check=True)
subprocess.run([exe,"--exact","scrolled_away::tests::only_measure_areas_that_can_be_left_out",
                "--nocapture"],check=True)
