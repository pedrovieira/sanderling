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
    page_log = log.with_suffix(".page.log")
    page_log.write_bytes(b"")
    env = dict(os.environ, J8_TRACE_BACKENDS="1", SANDERLING_PAGE_ERRORS=str(page_log.resolve()))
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
    page_data = page_log.read_bytes()
    data = log.read_bytes() + b"\n" + page_data
    require(proc.returncode == 0 and b"panicked at" not in data, f"{label} failed, see {log}")
    result = dict(binary_sha256=digest(exe), log_sha256=digest(log), page_sha256=digest(page_log), visits=rows)
    if probe:
        import portable_probe37
        require(b"PORTABLE37 install " in page_data, f"No page-process installations in {page_log}")
        result["probe"] = portable_probe37.review(data, probe)
    else:
        require(b"PORTABLE37 " not in data, "Use an uninstrumented browser for the clean gate")
    path = log.with_suffix(".json")
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(path, flush=True)
    return rows


def fixture(js, mode):
    # Only this synthetic fixture gets a suffix. Keep each script identical
    # across its six visits so both compilation and cache reuse are exercised.
    if mode:
        import portable_probe37
        require(mode in portable_probe37.MODES, "Invalid fixture mode")
        for function in portable_probe37.NAMES:
            name = function.encode("ascii")
            require(js.count(b"function " + name + b"(") == 1, f"Missing declaration for {function}")
            js, count = re.subn(rb"\b" + name + rb"\b", name + b"_" + mode.encode("ascii"), js)
            require(count >= 2, f"No call sites for {function}")
    return b"<!doctype html><meta charset=utf-8><title>Loading</title><body><script>" + js + b"</script>"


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
    visits = 6
    modes = ("normal", "budget", "null", "mismatch") if args.probe else (None,)
    with HTTPServer(("127.0.0.1", 0), Page) as server:
        server.pages = {}
        for mode in modes:
            page = fixture(js, mode)
            for i in range(visits):
                server.pages[f"/{mode or 'clean'}/calls{i}"] = page
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            reference = None
            for key, exe in builds.items():
                for mode in modes:
                    result = run(exe, key, f"http://127.0.0.1:{server.server_port}/{mode or 'clean'}/", mode, visits)
                    if reference is None:
                        reference = result
                    else:
                        require(result == reference, f"Result differs for {key}")
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
