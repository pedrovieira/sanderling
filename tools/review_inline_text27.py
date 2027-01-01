"""Capture and replay mutation, CSS, range geometry and full-frame text parity."""
from hashlib import sha256
import json
from pathlib import Path
import zlib

from review_combined_calls import check


FIXTURE = "229ce693fac7dbdd673ca5c4565277fc31570413bbc7e81147d19ca4bd9d7a0d"
STAGES = ("initial", "mutated", "restyled")
NAMES = ("word", "break-all", "anywhere", "space", "double-space", "across-spans",
         "preserved", "tab", "newline", "upper", "capital", "mixed-bidi", "combining",
         "punctuation", "break-spaces", "no-wrap")


def page(fixture, stage):
    program = "window.out=(" + fixture + ")(" + json.dumps(stage) + ");"
    return ("<!doctype html><meta charset=utf-8><title>waiting</title><body><script>" +
            program + "\ndocument.title = btoa(unescape(encodeURIComponent(JSON.stringify(window.out))));"
            "</script>").encode()


def verify(checked, hashes):
    check(sha256(checked["inline/fixture.js"]).hexdigest() == FIXTURE and
          json.loads(checked["inline/builds.json"]) == {k:hashes[k] for k in "CET"}, "Text check identity")
    chrome = checked["inline/chrome.txt"].decode().strip()
    check(chrome.startswith("Google Chrome "), "Missing Chrome version")
    source = checked["inline/fixture.js"].decode()
    states, frames = {}, {}
    for stage in STAGES:
        check(checked["inline/" + stage + ".html"] == page(source, stage), "Text fixture page")
        for label in ("Chrome", "C", "E", "T"):
            prefix = "inline/" + label + "/" + stage
            state = json.loads(checked[prefix + ".json"])
            rows = state["rows"]
            check(state["stage"] == stage and tuple(r["name"] for r in rows) == NAMES, "Text cases "+prefix)
            for row in rows:
                check(len(row["css"]) == 5 and len(row["box"]) == 4 and row["box"][2] > 0 and
                      row["box"][3] > 0 and len(row["fragments"]) in (1,2), "Text geometry "+prefix)
                for text, selection, box, units in row["fragments"]:
                    length = len(text.encode("utf-16-le")) // 2
                    check(isinstance(selection,str) and len(box)==4 and length>0 and
                          [entry[0] for entry in units]==list(range(length)) and
                          all(len(rect)==4 and all(len(r)==4 for r in rects)
                              for _,rect,rects in units), "Text code-unit ranges "+prefix)
            if label == "Chrome":
                check([r["initial"] for r in rows[:6]] == [1,2,2,2,2,1] and
                      rows[8]["initial"] == 2 and rows[-1]["initial"] == 1, "CSS wrap oracle")
                png = checked[prefix+".png"]
                check(png[:8] == b"\x89PNG\r\n\x1a\n" and int.from_bytes(png[16:20],"big")==1280 and
                      int.from_bytes(png[20:24],"big")==900, "Chrome frame "+prefix)
                continue
            packet = checked[prefix+".jpg"]
            pixels = zlib.decompress(checked[prefix+".rgb.zlib"])
            check(packet.startswith(b"\xff\xd8") and packet.endswith(b"\xff\xd9") and
                  len(pixels)==1280*900*3 and b"panicked at" not in checked[prefix+".log"], "Text capture "+prefix)
            states[label,stage] = checked[prefix+".json"]
            frames[label,stage] = (sha256(packet).hexdigest(),sha256(pixels).hexdigest())
        for label in "ET":
            check(states[label,stage]==states["C",stage] and frames[label,stage]==frames["C",stage],
                  "Text rendering discrepancy "+label+" "+stage)
    check(len({frames["C",s][1] for s in STAGES})==len(STAGES), "No paint difference across stages")
    return {"chrome":chrome, "stages":list(STAGES), "specimens_per_stage":len(NAMES),
            "release_rgb_sha256":{s:frames["C",s][1] for s in STAGES}}


def capture(apps):
    import os
    import subprocess
    import observe_stylo as observer
    from preview27_parity import serve

    check(os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted", "Hosted only")
    root = Path("results")
    target = root/"inline"
    target.mkdir()
    source = (Path(__file__).resolve().parents[1]/"tests"/"inline-text-layout.js").read_bytes()
    check(sha256(source).hexdigest()==FIXTURE, "Wrong text fixture")
    (target/"fixture.js").write_bytes(source)
    hashes = json.loads((root/"builds.json").read_bytes())["hashes"]
    observer.write(target/"builds.json",{k:hashes[k] for k in "CET"})
    (target/"chrome.txt").write_bytes(subprocess.check_output(["google-chrome","--version"]))
    labels = ["Chrome","C","E","T"]
    for label in labels:
        (target/label).mkdir()
    for stage in STAGES:
        content = page(source.decode(),stage)
        (target/(stage+".html")).write_bytes(content)
        with serve(content) as url, serve(b"<!doctype html><title>Text layout</title><body>") as empty:
            for label in labels:
                folder = target/label
                result = (observer.chrome(url,folder,stage) if label=="Chrome" else
                          observer.capture(apps[label],empty,folder,stage,content))
                observer.write(folder/(stage+".json"),result)
    files = {p.relative_to(root).as_posix():p.read_bytes() for p in target.rglob("*") if p.is_file()}
    print(verify(files,hashes),flush=True)
