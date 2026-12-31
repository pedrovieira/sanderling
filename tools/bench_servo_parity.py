"""Compare detached CSS declarations and fractional canvas edges on the actual packages."""
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import zlib
from http.server import HTTPServer

from bench_jit import Page
from bench_speedometer import Browser, require
from bench_targeted import rgb_frame


HTML = b"""<!doctype html><meta charset="utf-8"><style>body{margin:0;background:white}
canvas{position:absolute;left:-.5px;top:0;width:100px;height:20px;image-rendering:pixelated}
</style><canvas width="4" height="1"></canvas><script>
const ctx = document.querySelector('canvas').getContext('2d');
ctx.fillStyle = 'red'; ctx.fillRect(0, 0, 1, 1);
ctx.fillStyle = 'blue'; ctx.fillRect(1, 0, 3, 1);
function declarations(markup) {
    const doc = new DOMParser().parseFromString(markup, 'text/html');
    const style = doc.body.firstElementChild.style;
    style.setProperty('width', '12');
    const width = style.width;
    style.cssText = 'height: 13';
    return [doc.compatMode, width, style.height];
}
window.state = [document.compatMode, declarations('<div></div>'),
                declarations('<!doctype html><div></div>')];
</script>"""


def capture(exe, url, folder):
    folder.mkdir(parents=True)
    with (folder / "browser.log").open("wb") as log, subprocess.Popen(
        [str(exe.resolve()), "--mcp", "--show"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=log, text=True, encoding="utf8",
    ) as proc:
        try:
            browser = Browser(proc)
            browser.call("open", url=url)
            browser.viewport = browser.evaluate("[innerWidth, innerHeight, devicePixelRatio]")
            require(browser.viewport == [1280, 900, 1], "Unexpected viewport")
            browser.check_focus()
            state = browser.evaluate("window.state")
            require(state[0] == "CSS1Compat" and state[1][0] == "BackCompat" and
                    state[2][0] == "CSS1Compat", "Document modes missing")
            time.sleep(.8)
            frame = rgb_frame(1280, 900)
            time.sleep(.3)
            require(frame == rgb_frame(1280, 900), "Unstable canvas frame")
            y = 10
            row = [frame[3*(1280*y+x):3*(1280*y+x+1)] for x in range(110)]
            blue = next((i for i, pixel in enumerate(row) if pixel[2] > 220 and pixel[0] < 30), None)
            require(blue is not None and row[5][0] > 220 and row[5][2] < 30, "Canvas paint missing")
            (folder / "frame.rgb.zlib").write_bytes(zlib.compress(frame))
            detail = dict(declarations=state, first_blue=blue)
            (folder / "state.json").write_text(json.dumps(detail), encoding="utf8")
            return detail, frame
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
            require(proc.returncode == 0, "Browser failed to exit cleanly")


def compare(apps, *, strict=True):
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted Linux only")
    folder = Path("results/servo-parity")
    with HTTPServer(("127.0.0.1", 0), Page) as server:
        server.pages = {"/": HTML}
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            records = {k: capture(exe, f"http://127.0.0.1:{server.server_port}/", folder/k)
                       for k, exe in apps.items()}
        finally:
            server.shutdown()
            thread.join()
    baseline, pixels = records["R"]
    result = {k: dict(**state, same_css=state["declarations"] == baseline["declarations"],
                      same_frame=frame == pixels) for k, (state, frame) in records.items()}
    print(json.dumps(result), flush=True)
    (folder / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    if strict:
        require(all(r["same_css"] and r["same_frame"] for r in result.values()), "Servo parity mismatch")
