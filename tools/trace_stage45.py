"""On the hosted VM run instrument against the pinned checkout, then run EXE.
After extracting the artifact: python3 trace_stage45.py review stage45
No benchmark score is fetched or written. Review needs only the Python stdlib.
"""
from array import array
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import contextmanager
import gzip
from hashlib import sha256
from http.server import HTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time

REV = "5ad306456edb9e5407ea2d3be5456102018d737c"
SP = "1386415be8fef2f6b6bbdbe1828872471c5d802a"
EXPECTED = {"reports": [[6000, 1000, 2000, 600]], "pricing": [1771685, 35433700]}
DOCUMENTS = {  # Exact documents in the verified W census, hosted run 52972422637.
    "pricing": "10fc2b7c6aa5a4ff9ec836329adee49843a5e95c4159e98ab8542c9fce320b90",
    "reports": "f1020c58a62618bd8376b1fd2d49837d79e8695e112fbe429f18302e550e0edb",
}
REPEATS = 5
PERIOD = 333331
EDGE_NS = 100
STAGES = ("new", "before_request", "before_deferred", "pending", "ready", "shelf_ready",
          "installed", "failed", "never", "borrowed")
STUBS = "launch careful call construct getter direct direct_far append reach".split()
LINE = re.compile(r"^\s*(.+?)\s+(\d+)\s+(\d+)\.(\d{9}):\s+(?:0x)?([a-fA-F0-9]+)\s+(.+) \((.*)\)$")
LOST = re.compile(r"lost [1-9]\d* (event|sample|chunk)|PERF_RECORD_LOST|THROTTLE|perf_event_open.*failed", re.I)


