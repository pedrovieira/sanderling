"""Hosted browser checks for ordinary and shared J8 calls.

Place this beside bench_shapes.py and place j8-portable-calls.js in tests/ or
beside this file. Example from the hosted working directory

  python3 harness/tools/portable_gate37.py R=engines/R/sanderling P=engines/P/sanderling --shapes

Use --probe only with a separate instrumented executable built by portable_probe37.py.
"""
import argparse
from hashlib import sha256
from http.server import HTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import threading

from bench_jit import Page
from bench_speedometer import Browser


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def digest(path):
    result = sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1 << 20), b""):
            result.update(chunk)
    return result.hexdigest()


def run(exe, label, url, probe, visits):
    suffix = "-" + (probe or "clean")
    log = Path("results") / (label + "-portable37" + suffix + ".log")
    env = dict(os.environ, J8_TRACE_BACKENDS="1")
    env.pop("J8_PORTABLE37_PROBE", None)
    if probe:
        env["J8_PORTABLE37_PROBE"] = probe
    rows = []
    with log.open("wb") as err, subprocess.Popen(
            [str(exe.resolve()), "--mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=err, encoding="utf8", text=True, env=env) as proc:
        watchdog = threading.Timer(300, proc.kill)
        watchdog.daemon = True
        watchdog.start()
        try:
            browser = Browser(proc)
            for visit in range(visits):
                browser.call("open", url=url + "calls" + str(visit))
                results = []

                def check(script, expected):
                    value = browser.evaluate(script)
                    require(value == expected, f"{label} visit {visit} {script} returned {value!r}, expected {expected!r}")
                    results.append(value)

                check("document.title", "portable " + str(visit))
                for n in (32768, 32768, 32768):
                    check(f"window.warm37({n})", n * (51 + 6 * visit))
                check("window.pressure37(131072)", 131071)
                check("window.warm37(16384)", 16384 * (51 + 6 * visit))
                check("window.cases37()", "portable calls ok")
                check("window.realm37()", "realms ok")
                check("window.warm37(8192)", 8192 * (51 + 6 * visit))
                rows.append(results)
                print(label, probe or "clean", "visit", visit, "checks passed", flush=True)
        finally:
            try:
                proc.stdin.close()
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
            finally:
                watchdog.cancel()
    data = log.read_bytes()
    require(proc.returncode == 0 and b"panicked at" not in data, f"{label} failed, see {log}")
    result = dict(binary_sha256=digest(exe), log_sha256=digest(log), visits=rows)
    if probe:
        import portable_probe37
        result["probe"] = portable_probe37.review(data, probe)
    else:
        require(b"PORTABLE37 " not in data, "Use an uninstrumented browser for the clean gate")
    path = log.with_suffix(".json")
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(path, flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apps", nargs="+", metavar="LABEL=EXECUTABLE")
    parser.add_argument("--shapes", action="store_true", help="also run the existing browser and rendering checks")
    parser.add_argument("--probe", action="store_true", help="run diagnostic builds in four modes")
    args = parser.parse_args()
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "Use a hosted runner")
    require(not (args.probe and args.shapes), "Run --shapes only on clean binaries")
    builds = {}
    for item in args.apps:
        key, _, path = item.partition("=")
        require(re.fullmatch(r"[A-Za-z0-9_-]+", key) and key not in builds and Path(path).is_file(), item)
        builds[key] = Path(path)
    here = Path(__file__).resolve().parent
    script = next((d / "j8-portable-calls.js" for d in (here, here.parent / "tests")
                   if (d / "j8-portable-calls.js").is_file()), None)
    require(script, "Missing j8-portable-calls.js")
    js = script.read_bytes()
    require(len(js) > 1000 and b"</script" not in js.lower(), "Unexpected fixture")
    print("Fixture", sha256(js).hexdigest(), flush=True)
    Path("results").mkdir(exist_ok=True)
    if args.shapes:
        import bench_shapes
        bench_shapes.verify_apps(builds)
    page = b"<!doctype html><meta charset=utf-8><title>Loading</title><body><script>" + js + b"</script>"
    visits = 6
    with HTTPServer(("127.0.0.1", 0), Page) as server:
        server.pages = {f"/calls{i}": page for i in range(visits)}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            reference = None
            for key, exe in builds.items():
                for mode in (("normal", "budget", "null", "mismatch") if args.probe else (None,)):
                    result = run(exe, key, f"http://127.0.0.1:{server.server_port}/", mode, visits)
                    if reference is None:
                        reference = result
                    else:
                        require(result == reference, f"Result differs for {key}")
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
