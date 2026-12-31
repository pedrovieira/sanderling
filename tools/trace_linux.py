"""Attribute Speedometer action times on a disposable Linux VM. Never store a score."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from bench_speedometer import Browser, Page, Server, export, require, verify


def threads(pid):
    # Limit the sample to the browser we started and its own child processes.
    seen = set()
    pending = [pid]
    while pending:
        group = pending.pop()
        if group in seen:
            continue
        seen.add(group)
        path = Path(f"/proc/{group}/task")
        try:
            tasks = list(path.iterdir())
        except FileNotFoundError:
            continue
        for task in tasks:
            try:
                pending.extend(map(int, (task / "children").read_bytes().split()))
                yield group, int(task.name), (task / "comm").read_text().strip()
            except (FileNotFoundError, ProcessLookupError):
                continue


def sample(pid, done):
    # Record only changes. The unit of both scheduler counters is nanoseconds.
    before = {}
    names = {}
    last_refresh = 0
    handles = {}
    with open("results/scheduler.jsonl", "w") as log:
        try:
            while not done.is_set():
                start = time.monotonic()
                if start - last_refresh >= .15:
                    latest = set()
                    for group, tid, name in threads(pid):
                        latest.add(tid)
                        if tid not in handles:
                            try:
                                handles[tid] = open(f"/proc/{group}/task/{tid}/schedstat", "rb", buffering=0)
                            except (FileNotFoundError, ProcessLookupError):
                                continue
                        if names.get(tid) != name:
                            print(json.dumps(["name", group, tid, name]), file=log)
                            names[tid] = name
                    for tid in handles.keys() - latest:
                        handles.pop(tid).close()
                        before.pop(tid, None)
                    last_refresh = start
                changes = []
                previous = time.time_ns()
                for tid, handle in handles.items():
                    try:
                        raw = os.pread(handle.fileno(), 128, 0)
                    except (FileNotFoundError, ProcessLookupError):
                        continue
                    if not raw:
                        continue
                    current = tuple(map(int, raw.split()))
                    if current != before.get(tid):
                        changes.append((tid, *current))
                        before[tid] = current
                print(json.dumps(["tick", previous, time.time_ns(), changes], separators=(",", ":")), file=log)
                done.wait(max(.001, .005 - (time.monotonic() - start)))
        finally:
            for handle in handles.values():
                handle.close()


def timeline(browser, out):
    origin, count = browser.evaluate(
        '[performance.timeOrigin, performance.getEntriesByType("measure").length]'
    )
    items = []
    for i in range(0, count, 40):
        items += browser.evaluate(
            f'performance.getEntriesByType("measure").slice({i},{i+40})'
            '.map(e => [e.name, e.startTime, e.duration])'
        )
    require(len(items) == count and count >= 1160, "Incomplete action timing")
    (out/"timeline.json").write_text(json.dumps([origin, items]))
    print(count, "performance measures")


class Diagnostic(Browser):
    profiling = False
    profiler = None

    def start_profiler(self):
        # Wait for the script process handling the actual page. Auxiliary
        # processes, such as the proxy resolver, can exit during startup.
        for _ in range(50):
            ids = {group for group, _, name in threads(self.proc.pid) if name.startswith("Script#")}
            if ids:
                break
            time.sleep(.1)
        require(len(ids) == 1, f"Expected one script process, saw {ids}")
        self.profile_pid = ids.pop()
        targets = str(self.profile_pid)
        print("Profiling browser script process", targets)
        perf = Path(os.environ["PERF"]).resolve(strict=True)
        require(perf.name == "perf" and perf.is_relative_to("/usr/lib")
                and perf.stat().st_uid == 0, "Expected the system profiler")
        args = ["sudo", "-n", str(perf), "record", "--clockid", "mono",
                "-e", "cpu-clock:u", "-c", "1000003", "-p", targets, "-o", "-"]
        with open("browser.perf", "wb") as samples:
            self.profiler = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=samples)
        time.sleep(.5)
        require(self.profiler.poll() is None, "Profiler failed at startup")

    def call(self, name, **args):
        value = super().call(name, **args)
        if self.profiling and name == "open" and self.profiler is None:
            self.start_profiler()
        return value

    def request(self, method, params):
        # A profiler may print a startup banner before the first MCP reply.
        if method != "initialize":
            return super().request(method, params)
        self.seq += 1
        message = dict(jsonrpc="2.0", method=method, params=params, id=self.seq)
        print(json.dumps(message), file=self.proc.stdin, flush=True)
        for line in self.proc.stdout:
            if not line.startswith("{"):
                print(line[:150].rstrip())
                continue
            reply = json.loads(line)
            require(reply.get("id") == self.seq and "result" in reply, "Unexpected first reply")
            return reply["result"]
        raise RuntimeError("No initialization reply")


def run(profile):
    require(sys.platform == "linux" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted",
            "Expected a hosted Linux VM")
    out = Path("results") / ("profile" if profile else "scheduler")
    out.mkdir()
    app = Path("engines/J/sanderling").resolve()
    cmd = [str(app), "--mcp", "--show"]
    env = os.environ.copy()
    if not profile:
        env["SANDERLING_SLOW_STEPS"] = str((out/"steps.jsonl").resolve())
    with tempfile.TemporaryDirectory() as folder:
        expected = export(Path("benchmark"), Path(folder))

        def serve(*args):
            return Page(*args, directory=folder)

        with Server(("127.0.0.1", 0), serve) as server, (out/"browser.log").open("wb") as log:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            with subprocess.Popen(cmd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=log, text=True, encoding="utf8") as proc:
                done = threading.Event()
                watch = browser = None
                try:
                    browser = Diagnostic(proc)
                    browser.profiling = profile
                    if not profile:
                        watch = threading.Thread(target=sample, args=(proc.pid, done), daemon=True)
                        watch.start()
                    epoch_start = time.time_ns() - time.monotonic_ns()
                    rows, info = browser.measure(f"http://127.0.0.1:{server.server_port}/", out)
                    epoch_end = time.time_ns() - time.monotonic_ns()
                    (out/"offsets.json").write_text(json.dumps([epoch_start, epoch_end]))
                    timeline(browser, out)
                    require(info["viewport"] == [1280, 900, 1], "Unexpected viewport")
                    verify(rows, expected)
                    if profile:
                        until = time.monotonic_ns()
                        require(any(pid == browser.profile_pid and name.startswith("Script#")
                                    for pid, _, name in threads(proc.pid)), "Lost the profiled script process")
                        require(browser.profiler.poll() is None, "Profiler stopped before end of trace")
                        (out / "jit-process.json").write_text(json.dumps(dict(pid=browser.profile_pid, until_ns=until)))
                finally:
                    done.set()
                    if watch:
                        watch.join(10)
                    proc.stdin.close()
                    try:
                        proc.wait(timeout=45)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        raise
                    if browser and browser.profiler and browser.profiler.poll() is None:
                        require(browser.profiler.wait(timeout=45) == 0, "Profiler did not finish")
                    server.shutdown()
            require(proc.returncode == 0, "Unexpected browser exit")
    require(b"panicked at" not in (out/"browser.log").read_bytes(), "Browser panic")
    if not profile:
        require((out.parent/"scheduler.jsonl").stat().st_size > 100000, "No scheduler samples")
    print("Verified all 580 actions. Diagnostic only.")


if __name__ == "__main__":
    run(sys.argv[1:] == ["--profile"])
