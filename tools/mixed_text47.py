"""Hosted browser string diagnostic. Only review reads existing measurements offline."""
import csv
import functools
import hashlib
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


HERE = Path(__file__).resolve().parent
OUT = Path("results")
APPS = {k: Path("engines") / k / "sanderling" for k in "VS"}
PINS = {"V": (53000100200, "bc814c5513e34ce88f1eb15756bf1b88374352f0"),
        "S": (53009543778, "6643ef3761029ba8fa0b6a0744d78eaf57d99350")}
CONTROL = "a7d8fc77f4900a5897d4f9ca1550afc2c3ee73739d8ca6e76ad19dc6ef1b4940"
SEEDS = {"ascii": "abcdefghijklmnopqrstuvwxyz012345", "mixed": "x"*24 + "京Жéかな文💡",
         "dense": "東京かなЖé💡"}
COUNTS = {32: 16384, 256: 8192, 4096: 1024, 65536: 64}
OPS = ("dom-get", "dom-set", "json-parse", "json-stringify")
CELLS = list(itertools.product(OPS, SEEDS, COUNTS))
ORDERS = ("VS", "SV", "SV", "VS", "VS", "SV")


def check(ok, message):
    if not ok:
        raise ValueError(str(message))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def order(pair):
    cells = CELLS.copy()
    random.Random(471000 + pair).shuffle(cells)
    return cells


def receipts():
    meta = json.loads((OUT / "builds.json").read_text())
    check(set(meta["hashes"]) == set(APPS), "unexpected binaries")
    for k, (run, sha) in PINS.items():
        config = meta["spec"]["builds"][k]
        check((config["run"], config["revision"]) == (run, sha), k)
        check((OUT / f"{k}-revision.txt").read_text().strip() == sha, k)
        check((OUT / f"{k}-builds.sha256").read_text().splitlines()[0].split() ==
              [meta["hashes"][k], "sanderling"], k)
    check(meta["hashes"]["V"] == CONTROL != meta["hashes"]["S"], "package mismatch")
    return meta["hashes"]


def prepare():
    from bench_release_variants import stage_binaries
    spec = json.loads((HERE / "linux-mixed-text-p25.json").read_text())
    OUT.mkdir(exist_ok=True)
    for k, (run, revision) in PINS.items():
        item = spec["builds"][k]
        check((item["run"], item["revision"]) == (run, revision), "wrong build " + k)
    stage_binaries(spec, APPS)
    print(receipts())
    for name in ("mixed_text47.py", "mixed_text47.js", "linux-mixed-text-p25.json"):
        shutil.copy2(HERE / name, OUT / name)
    (OUT / "fixture.sha256").write_text(digest(OUT / "mixed_text47.js") + "\n")