def check(ok, why):
    if not ok:
        raise ValueError(why)


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf8")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def instrument():
    check(sys.platform == "linux" and os.uname().machine == "x86_64"
          and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted Linux only")
    git = lambda *args: subprocess.check_output(["git", *args]).decode()
    check(git("rev-parse", "HEAD").strip() == REV, "Wrong source")
    js = Path("js/crates")
    lib, interp, machine = [js/"j8executor/src"/(x+".rs") for x in ("lib", "interp", "machine")]
    compiler, shelf = [js/"j8cranelift/src"/(x+".rs") for x in ("lib", "kept")]
    files = {p: p.read_text() for p in (lib, interp, machine, compiler, shelf)}
    for p, body in files.items():
        check(git("show", "HEAD:" + p.as_posix()) == body, f"Dirty input {p}")

    def edit(p, old, new):
        check(files[p].count(old) == 1, f"Ambiguous or absent anchor {old!r} in {p}")
        files[p] = files[p].replace(old, new)

    def after(p, old, extra):
        edit(p, old, old+extra)

    after(lib, "    records: Cell<bool>,", "\n    cached45: Cell<bool>,")
    after(lib, "            records: Cell::new(false),", "\n            cached45: Cell::new(false),")
    after(machine, "            let found = machine.is_some();", "\n            prepared.cached45.set(found);")
    # Save an integer, never an ExecutionData reference across reentrant runs.
    after(lib, "    fn run<'scope>(&self, a: &mut Scope<'scope, '_>, st: &mut State<'scope>, budget: &mut Budget<'_>) -> Result<Option<Outcome<'scope>>, Error> {",
          "\n        let _stage45 = crate::machine::stage45::Scope::save();")
    key = "                match h(&mut core, st, prepared, w, f, window, given)? {"
    edit(lib, key, "                crate::machine::stage45::dispatch(prepared);\n"+key)
    # go_on! follows full handlers, including loop heat transitions. The
    # fast path also changes frames after a successful short call or return.
    key = "            next_in!($core, $st, prepared, f, window, insns);"
    edit(interp, key, "            crate::machine::stage45::dispatch(prepared);\n"+key)
    after(interp, "                        let insns = &prepared.code.insns[..];",
          "\n                        crate::machine::stage45::dispatch(prepared);")
    after(interp, "            $core.budget.tick -= 1;",
          "\n            crate::machine::stage45::poll($prepared);")

    # Reduced trace_jit_methods.py. Register installs and retirement, never
    # guess method identity from a perf-map address that could have been reused.
    after(machine, "    sites: Box<[Site]>,\n",
          "    lease45: std::sync::OnceLock<stage45::Lease>,\n    length45: usize,\n")
    edit(machine, "enter: usize, entries: &[u32], sites:", "enter: usize, length45: usize, entries: &[u32], sites:")
    edit(machine, "entries: numbers.into(), sites, memory",
         "entries: numbers.into(), sites, lease45: std::sync::OnceLock::new(), length45, memory")
    # Heat::end_older retains site metadata after its executable is dropped.
    # That placeholder owns no executable range and must not issue a lease.
    after(machine, "let rest = Machine { enter: old.enter, launcher: old.launcher,",
          " lease45: std::sync::OnceLock::new(), length45: 0,")
    after(machine, "            Some(Some(machine)) => {\n",
          "                if machine.length45 != 0 {\n"
          "                    machine.lease45.get_or_init(|| stage45::install(machine.enter.0.get(), machine.length45));\n"
          "                }\n")
    edit(compiler, "Machine::new(launcher, at[0], &entries", "Machine::new(launcher, at[0], size, &entries")
    edit(shelf, "memory.base() + function.at, &function.entries",
         "memory.base() + function.at, function.size, &function.entries")
    edit(compiler, "        let places = codes.map(|c| {",
         "        let mut labels = " + json.dumps(STUBS) + ".into_iter();\n"
         "        let places = codes.map(|c| {\n"
         "            Machine::stub45(at, c.len(), labels.next().expect(\"one name per stub\"));")
    files[machine] += Path(__file__).with_name("stage45.rs").read_text().rstrip()+"\n"
    for p, body in files.items():
        p.write_text(body)


def env_for(path):
    env = dict(os.environ, SANDERLING_PAGE_ERRORS=str(path))
    for name in ("J8_TRACE_JIT", "J8_ADAPTIVE_JIT", "SANDERLING_SLOW_STEPS", "SANDERLING_PROCESSES"):
        env.pop(name, None)
    return env


def profiler(proc, folder, tmp):
    from trace_linux import threads
    for _ in range(100):
        groups = {pid for pid, _, name in threads(proc.pid) if name.startswith("Script#")}
        if groups or proc.poll() is not None:
            break
        time.sleep(.025)
    check(len(groups) == 1, f"Expected one content process, got {groups}")
    pid = groups.pop()
    perf = Path(os.environ["PERF"]).resolve(strict=True)
    check(perf.name == "perf" and perf.is_relative_to("/usr/lib") and perf.stat().st_uid == 0,
          "Expected the system profiler")
    args = ["sudo", "-n", str(perf), "record", "--clockid", "mono", "-e", "cpu-clock:u",
            "-c", str(PERIOD), "-p", str(pid), "-o", "-"]
    save(folder/"recorder.json", dict(pid=pid, args=args))
    with (tmp/"cpu.perf").open("wb") as samples, (folder/"record.log").open("wb") as log:
        recorder = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=samples, stderr=log)
    time.sleep(.45)
    check(recorder.poll() is None, "Profiler startup failed")
    return recorder


def extract(tmp, folder):
    # Keep only interpreter events and Script# leaves. No user stacks.
    with gzip.open(folder/"state.log.gz", "wb") as out:
        for path in (tmp/"child.log", tmp/"parent.log"):
            if not path.exists():
                continue
            with path.open("rb") as f:
                for line in f:
                    check(b"panicked at" not in line, "Browser panic")
                    if b"J8STAGE45 " in line or b"J8MAP45 " in line:
                        check(line.startswith((b"J8STAGE45 ", b"J8MAP45 ")), "Interleaved events")
                        out.write(line)
    args = [os.environ["PERF"], "script", "--ns", "--no-inline", "-i", "-", "-F", "comm,tid,time,ip,sym,dso"]
    with (tmp/"cpu.perf").open("rb") as raw, (folder/"script.log").open("wb") as log, \
            gzip.open(folder/"leaves.gz", "wb") as out:
        with subprocess.Popen(args, stdin=raw, stdout=subprocess.PIPE, stderr=log) as convert:
            for line in convert.stdout:
                if line.lstrip().startswith(b"Script#"):
                    out.write(line)
            check(convert.wait() == 0, "perf script failed")


