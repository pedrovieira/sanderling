"""Check opaque tile output against the published browser across four scene changes."""
from hashlib import sha256
import json
from pathlib import Path
import zlib

from review_combined_calls import check
from preview28_release import REVISIONS28


FIXTURE = "1104dceed7eb80235c37a0186eb8e6d5b057cb4cdd31a435b15d71a99b52801e"
STAGES = {"initial":b"\0\xff\0", "overlap":b"\xff\0\0", "scrolled":b"\0\0\xff", "restored":b"\0\xff\0"}
NAMES = ["paper", "field", "cut", "overlap", "scroller", "inside", "badge"]
COMPOSITOR_VARIANTS = {"g","v","u"}


def scene_labels(browsers):
    if COMPOSITOR_VARIANTS.isdisjoint(browsers):
        return ()
    check("8" in browsers, "Missing published compositor reference")
    return ("8", *(k for k in browsers if k in REVISIONS28 and k != "8"))


def page(source, stage):
    return ('<!doctype html><meta charset=utf-8><title>Waiting</title><body><script>'
            'window.out=(' + source + ')(' + json.dumps(stage) + ');\n'
            'document.title = btoa(JSON.stringify(window.out));</script>').encode()


def verify(checked, hashes):
    labels = scene_labels(hashes)
    check(bool(labels), "Missing compositor candidate")
    source = checked["compositor/fixture.js"]
    check(sha256(source).hexdigest()==FIXTURE and json.loads(checked["compositor/builds.json"])==
          {k:hashes[k] for k in labels},"Compositor input identities")
    chrome = checked["compositor/chrome.txt"].decode().strip()
    check(chrome.startswith("Google Chrome "),"Chrome identity")
    paints = {}
    for stage, beacon in STAGES.items():
        check(checked[f"compositor/{stage}.html"]==page(source.decode(),stage), "Scene replay "+stage)
        reference = None
        for label in ("Chrome", *labels):
            prefix = f"compositor/{label}/{stage}"
            raw = checked[prefix+".json"]
            state = json.loads(raw)
            for rows in (state["initial"],state["now"]):
                check([r[0] for r in rows]==NAMES and all(len(r[1])==4 and r[1][2]>0 and r[1][3]>0 for r in rows),
                      "Scene geometry "+prefix)
            scroll_y = 165 if stage=="scrolled" else 0
            check(state["stage"]==stage and state["scroll"]==[0,scroll_y] and
                  state["now"][4][-1]==(86 if stage=="scrolled" else 0) and
                  state["now"][-1][2]=="rgb("+", ".join(map(str,beacon))+")", "Scene mutations "+prefix)
            if label == "Chrome":
                png = checked[prefix+".png"]
                check(png[:8]==b"\x89PNG\r\n\x1a\n" and png[16:24]==b"\0\0\x05\0\0\0\x03\x84", "Chrome picture")
                continue
            check(state["viewport"]==[1280,900], "Scene viewport")
            jpg = checked[prefix+".jpg"]
            pixels = zlib.decompress(checked[prefix+".rgb.zlib"])
            i = 3*(10*1280+10)
            check(len(pixels)==1280*900*3 and pixels[i:i+3]==beacon and
                  jpg.startswith(b"\xff\xd8") and jpg.endswith(b"\xff\xd9") and
                  b"panicked at" not in checked[prefix+".log"], "Scene paint "+prefix)
            observed = (raw,jpg,pixels)
            if reference is None:
                reference = observed
                paints[stage] = sha256(pixels).hexdigest()
            else:
                check(observed==reference, "Same-release compositor changed "+prefix)
    check(paints["initial"]==paints["restored"] and len(set(paints.values()))==3,"Restored framebuffer")
    return dict(chrome=chrome, stages=list(STAGES), frames=paints, full_frame_pixels_per_capture=1280*900)


def capture(apps):
    import os
    import subprocess
    import observe_stylo as observer
    from preview27_parity import serve

    check(os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted capture")
    root = Path("results")
    target = root/"compositor"
    target.mkdir()
    fixture = Path(__file__).resolve().parents[1]/"tests"/"compositor-solids.js"
    source = fixture.read_bytes()
    check(sha256(source).hexdigest()==FIXTURE,"Compositor fixture")
    (target/"fixture.js").write_bytes(source)
    hashes = json.loads((root/"builds.json").read_bytes())["hashes"]
    labels = scene_labels(hashes)
    observer.write(target/"builds.json",{k:hashes[k] for k in labels})
    (target/"chrome.txt").write_bytes(subprocess.check_output(["google-chrome","--version"]))
    for label in ("Chrome",*labels):
        (target/label).mkdir()
    for stage in STAGES:
        content = page(source.decode(),stage)
        (target/(stage+".html")).write_bytes(content)
        with serve(content) as url, serve(b"<!doctype html><title>Compositor</title><body>") as blank:
            for label in ("Chrome",*labels):
                folder = target/label
                value = (observer.chrome(url,folder,stage) if label=="Chrome" else
                         observer.capture(apps[label],blank,folder,stage,content))
                observer.write(folder/(stage+".json"),value)
    files = {p.relative_to(root).as_posix():p.read_bytes() for p in target.rglob("*") if p.is_file()}
    print(verify(files,hashes),flush=True)