@functools.cache
def oracle(op, kind, n):
    seed = SEEDS[kind]
    width = len(seed.encode("utf-16-le")) // 2
    check(n % width == 0, "bad input width")
    payload = "B" + (seed * (n // width))[1:]
    check(len(payload.encode("utf-16-le")) == 2*n, "unexpected payload")
    s = json.dumps({"text": payload}, ensure_ascii=False, separators=(",", ":")) if op == "json-stringify" else payload
    raw = s.encode("utf-16-le")
    h = 2166136261
    for i in range(0, len(raw), 2):
        h = ((h ^ (raw[i] + 256 * raw[i + 1])) * 16777619) & 0xffffffff
    return len(payload.encode()), h, 0 if op == "dom-set" else len(raw) + ord("A") + ord("B")


def validate(cell, samples):
    n = cell[2]
    _, h, check_pair = oracle(*cell)
    check(len(samples) == 4, "incomplete samples")
    for i, (ms, total, actual) in enumerate(samples):
        count = COUNTS[n] if i else max(8, COUNTS[n] // 8)
        check(h == actual and total == (count // 2) * check_pair, (cell, samples))
        check(math.isfinite(ms) and (ms > 0 or (i == 0 and ms == 0)), (cell, ms))
    return st.median(s[0] for s in samples[1:])


def run():
    from bench_speedometer import Browser
    from bench_jit import Page
    hashes = receipts()
    check(hashes == {k: digest(path) for k, path in APPS.items()}, "transferred executables changed")
    check(not any(k.startswith("J8_") for k in os.environ), "unexpected J8 environment")
    source = (OUT / "mixed_text47.js").read_text(encoding="utf-8")
    host = dict(machine=socket.gethostname(), run=os.getenv("GITHUB_RUN_ID"), harness=os.getenv("GITHUB_SHA"))
    (OUT / "host.json").write_text(json.dumps(host))
    with HTTPServer(("127.0.0.1", 0), Page) as server, (OUT / "batches.jsonl").open("x") as raw:
        server.pages = {"/": b'<!doctype html><meta charset=utf-8><title>String diagnostic</title><body></body>'}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        for pair, labels in enumerate(ORDERS):
            for label in labels:
                print("pair", pair, label, flush=True)
                log = OUT / f"{label}-{pair}.log"
                with log.open("wb") as err, subprocess.Popen(
                    [str(APPS[label].resolve()), "--mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=err, text=True, encoding="utf8",
                ) as proc:
                    try:
                        browser = Browser(proc)
                        browser.call("open", url=url)
                        check(browser.evaluate("document.title") == "String diagnostic", "wrong page")
                        check(browser.evaluate(source) == "mixed text ready", "fixture failed")
                        for cell in order(pair):
                            op, kind, n = cell
                            args = json.dumps([op, n, SEEDS[kind], COUNTS[n]])
                            samples = browser.evaluate(f"window.text47(...{args})")
                            validate(cell, samples)
                            print(json.dumps([pair, label, cell, samples]), file=raw, flush=True)
                    finally:
                        proc.stdin.close()
                        try:
                            proc.wait(timeout=20)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            raise
                check(proc.returncode == 0 and b"panicked at" not in log.read_bytes(), log)
        server.shutdown()


def review():
    print(receipts())
    check(digest(OUT / "mixed_text47.js") == (OUT / "fixture.sha256").read_text().strip(), "fixture hash")
    rows = (OUT / "batches.jsonl").read_text().splitlines()
    expected = [(p, k, list(c)) for p, labels in enumerate(ORDERS) for k in labels for c in order(p)]
    times = {}
    for line, key in zip(rows, expected, strict=True):
        p, k, cell, samples = json.loads(line)
        check((p, k, cell) == key, "wrong pair or cell order")
        times[p, k, tuple(cell)] = validate(tuple(cell), samples)
    with (OUT / "summary.csv").open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["op", "input", "utf16_units", "utf8_bytes", "operations", "pairs",
                         "V_ms", "S_ms", "V_cv_pct", "S_cv_pct", "V_Munits_s", "S_Munits_s",
                         "S_V_throughput_pct", "lower95", "upper95", "S_wins", "min_batch_ms"])
        for cell in CELLS:
            n = cell[2]
            a, b = [[times[i, k, cell] for i in range(len(ORDERS))] for k in "VS"]
            logs = [math.log(x / y) for x, y in zip(a, b, strict=True)]
            center = st.mean(logs)
            half = 2.570582 * st.stdev(logs) / math.sqrt(6)
            mid = [st.median(x) for x in (a, b)]
            cv = [100 * st.stdev(x) / st.mean(x) for x in (a, b)]
            rates = [n * COUNTS[n] / (1000 * t) for t in mid]
            delta = [100 * math.expm1(v) for v in (center, center - half, center + half)]
            writer.writerow([*cell, oracle(*cell)[0], COUNTS[n], 6, *mid, *cv, *rates, *delta,
                             sum(v > 0 for v in logs), min(a + b)])
    print("48 workload cells, six same-host pairs each. Throughput change uses V time divided by S time.")
    print("Each process contributes the median of three batches. Intervals use paired log ratios, df=5.")
    print("Exploratory per-cell intervals. No correction for multiple comparisons or host-to-host variation.")


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "review":
        if len(sys.argv) == 3:
            OUT = Path(sys.argv[2])
        review()
    else:
        check(sys.platform == "linux" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted", "hosted Linux only")
        {"prepare": prepare, "run": run}[mode]()