@contextmanager
def capture(app, args, folder):
    folder.mkdir()
    with tempfile.TemporaryDirectory() as root:
        tmp = Path(root)
        with (tmp/"parent.log").open("wb") as log, subprocess.Popen(
                [str(app), *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=log, env=env_for(tmp/"child.log"), text=True, encoding="utf8") as proc:
            rec = None
            def start():
                nonlocal rec
                check(rec is None, "Already recording")
                rec = profiler(proc, folder, tmp)
            try:
                yield proc, start
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    raise
                if rec:
                    check(rec.wait(timeout=45) == 0, "Profiler failed")
            check(proc.returncode == 0, "Browser failed")
        extract(tmp, folder)


def page_run(app, folder, name, html):
    from bench_jit import Page
    # Keep the original document and --measure lifetime. Hold the one
    # response until perf is attached, outside the analysis interval.
    release, request = threading.Event(), threading.Event()
    times = []
    class Held(Page):
        def do_GET(self):
            if self.path == "/suite":
                request.set()
                if not release.wait(20):
                    return self.send_error(503)
                times.append(time.monotonic_ns())
            super().do_GET()
    with HTTPServer(("127.0.0.1", 0), Held) as server:
        server.pages = {"/suite": html}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/suite"
            with capture(app, ["--measure", url], folder) as (proc, start):
                check(request.wait(30), "No document request")
                try:
                    start()
                finally:
                    release.set()
                check(proc.wait(timeout=45) == 0, "Page failed")
                end = time.monotonic_ns()
                raw = proc.stdout.read()
                (folder/"page.json").write_text(raw)
                check(len(times) == 1, "Unexpected requests")
                save(folder/"window.json", [times[0], end])
                answers(name, raw)
        finally:
            release.set()
            server.shutdown()


def answers(name, raw):
    values = json.loads(json.loads(raw)["title"])
    check([v for _, v in values] == EXPECTED[name], f"Wrong {name} answer")


def labels(expected):
    result = {f"{s}.{a}-{p}": (s, a, p) for s, actions in expected.items()
              for a in actions for p in ("sync", "async")}
    check(len(expected) == 20 and len(result) == 116, "Wrong Speedometer suite set")
    return result


def speedometer(app, folder):
    from bench_speedometer import Browser, Page, REVISION, Server, export
    check(REVISION == SP, "Wrong Speedometer")
    with tempfile.TemporaryDirectory() as root:
        expected = export(Path("benchmark"), Path(root))
        names = labels(expected)
        def serve(*args):
            return Page(*args, directory=root)
        with Server(("127.0.0.1", 0), serve) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with capture(app, ["--mcp", "--show"], folder) as (proc, start):
                    browser = Browser(proc)
                    url = f"http://127.0.0.1:{server.server_port}/"
                    browser.call("open", url=url)
                    start()
                    time.sleep(1)
                    title, address, *viewport = browser.evaluate(
                        "[document.title,location.href,innerWidth,innerHeight,devicePixelRatio]")
                    check(title == "Speedometer 3.1" and address.split("#")[0] == url
                          and viewport == [1280, 900, 1], "Wrong viewport or page")
                    browser.viewport = viewport
                    browser.check_focus()
                    offset = time.time_ns() - time.monotonic_ns()
                    browser.evaluate('document.querySelector(".start-tests-button").click(); true')
                    # Preserve the stock start and default iteration settings.
                    # Stop observing after every label has occurred once.
                    first = {}
                    index = 0
                    for _ in range(60):
                        time.sleep(12)
                        browser.check_focus()
                        origin, n = browser.evaluate(
                            '[performance.timeOrigin, performance.getEntriesByType("measure").length]')
                        check(n >= index, "Measurements reset")
                        while index < n and len(first) < len(names):
                            stop = min(n, index + 40)
                            rows = browser.evaluate(
                                f'performance.getEntriesByType("measure").slice({index},{stop})'
                                '.map(e => [e.name, e.startTime, e.duration])')
                            check(len(rows) == stop-index, "Missing marks")
                            index = stop
                            for label, begin, ms in rows:
                                if label in names and len(first) != len(names):
                                    check(label not in first, "Duplicate before all first marks")
                                    first[label] = [begin, ms]
                        if len(first) == len(names):
                            break
                    check(len(first) == 116, "Missing first actions")
                    end_offset = time.time_ns() - time.monotonic_ns()
                    save(folder/"window.json", dict(expected=expected, origin=origin, marks=first,
                                                   offsets=[offset, end_offset], viewport=viewport))
            finally:
                server.shutdown()

def windows(folder, name):
    data = json.loads((folder/"window.json").read_text())
    if name != "speedometer":
        answers(name, (folder/"page.json").read_text())
        lo, hi = data
        check(0 < lo < hi, "Bad navigation interval")
        return [(lo, hi, name, "page")], 0
    names = labels(data["expected"])
    check(set(names) == set(data["marks"]) and data["viewport"] == [1280, 900, 1], "Incomplete first visit")
    start, end = data["offsets"]
    drift = abs(start-end)
    check(drift < 10_000_000, "Clock drift")
    segments = []
    for label, (begin, ms) in data["marks"].items():
        s, _, phase = names[label]
        check(ms >= 0 and begin >= 0, "Negative duration")
        lo = round((data["origin"] + begin)*1_000_000) - start
        segments.append((lo, lo+round(ms*1_000_000), s, phase))
    return sorted(segments), drift+1_000_000


def history(folder, pid):
    tape, seq = defaultdict(lambda: array("Q")), Counter()
    by_page = defaultdict(list)
    active, stubs = {}, set()
    events = last = 0
    with gzip.open(folder/"state.log.gz", "rt") as f:
        for line in f:
            tag, process, body = line.split(maxsplit=2)
            if int(process) != pid:
                continue
            if tag == "J8STAGE45":
                tid, index, words = body.split(maxsplit=2)
                tid, index = int(tid), int(index)
                check(index == seq[tid], "Packet loss or TID reuse")
                seq[tid] += 1
                values = json.loads(words)
                check(1 <= len(values) <= 96, "Bad tape packet")
                target = tape[tid]
                for w in values:
                    check(w > 15 and (w % 16 < len(STAGES) or w % 16 == 15)
                          and (not target or w // 16 >= target[-1] // 16), "Bad transition")
                    target.append(w)
            else:
                index, stamp, kind, arg, length = body.split()
                index, stamp, arg, length = map(int, (index, stamp, arg, length))
                events += 1
                check(tag == "J8MAP45" and events == index and stamp >= last and stamp > 0, "Code map gap")
                last = stamp
                if kind == "end":
                    check(length == 0 and arg in active, "Missing install")
                    active.pop(arg)[3] = stamp
                else:
                    check(kind == "method" or kind in STUBS and kind not in stubs, "Invalid J8 kind")
                    check(arg > 0 and 0 < length < 1 << 30, "Bad J8 span")
                    entry = [arg, arg+length, stamp, 1 << 63, kind]
                    if kind == "method":
                        active[index] = entry
                    else:
                        stubs.add(kind)
                    for page in range(arg >> 12, ((arg+length-1) >> 12)+1):
                        by_page[page].append(entry)
    check(tape and (not events or set(STUBS) == stubs), "No tape or partial launcher")
    return tape, by_page, events


def stage_at(tape, stamp):
    if not tape:
        return "missing"
    j = bisect_right(tape, stamp*16+15)
    if j == 0 or j == len(tape):
        return "unsealed"
    lo, state = divmod(tape[j-1], 16)
    if min(stamp-lo, tape[j]//16-stamp) <= EDGE_NS:
        return "edge"
    return "outside" if state == 15 else STAGES[state]


def classify(sym, dso, ip, tid, stamp, tape, by_page, pid):
    if dso.startswith("/tmp/perf-"):
        check(dso == f"/tmp/perf-{pid}.map", "Wrong perf map")
        hits = [kind for lo, hi, start, stop, kind in by_page.get(ip >> 12, ())
                if lo <= ip < hi and start <= stamp < stop]
        if not hits:
            return "unresolved_map"
        if set(hits) == {"method"}:
            # Multiple live instances can share code. Class only, no identity.
            return "compiled" if len(hits) == 1 else "compiled_shared"
        return "stub."+hits[0] if len(hits) == 1 else "ambiguous_map"
    if "stage45" in sym:
        return "probe"
    direct = re.search(r"j8executor::interp::(short|light|handler)(?:::|$)", sym)
    if direct:
        return "interp."+stage_at(tape.get(tid), stamp)+"."+direct[1]
    if ("j8executor::machine" in sym or "j8executor::interp::into_machine" in sym
            or "j8executor::Executor>::machine_" in sym):
        return "machine_support"
    if "j8executor::interp" in sym:
        return "other_interp_helpers"
    if "j8executor" in sym:
        return "other_executor"
    if re.search(r"\bj8[a-z_]+::", sym):
        return "other_j8"
    if sym in ("[unknown]", "unknown"):
        return "unresolved_native"
    if "script::" in sym:
        return "script_dom"
    if re.search(r"\b(?:layout|style|layout_2020)::", sym):
        return "layout_style"
    return "other_native"


def totals(c):
    n = c.total()
    def group(*prefixes):
        return sum(v for key, v in c.items() if key.startswith(prefixes))
    result = dict(before_request=group("interp.before_", "interp.new."), pending=group("interp.pending."),
                  ready=group("interp.ready."), shelf_ready=group("interp.shelf_ready."),
                  installed=group("interp.installed."), unavailable=group("interp.never.", "interp.failed."))
    result["unknown_stage"] = group("interp.") - sum(result.values())
    result.update(compiled=group("compiled"), launcher=group("stub."), j8_support=group(
        "machine_support", "other_interp_helpers", "other_executor", "other_j8"),
        probe=group("probe"), unresolved=group("unresolved", "ambiguous"),
        other=group("other_native", "script_dom", "layout_style"))
    check(sum(result.values()) == n, "Unassigned leaves")
    return dict(samples=n, sample_cpu_ms=round(n * PERIOD / 1e6, 3), groups=result,
                share_pct={k: round(100*v/n, 3) if n else None for k, v in result.items()},
                leaves=dict(c))


def analyze(folder, name, aggregate, breakdown):
    record = json.loads((folder/"recorder.json").read_text())
    pid = record["pid"]
    check(record["args"][3:] == ["record", "--clockid", "mono", "-e", "cpu-clock:u",
                                  "-c", str(PERIOD), "-p", str(pid), "-o", "-"], "Wrong recording settings")
    for log in ("record.log", "script.log"):
        check(not LOST.search((folder/log).read_text(errors="replace")), "Lost or throttled samples")
    tape, by_page, events = history(folder, pid)
    spans, margin = windows(folder, name)
    starts = [s[0] for s in spans]
    ends = []
    for _, hi, *_ in spans:
        ends.append(max(ends[-1] if ends else hi, hi))
    c, excluded = Counter(), Counter()
    with gzip.open(folder/"leaves.gz", "rt", errors="replace") as f:
        for line in f:
            m = LINE.fullmatch(line.rstrip())
            check(m and m[1].startswith("Script#"), "Malformed Script# sample")
            stamp = int(m[3])*1_000_000_000 + int(m[4])
            j = bisect_right(starts, stamp+margin)-1
            if j < 0 or ends[j] < stamp-margin:
                excluded["outside"] += 1
                continue
            lo, hi, suite, phase = spans[j]
            if lo+margin > stamp or hi-margin <= stamp or (j and ends[j-1] >= stamp-margin):
                excluded["edge_or_overlap"] += 1
                continue
            kind = classify(m[6], m[7], int(m[5], 16), int(m[2]), stamp, tape, by_page, pid)
            c[kind] += 1
            breakdown[(suite, phase)][kind] += 1
    check(c.total() > 0, f"No timed Script# CPU for {folder.name}")
    aggregate.update(c)
    return dict(**totals(c), excluded=dict(excluded), margin_ns=margin, spans=len(spans),
                tape_transitions=sum(map(len, tape.values())), map_events=events,
                inner_interval_ms=round(sum(max(0, hi-lo-2*margin) for lo, hi, *_ in spans)/1e6, 3))


def review(folder):
    root = folder.parent
    meta = json.loads((folder/"metadata.json").read_text())
    check((root/"revision.txt").read_text().strip() == meta["revision"] == REV
          and (root/"benchmark.txt").read_text().strip() == meta["benchmark"] == SP
          and (root/"executables.txt").read_text().split()[0] == meta["executable"]
          and digest(Path(__file__)) == meta["recorder"]
          and digest(root/"stage45.rs") == meta["probe"]
          and digest(root/"instrumentation.patch") == meta["patch"], "Provenance mismatch")
    result = dict(revision=REV, benchmark=SP, period_ns=PERIOD, stage_edge_ns=EDGE_NS, workloads={})
    for name in ("speedometer", *EXPECTED):
        if name != "speedometer":
            check(meta["pages"][name] == DOCUMENTS[name] == digest(folder/f"{name}.html"), "Page bytes changed")
            chrome_answers(folder, name)
        counts, parts, rows = Counter(), defaultdict(Counter), {}
        for key in ([name] if name == "speedometer" else [f"{name}-{i+1}" for i in range(REPEATS)]):
            rows[key] = analyze(folder/key, name, counts, parts)
        answer = totals(counts)
        direct = sum(n for k, n in counts.items() if k.startswith("interp."))
        check(direct > answer["groups"]["unknown_stage"], f"No classified direct interpreter CPU for {name}")
        if name == "speedometer":
            check(answer["groups"]["compiled"] and answer["groups"]["launcher"], "No live generated code samples")
        print(name, answer["samples"], "samples", answer["share_pct"], flush=True)
        result["workloads"][name] = dict(**answer, processes=rows,
            by_suite_phase={f"{s}/{p}": totals(c) for (s,p), c in sorted(parts.items())})
    return result


def chrome_answers(folder, name):
    from html import unescape
    raw = (folder/f"{name}.chrome.html").read_text()
    data = json.loads(unescape(re.search(r"<title>(.*?)</title>", raw, re.S)[1]))
    check([v for _, v in data] == EXPECTED[name], "Chrome reference mismatch")


def run(app):
    import bench_engine
    out = Path("results/stage45")
    out.mkdir()
    meta = dict(revision=REV, benchmark=SP, executable=digest(app), recorder=digest(Path(__file__)),
                probe=digest(out.parent/"stage45.rs"), patch=digest(out.parent/"instrumentation.patch"), pages={})
    (out/"chrome-version.txt").write_bytes(subprocess.check_output(["google-chrome", "--version"]))
    for name in EXPECTED:
        html, cases, values = bench_engine.workload(name)
        check(values == EXPECTED[name] and cases == (["metrics"] if name == "reports" else ["calls","repeated"]),
              "Wrong business workload")
        document = (out/f"{name}.html").resolve()
        document.write_bytes(html)
        meta["pages"][name] = digest(document)
        check(meta["pages"][name] == DOCUMENTS[name], "Workload differs from W census")
        with tempfile.TemporaryDirectory() as tmp:
            chrome = subprocess.run(["google-chrome", "--headless", "--no-first-run", f"--user-data-dir={tmp}/profile",
                                     "--dump-dom", document.as_uri()], capture_output=True, timeout=90, check=True)
        (out/f"{name}.chrome.html").write_bytes(chrome.stdout)
        chrome_answers(out, name)
    save(out/"metadata.json", meta)
    speedometer(app, out/"speedometer")
    for i in range(REPEATS):
        for name in EXPECTED:
            page_run(app, out/f"{name}-{i+1}", name, (out/f"{name}.html").read_bytes())
    save(out/"summary.json", review(out))


if __name__ == "__main__":
    if sys.argv[1:] == ["instrument"]:
        instrument()
    elif len(sys.argv) == 3 and sys.argv[1] == "run":
        run(Path(sys.argv[2]).resolve(strict=True))
    elif len(sys.argv) == 3 and sys.argv[1] == "review":
        folder = Path(sys.argv[2])
        check(review(folder) == json.loads((folder/"summary.json").read_text()), "Replay mismatch")
    else:
        raise SystemExit("trace_stage45.py instrument | run EXE | review DIRECTORY")
