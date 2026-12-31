"""Measure fresh-process launch to a checked document on ordinary packaged browsers."""
import argparse
import base64
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import socket
from statistics import mean
import subprocess
import tempfile
import threading
from time import perf_counter_ns

from bench_speedometer import Browser, require


NAMES = "RWVL"
EXPECTED = {
    "R": "2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79",
    "W": "3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6",
    "V": "a7d8fc77f4900a5897d4f9ca1550afc2c3ee73739d8ca6e76ad19dc6ef1b4940",
}


class Page(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


def launch(exe, url, log_path):
    with tempfile.TemporaryDirectory() as tmp, log_path.open("wb") as log:
        home = Path(tmp).resolve()
        env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / "config"),
                   XDG_CACHE_HOME=str(home / "cache"), XDG_DATA_HOME=str(home / "data"))
        start = perf_counter_ns()
        with subprocess.Popen([exe.resolve(), "--mcp", "--show"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf8", env=env) as proc:
            try:
                browser = Browser(proc)
                ready = perf_counter_ns()
                browser.call("open", url=url)
                state = browser.evaluate("[document.title,location.href,document.visibilityState,innerWidth,innerHeight,devicePixelRatio,progress()]")
                shown = perf_counter_ns()
                require(state == ["journal ready", url, "visible", 1280, 900, 1, [-1, 250, 72]], str(state))
                pixels = base64.b64decode(browser.call("screenshot")["data"], validate=True)
                require(len(pixels) > 5000 and pixels.startswith(b"\xff\xd8"), "Missing journal frame")
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    raise
        require(proc.returncode == 0 and b"panicked at" not in log_path.read_bytes(), "Browser terminated unexpectedly")
    return {"ready_ms": (ready-start)/1e6, "document_ms": (shown-start)/1e6,
            "navigation_ms": (shown-ready)/1e6, "frame_bytes": len(pixels)}


def orders(host):
    # A four-treatment Williams square balances position and preceding browser.
    for cycle in range(2):
        for row in range(4):
            shift = (row + host) % 4
            order = [NAMES[(step + shift) % 4] for step in (0, 1, 3, 2)]
            yield order if not cycle else order[::-1]


def measure(host, out):
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "Requires a hosted VM")
    out.mkdir()
    hashes = json.loads(Path("engines/hashes.json").read_text())
    candidate, filename = Path("candidate/builds.sha256").read_text().split()
    require(filename == "sanderling" and hashes == dict(EXPECTED, L=candidate), "Unexpected control hashes")
    apps = {k: Path("engines", k, "sanderling") for k in NAMES}
    for key, app in apps.items():
        require(sha256(app.read_bytes()).hexdigest() == hashes[key], f"Wrong image for {key}")
    pages = Path(__file__).resolve().parent / "training"
    fixture = sha256((pages / "journal.html").read_bytes()).hexdigest()
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Page, directory=str(pages))) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/journal.html"
        try:
            for key in list(orders(host))[0]:
                launch(apps[key], url, out / f"warm-{key}.log")
            rows = []
            for block, keys in enumerate(orders(host)):
                for position, key in enumerate(keys):
                    timings = launch(apps[key], url, out / f"{block}-{key}.log")
                    rows.append(dict(block=block, position=position, browser=key, **timings))
        finally:
            server.shutdown()
    receipt = dict(host=host, machine=socket.gethostname(), hashes=hashes, fixture=fixture, rows=rows)
    (out/"startup.json").write_text(json.dumps(receipt, indent=2) + "\n")


def review(paths):
    receipts = [json.loads(p.read_text()) for p in paths]
    require(len(receipts) == 4 and {r["host"] for r in receipts} == set(range(4)), "Incomplete host set")
    require(all(r["hashes"] == receipts[0]["hashes"] and r["fixture"] == receipts[0]["fixture"] for r in receipts),
            "Different binaries or page")
    for r in receipts:
        expected = [(i, p, k) for i, keys in enumerate(orders(r["host"])) for p, k in enumerate(keys)]
        require([(x["block"], x["position"], x["browser"]) for x in r["rows"]] == expected, "Changed block order")
        require(all(x[m] > 0 for x in r["rows"] for m in ["ready_ms", "document_ms", "navigation_ms"]), "Invalid timing")
    effects = {}
    for ref in "VWR":
        effects[ref] = {}
        for metric in ["document_ms", "ready_ms", "navigation_ms"]:
            hosts = []
            for r in receipts:
                values = {(x["block"], x["browser"]): x[metric] for x in r["rows"]}
                hosts.append(mean(math.log(values[b, "L"]/values[b, ref]) for b in range(8)))
            avg = mean(hosts)
            err = 3.182446305 * math.sqrt(sum((v-avg)**2 for v in hosts) / 12)
            effects[ref][metric] = [100*math.expm1(x) for x in (avg, avg-err, avg+err)]
    print(json.dumps(dict(launches=128, effects=effects), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--host", type=int, choices=range(4))
    choice.add_argument("--review", type=Path, nargs=4)
    args = parser.parse_args()
    if args.host is None:
        review(args.review)
    else:
        measure(args.host, Path("startup"))
