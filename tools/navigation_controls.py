"""Measure fresh report navigation and two script-free controls on hosted Linux."""
import argparse
from collections import defaultdict
from hashlib import sha256
from http.server import HTTPServer
from itertools import permutations
import json
from math import isfinite, sqrt
import os
from pathlib import Path
from statistics import mean, stdev
import subprocess
import threading


HASHES = {
    "W": "3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6",
    "C": "06110d72f568674b10eead230aaa4b8e2bbd86a08eb3ceed2af0a52246205a3f",
    "E": "50866a3e95c5afce07d8d216c179d8ebaeb8a0042ecb787b165edb50cbac4377",
}
PAGES = {
    "blank": (37, "fdfd5f8a916019993789fe009ed470aa2165b2d8fb40b79bf965a007bedd014f"),
    "padded": (2398, "ffe3a8e07c71b9296f7b69b4c546dcf3b9410f400a53ff01d5a3e30d05aec866"),
    "reports": (2398, "f1020c58a62618bd8376b1fd2d49837d79e8695e112fbe429f18302e550e0edb"),
}
RESOURCES = {
    "lists/easylist.txt": "5e7ce5b85bbead7c716f55c8ee1f56df58ad1c09c936efbd9ebc399dfa216552",
    "lists/easyprivacy.txt": "32dcf24e22c96b641ce7a18702334dd826151389bdc9f473cadc6e123985db58",
    "lists/README.txt": "49212ab986a2b4add8e0d14086d079a2dced69ca5b49f25efd24fc312fb9c6bb",
    "extensions/README.txt": "0a41613dbe48be6743218abd7189464657b809bcdf85568eaa8bc79a8393cfc2",
}
HOSTS = 6
BLOCKS = 12
OUT = Path("navigation")
PAIRS = ("EW", "EC", "CW")


def require(value, message):
    if not value:
        raise ValueError(message)


def fingerprint(data):
    return sha256(data).hexdigest()


def schedule(host):
    page_orders = list(permutations(PAGES))
    app_orders = list(permutations(HASHES))
    for block in range(BLOCKS):
        for page in page_orders[(block + host) % 6]:
            index = list(PAGES).index(page)
            for app in app_orders[(block + host + 2 * index) % 6]:
                yield block, page, app


def check_fixtures(pages):
    for name, data in pages.items():
        require((len(data), fingerprint(data)) == PAGES[name], "Wrong fixture " + name)
    require(set(pages) == set(PAGES), "Fixture coverage")


def fixtures():
    from bench_engine import workload
    reports, _, answers = workload("reports")
    require(answers == [[6000, 1000, 2000, 600]], "Report oracle")
    blank = b"<!doctype html><title>control</title>"
    padding = b" " * (len(reports) - len(blank) - 7)
    pages = {"blank": blank, "padded": blank + b"<!--" + padding + b"-->", "reports": reports}
    check_fixtures(pages)
    return pages


def intervals(page, measured):
    costs = {k: measured[k] for k in ("load_ms", "startup_ms")}
    if page == "reports":
        (calculation, answer), = json.loads(measured["title"])
        require(answer == [6000, 1000, 2000, 600], "Wrong report totals")
        costs.update(calculation=calculation, outside=costs["load_ms"] - calculation)
    else:
        require(measured["title"] == "control", "Wrong static title")
    require(all(isfinite(v) and v > 0 for v in costs.values()), "Invalid clock")
    return costs


