"""Exact within-release behavior checks. Record all cross-release differences separately."""
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from hashlib import sha256
from http.server import HTTPServer
import io
import json
from pathlib import Path
import shutil
import subprocess
import threading
import zlib

import bench_images
import bench_servo_parity
import bench_shapes
import bench_targeted
from bench_jit import Page
from review_combined_calls import check


OUT = Path("results")
REVISIONS = {
    "W": "5ad306456edb9e5407ea2d3be5456102018d737c",
    "V": "bc814c5513e34ce88f1eb15756bf1b88374352f0",
    "Y": "0ec50c8dbf697ed7217f7ac93bbfc2d237360130",
    "M": "8453966391d52a7aafa4d0ebf46041f6ee1e96cd",
}


def save(path, value):
    with (OUT / path).open("x", encoding="utf8") as f:
        json.dump(value, f, indent=2)
        f.write("\n")


@contextmanager
def serve(page):
    with HTTPServer(("127.0.0.1", 0), Page) as server:
        server.pages = {"/":page}
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()


def capture(label, exe):
    with serve(bench_servo_parity.HTML) as url:
        bench_servo_parity.capture(exe, url, OUT / "servo-parity" / label)
    with serve(bench_targeted.PAGE) as url:
        log = bench_targeted.capture(exe, label, url, OUT / "targeted" / label, True)
        check(b"TARGETED34 " not in log, "Unexpected instrumentation")
    # Preserve the values from the unchanged validator, including the six
    # script reloads and the exact JS result of each independent case.
    trace = io.StringIO()
    try:
        with redirect_stdout(trace):
            bench_shapes.verify_apps({label:exe})
    finally:
        (OUT / f"{label}-checks.txt").write_text(trace.getvalue(), encoding="utf8")
        print(trace.getvalue(), end="", flush=True)
    lines = [s[len(label)+1:] for s in trace.getvalue().splitlines() if s.startswith(label+" ")]
    titles = ["line_clamp lines ready", "root_container container ready", *[f"tiers ok {i}" for i in range(6)]]
    check(lines[:len(titles)] == titles, "Load outcomes differ on "+label)
    answers = []
    for i, (case, expected) in enumerate(bench_shapes.CASES, len(titles)):
        name, value = lines[i].split(" ", 1)
        actual = json.loads(value)
        check(name == case and actual == expected, f"Unexpected {label} answer for {case}")
        answers.append([case,actual])
    save(f"{label}-answers.json", dict(loads=lines[:len(titles)], answers=answers))
    bench_images.compare({label:exe})


def files(label):
    names = ["servo-parity/{}/state.json", "servo-parity/{}/frame.rgb.zlib", "{}-answers.json",
             "{}-geometry.json", "{}-fragment.json", "{}-fragment.jpg"]
    names += ["{}-"+Path(name).stem+".json" for name, _, _ in bench_shapes.SNAPSHOTS]
    names += [f"targeted/{{}}/{i}.{ext}" for i in range(3) for ext in ("json","jpg","rgb.zlib")]
    names += [f"mixed/{{}}/{i}.{ext}" for i in range(3) for ext in ("json","jpg")]
    result = {name:(OUT / name.format(label)).read_bytes() for name in names}
    check(len(result)==len(names) and all(result.values()), f"Empty or duplicate evidence on {label}")
    return result


def digest(data):
    return {key:sha256(raw).hexdigest() for key, raw in data.items()}


def rgb(key, data):
    if key.endswith(".zlib"):
        w, h, raw = 1280, 900, zlib.decompress(data)
    elif shutil.which("ffmpeg"):
        # Decode only for the explanatory report. Equality always uses the
        # original encoded frame including every byte of the JPEG.
        ppm = subprocess.check_output(["ffmpeg","-v","error","-threads","1","-i","pipe:0",
            "-threads","1","-frames:v","1","-vcodec","ppm","-pix_fmt","rgb24","-f","image2pipe","pipe:1"],
            input=data, timeout=30)
        magic, size, maximum, raw = ppm.split(b"\n", 3)
        check(magic==b"P6" and maximum==b"255", "Unexpected RGB decoder output")
        w, h = map(int, size.split())
    else:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
            raw = im.convert("RGB").tobytes()
    check(w > 0 and h > 0 and len(raw)==3*w*h, "Truncated image")
    return w, h, raw


