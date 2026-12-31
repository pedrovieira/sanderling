"""Measure the GitHub image's preinstalled reference browsers alongside Sanderling.

Use the same pinned source, visible viewport, start button, focus checks and full
result verification for every browser. No WebDriver dependency is installed.
"""
import contextlib
import ctypes
import struct
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

from bench_speedometer import Browser, Page, REVISION, Server, export, require, verify
from bench_windows import ORDERS


def fit_desktop():
    """Use a supported desktop mode on the ephemeral VM without saving settings."""
    require(sys.platform == "win32" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted",
            "Use the hosted Windows runner")
    user = ctypes.WinDLL("user32")
    choices = []
    for i in range(1024):
        # DEVMODEW, including dmSize. Retain the driver's own mode data.
        mode = ctypes.create_string_buffer(220)
        struct.pack_into("<H", mode, 68, len(mode))
        if not user.EnumDisplaySettingsW(None, i, mode):
            break
        bits, w, h = struct.unpack_from("<III", mode, 168)
        if bits == 32 and w >= 1024 and h >= 900:
            choices.append((w*h, w, h, mode))
    if user.GetSystemMetrics(1) < 900:
        for _, w, h, mode in sorted(choices, key=lambda x:x[0]):
            # CDS_TEST, then switch for this session only.
            if user.ChangeDisplaySettingsW(mode, 2) == 0 and user.ChangeDisplaySettingsW(mode, 0) == 0:
                time.sleep(2)
                break
    size = [user.GetSystemMetrics(i) for i in (0, 1)]
    print("Reference desktop", size, flush=True)
    (Path("results") / "display.json").write_text(json.dumps(size), encoding="utf8")
    return size


class Reference(Browser):
    def __init__(self, base, name, desktop):
        self.base = base
        options = {"browserName": name}
        if name == "chrome" and desktop[1] < 900:
            # A single native window leaves room for the viewport on the smallest image.
            options["goog:chromeOptions"] = {"args": ["--app=about:blank"]}
        session = self.send("POST", "/session", {"capabilities": {"alwaysMatch": options}})
        self.base += "/session/" + session["sessionId"]
        self.version = session["capabilities"]["browserVersion"]
        self.name = name

    def send(self, method, path, data=None):
        request = urllib.request.Request(self.base + path, method=method,
            data=json.dumps(data).encode("utf8") if data is not None else None,
            headers={"Content-Type": "application/json; charset=utf-8"})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.load(response)["value"]
        except urllib.error.HTTPError as err:
            raise RuntimeError(path + " " + err.read(1200).decode("utf8", errors="replace")) from err

    def evaluate(self, script):
        if sys.platform == "linux" and script == 'document.querySelector(".start-tests-button").click(); true':
            # Give the visible page the same focus as a user pressing Start.
            element = self.send("POST", "/element", {"using": "css selector", "value": ".start-tests-button"})
            self.send("POST", "/element/" + element["element-6066-11e4-a52e-4f735466cecf"] + "/click", {})
            return True
        if not script.startswith("document.querySelector("):
            script = "return (" + script + ");"
        return self.send("POST", "/execute/sync", {"script": script, "args": []})

    def call(self, name, **args):
        if name == "open":
            return self.send("POST", "/url", {"url": args["url"]})
        if name == "screenshot":
            return {"data": self.send("GET", "/screenshot")}
        raise ValueError(name)

    def size(self, viewport):
        width, height = viewport
        self.call("open", url="about:blank")
        # The hosted desktop can be 1024 x 728. Ask for a standard popup
        # on this blank page when the full tab strip would obscure content.
        metrics = "[innerWidth,innerHeight,outerWidth,outerHeight,screen.availWidth,screen.availHeight]"
        w,h,ow,oh,sw,sh = self.evaluate(metrics)
        self.popup = sh < height + (oh - h)
        if self.popup:
            parent = self.send("GET", "/window")
            self.evaluate(f"!!window.open('about:blank','_blank','popup,width={width},height={height},left=10,top=0')")
            time.sleep(1)
            other, = [h for h in self.send("GET","/window/handles") if h != parent]
            self.send("DELETE", "/window")
            self.send("POST","/window",{"handle":other})
        for _ in range(5):
            time.sleep(.4)
            w,h,ow,oh,sw,sh = self.evaluate(metrics)
            print(self.name,self.version,"popup",self.popup,"dimensions",w,h,ow,oh,sw,sh,flush=True)
            if (w,h)==viewport:
                break
            self.send("POST","/window/rect",{"x":8,"y":0,"width":ow+width-w,"height":oh+height-h})
        require(self.evaluate("[innerWidth,innerHeight,devicePixelRatio]")==[width,height,1],"Viewport did not settle")
        w,h,ow,oh,sw,sh = self.evaluate(metrics)
        require(oh <= sh + 12 and ow <= sw, "Reference window too large for the desktop")
        self.viewport=[width,height,1]
        self.check_focus()


    def check_focus(self):
        if not getattr(self, "window_history", None):
            return super().check_focus()
        state = self.evaluate(
            '[document.visibilityState, document.hasFocus(), innerWidth, innerHeight, devicePixelRatio,'
            ' location.hash, window.benchmarkClient?._measuredValuesList?.length]'
        )
        require(state[0] == "visible" and state[2:5] == self.viewport, "Reference visibility or size changed")
        if not state[1]:
            require(state[5:] == ["#summary", 10], "Reference document lost focus during the test")
        self.window_history()


