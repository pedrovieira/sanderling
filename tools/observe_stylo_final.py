"""Observe final Preview 27 using the previous shadow-part recorder and identical inputs."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import time
import zlib

import bench_release_variants as release
from bench_speedometer import require
import observe_stylo as original
from preview27_parity import serve
from wait_release_build import get, wait

OUT = Path("results")
BUILDS = {
    "Z": dict(run=53029597810, artifact="linux-upstream-final27",
              revision="106361c387ee038aa06339f42010da6879d7ff9a",
              workflow="dc9b9b3f31938d8fa9765c9c1ee71103492db505"),
    "A": dict(run=53029885504, artifact="linux-pr9-final27",
              revision="dd8edb8c20e4f30c2d035167d7db294645b5600c",
              workflow="575c40e6238f3f632e5b4747198429c8a36507ea"),
    "Q": dict(run=53031196714, artifact="linux-stylo-final27",
              revision="ccbc3310fec76f4492c25bbbd65f2717c1bc7b1f",
              workflow="dde220ad2b81a84b92bce24b33c6690aec643d04"),
}
ROWS = dict(fixture=115, tile=104, other=108, restyle=112, restore=116)
PART = dict(tile=["tile",59,13], other=["other",61,13], restyle=["other",61,15], restore=["tile",59,15])
PAIRS = (("A","Z"), ("Q","Z"), ("Q","A"))


def receipts(mode, deadline):
    for label, build in BUILDS.items():
        print("Checking", mode, label, build["run"], flush=True)
        wait(build, mode, deadline)
        run = get("runs/"+str(build["run"]))
        require(run["id"] == build["run"] and run["head_sha"] == build["workflow"]
                and run["head_branch"] == "bench/speedometer-windows" and run["event"] == "push"
                and run["repository"]["full_name"] == "sanderlingbrowser/sanderling", "Wrong build "+label)
        if mode == "complete":
            require(run["conclusion"] == "success", "Build failed "+label)
        items = get(f"runs/{build['run']}/artifacts?per_page=100")["artifacts"]
        package, = [a for a in items if a["name"] == build["artifact"] and not a["expired"]]
        require(package["size_in_bytes"] > 0 and package["digest"].startswith("sha256:"), "Missing package")
        info = dict(build=build, state=run["status"], conclusion=run["conclusion"],
                    package={k:package[k] for k in ("id","size_in_bytes","digest")})
        if mode == "complete":
            previous = json.loads((OUT/f"{label}-artifact.json").read_bytes())
            require(previous["package"] == info["package"], "Changed package "+label)
        original.write(OUT/f"{label}-{mode}.json", info)


def main():
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted only")
    source = (original.ROOT / "tests/stylo-selector-mutations.js").read_bytes()
    require(sha256(source).hexdigest() == "e3cdc39c0eddc1c3003173d81a069d422391cb1fcb9d92ce71ad282b81d54470",
            "Unexpected selector fixture")
    require(tuple(ROWS) == original.STAGES, "Unexpected recorder stages")
    OUT.mkdir()
    deadline = time.monotonic() + 95*60
    spec = json.loads((original.ROOT / "tools/linux-stylo-final-preview27.json").read_bytes())
    subset = {k:spec["builds"][k] for k in BUILDS}
    require(subset == {k:{name:value for name,value in pin.items() if name != "workflow"}
                       for k,pin in BUILDS.items()}, "Unexpected study inputs")
    receipts("artifact", deadline)
    apps = {k:Path("engines")/k/"sanderling" for k in BUILDS}
    release.stage_binaries(dict(builds=subset), apps)
    require(len({(OUT/f"{k}-rust.txt").read_bytes() for k in apps}) == 1, "Compiler mismatch")
    z, a, q = [(OUT/f"{k}-inputs.sha256").read_text().splitlines() for k in apps]
    require(len(z)==2 and z==a[:2] and len(a)==3 and a==q and
            z[1].split()==["7e21e21a8182ae2faeff8b7a2758d1ba751cf2102234f364b9ec8813aee18a79","packaging/profile/often.profdata.xz"]
            and a[2].split()==["3dc26160db332153f8a411c10d9668c2c80dbeb7a59b93bbbd2e4069ba0f89e1","packaging/profile/linux.profdata.xz"],
            "Compiler profile mismatch")
    (OUT/"fixture.js").write_bytes(source)
    (OUT/"observer.py").write_bytes(Path(original.__file__).read_bytes())
    (OUT/"observer-final.py").write_bytes(Path(__file__).read_bytes())
    (OUT/"chrome.txt").write_bytes(subprocess.check_output(["google-chrome","--version"]))
    for key in ["Chrome",*apps]:
        (OUT/key).mkdir()
    comparisons, mismatches, failures = {}, {}, []
    for stage, count in ROWS.items():
        content = original.page(source.decode(), stage)
        (OUT/(stage+".html")).write_bytes(content)
        observed = {}
        mismatches[stage] = {}
        blank = b"<!doctype html><title>Property checks</title><body></body>"
        with serve(content) as url, serve(blank) as empty:
            for key in ["Chrome",*apps]:
                folder = OUT/key
                if key == "Chrome":
                    result = original.chrome(url,folder,stage)
                else:
                    result = original.capture(apps[key],empty,folder,stage,content)
                original.write(folder/(stage+".json"), result)
                require(result.get("result") == "ok" and len(result["rows"]) == count, "Incomplete "+key+" "+stage)
                differences = [r for r in result["rows"] if r[1] != r[2]]
                observed[key] = result
                mismatches[stage][key] = differences
                if key == "Chrome":
                    if differences:
                        failures.append([stage,key,differences])
                    if stage in PART and [result["box"][i] for i in (0,3,4)] != PART[stage]:
                        failures.append([stage,key,result["box"]])
                else:
                    require([(r[0],r[2]) for r in result["rows"]] ==
                            [(r[0],r[2]) for r in observed["Chrome"]["rows"]], "Changed check order")
                    rgb = zlib.decompress((folder/(stage+".rgb.zlib")).read_bytes())
                    require(len(rgb)==1280*900*3, "Missing RGB pixels")
                print(stage,key,count,result["box"],differences,flush=True)
        comparisons[stage] = {}
        for trial,base in PAIRS:
            pair = dict(values=observed[trial]==observed[base])
            for field, ext in (("jpeg",".jpg"),("rgb",".rgb.zlib")):
                pair[field] = (OUT/trial/(stage+ext)).read_bytes() == (OUT/base/(stage+ext)).read_bytes()
            comparisons[stage][trial+"/"+base] = pair
            if not all(pair.values()):
                failures.append([stage,trial,base,pair])
        original.write(OUT/"summary.json",dict(pairs=comparisons, against_chrome=mismatches, failures=failures))
    require(not failures, "Inspect preserved observations "+str(failures))
    receipts("complete",deadline)


if __name__ == "__main__":
    main()
