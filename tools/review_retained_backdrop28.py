"""Check the same live page through hidden mutations, overlap, scroll and reveal."""
from hashlib import sha256
import json
from pathlib import Path
import zlib

from review_combined_calls import check

FIXTURE = "325aef74143699629eec92ff0a68999b55e2060a242d19380abdfd27042ddfb2"
MARKERS = ("00ff00", "00ff00", "0000ff", "ff0000", "ffff00", "00ffff", "00ff00")
BODY = (
    ("ff0000", "ff0000", "ff0000"), ("ff0000", "ff0000", "ff0000"),
    ("ff00ff", "ffff00", "00ffff"), ("00ff00", "000000", "000000"),
    ("0000ff", None, None), ("ff00ff", "ffff00", "00ffff"), ("ff0000", "ff0000", "ff0000"),
)


def pixels_match(pixels, stage):
    if len(pixels)!=1280*900*3:
        return False
    for (x,y), hex_color in zip(((10,10),(80,110),(370,185),(800,600)),(MARKERS[stage],*BODY[stage])):
        offset=3*(1280*y+x)
        if hex_color is not None and pixels[offset:offset+3]!=bytes.fromhex(hex_color):
            return False
    return True


def verify(checked, labels):
    check(sha256(checked["retained/fixture.html"]).hexdigest()==FIXTURE,"Retention fixture")
    reference=None
    for label in labels:
        scenes=[]
        for stage in range(len(MARKERS)):
            prefix=f"retained/{label}/{stage}"
            packet=checked[prefix+".jpg"]
            pixels=zlib.decompress(checked[prefix+".rgb.zlib"])
            raw=checked[prefix+".json"]
            state=json.loads(raw)
            check(state["stage"]==stage and state["scroll"]==[0,175 if stage in (4,5) else 0],
                  "Retained scroll "+prefix)
            check([r[0] for r in state["rows"]]==["page","under","latent","cover","near","marker"] and
                  state["rows"][1][1][2]==(164 if stage in (0,6) else 220) and
                  state["rows"][2][2]==("none" if stage in (0,6) else "block") and
                  state["rows"][3][2]==("none" if stage in (2,5) else "block") and
                  state["rows"][1][-1]==("" if stage in (0,6) else "Changed under the cover"),"Retained state "+prefix)
            check(packet[:2]==b"\xff\xd8" and packet[-2:]==b"\xff\xd9" and pixels_match(pixels,stage),"Retained pixels "+prefix)
            scenes.append((raw,sha256(packet).hexdigest(),sha256(pixels).hexdigest()))
        check(scenes[0][1:]==scenes[1][1:]==scenes[6][1:] and len({s[2] for s in scenes})==5,
              "Hidden mutations and restored frame "+label)
        if reference is None:
            reference=scenes
        else:
            check(scenes==reference,"Retained DOM, screenshot or framebuffer changed "+label)
    return {"stages":len(MARKERS),"labels":list(labels),"rgb":[s[2] for s in reference]}


def capture_page(browser, root, label, *, name="retained", fixture_name="retained-backdrop.html",
                 expected=FIXTURE, stages=len(MARKERS), matches=pixels_match):
    import base64
    import time
    from bench_targeted import rgb_frame
    from preview27_parity import serve

    fixture=(Path(__file__).resolve().parents[1]/"tests"/fixture_name).read_bytes()
    check(sha256(fixture).hexdigest()==expected,"Fixture identity "+fixture_name)
    out=root/name
    folder=out/label
    folder.mkdir(parents=True)
    (out/"fixture.html").write_bytes(fixture)
    spans=[]
    with serve(fixture) as url:
        browser.call("open",url=url)
        time.sleep(.6)
        browser.viewport=browser.evaluate("[innerWidth,innerHeight,devicePixelRatio]")
        check(browser.viewport==[1280,900,1],"Retention viewport")
        browser.check_focus()
        def grab():
            pkt=base64.b64decode(browser.call("screenshot")["data"],validate=True)
            return pkt,rgb_frame(1280,900)
        for stage in range(stages):
            start=time.monotonic_ns()
            state=json.loads(browser.evaluate(f"JSON.stringify(setStage({stage}))"))
            (folder/f"{stage}.json").write_text(json.dumps(state,sort_keys=True,separators=(",",":")))
            deadline=time.monotonic()+12
            while time.monotonic()<deadline:
                jpg,pixels=grab()
                if matches(pixels,stage):
                    time.sleep(.2)
                    if (jpg,pixels)==grab():
                        break
                time.sleep(.1)
            else:
                (folder/f"{stage}-failed.jpg").write_bytes(jpg)
                (folder/f"{stage}-failed.rgb.zlib").write_bytes(zlib.compress(pixels))
                raise ValueError("Unstable scene "+name+" "+label+" "+str(stage))
            (folder/f"{stage}.jpg").write_bytes(jpg)
            (folder/f"{stage}.rgb.zlib").write_bytes(zlib.compress(pixels))
            spans.append([stage,start,time.monotonic_ns()])
    (folder/"spans.json").write_text(json.dumps(spans))


def capture(apps, *, name="retained", record=capture_page, verify_frames=verify):
    import os
    import subprocess
    from bench_speedometer import Browser
    from review_compositor28 import scene_labels
    check(os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted only")
    root=Path("results")
    labels=scene_labels(apps)
    for label in labels:
        log=root/(name+"-"+label+".log")
        with log.open("wb") as err, subprocess.Popen([str(apps[label].resolve()),"--mcp","--show"],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE, stderr=err,text=True,encoding="utf8") as proc:
            try:
                record(Browser(proc),root,label)
            finally:
                proc.stdin.close()
                proc.wait(timeout=30)
        check(proc.returncode==0 and b"panicked at" not in log.read_bytes(),"Retention browser exit "+label)
    files={p.relative_to(root).as_posix():p.read_bytes() for p in (root/name).rglob("*") if p.is_file()}
    print(verify_frames(files,labels),flush=True)
