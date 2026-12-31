"""Compare geometry and complete frames in fresh Sanderling processes.

Place beside bench_speedometer.py. In an isolated Linux Xvfb session run
python3 harness/tools/bench_targeted.py J P F
Use --rgb to also compare the full 24-bit X11 client image losslessly.
Use --coverage J D only with a separate trace_targeted.py build in engines/D.
"""
import argparse
import base64
import hashlib
from http.server import HTTPServer
import json
import math
import os
from pathlib import Path
import re
import subprocess
import threading
import time

from bench_jit import Page
from bench_speedometer import Browser, require


PAGE = b"""<!doctype html>
<html id="root"><meta charset="utf-8"><title>Border queries</title>
<style>
html { background:#15304c; color:#14344d; font:15px/18px monospace }
body { margin:0; padding:16px; width:760px }
#panel { position:relative; width:352px; padding:8px; border:3px solid #90e1ba; background:#efe9cc }
#relative { position:relative; top:2.25px; left:-4px; padding:3px 8px; background:#b9d9ec }
#leaf { width:72.5px; height:23px; padding:3px; border:2px solid #253546; background:#f08367 }
#words { width:131px; margin:5px 0 }
#inline { background:#ffe07e; padding:0 2px }
#atomic { display:inline-block; width:25px; height:13px; background:#12586b }
#transform { width:197px; padding:7px; transform-origin:0 0; background:#b6d4d3 }
#turned { height:14px; width:84px; background:#3b8999 }
#scroll { overflow:scroll; width:238px; height:88px; border:3px solid #ea9b68; margin:10px 0 }
#track { width:380px; height:192px; padding:8px; background:#f7efd6 }
#sticky { position:sticky; top:4px; left:9px; background:#9cdcbd; width:68px; height:21px }
#item { width:88px; height:25px; margin:35px 0 0 72px; background:#c7575d }
#wide, #deep { width:155px; padding:2px; background:#90e1ba; margin-top:5px }
#last, #bottom { width:90px; height:9px; background:#285568 }
#modal { position:fixed; inset:40px auto auto 470px; margin:0; border:4px solid #feac65;
         padding:15px; background:#fbf1d2; color:#15304c; outline:none }
#modal::backdrop { background:rgba(0,12,35,.23) }
#popup { padding:6px; width:132px; background:#90e1ba }
</style>
<body>
<div id="panel"><div id="relative"><div id="leaf"></div></div>
<div id="words"><span id="inline">one two three four five six seven eight nine</span></div>
<div>line <span id="atomic"></span> end</div>
<div id="transform"><div id="turned"></div></div></div>
<div id="scroll"><div id="track"><div id="sticky">sticky</div><div id="item"></div></div></div>
<div id="wide"></div><div id="deep"></div>
<dialog id="modal"><div id="popup">top layer</div></dialog>
<script>
"use strict";
const el = id => document.getElementById(id);
function add(parent) {
    const node = document.createElement("div");
    parent.appendChild(node);
    return node;
}
const wide = el("wide");
for (let i = 0; i < 540; i++) add(wide).style.height = "0.25px";
add(wide).id = "last";
let deep = el("deep");
for (let i = 0; i < 42; i++) deep = add(deep);
add(deep).id = "bottom";

const rect = r => [r.left, r.top, r.width, r.height, r.right, r.bottom];
const bounds = node => rect(node.getBoundingClientRect());
let mutation = 0;
function dirty() {
    document.body.style.paddingLeft = (14 + (++mutation % 9) * 1.25) + "px";
}
function read(id) {
    const node = el(id);
    dirty();
    const first = bounds(node);
    const repeated = bounds(node);
    const neighbor = bounds(el(id === "leaf" ? "relative" : "leaf"));
    const rects = Array.from(node.getClientRects(), rect);
    const parent = node.offsetParent;
    return [id, first, repeated, neighbor, rects,
        [node.offsetLeft, node.offsetTop, node.offsetWidth, node.offsetHeight],
        [node.clientLeft, node.clientTop, node.clientWidth, node.clientHeight],
        [node.scrollLeft, node.scrollTop, node.scrollWidth, node.scrollHeight],
        parent ? parent.id || parent.tagName : null];
}
window.inspectBoxes = stage => {
    const modal = el("modal");
    if (stage === 1) modal.showModal();
    if (stage === 2) modal.close();
    el("relative").style.left = [-4, 19.75, 3][stage] + "px";
    el("transform").style.transform = ["none", "translate(17px,4px) scale(1.1,.8)", "rotate(-5deg)"][stage];
    el("words").style.width = [131, 85, 177][stage] + "px";
    el("leaf").style.backgroundColor = ["#f08367", "#c75461", "#2ea699"][stage];
    el("track").style.paddingTop = [8, 13, 21][stage] + "px";
    const scroller = el("scroll");
    scroller.scrollLeft = [0, 37, 18][stage];
    scroller.scrollTop = [0, 39, 57][stage];

    // Consecutive invalidations with exactly one geometry lookup in between.
    const singles = [];
    for (let i = 0; i < 16; ++i) {
        el("panel").style.paddingTop = (7.5 + (i % 7) * 1.25) + "px";
        singles.push(bounds(el("leaf")));
    }
    const ids = ["root", "panel", "relative", "leaf", "inline", "atomic", "turned",
                 "item", "sticky", "scroll", "last", "bottom", "modal", "popup"];
    const rows = ids.map(read);
    // End the task after a single read. The next rendering update must still
    // build valid offsets, including for fragments outside the measured path.
    el("panel").style.paddingTop = (19 + 2 * stage) + "px";
    const final = bounds(el("leaf"));
    return JSON.stringify({ stage, open:modal.open, rows, singles, final });
};
</script></body></html>"""