@contextlib.contextmanager
def watch_desktop(browser, out):
    """Record every active-window transition, including while the benchmark owns focus in an iframe."""
    if sys.platform != "linux":
        yield
        return
    prop = ["xprop", "-root", "_NET_ACTIVE_WINDOW"]
    initial = subprocess.check_output(prop, text=True).strip()
    window = initial.split()[-1]
    require(window.startswith("0x") and int(window, 16), "Reference window is inactive")
    detail = subprocess.check_output(["xprop", "-id", window, "WM_CLASS", "_NET_WM_PID"], text=True)
    pid = int(detail.splitlines()[-1].split()[-1])
    require("google-chrome" in detail.lower() and
            Path(f"/proc/{pid}/exe").resolve() == Path("/opt/google/chrome/chrome").resolve(),
            "Active window does not belong to the measured Chrome process")
    (out / "window.txt").write_text(detail)
    log = out / "active-window.txt"
    with log.open("w") as stream, subprocess.Popen(
        ["stdbuf", "-oL", "xprop", "-root", "-spy", "_NET_ACTIVE_WINDOW"], stdout=stream
    ) as monitor:
        def verify_window():
            lines = log.read_text().splitlines()
            require(monitor.poll() is None and bool(lines) and all(line.strip() == initial for line in lines),
                    "Native active window changed")
        try:
            for _ in range(100):
                if log.stat().st_size:
                    break
                time.sleep(.03)
            verify_window()
            browser.window_history = verify_window
            yield
            verify_window()
        finally:
            browser.window_history = None
            monitor.terminate()
            monitor.wait(timeout=5)


@contextlib.contextmanager
def session(name, out, desktop, viewport):
    location, binary = {"chrome": ("CHROMEWEBDRIVER","chromedriver.exe"),
                        "firefox": ("GECKOWEBDRIVER","geckodriver.exe")}[name]
    if sys.platform == "win32":
        driver = Path(os.environ[location]) / binary
    else:
        executable = shutil.which(Path(binary).stem)
        require(executable, f"Image is missing {binary[:-4]}")
        driver = Path(executable)
    require(driver.is_file(), str(driver))
    with socket.socket() as free:
        free.bind(("127.0.0.1",0))
        port = free.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    args = [driver, f"--port={port}"]
    with (out/"driver.log").open("wb") as log, subprocess.Popen(args,stdout=log,stderr=log) as proc:
        try:
            for _ in range(100):
                require(proc.poll() is None,"Driver exited")
                try:
                    with urllib.request.urlopen(base+"/status",timeout=2) as response:
                        if json.load(response)["value"]["ready"]:
                            break
                except OSError:
                    pass
                time.sleep(.1)
            else:
                raise TimeoutError("Driver did not start")
            browser = Reference(base, name, desktop)
            try:
                browser.size(viewport)
                yield browser
            finally:
                browser.send("DELETE","")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=30)