def differences(key, a, b, pair):
    same = a == b
    result = dict(exact=same)
    if key.endswith(".json"):
        return result
    if same:
        return dict(result, pixels=0, bounds=None)
    w, h, left = rgb(key, a)
    u, v, right = rgb(key, b)
    # Missing pixels on either side count as differences as well.
    spans, counts, peaks, colors = [], 0, [0,0,0], Counter()
    for y in range(max(h,v)):
        if w == u and left[3*y*w:3*(y+1)*w] == right[3*y*w:3*(y+1)*w]:
            continue
        begin = None
        for x in range(max(w,u)):
            i, j = 3*(y*w+x), 3*(y*u+x)
            p = left[i:i+3] if x<w and y<h else b""
            q = right[j:j+3] if x<u and y<v else b""
            if p != q:
                if begin is None:
                    begin = x
                counts += 1
                colors[(p.hex(),q.hex())] += 1
                for c in range(min(len(p),len(q))):
                    peaks[c] = max(peaks[c], abs(p[c]-q[c]))
            elif begin is not None:
                spans.append([y,begin,x-1])
                begin = None
        if begin is not None:
            spans.append([y,begin,max(w,u)-1])
    bounds = ([min(x[1] for x in spans), spans[0][0], max(x[2] for x in spans), spans[-1][0]]
              if spans else None)
    name = "diff-"+pair+"-"+key.format("image").replace("/","-")+".spans.zlib"
    (OUT / name).write_bytes(zlib.compress(json.dumps(spans,separators=(",",":")).encode()))
    return dict(result, sizes=[[w,h],[u,v]], pixels=counts, bounds=bounds, max_channel_delta=peaks,
                frequent_color_pairs=colors.most_common(6), inclusive_y_x0_x1=name)


def prepare(spec, apps):
    labels = "".join(apps)
    check(labels in ("RWVY","RWYM") and spec["servo_parity"] is True and
          all(spec["builds"][k]["revision"] == REVISIONS[k] for k in labels[1:]),
          "Unrecognized release groups")
    pairs = {"W":"R","V":"R"} if labels=="RWVY" else {"W":"R","M":"Y"}
    target = OUT / "targeted"
    target.mkdir()
    (target / "fixture.html").write_bytes(bench_targeted.PAGE)
    hashes = json.loads((OUT / "builds.json").read_text())["hashes"]
    check(list(hashes)==list(apps) and len(set(hashes.values()))==len(apps), "Duplicate builds")
    save("targeted/builds.json", hashes)
    for k in "RY":
        check(sha256(apps[k].read_bytes()).hexdigest()==hashes[k], "Reference changed")
        capture(k, apps[k])
    refs = {k:files(k) for k in "RY"}
    stock = {k:digest(data) for k,data in refs.items()}
    save("references27.json", dict(release={"25":"R","27":"Y"}, exact_pairs=pairs,
                                   executables={k:hashes[k] for k in "RY"}, frozen=stock))
    results = {}
    for trial, base in [("Y","R"), *pairs.items()]:
        if trial != "Y":
            check(sha256(apps[trial].read_bytes()).hexdigest()==hashes[trial], "Candidate changed")
            capture(trial, apps[trial])
        current = files(trial)
        pair = base+"-"+trial
        report = {k:differences(k,v,current[k],pair) for k,v in refs[base].items()}
        changed = [k for k,d in report.items() if not d["exact"]]
        results[pair] = dict(reference=base, trial=trial, required=trial!="Y",
                             hashes=digest(current), changed=changed, comparisons=report)
        save("comparison-"+pair+".json",results[pair])
        print(pair, "different files", changed, flush=True)
    check(all(files(k)==refs[k] for k in "RY"), "Frozen reference changed")
    css = {}
    for k in labels:
        base = pairs.get(k,k)
        state = json.loads((OUT / "servo-parity" / k / "state.json").read_bytes())
        css[k] = dict(**state, reference=base,
                      same_css=state["declarations"]==json.loads(refs[base]["servo-parity/{}/state.json"])["declarations"],
                      same_frame=(OUT / "servo-parity" / k / "frame.rgb.zlib").read_bytes()==refs[base]["servo-parity/{}/frame.rgb.zlib"])
    save("servo-parity/summary.json", css)
    failures = {k:v["changed"] for k,v in results.items() if v["required"] and v["changed"]}
    save("parity27.json", dict(reference_files=stock, pairs=results, failures=failures))
    check(not failures, f"Same-release parity failures {failures}")