IDS = "root panel relative leaf inline atomic turned item sticky scroll last bottom modal popup".split()


def verify(raw, stage):
    data = json.loads(raw)
    require(data["stage"] == stage and data["open"] == (stage == 1), "Wrong dialog stage")
    require([row[0] for row in data["rows"]] == IDS, "Missing geometry records")
    require(len(data["singles"]) == 16 and len({r[1] for r in data["singles"]}) > 1,
            "Ancestor mutations did not move the measured child")
    rows = {row[0]: row for row in data["rows"]}
    for name, first, again, neighbor, rects, offset, client, scroll, parent in data["rows"]:
        require(first == again, f"{name} changed on the second read at stage {stage}")
        for rect in [first, again, neighbor, *rects]:
            require(len(rect) == 6 and all(math.isfinite(x) for x in rect), f"Invalid {name} rect")
        require(all(len(v) == 4 and all(math.isfinite(x) for x in v) for v in (offset, client, scroll)),
                f"Invalid {name} metrics")
    require(len(rows["inline"][4]) > 1, "Inline text did not wrap")
    require(all(rows[k][1][2] > 0 for k in ("root", "leaf", "last", "bottom")), "Empty test box")
    require(bool(rows["popup"][4]) == (stage == 1), "Unexpected top-layer contents")
    if stage:
        require(min(rows["scroll"][7][:2]) > 0, "Scroller did not move in both axes")


def rgb_frame(width, height):
    """Read the single matching Xvfb client on the isolated benchmark display."""
    import ctypes as c
    lib = c.CDLL("libX11.so.6")
    ptr, window, uint, integer = c.c_void_p, c.c_ulong, c.c_uint, c.c_int

    class Image(c.Structure):
        _fields_ = [(key, integer) for key in ("w", "h", "offset", "format")] + [
            ("data", ptr)] + [(key, integer) for key in
            ("order", "unit", "bit_order", "pad", "depth", "stride", "bits")] + [
            ("red", window), ("green", window), ("blue", window)]

    def bind(name, result, *args):
        func = getattr(lib, name)
        func.restype, func.argtypes = result, args
        return func

    display = bind("XOpenDisplay", ptr, c.c_char_p)(None)
    require(display, "Xvfb display unavailable")
    try:
        root = bind("XDefaultRootWindow", window, ptr)(display)
        children, count = c.POINTER(window)(), uint()
        query = bind("XQueryTree", integer, ptr, window, ptr, ptr, ptr, ptr)
        require(query(display, root, c.byref(window()), c.byref(window()),
                      c.byref(children), c.byref(count)), "No X11 window tree")
        try:
            wins = list(children[:count.value]) if count.value else []
        finally:
            if children:
                bind("XFree", integer, ptr)(children)
        geometry = bind("XGetGeometry", integer, ptr, window, *([ptr] * 7))
        matches = []
        for win in wins:
            w, h, depth = uint(), uint(), uint()
            if geometry(display, win, c.byref(window()), c.byref(integer()), c.byref(integer()),
                        c.byref(w), c.byref(h), c.byref(uint()), c.byref(depth)):
                if (w.value, h.value, depth.value) == (width, height, 24):
                    matches.append(win)
        require(len(matches) == 1, f"Expected one matching X11 window, saw {len(matches)}")
        read = bind("XGetImage", c.POINTER(Image), ptr, window, integer, integer, uint, uint, window, integer)
        frame = read(display, matches[0], 0, 0, width, height, 0xffffff, 2)
        require(frame, "Could not capture X11 client")
        try:
            info = frame.contents
            require((info.w, info.h, info.order, info.stride, info.bits, info.red, info.green, info.blue)
                    == (width, height, 0, width * 4, 32, 0xff0000, 0xff00, 0xff), "Unexpected X11 format")
            pixels = c.string_at(info.data, info.stride * height)
            rgb = bytearray(3 * width * height)
            rgb[0::3], rgb[1::3], rgb[2::3] = pixels[2::4], pixels[1::4], pixels[0::4]
            return bytes(rgb)
        finally:
            bind("XDestroyImage", integer, ptr)(frame)
    finally:
        bind("XCloseDisplay", integer, ptr)(display)