def reference(name, out, desktop, viewport):
    out.mkdir()
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        expected=export(Path("benchmark"),root)
        with Server(("127.0.0.1",0), lambda *args: Page(*args,directory=root)) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                with session(name, out, desktop, viewport) as browser, watch_desktop(browser, out):
                    try:
                        rows,info=browser.measure(f"http://127.0.0.1:{server.server_port}/",out,compact=viewport == (850, 650))
                    except ValueError:
                        import base64
                        (out / "failed.png").write_bytes(base64.b64decode(browser.call("screenshot")["data"]))
                        print("Failed viewport check", browser.evaluate(
                            "[document.visibilityState,document.hasFocus(),innerWidth,innerHeight,location.hash]"))
                        raise
                    info.update(reference=name,version=browser.version,popup=browser.popup,
                                app_window=name=="chrome" and desktop[1]<900)
            finally:
                server.shutdown()
    require(info["viewport"] == [*viewport, 1], "Reference viewport changed")
    score=verify(rows,expected)
    require(abs(float(info["display"])-score)<.055,"Display mismatch")
    info.update(revision=REVISION,score=score)
    (out/"screen.jpg").rename(out/"screen.png")
    (out/"score.json").write_text(json.dumps(info,indent=2),encoding="utf8")
    # Local driver logs can include temporary paths and connection details.
    (out/"driver.log").unlink()


if __name__=="__main__":
    if sys.platform!="win32" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        sys.exit("Run only on a disposable Windows runner.")
    base=Path("results")
    browsers={"B":"chrome","C":"firefox"}
    paths={"P":Path(os.environ["PREVIEW14"]),"A":Path("engines/engine-inlined/sanderling.exe")}
    hashes={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()}
    require(hashes["P"]=="b7cdde0c0620241cae42b003c1e332098d83806e7519216de7b7c16dd5482b80","Preview 14 differs")
    require(hashes["A"]=="9f8bfa213e3ea38c617713ca99b9297e8cc2b2d366e5c836eb9c4afa37ebef0b","PR differs")
    desktop=fit_desktop()
    versions={}
    for name in browsers.values():
        # Fail early if a driver cannot open a visible window of the right size.
        with session(name, base, desktop, (850, 650)) as browser:
            versions[name]=browser.version
        (base/"driver.log").unlink()
    scores={k:[] for k in "PABC"}
    for i,order in enumerate(ORDERS,1):
        for k in order:
            print("Round",i,k,flush=True)
            out=base/f"round-{i}-{k}"
            if k in browsers:
                reference(browsers[k], out, desktop, (850, 650))
            else:
                subprocess.run([sys.executable,"-u",Path(__file__).with_name("bench_speedometer.py"),
                                "--compact",paths[k],"benchmark",out],check=True)
            info=json.loads((out/"score.json").read_bytes())
            require(info["viewport"]==[850,650,1] and info["revision"]==REVISION,"Invalid measurement")
            if k in paths:
                require(info["sha256"]==hashes[k],"Binary mismatch")
            else:
                require(info["version"]==versions[browsers[k]],"Reference version changed")
            scores[k].append(info["score"])
            print(k,info["score"],flush=True)
    print("Medians",{k:statistics.median(v) for k,v in scores.items()})
