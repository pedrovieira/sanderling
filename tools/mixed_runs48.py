"""Independent V/S/T/Q browser diagnostic on the original inputs and a held-out set."""
from collections import defaultdict
import csv
import functools
from http.server import HTTPServer
import itertools
import json
import math
import os
from pathlib import Path
import random
import shutil
import socket
import statistics as st
import subprocess
import sys
import threading

import mixed_text47 as prior
from mixed_text47 import check, digest

HERE = Path(__file__).resolve().parent
OUT = Path("results")
CONTROL = "bc814c5513e34ce88f1eb15756bf1b88374352f0"
SPEC = dict(builds={
    "V": dict(run=53000100200, artifact="linux-servo-text-boundaries-p25", revision=CONTROL, sha256=prior.CONTROL),
    "S": dict(run=53009543778, artifact="linux-mixed-text-p25", revision="6643ef3761029ba8fa0b6a0744d78eaf57d99350",
              sha256="7e72693108c38857f9c048a5aba743022449bfbd98dc4ab8de04f4ad8ab18b1f"),
    "T": dict(run=53014382384, artifact="linux-mixed-runs-p25", revision="938524d7447dec65f7459d9faa43374587502a68"),
    "Q": dict(run=53014070257, artifact="linux-integrated-repeat-p25", revision=CONTROL),
})
APPS = {k: Path("engines") / k / "sanderling" for k in SPEC["builds"]}
ORDERS = ("VSQT", "TQSV", "STVQ", "QVTS", "VTSQ", "QSTV")
HELD = {97: 8192, 769: 4096, 6151: 512, 24593: 128}
CELLS = list(itertools.product(prior.OPS, ("prefix", "interior", "suffix"), HELD))
SETS = ("original", "held")


def check_fixture(root):
    check(digest(root / "mixed_text47.js") == "dd3732c395acfed3def91b22b4cbbaf578ff28d0e127952c827fef6079c355eb",
          "changed original JS")
    check(digest(root / "mixed_text47.py") == "d38bd8bc0f985b2b94cfc4ef7d83d170f449793779778ca76623ec6cedfaf2cb",
          "changed original oracle")


def held_fixture():
    # Only change how inputs are built before timing. The same checksum and timed loops run.
    source = (OUT/"mixed_text47.js").read_text()
    start = source.index("    if (n % seed.length")
    end = source.index("    for (let j = 0;", start)
    return source[:start] + """    const assemble = k => seed.map(part => part[k].repeat(part[2])).join("");
    const values = ["A", "B"].map(letter => letter + assemble(0));
    const objects = values.map(text => ({text}));
    const encoded = ["A", "B"].map(letter => '{"text":"' + letter + assemble(1) + '"}');
    if (values[0].length !== n) throw Error("held-out length");
""" + source[end:]


def receipts():
    check_fixture(OUT)
    check((OUT/"held48.js").read_text() == held_fixture(), "held fixture changed")
    builds = json.loads((OUT/"builds.json").read_text())
    check(builds["spec"] == SPEC and set(builds["hashes"]) == set(APPS), "wrong cohort")
    for k, item in SPEC["builds"].items():
        h = builds["hashes"][k]
        check((OUT/f"{k}-revision.txt").read_text().strip() == item["revision"], k)
        check((OUT/f"{k}-builds.sha256").read_text().splitlines()[0].split() == [h, "sanderling"], k)
        check(item.get("sha256", h) == h, k)
    check((OUT/"Q-inputs.sha256").read_bytes() == (OUT/"V-inputs.sha256").read_bytes(), "V/Q source inputs")
    check((OUT/"Q-rust.txt").read_bytes() == (OUT/"V-rust.txt").read_bytes(), "V/Q compiler")
    return builds["hashes"]