def collect(host):
    from bench_jit import Page
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and host in range(HOSTS), "Hosted only")
    pages = fixtures()
    OUT.mkdir(exist_ok=True)
    for name, data in pages.items():
        (OUT / (name + ".html")).write_bytes(data)
    apps = {label: Path("engines", label, "sanderling").resolve(strict=True) for label in HASHES}
    for label, app in apps.items():
        require(fingerprint(app.read_bytes()) == HASHES[label], "Executable identity")
        for name, digest in RESOURCES.items():
            require(fingerprint((app.parent / name).read_bytes()) == digest, "Resource identity")
    visit_counts = []

    class Served(Page):
        def do_GET(self):
            if self.path == "/page":
                visit_counts.append(fingerprint(self.server.pages["/page"]))
            super().do_GET()

    env = dict(os.environ)
    for key in ("J8_ADAPTIVE_JIT", "J8_TRACE_JIT", "SANDERLING_SLOW_STEPS", "SANDERLING_PROCESSES"):
        env.pop(key, None)
    with HTTPServer(("127.0.0.1", 0), Served) as server, (OUT / "rows.jsonl").open("w") as log:
        url = f"http://127.0.0.1:{server.server_port}/page"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for block, page, app in schedule(host):
                server.pages = {"/page": pages[page]}
                visit_counts.clear()
                result = subprocess.run([apps[app], "--measure", url], env=env, capture_output=True, timeout=45, check=True)
                require(b"panicked at" not in result.stderr and visit_counts == [PAGES[page][1]], "Request failure")
                measured = json.loads(result.stdout)
                require(measured["url"] == url, "Unexpected URL")
                intervals(page, measured)
                print(json.dumps(dict(block=block, page=page, app=app, http=visit_counts[:], raw=measured)), file=log, flush=True)
        finally:
            server.shutdown()
    meta = dict(host=host, url=url, hashes=HASHES, resources=RESOURCES, run=os.environ["GITHUB_RUN_ID"],
                revision=os.environ["GITHUB_SHA"], image=os.environ["ImageVersion"], source=fingerprint(Path(__file__).read_bytes()))
    (OUT / "meta.json").write_text(json.dumps(meta))


def estimate(values):
    require(len(values) == HOSTS, "Incomplete worker group")
    delta = mean(values)
    half = 2.570581836 * stdev(values) / sqrt(HOSTS)
    return dict(ms=delta, low=delta-half, high=delta+half, workers=values)


def review(folders):
    groups = defaultdict(dict)
    seen, urls, runs = set(), set(), set()
    for folder in folders:
        meta = json.loads((folder / "meta.json").read_bytes())
        host = meta["host"]
        require(host not in seen and host in range(HOSTS), "Duplicate worker")
        seen.add(host)
        runs.add((meta["run"], meta["revision"], meta["source"]))
        urls.add(meta["url"])
        require(meta["hashes"] == HASHES and meta["resources"] == RESOURCES, "Wrong packages")
        check_fixtures({p: (folder / (p + ".html")).read_bytes() for p in PAGES})
        rows = [json.loads(line) for line in (folder / "rows.jsonl").read_bytes().splitlines()]
        require([(r["block"], r["page"], r["app"]) for r in rows] == list(schedule(host)), "Order or coverage")
        readings = {}
        for row in rows:
            page, app, block = row["page"], row["app"], row["block"]
            require(row["raw"]["url"] == meta["url"] and row["http"] == [PAGES[page][1]], "Response differs")
            for metric, value in intervals(page, row["raw"]).items():
                readings[page, block, app, metric] = value
        for a, b in PAIRS:
            for page, metric in sorted({(k[0], k[3]) for k in readings}):
                deltas = [readings[page, block, a, metric] - readings[page, block, b, metric] for block in range(BLOCKS)]
                groups[a+b, page, metric][host] = mean(deltas)
    require(len(seen) == HOSTS and len(runs) == 1, "Mixed run or absent worker")
    contrasts = {}
    for pair in PAIRS:
        for page1, metric1, page2 in (("padded","load_ms","blank"),("reports","outside","padded")):
            values = [groups[pair,page1,metric1][h] - groups[pair,page2,"load_ms"][h] for h in range(HOSTS)]
            contrasts[f"{pair}/{page1}-{page2}"] = estimate(values)
    effects = {"/".join(key): estimate([values[h] for h in range(HOSTS)]) for key,values in groups.items()}
    return dict(run=next(iter(runs))[0], visits=HOSTS*BLOCKS*len(HASHES)*len(PAGES), effects=effects, contrasts=contrasts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--host", type=int, choices=range(HOSTS))
    mode.add_argument("--review", type=Path, nargs=HOSTS)
    args = parser.parse_args()
    if args.review:
        print(json.dumps(review(args.review), indent=2))
    else:
        collect(args.host)
