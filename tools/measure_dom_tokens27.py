"""Compare DOM token storage on the existing card page and a whitespace control."""
import argparse
from http.server import HTTPServer
import json
from math import isfinite
import os
from pathlib import Path
from statistics import mean
import subprocess
from threading import Thread

from navigation_controls import estimate, fingerprint, HASHES as ORIGINAL, HOSTS, require, RESOURCES


HASHES = {**ORIGINAL, "D": "d8f57051a51556b4e10c877d8b8e7f0efc03d7269fad0a3d059bfd767fe89ec9"}
PAGES = {
    "app": (2153, "d94acdbab47e21c8c9f950da56fdf35a14a35bddcd45a1127bf45c1039077678"),
    "spaces": (2157, "ec763e16abdd14532003882610a5cf55aa3f5f137b5766decaebefb7dd21193f"),
}
PHASES = ("prepare", "replace", "first_layout", "sort", "redraw_layout", "class_changes", "restyle")
ORDERS = ("W C D E", "C E W D", "E D C W", "D W E C")
PAIRS = ("DE", "DC", "DW")
BLOCKS = 8
OUT = Path("dom-token-costs")


def pages():
    from bench_engine import workload
    original, names, answers = workload("layout")
    require(tuple(names) == PHASES and answers == ["app ready"] * 7, "Layout workload changed")
    padded = original
    for literal, changed in ((b'card.className = "card"', b'card.className = " card "'),
                             (b'class="row"', b'class=" row "')):
        require(padded.count(literal) == 1, "Class assignment changed")
        padded = padded.replace(literal, changed)
    return {"app": original, "spaces": padded}


def schedule(host):
    for block in range(BLOCKS):
        for page in (("app", "spaces") if (block + host) % 2 == 0 else ("spaces", "app")):
            for label in ORDERS[(block + host + 2 * (page == "spaces")) % 4].split():
                yield block, page, label


def check_pages(fixtures):
    require({p: (len(data), fingerprint(data)) for p, data in fixtures.items()} == PAGES, "Page identity")


def costs(raw, url):
    require(raw["url"] == url, "Wrong navigation")
    values = json.loads(raw["title"])
    require(len(values) == len(PHASES) and all(v[1] == "app ready" for v in values), "Layout checks")
    times = {k: v[0] for k, v in zip(PHASES, values, strict=True)}
    times["load"] = raw["load_ms"]
    require(times["load"] > 0 and all(isfinite(v) and v >= 0 for v in times.values()), "Clocks")
    return times


def record(host):
    from bench_jit import Page
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted only")
    fixtures = pages()
    check_pages(fixtures)
    apps = {label: Path("engines", label, "sanderling").resolve(strict=True) for label in HASHES}
    for label, exe in apps.items():
        require(fingerprint(exe.read_bytes()) == HASHES[label], "Executable differs: " + label)
        for name, digest in RESOURCES.items():
            require(fingerprint((exe.parent / name).read_bytes()) == digest, "Resources")
    requests = []

    class Served(Page):
        def do_GET(self):
            if self.path == "/page":
                requests.append(fingerprint(self.server.pages[self.path]))
            super().do_GET()

    OUT.mkdir(exist_ok=True)
    for name, data in fixtures.items():
        (OUT / (name + ".html")).write_bytes(data)
    env = os.environ.copy()
    for key in ("J8_TRACE_JIT", "J8_ADAPTIVE_JIT", "SANDERLING_SLOW_STEPS", "SANDERLING_PROCESSES"):
        env.pop(key, None)
    with HTTPServer(("127.0.0.1", 0), Served) as server, (OUT / "rows.jsonl").open("x") as log:
        url = f"http://127.0.0.1:{server.server_port}/page"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for block, page, label in schedule(host):
                server.pages = {"/page": fixtures[page]}
                requests.clear()
                result = subprocess.run([apps[label], "--measure", url], env=env, capture_output=True, check=True, timeout=60)
                require(b"panicked at" not in result.stderr and requests == [PAGES[page][1]], "Request or browser failure")
                raw = json.loads(result.stdout)
                costs(raw, url)
                print(json.dumps(dict(block=block, page=page, label=label, raw=raw, http=requests[:])), file=log, flush=True)
        finally:
            server.shutdown()
            thread.join()
    meta = dict(host=host, url=url, run=os.environ["GITHUB_RUN_ID"], revision=os.environ["GITHUB_SHA"],
                image=os.environ["ImageVersion"], hashes=HASHES, source=fingerprint(Path(__file__).read_bytes()))
    (OUT / "meta.json").write_text(json.dumps(meta))


def review(folders):
    workers = {}
    cohorts = set()
    for folder in folders:
        meta = json.loads((folder / "meta.json").read_bytes())
        host = meta["host"]
        require(host in range(HOSTS) and host not in workers and meta["hashes"] == HASHES, "Worker identity")
        cohorts.add((meta["run"], meta["revision"], meta["source"]))
        require(meta["source"] == fingerprint(Path(__file__).read_bytes()), "Recorder identity")
        check_pages({key: (folder / (key + ".html")).read_bytes() for key in PAGES})
        rows = [json.loads(line) for line in (folder / "rows.jsonl").read_bytes().splitlines()]
        require([(r["block"], r["page"], r["label"]) for r in rows] == list(schedule(host)), "Order")
        samples = {}
        for r in rows:
            require(r["http"] == [PAGES[r["page"]][1]], "Wrong response")
            samples[r["block"], r["page"], r["label"]] = costs(r["raw"], meta["url"])
        result = {}
        for a, b in PAIRS:
            for page in PAGES:
                for metric in (*PHASES, "load"):
                    diffs = [samples[i,page,a][metric] - samples[i,page,b][metric] for i in range(BLOCKS)]
                    result[a+b,page,metric] = mean(diffs)
        workers[host] = result
    require(set(workers) == set(range(HOSTS)) and len(cohorts) == 1, "Incomplete worker group")
    effects = {"/".join(key): estimate([workers[h][key] for h in range(HOSTS)]) for key in workers[0]}
    contrast = estimate([workers[h]["DE","app","prepare"] - workers[h]["DE","spaces","prepare"] for h in range(HOSTS)])
    return dict(run=next(iter(cohorts))[0], visits=HOSTS*BLOCKS*len(PAGES)*len(HASHES),
                effects=effects, class_preparation_contrast=contrast)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--host", type=int, choices=range(HOSTS))
    group.add_argument("--review", type=Path, nargs=HOSTS)
    args = parser.parse_args()
    if args.review:
        print(json.dumps(review(args.review), indent=2))
    else:
        record(args.host)