def prepare():
    from bench_release_variants import stage_binaries
    check_fixture(HERE)
    OUT.mkdir(exist_ok=True)
    spec = OUT / "pins.json"
    spec.write_text(json.dumps(SPEC, indent=2))
    subprocess.run([sys.executable, str(HERE/"wait_release_build.py"), str(spec), "complete"], check=True)
    stage_binaries(SPEC, {k: APPS[k] for k in "VST"})
    # A same-source rebuild is allowed to match the original hash exactly.
    item = SPEC["builds"]["Q"]
    src = Path("inputs/Q")
    subprocess.run(["gh", "run", "download", str(item["run"]), "-R", "sanderlingbrowser/sanderling",
                    "-n", item["artifact"], "-D", src], check=True)
    for name in ("builds.sha256", "revision.txt", "inputs.sha256", "rust.txt"):
        shutil.copyfile(src/name, OUT/("Q-"+name))
    shutil.copytree(APPS["V"].parent, APPS["Q"].parent)
    shutil.copyfile(src/"sanderling", APPS["Q"])
    APPS["Q"].chmod(0o755)
    builds = json.loads((OUT/"builds.json").read_text())
    builds["hashes"]["Q"] = digest(APPS["Q"])
    (OUT/"builds.json").write_text(json.dumps(builds, indent=2))
    for name in ("mixed_text47.js", "mixed_text47.py", "mixed_runs48.py"):
        shutil.copyfile(HERE/name, OUT/name)
    (OUT/"held48.js").write_text(held_fixture())
    print(receipts())


