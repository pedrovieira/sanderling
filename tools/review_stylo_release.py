"""Verify the shipped Preview 27 selector captures against the original final-main receipt.

Offline: python3 tools/review_stylo_release.py path/to/checks.zip
The offline path reads bytes only. The hosted capture uses the existing staged C binary.
"""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile
import zlib


RUN = 53031662349
REV = "139a2b53a9dd30810a8febe2a08a2889f60c78ee"
REPO = "sanderlingbrowser/sanderling"
RELEASE = "06110d72f568674b10eead230aaa4b8e2bbd86a08eb3ceed2af0a52246205a3f"
CHECKSUMS = "6a383d04e7d6c086aac8a2c5d993a62e88742394079aa5c7149597d0f6fac666"
SOURCE = "e3cdc39c0eddc1c3003173d81a069d422391cb1fcb9d92ce71ad282b81d54470"
DRIVER = "8f4ffda12d4a8cde2e1c838b520ecd924e052275895e19f493c7ecf1619fc724"
FINAL = "f10f8d275af2e204994af42d80d27ba4409691929ca64091c697962cda56f486"
STAGES = {"fixture":115, "tile":104, "other":108, "restyle":112, "restore":116}
LINUX = {
    "Z": "74cb9cd45d327d1bc4073bbc2060239e2449a7147beacb209df47590015401e8",
    "A": "26eb84a2d1b7eb1ea7d12e3d3d76176778c673cb75336847de6bdcd370b960a7",
    "Q": "39d8c780575daaa53b86de699a4fc01c8c48795bed1ba3e8680b846c43f0e0da",
}
# Exact source, build workflow and GitHub package for each final-main observer input.
PACKAGES = {
    "Z": (53029597810, "linux-upstream-final27", "106361c387ee038aa06339f42010da6879d7ff9a",
          "dc9b9b3f31938d8fa9765c9c1ee71103492db505", 18357467074,
          "612f39869b849b2c4655efda35a730b9bf2ec99ebe8bb8fccd97934f97c66839"),
    "A": (53029885504, "linux-pr9-final27", "dd8edb8c20e4f30c2d035167d7db294645b5600c",
          "575c40e6238f3f632e5b4747198429c8a36507ea", 18358025389,
          "9c4ec22baa30497c4835323944dafb34cf5d09f1b4f6f4a1f852bf6d82c80c16"),
    "Q": (53031196714, "linux-stylo-final27", "ccbc3310fec76f4492c25bbbd65f2717c1bc7b1f",
          "dde220ad2b81a84b92bce24b33c6690aec643d04", 18356069917,
          "31cfbddf277cd5ba091dcfc23ecbc5b67aaef2ae8b08429965c4508569f73e23"),
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def compact_digest(value):
    return digest(json.dumps(value, separators=(",",":")).encode())


def unpack(stream):
    files = {}
    with ZipFile(stream) as z:
        for item in z.infolist():
            if item.is_dir():
                continue
            name = item.filename.removeprefix("results/")
            check(name not in files and not re.search(r"[:\\]", name) and
                  not {"", ".", ".."}.intersection(name.split("/")), "Invalid entry "+name)
            files[name] = z.read(item)
    return files


def pin(spec):
    item = spec["shadow_observer"]
    check(item["run"] == RUN and item["revision"] == REV and
          type(item["artifact_id"]) is int and item["artifact_id"] > 0 and
          re.fullmatch("[0-9a-f]{64}",item["sha256"]), "Unexpected observer pin")
    return item


def observer(spec, checked, hashes):
    item = pin(spec)
    builds = json.loads(checked["builds.json"])
    check(builds["spec"] == spec and builds["hashes"] == hashes and set(hashes) == set("RWCAQ"),
          "Wrong release study")
    shipped = spec["builds"]["C"]
    sums = checked["C-SHA256SUMS.txt"]
    check(shipped["sha256"] == hashes["C"] == RELEASE and
          shipped["revision"] == "60d2606b1d9f82caa37f3301f97b9e381631c309" and
          shipped["checksums_sha256"] == digest(sums) == CHECKSUMS and
          [shipped["archive_sha256"],shipped["asset"]] in [x.split() for x in sums.decode().splitlines()]
          and json.loads(checked["C-release.json"])["source"] == shipped, "Wrong published release")
    receipt = json.loads(checked["shadow/receipt.json"])
    run, art = receipt["run"], receipt["artifact"]
    archive = checked["shadow/observer.zip"]
    check(run["id"] == RUN and run["head_sha"] == REV and run["status"] == "completed" and
          run["conclusion"] == "success" and run["repository"] == REPO and
          run["head_branch"] == "bench/speedometer-windows" and run["event"] == "push", "Observer receipt")
    check(art["id"] == item["artifact_id"] and art["name"] == "linux-stylo-final-observations" and
          art["workflow_run"]["id"] == RUN and art["workflow_run"]["head_sha"] == REV and
          art["size_in_bytes"] == len(archive) and digest(archive) == item["sha256"] and
          art["digest"] == "sha256:"+item["sha256"], "Observer archive mismatch")
    files = unpack(BytesIO(archive))
    check(digest(files["fixture.js"]) == SOURCE and digest(files["observer.py"]) == DRIVER and
          digest(files["observer-final.py"]) == FINAL, "Changed observation source")
    check(compact_digest([digest(files[s+".html"]) for s in STAGES]) ==
          "fc87ec152b9c51775a34761e4ad6c6f32956e02b93e520b3edbacbbf1c9beb25", "Changed stages")
    saved = json.loads(files["builds.json"])
    check(saved["hashes"] == LINUX and len(set(saved["hashes"].values()) | {RELEASE}) == 4,
          "Unexpected executable cohort")
    for name,(job,package,source,workflow,art_id,package_hash) in PACKAGES.items():
        record = dict(run=job,artifact=package,revision=source)
        before, after = [json.loads(files[f"{name}-{state}.json"]) for state in ("artifact","complete")]
        check(saved["spec"]["builds"][name] == record and
              before["build"] == after["build"] == dict(record, workflow=workflow) and
              after["state"] == "completed" and after["conclusion"] == "success" and
              before["package"] == after["package"] and after["package"]["id"] == art_id and
              after["package"]["digest"] == "sha256:"+package_hash, "Wrong source package "+name)
        exe = saved["hashes"][name]
        check(files[name+"-revision.txt"].decode().strip() == source and
              files[name+"-builds.sha256"].decode().splitlines()[0].split() == [exe,"sanderling"],
              "Missing binary receipt "+name)
        if name in "AQ":
            check(hashes[name] == exe and all(spec["builds"][name][k] == v for k,v in record.items()) and
                  all(checked[name+"-"+f] == files[name+"-"+f]
                      for f in ("revision.txt","builds.sha256","inputs.sha256","rust.txt")),
                  "Candidate differs from observer "+name)
    return files


def compare(spec, checked, hashes):
    files = observer(spec, checked, hashes)
    report = json.loads(files["summary.json"])
    check(not report["failures"] and set(report["pairs"]) == set(STAGES), "Failed observer")
    oracle, stages, failures = [], {}, []
    for stage,count in STAGES.items():
        chrome = json.loads(files["Chrome/"+stage+".json"])
        png = files["Chrome/"+stage+".png"]
        check(chrome["result"] == "ok" and len(chrome["rows"]) == count and
              all(r[1] == r[2] for r in chrome["rows"]) and report["against_chrome"][stage]["Chrome"] == []
              and png[:8] == b"\x89PNG\r\n\x1a\n" and png[16:24] == b"\x00\x00\x05\x00\x00\x00\x03\x84"
              and png.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82"), "Incomplete Chrome oracle "+stage)
        oracle.append([chrome["rows"],chrome["box"]])
        records, differences = {}, {}
        for label in "ZAQC":
            source = checked if label == "C" else files
            prefix = ("shadow/" if label == "C" else "") + label+"/"+stage
            raw, jpg, compressed, log = [source[prefix+ext] for ext in (".json",".jpg",".rgb.zlib",".log")]
            state = json.loads(raw)
            check(state["result"] == "ok" and state["viewport"] == [1280,900,1] and
                  [[r[0],r[2]] for r in state["rows"]] == [[r[0],r[2]] for r in chrome["rows"]] and
                  len(zlib.decompress(compressed)) == 1280*900*3 and b"panicked at" not in log and
                  jpg.startswith(b"\xff\xd8") and jpg.endswith(b"\xff\xd9"), "Bad capture "+prefix)
            differences[label] = [r for r in state["rows"] if r[1] != r[2]]
            if label != "C":
                check(report["against_chrome"][stage][label] == differences[label], "Wrong read comparison "+prefix)
            records[label] = dict(values=raw, jpeg=jpg, rgb=compressed)
        pairs = {}
        for key in ("A/Z","Q/Z","Q/A","C/Z","C/A","C/Q"):
            a,b = key.split("/")
            pair = pairs[key] = {k:records[a][k] == records[b][k] for k in records[a]}
            if a != "C":
                check(pair == report["pairs"][stage][key], "Original comparison mismatch "+key)
            if not all(pair.values()):
                failures.append([stage,key,pair])
        stages[stage] = dict(pairs=pairs,against_chrome=differences,
                             box=json.loads(records["C"]["values"])["box"], rows=count)
    # Pin every label, value, expected answer and box from the original Chrome oracle.
    check(compact_digest(oracle) == "a1e1507d808be3a639782406e5e425d2c9118362a0ea80e65453c5efefe4418a",
          "Chrome oracle changed")
    binaries = {**json.loads(files["builds.json"])["hashes"],"C":RELEASE}
    return dict(observer=pin(spec), binaries=binaries, chrome=files["chrome.txt"].decode().strip(),
                reads_per_browser=sum(STAGES.values()), stages=stages, failures=failures)


def verify(spec, checked, hashes):
    result = compare(spec,checked,hashes)
    check(json.loads(checked["shadow/summary.json"]) == result, "Saved shadow comparison differs")
    check(not result["failures"], "Published browser parity failure "+str(result["failures"]))
    return dict(observer=result["observer"], hashes=result["binaries"], stages=list(STAGES),
                reads_per_browser=sum(STAGES.values()), chrome=result["chrome"])


def capture(spec, apps):
    import os
    import subprocess
    import observe_stylo as original
    from preview27_parity import serve

    check(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted capture only")
    item = pin(spec)
    root = Path("results")
    out = root/"shadow"
    folder = out/"C"
    folder.mkdir(parents=True)
    hashes = json.loads((root/"builds.json").read_bytes())["hashes"]
    def api(path):
        return subprocess.check_output(["gh","api",f"repos/{REPO}/actions/"+path],timeout=90)
    run = json.loads(api(f"runs/{RUN}"))
    endpoint = f"artifacts/{item['artifact_id']}"
    items = json.loads(api(f"runs/{RUN}/artifacts?per_page=100"))["artifacts"]
    art, = [a for a in items if a["id"] == item["artifact_id"]]
    check(not art["expired"] and art["digest"] == "sha256:"+item["sha256"], "Wrong or expired archive")
    receipt = {k:run[k] for k in ("id","head_sha","status","conclusion","head_branch","event")}
    receipt["repository"] = run["repository"]["full_name"]
    original.write(out/"receipt.json",dict(run=receipt,artifact={k:art[k] for k in
                   ("id","name","size_in_bytes","workflow_run","digest")}))
    (out/"observer.zip").write_bytes(api(endpoint+"/zip"))
    checked = {p.relative_to(root).as_posix():p.read_bytes() for p in root.iterdir() if p.is_file()}
    checked.update({"shadow/"+p.name:p.read_bytes() for p in out.iterdir() if p.is_file()})
    saved = observer(spec,checked,hashes)
    fixture = (original.ROOT/"tests/stylo-selector-mutations.js").read_bytes()
    check(fixture == saved["fixture.js"] and Path(original.__file__).read_bytes()==saved["observer.py"],
          "Capture helper differs from observer")
    check(set(apps)==set("RWCAQ") and digest(apps["C"].read_bytes())==RELEASE, "Wrong staged browser")
    with serve(b"<!doctype html><title>Property checks</title><body></body>") as url:
        for stage in STAGES:
            content = original.page(fixture.decode(),stage)
            check(content == saved[stage+".html"], "Changed capture page "+stage)
            result = original.capture(apps["C"],url,folder,stage,content)
            original.write(folder/(stage+".json"),result)
            print("C",stage,len(result["rows"]),result["box"],flush=True)
    checked.update({"shadow/C/"+p.name:p.read_bytes() for p in folder.iterdir() if p.is_file()})
    original.write(out/"summary.json",compare(spec,checked,hashes))
    checked["shadow/summary.json"] = (out/"summary.json").read_bytes()
    return verify(spec,checked,hashes)


if __name__ == "__main__":
    import sys
    files = unpack(Path(sys.argv[1]))
    meta = json.loads(files["builds.json"])
    print(json.dumps(verify(meta["spec"],files,meta["hashes"]),indent=2))
