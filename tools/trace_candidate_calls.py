"""Probe eligible native_call entries in a disposable Linux coverage build."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading

from bench_speedometer import Browser, Page, REVISION, Server, export, require, verify
from trace_targeted import summarize


SITE = "        debug_assert!(n.quick.is_none() && n.forward == j8framework::Forward::No && n.twin.is_none());"
PROBE = r"""
        // A static in a generic function is shared by its instantiations.
        static ENTERED: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
        let count = ENTERED.fetch_add(1, std::sync::atomic::Ordering::Relaxed) + 1;
        if count.is_power_of_two() || count % 1024 == 0 {
            let line = std::format!("NATIVE34 {} {}\n", std::process::id(), count);
            let _ = std::io::Write::write_all(&mut std::io::stderr(), line.as_bytes());
        }"""


def instrument():
    path = Path("js/crates/j8executor/src/interp.rs")
    text = path.read_text()
    require(text.count(SITE) == 1 and "NATIVE34 " not in text, "Unexpected native call probe site")
    require(text.index("fn native_call[") < text.index(SITE) <
            text.index("let answer = core.exe.native_at(", text.index("fn native_call[")),
            "Expected eligibility guard before native_at")
    path.write_text(text.replace(SITE, SITE + PROBE))


def native(messages):
    # Different threads may write their milestones out of order. The largest
    # observed value is a process-wide watermark, including any earlier setup.
    values = defaultdict(set)
    for pid, count in re.findall(rb"(?m)^NATIVE34 ([1-9]\d*) ([1-9]\d*)$", messages):
        pid, count = int(pid), int(count)
        require(count % 1024 == 0 or count.bit_count() == 1, "Bad native milestone")
        require(count not in values[pid], "Duplicated native milestone")
        values[pid].add(count)
    require(values and sum(map(len, values.values())) == messages.count(b"NATIVE34 "),
            "Missing or malformed eligible native call events")
    result = {pid: dict(first=min(v), last=max(v), milestones=len(v),
                        calls_between_inclusive=max(v) - min(v) + 1) for pid, v in values.items()}
    print("Eligible native call milestones by PID", result)
    return result


def fixture():
    out = Path("results/targeted-coverage")
    # The fixture sets SANDERLING_PAGE_ERRORS, so content-process stderr is in page.log.
    def output(label):
        folder = out / label
        return b"\n".join(p.read_bytes() for p in (folder / "browser.log", folder / "page.log") if p.exists())

    require(b"NATIVE34 " not in output("J"), "Instrumented control")
    calls = native(output("D"))
    (out / "native.json").write_text(json.dumps(calls, indent=2))


class Coverage(Browser):
    """Bracket Start Test through summary polling, excluding setup and row export."""

    def __init__(self, proc, log):
        self.log = log
        self.start = self.end = None
        super().__init__(proc)

    def evaluate(self, script):
        if ".start-tests-button" in script:
            require(self.start is None, "Repeated benchmark start")
            self.start = self.log.stat().st_size
        if script == "benchmarkClient._measuredValuesList.length":
            self.end = self.log.stat().st_size
        return super().evaluate(script)


def workload():
    out = Path("results/workload")
    out.mkdir()
    app = Path("engines/D/sanderling").resolve()
    log = out / "browser.log"
    with tempfile.TemporaryDirectory() as source, tempfile.TemporaryDirectory() as scratch:
        expected = export(Path("benchmark"), Path(source))

        def serve(*args):
            return Page(*args, directory=source)

        with Server(("127.0.0.1", 0), serve) as server, log.open("wb") as stderr:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with subprocess.Popen([str(app), "--mcp", "--show"], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=stderr, text=True, encoding="utf8") as proc:
                    try:
                        browser = Coverage(proc, log)
                        rows, info = browser.measure(f"http://127.0.0.1:{server.server_port}/", Path(scratch))
                    finally:
                        proc.stdin.close()
                        try:
                            proc.wait(timeout=45)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            raise
            finally:
                server.shutdown()
    messages = log.read_bytes()
    require(proc.returncode == 0 and b"panicked at" not in messages and b"network error:" not in messages,
            "Browser error in workload")
    require(info["viewport"] == [1280, 900, 1], "Unexpected workload viewport")
    require(abs(float(info["display"]) - verify(rows, expected)) < .055, "Inconsistent benchmark summary")
    require(browser.start is not None and browser.end is not None and
            0 <= browser.start < browser.end <= len(messages), "No workload log interval")
    active = messages[browser.start:browser.end]
    actions = sum(len(x["tests"]) for row in rows for x in row["tests"].values())
    require(actions == 580, "Incomplete benchmark")
    evidence = dict(revision=REVISION, viewport=info["viewport"], iterations=len(rows),
                    suites=expected, actions=actions, stderr_sha256=hashlib.sha256(messages).hexdigest(),
                    stderr_start=browser.start, stderr_end_exclusive=browser.end,
                    scope="Start Test through summary polling, including harness activity",
                    layout=summarize(active, fixture=False), native_milestones_by_pid=native(active))
    (out / "coverage.json").write_text(json.dumps(evidence, indent=2))
    print("Verified 580 actions and both candidate paths. Coverage only.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("instrument", "fixture", "workload"))
    args = parser.parse_args()
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "Use a disposable hosted VM")
    {"instrument": instrument, "fixture": fixture, "workload": workload}[args.task]()