def parts(kind, n):
    # Split an equal-width payload around a variable-position ASCII span. Every
    # payload also contains astral text and characters requiring JSON escapes.
    special = '💡"\\\n\t'
    width = lambda s: len(s.encode("utf-16-le")) // 2
    def fill(token, units, filler):
        count, extra = divmod(units, width(token))
        return [(token, count), (filler, extra)]
    space = n - 1 - width(special)
    ascii_units = 2 * space // 3
    rest = space - ascii_units
    before = {"prefix": 0, "interior": rest // 2, "suffix": rest}[kind]
    result = fill("ひЖ𝄞배É", before, "ö")
    result += [(special, 1)] + fill("a north wind over the harbor. ", ascii_units, "r")
    result += fill("🛰あåλΩ", rest-before, "界")
    return [[t, json.dumps(t, ensure_ascii=False)[1:-1], c] for t, c in result if c]


@functools.cache
def expected(op, kind, n):
    text = "B" + "".join(token * count for token, _, count in parts(kind, n))
    check(len(text.encode("utf-16-le")) == n*2, "held-out length")
    output = json.dumps({"text": text}, ensure_ascii=False, separators=(",", ":")) if op == "json-stringify" else text
    raw = output.encode("utf-16-le")
    h = 2166136261
    for i in range(0, len(raw), 2):
        h = ((h ^ (raw[i] + 256*raw[i+1])) * 16777619) & 0xffffffff
    return len(text.encode()), h, 0 if op == "dom-set" else len(raw)+131


def validate(cell, samples):
    n = cell[2]
    if n not in HELD:
        return prior.validate(cell, samples)
    _, h, check_pair = expected(*cell)
    check(len(samples) == 4, "missing batches")
    for i, (ms, total, actual) in enumerate(samples):
        count = HELD[n] if i else max(8, HELD[n] // 8)
        check(h == actual and total == (count // 2)*check_pair, (cell, samples))
        check(math.isfinite(ms) and (ms > 0 or (i == 0 and ms == 0)), (cell, ms))
    return st.median(x[0] for x in samples[1:])


def plan():
    for grid in SETS:
        for i, labels in enumerate(ORDERS):
            order = prior.order(i) if grid == "original" else CELLS.copy()
            if grid == "held":
                random.Random(81823+i).shuffle(order)
            for label in labels:
                yield grid, i, label, order


def run():
    from bench_speedometer import Browser
    from bench_jit import Page
    check(receipts() == {k:digest(p) for k,p in APPS.items()}, "binaries changed")
    check(not any(k.startswith("J8_") for k in os.environ), "unexpected J8 environment")
    (OUT/"host.json").write_text(json.dumps([socket.gethostname(), os.getenv("GITHUB_RUN_ID"), os.getenv("GITHUB_SHA")]))
    with HTTPServer(("127.0.0.1", 0), Page) as server, (OUT/"batches.jsonl").open("x") as raw:
        server.pages = {"/": b'<!doctype html><meta charset=utf-8><title>String diagnostic</title><body></body>'}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        for grid, pair, label, order in plan():
            print(grid, pair, label, flush=True)
            source = (OUT/("mixed_text47.js" if grid == "original" else "held48.js")).read_text()
            log = OUT / f"{grid}-{label}-{pair}.log"
            with log.open("wb") as err, subprocess.Popen([str(APPS[label].resolve()), "--mcp"],
                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf8") as proc:
                try:
                    browser = Browser(proc)
                    browser.call("open", url=url)
                    check(browser.evaluate("document.title") == "String diagnostic", "wrong page")
                    check(browser.evaluate(source) == "mixed text ready", "fixture failed")
                    for cell in order:
                        op, kind, n = cell
                        data, count = ((prior.SEEDS[kind], prior.COUNTS[n]) if grid == "original"
                                       else (parts(kind, n), HELD[n]))
                        args = json.dumps([op, n, data, count])
                        samples = browser.evaluate(f"window.text47(...{args})")
                        validate(cell, samples)
                        print(json.dumps([grid, pair, label, cell, samples]), file=raw, flush=True)
                finally:
                    proc.stdin.close()
                    try:
                        proc.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        raise
            check(proc.returncode == 0 and b"panicked at" not in log.read_bytes(), log)
        server.shutdown()


def effect(logs):
    center = st.mean(logs)
    half = 2.570582 * st.stdev(logs) / math.sqrt(6)
    return [100 * math.expm1(v) for v in (center, center-half, center+half)] + [sum(x > 0 for x in logs)]


def review():
    print(receipts())
    rows = (OUT/"batches.jsonl").read_text().splitlines()
    planned = [(g,p,k,list(c)) for g,p,k,cells in plan() for c in cells]
    times = {}
    for line, key in zip(rows, planned, strict=True):
        g,p,k,cell,samples = json.loads(line)
        check((g,p,k,cell) == key, "wrong sample order")
        times[g,p,k,tuple(cell)] = validate(tuple(cell), samples)
    groups = defaultdict(lambda: defaultdict(list))
    with (OUT/"summary.csv").open("w", newline="") as stream:
        w = csv.writer(stream)
        w.writerow("grid candidate reference operation input units bytes count reference_ms candidate_ms reference_cv_pct candidate_cv_pct pct low high wins".split())
        for grid, cells in zip(SETS, (prior.CELLS, CELLS), strict=True):
            for c,r in ("TV","TQ","QV","SV","TS"):
                for cell in cells:
                    a,b = [[times[grid,i,k,cell] for i in range(6)] for k in (r,c)]
                    logs = [math.log(x/y) for x,y in zip(a,b,strict=True)]
                    width = (prior.oracle if grid == "original" else expected)(*cell)[0]
                    count = (prior.COUNTS if grid == "original" else HELD)[cell[2]]
                    w.writerow([grid,c,r,*cell,width,count,st.median(a),st.median(b),
                                100*st.stdev(a)/st.mean(a),100*st.stdev(b)/st.mean(b),*effect(logs)])
                    for op,kind in (("all","all"),("all",cell[1]),(cell[0],"all"),cell[:2]):
                        for i,v in enumerate(logs):
                            groups[grid,c,r,op,kind][i].append(v)
    with (OUT/"grouped.csv").open("w", newline="") as stream:
        w = csv.writer(stream)
        w.writerow("grid candidate reference operation input pct low high wins".split())
        for key, pairs in groups.items():
            vals = effect([st.mean(pair) for pair in pairs.values()])
            w.writerow([*key,*vals])
            if key[3] == "all":
                print(*key, "{:+.2f}% [{:+.2f}, {:+.2f}] {}/6".format(*vals))
    print("Throughput change from paired log ratios on one host. Intervals summarize six process blocks.")


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "review":
        if len(sys.argv) > 2:
            OUT = Path(sys.argv[2])
        review()
    else:
        check(sys.platform == "linux" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted", "hosted Linux only")
        {"prepare":prepare, "run":run}[mode]()
