"""Check the exact benchmark binaries against JS, DOM and rendering cases."""

import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from http.server import HTTPServer

from bench_jit import Page
from bench_speedometer import Browser
from bench_windows import applications


SNAPSHOTS = []

CASES = [
    ("j8-native-calls.js", "native calls ok"),
    ("j8-same-value.js", "same value ok"),
    ("j8-array-slices.js", "slice ok"),
    ("j8-host-frames.js", "host frames ok"),
    ("j8-weighted-calls.js", "frames ok"),
    ("j8-packed-tags.js", "packed ok"),
    ("j8-return-values.js", "returns ok"),
    ("j8-shape-transitions.js", "transitions ok"),
    ("j8-secondary-lookup.js", "secondary ok"),
    ("j8-header-paths.js", "paths ok"),
    ("j8-builtin-queries.js", "queries ok"),
    ("j8-loop-helpers.js", "helpers ok"),
    ("j8-call-windows.js", "windows ok"),
    ("j8-string-conversion.js", "conversion ok"),
    ("j8-paired-calls.js", [12288, 8192, 8192, 4096]),
    ("j8-property-keys.js", "keys ok"),
    ("j8-fast-paths.js", [98800, 4701, 2000, 12000]),
    ("j8-dispatch.js", [16384, 8192, 2048, 16444, 58691878]),
    ("j8-cold.js", 112687500),
    ("j8-host-strings.js", "strings ok"),
    ("dom-insertion.js", "insertion ok"),
]


def check(label, build, reference, url):
    log = Path("results") / (label + "-checks.log")
    tests = Path(__file__).resolve().parents[1] / "tests"
    with log.open("wb") as err, subprocess.Popen(
        [str(build.resolve()), "--mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=err, encoding="utf8", text=True, env=dict(os.environ, J8_TRACE_BACKENDS="1"),
    ) as proc:
        try:
            browser = Browser(proc)
            for name, expected in (("line_clamp", "lines ready"), ("root_container", "container ready")):
                browser.call("open", url=url + name)
                value = browser.evaluate("document.title")
                print(label, name, value, flush=True)
                if value != expected:
                    raise ValueError(f"{label} {name} returned {value!r}")
            for visit in range(6):
                browser.call("open", url=url + "tiers" + str(visit))
                if browser.evaluate("document.title") != "tiers ok":
                    raise ValueError(f"{label} failed on script load {visit}")
                for attempt in range(3):
                    if browser.evaluate("window.checkTiers()") != "tiers ok":
                        raise ValueError(f"{label} failed on visit {visit}, attempt {attempt}")
                print(label, "tiers ok", visit, flush=True)
            for name, expected in CASES:
                browser.call("open", url=url)
                value = browser.evaluate((tests / name).read_text(encoding="utf-8-sig"))
                print(label, name, json.dumps(value), flush=True)
                if value != expected:
                    raise ValueError(f"{label} {name} returned {value!r}")
            browser.call("open", url=url)
            for name, title, count in SNAPSHOTS:
                snapshot = json.loads(browser.evaluate((tests / name).read_text(encoding="utf-8-sig")))
                if snapshot["result"] != title or len(snapshot["rows"]) != count:
                    raise ValueError(f"{label} incomplete {name}")
                path = Path("results") / f"{label}-{Path(name).stem}.json"
                path.write_text(json.dumps(snapshot, indent=2), encoding="utf8")
                if label != reference and path.read_bytes() != path.with_name(
                    f"{reference}-{Path(name).stem}.json"
                ).read_bytes():
                    raise ValueError(f"{label} {name} differs from {reference}")
                browser.call("open", url=url)
            geometry_case = (tests / "geometry-mutations.js").read_text(encoding="utf8")
            measured = json.loads(browser.evaluate(geometry_case))
            if len(measured["rows"]) != 59:
                raise ValueError(f"{label} did not finish all geometry mutations")
            snapshot = json.dumps(measured, separators=(",", ":")).encode("utf8")
            path = Path("results") / f"{label}-geometry.json"
            path.write_bytes(snapshot)
            print(label, "geometry", len(measured["rows"]), hashlib.sha256(snapshot).hexdigest(), flush=True)
            if label != reference and path.with_name(f"{reference}-geometry.json").read_bytes() != snapshot:
                raise ValueError(f"{label} geometry changed after mutation")
            browser.call("open", url=url)
            state = json.loads(browser.evaluate(
                (tests / "dom-parser-roots.js").read_text(encoding="utf-8-sig")
            ))
            image = base64.b64decode(browser.call("screenshot")["data"], validate=True)
            geometry = json.loads(browser.evaluate("""JSON.stringify(Array.from(document.body.querySelectorAll("*"), el => {
    const b = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return [el.tagName, b.x, b.y, b.width, b.height, s.color, s.borderLeftWidth];
}))"""))
            if len(geometry) < 30 or len(image) < 5000 or not image.startswith(b"\xff\xd8"):
                raise ValueError("Incomplete render")
            capture = json.dumps([state, geometry], indent=2).encode("utf8")
            for ext, data in (("json", capture), ("jpg", image)):
                file = Path("results") / f"{label}-fragment.{ext}"
                file.write_bytes(data)
                print(file, hashlib.sha256(data).hexdigest(), flush=True)
                if label != reference:
                    stock = file.with_name(f"{reference}-fragment.{ext}")
                    if stock.read_bytes() != data:
                        raise ValueError(f"{file} differs from {stock}")
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
    if proc.returncode or b"panicked at" in log.read_bytes():
        raise RuntimeError(f"{label} failed to exit normally")
    for line in log.read_text(encoding="utf8", errors="replace").splitlines():
        if "J8 compiled optimized" in line:
            print(label, line, flush=True)


def verify_apps(builds):
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        sys.exit("Run these checks on the hosted VM.")
    with HTTPServer(("127.0.0.1", 0), Page) as server:
        server.pages = {"/": b"<!doctype html><title>Property checks</title><body></body>"}
        script = Path(__file__).resolve().parents[1] / "tests" / "j8-recompiled.js"
        for name in ("line_clamp", "root_container"):
            server.pages["/" + name] = (script.parent / "pages" / (name + ".html")).read_bytes()
        page = (b"<!doctype html><meta charset=utf-8><title>Loading</title><body><script>"
                + script.read_bytes() + b"</script>")
        for visit in range(6):
            server.pages[f"/tiers{visit}"] = page
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for label, build in builds.items():
                check(label, build, next(iter(builds)), f"http://127.0.0.1:{server.server_port}/")
        finally:
            server.shutdown()


if __name__ == "__main__":
    if sys.platform == "linux" and sys.argv[1:] in (["--tiers"], ["--tags"], ["--cold"], ["--paths"], ["--dispatch"], ["--host"], ["--arrays"], ["--geometry"], ["--runtime"], ["--confirm"]):
        keys = {"--tiers": "RJDS", "--tags": "RJT", "--cold": "RJLH", "--paths": "RJPF", "--dispatch": "RJPF", "--host": "RJPF", "--arrays": "RJPF", "--geometry": "RJPF", "--runtime": "RJPF", "--confirm": "RJPF"}[sys.argv[1]]
        verify_apps({k: Path("engines")/k/"sanderling" for k in keys})
    elif sys.platform == "win32":
        verify_apps(applications())
    else:
        sys.exit("Unsupported test configuration.")