def capture(exe, label, url, folder, rgb):
    folder.mkdir(parents=True)
    log, page = folder / "browser.log", folder / "page.log"
    env = dict(os.environ, SANDERLING_PAGE_ERRORS=str(page.resolve()))
    shots, pixels = set(), set()
    with log.open("wb") as err, subprocess.Popen(
        [str(exe.resolve()), "--mcp", "--show"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=err, encoding="utf8", text=True, env=env,
    ) as proc:
        try:
            browser = Browser(proc)
            browser.call("open", url=url)
            time.sleep(.8)
            browser.viewport = browser.evaluate("[innerWidth,innerHeight,devicePixelRatio]")
            require(browser.viewport == [1280, 900, 1], "Unexpected test viewport")

            def grab():
                shot = base64.b64decode(browser.call("screenshot")["data"], validate=True)
                require(shot.startswith(b"\xff\xd8") and len(shot) > 5000, "Incomplete screenshot")
                return shot, rgb_frame(1280, 900) if rgb else None

            for stage in range(3):
                browser.check_focus()
                raw = browser.evaluate(f"inspectBoxes({stage})")
                (folder / f"{stage}.json").write_bytes(raw.encode("utf8"))
                verify(raw, stage)
                time.sleep(.6)
                shot, frame = grab()
                time.sleep(.3)
                require((shot, frame) == grab(), f"Frame still changing on {label} at stage {stage}")
                (folder / f"{stage}.jpg").write_bytes(shot)
                shots.add(shot)
                if rgb:
                    import zlib
                    (folder / f"{stage}.rgb.zlib").write_bytes(zlib.compress(frame))
                    pixels.add(frame)
                print(label, stage, len(IDS), "queries and 17 single reads",
                      hashlib.sha256(shot).hexdigest(), flush=True)
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
    messages = log.read_bytes() + (page.read_bytes() if page.exists() else b"")
    require(proc.returncode == 0 and b"panicked at" not in messages, f"Browser failed on {label}")
    require(len(shots) == 3 and (not rgb or len(pixels) == 3), f"Missing stage changes on {label}")
    return messages


def compare(apps, *, rgb=False, coverage=False):
    out = Path("results") / ("targeted-coverage" if coverage else "targeted")
    out.mkdir(parents=True)
    require(len(apps) >= 2 and (not coverage or len(apps) == 2), "Supply control and candidate(s)")
    hashes = {k: hashlib.sha256(path.read_bytes()).hexdigest() for k, path in apps.items()}
    require(len(set(hashes.values())) == len(hashes), "Duplicate executable")
    (out / "builds.json").write_text(json.dumps(hashes, indent=2))
    (out / "fixture.html").write_bytes(PAGE)
    control = next(iter(apps))
    with HTTPServer(("127.0.0.1", 0), Page) as server:
        server.pages = {"/": PAGE}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for label, exe in apps.items():
                messages = capture(exe, label, f"http://127.0.0.1:{server.server_port}/", out / label, rgb)
                if coverage and label != control:
                    from trace_targeted import summarize
                    counts = summarize(messages)
                    (out / "coverage.json").write_text(json.dumps(counts, indent=2))
                else:
                    require(b"TARGETED34 " not in messages, "Unexpected coverage instrumentation")
                if label == control:
                    continue
                for stage in range(3):
                    for ext in (["json", "jpg", "rgb.zlib"] if rgb else ["json", "jpg"]):
                        file = f"{stage}.{ext}"
                        require((out / control / file).read_bytes() == (out / label / file).read_bytes(),
                                f"{label} differs from {control} at {file}")
                print(label, "matches", control, "on every geometry record and complete frame")
        finally:
            server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", nargs="+")
    parser.add_argument("--rgb", action="store_true")
    parser.add_argument("--coverage", action="store_true")
    options = parser.parse_args()
    require(len(set(options.labels)) == len(options.labels) and
            all(re.fullmatch("[A-Za-z0-9_-]+", label) for label in options.labels), "Invalid build labels")
    compare({k: Path("engines") / k / "sanderling" for k in options.labels},
            rgb=options.rgb, coverage=options.coverage)
