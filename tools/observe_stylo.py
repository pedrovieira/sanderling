"""Read the five original binaries without scoring. Run only in the hosted workflow."""
import base64
from hashlib import sha256
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import zlib

import bench_release_variants as release
from bench_speedometer import Browser, require
from bench_targeted import rgb_frame
from preview27_parity import serve

ROOT = Path(release.__file__).resolve().parents[1]
OUT = Path("results")
STAGES = ("fixture", "tile", "other", "restyle", "restore")


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def page(program, stage):
    # Record the complete original sequence synchronously, including checks after the
    # first discrepancy. The four paint captures independently replay its exact prefix.
    line = 'if (value !== wanted) throw new Error(label + " expected " + wanted + ", got " + value);'
    assert program.count(line) == 1
    program = program.replace(line, "window.rows.push([label, value, wanted]);")
    if stage != "fixture":
        anchor = '        size(tile, 59, 13, "shadow part");'
        assert program.count(anchor) == 1
        program = program.split(anchor)[0].replace("width:61px; height:13px", "width:61px; height:13px; background:#1853cf")
        program += anchor + "\n"
        if stage != "tile":
            program += 'tile.setAttribute("part", "other"); size(tile, 61, 13, "rename part");\n'
        if stage in ("restyle", "restore"):
            program += 'inner.textContent += " span { height: 15px }"; size(tile, 61, 15, "restyle");\n'
        if stage == "restore":
            program += 'tile.setAttribute("part", "tile"); size(tile, 59, 15, "restore");\n'
        program += """const r = tile.getBoundingClientRect();
            window.box = [tile.getAttribute("part"), r.x, r.y, r.width, r.height,
                          getComputedStyle(tile).width, getComputedStyle(tile).height];
            return "ok";
        } finally {}
        })()"""
    payload = """<!doctype html><title>waiting</title><body><script>
    window.rows=[];window.box=null;
    try {
        const result = eval(%s);
        window.out = {result, rows:window.rows, box:window.box, viewport:[innerWidth, innerHeight, devicePixelRatio]};
    } catch(e) { window.out = {error:String(e), rows:window.rows}; }
    document.title = btoa(JSON.stringify(window.out));
    </script>""" % json.dumps(program)
    return payload.encode()


class Title(HTMLParser):
    reading = False
    value = ""

    def handle_starttag(self, tag, attrs):
        self.reading = tag == "title"

    def handle_endtag(self, tag):
        self.reading = False

    def handle_data(self, data):
        if self.reading:
            self.value += data


def chrome(url, folder, stage):
    with tempfile.TemporaryDirectory() as profile:
        cmd = ["google-chrome", "--headless", "--window-size=1280,900", "--force-device-scale-factor=1",
               "--user-data-dir="+profile]
        parser = Title()
        parser.feed(subprocess.check_output(cmd + ["--dump-dom", url], timeout=60).decode())
        snap = folder / (stage+".png")
        subprocess.run(cmd + ["--screenshot="+str(snap.resolve()), url], timeout=60, check=True)
        data = snap.read_bytes()
        require(data[:8] == b"\x89PNG\r\n\x1a\n" and data[16:24] == b"\x00\x00\x05\x00\x00\x00\x03\x84", "Chrome frame")
        return json.loads(base64.b64decode(parser.value, validate=True))


def capture(exe, url, folder, stage, content):
    log = folder / (stage+".log")
    with log.open("wb") as err, subprocess.Popen(
        [str(exe.resolve()), "--mcp", "--show"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=err, encoding="utf8", text=True,
    ) as proc:
        try:
            browser = Browser(proc)
            browser.call("open", url=url)
            time.sleep(.8)
            browser.viewport = browser.evaluate("[innerWidth,innerHeight,devicePixelRatio]")
            require(browser.viewport == [1280,900,1], "Browser viewport")
            browser.check_focus()
            # Match the original release gate's evaluation on a freshly opened document.
            script = content.decode().split("<script>",1)[1].split("document.title = btoa",1)[0]
            result = json.loads(browser.evaluate("(() => {\n"+script+"\nreturn JSON.stringify(window.out); })()"))
            def grab():
                image = base64.b64decode(browser.call("screenshot")["data"], validate=True)
                require(image.startswith(b"\xff\xd8") and image.endswith(b"\xff\xd9"), "Truncated JPEG")
                return image, rgb_frame(1280,900)
            jpg, frame = grab()
            time.sleep(.3)
            require((jpg,frame) == grab() and len(frame) == 1280*900*3, "Frame unstable")
            (folder / (stage+".jpg")).write_bytes(jpg)
            (folder / (stage+".rgb.zlib")).write_bytes(zlib.compress(frame))
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
    require(proc.returncode == 0 and b"panicked at" not in log.read_bytes(), "Browser exit")
    return result


def main():
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted only")
    spec = (ROOT / "tools/linux-stylo-matching-preview27.json").read_bytes()
    source = (ROOT / "tests/stylo-selector-mutations.js").read_bytes()
    require(sha256(spec).hexdigest() == "5e644be0db91c4609fdcff6612b6365bb5e63a11ae0cd9e8b43cbdec29d17302", "Wrong study")
    require(sha256(source).hexdigest() == "e3cdc39c0eddc1c3003173d81a069d422391cb1fcb9d92ce71ad282b81d54470", "Wrong fixture")
    study = json.loads(spec)
    study["builds"]["H"]["sha256"] = "93d56b748e8641bd2b576103c72b4d33c21614fde05d2dde1238885703a69785"
    apps = {k:Path("engines")/k/"sanderling" for k in "RWYMH"}
    OUT.mkdir()
    release.stage_binaries(study, apps)
    (OUT/"fixture.js").write_bytes(source)
    (OUT/"observer.py").write_bytes(Path(__file__).read_bytes())
    (OUT/"chrome.txt").write_bytes(subprocess.check_output(["google-chrome","--version"]))
    for key in ["Chrome",*apps]:
        (OUT/key).mkdir()
    summary, issues = {}, []
    for stage in STAGES:
        content = page(source.decode(), stage)
        (OUT/(stage+".html")).write_bytes(content)
        observed = {}
        blank = b"<!doctype html><title>Property checks</title><body></body>"
        with serve(content) as url, serve(blank) as empty:
            for key in ["Chrome",*apps]:
                folder = OUT/key
                result = chrome(url,folder,stage) if key == "Chrome" else capture(apps[key],empty,folder,stage,content)
                write(folder/(stage+".json"), result)
                require(result.get("result") == "ok" and len(result["rows"]) >= 100, "Incomplete "+key+" "+stage)
                mismatches = [r for r in result["rows"] if r[1] != r[2]]
                if key == "Chrome" and mismatches:
                    issues.append([stage,key,mismatches])
                print(stage,key,len(result["rows"]),result["box"],mismatches,flush=True)
                observed[key] = result
        summary[stage] = {}
        for trial, base in (("W","R"),("M","Y"),("H","Y"),("H","M")):
            equal = observed[trial] == observed[base]
            same = lambda ext: (OUT/trial/(stage+ext)).read_bytes() == (OUT/base/(stage+ext)).read_bytes()
            pair = summary[stage][trial+"/"+base] = dict(values=equal,jpeg=same(".jpg"),rgb=same(".rgb.zlib"))
            if not all(pair.values()):
                issues.append([stage,trial,base,pair])
        write(OUT/"summary.json",dict(pairs=summary,failures=issues))
    require(not issues, "Inspect preserved evidence "+str(issues))


if __name__ == "__main__":
    main()
