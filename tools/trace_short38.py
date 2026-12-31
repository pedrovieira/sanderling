"""Count sampled short interpreter dispatches by tier state on a hosted Linux build.

Run in a clean, disposable source checkout with python3 ../harness/tools/trace_short38.py instrument
Build once, then from the hosted workspace root use
xvfb-run -a -s '-screen 0 1440x1000x24' python3 harness/tools/trace_short38.py run engines/C/sanderling
For archived results use python3 trace_short38.py review results/short38

This diagnostic adds one thread-local countdown to each short dispatch. A sampled
dispatch is counted once before the fast attempt, including if it subsequently
falls back. Rates count entries. CPU shares require a separate leaf profile.
"""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from decimal import Decimal
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time


SOURCE = "79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d"
STAGES = ("new", "before_first", "deferred_before_first", "cached_learning",
          "worker_pending", "worker_ready", "failed_job", "compiled_fallback",
          "replacement_pending", "replacement_ready", "never", "busy")


def require(condition, why):
    if not condition:
        raise ValueError(why)


# The countdown is shared across all monomorphizations on one thread. A fresh
# pseudorandom gap of 1..8192 instructions avoids aliasing a tight loop.
SAMPLE = r"""
#[cfg(tail_calls)]
std::thread_local! {
    static SKIP38: core::cell::Cell<u32> = const { core::cell::Cell::new(1979) };
    static SEED38: core::cell::Cell<u32> = const { core::cell::Cell::new(196613) };
}

#[cfg(tail_calls)]
#[cold]
#[inline(never)]
fn sample_short38(prepared: &ExecutionData, op: u16) {
    let next = SEED38.get().wrapping_mul(1664525).wrapping_add(1013904223);
    SEED38.set(next);
    SKIP38.set(next >> 19);
    prepared.note_short38(op);
}
"""

REPORT = r"""
#[cfg(tail_calls)]
impl ExecutionData {
    pub(crate) fn note_short38(&self, op: u16) {
        let heat = &self.heat;
        let made = heat.is_made();
        let cached = self.cached38.get();
        let stage: u8 = match heat.stage.try_borrow() {
            Err(_) => 11,
            Ok(state) => match &*state {
                Stage::New => 0,
                Stage::Interpreted => if heat.waits.get() == 0 { 1 } else { 2 },
                Stage::Asked(job) => match job.get() {
                    None => if made { 8 } else { 4 },
                    Some(None) => 6,
                    Some(Some(_)) if made => 9,
                    Some(Some(_)) if cached => 3,
                    Some(Some(_)) => 5,
                },
                Stage::Made => 7,
                Stage::Never => 10,
            }
        };
        let flags = u8::from(made) | (u8::from(cached) << 1)
            | (u8::from(self.calls.get().is_some()) << 2) | (u8::from(heat.simple.get()) << 3);
        let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_nanos();
        std::eprintln!("J8SHORT38 {now} {op} {stage} {} {flags} {} {}",
            self.handlers.len(), heat.waits.get(), heat.looks.get());
    }
}
"""


def instrument():
    rev = subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip()
    require(rev == SOURCE, "Expected C at 79597cf")
    folder = Path("js/crates/j8executor/src")
    lib, machine, interp = [folder / (f + ".rs") for f in ("lib", "machine", "interp")]
    source = {p: p.read_text(encoding="utf8") for p in (lib, machine, interp)}
    for p, text in source.items():
        orig = subprocess.check_output(["git", "show", "HEAD:" + p.as_posix()]).decode()
        require(orig == text, f"Modified source {p}")

    def append(p, before, fragment):
        require(source[p].count(before) == 1, f"Unexpected source {before!r} in {p}")
        source[p] = source[p].replace(before, before + fragment)

    append(lib, "    records: Cell<bool>,", "\n    cached38: Cell<bool>,")
    append(lib, "            records: Cell::new(false),", "\n            cached38: Cell::new(false),")
    append(machine, "            let found = machine.is_some();", "\n            prepared.cached38.set(found);")
    source[machine] += REPORT
    source[interp] += SAMPLE
    key = "    if const { turns(OP) } {"
    require(source[interp].count(key) == 1 and "fn short['c" in source[interp], "Missing short handler")
    source[interp] = source[interp].replace(key, """    let left38 = SKIP38.get();
    if left38 == 0 {
        sample_short38(prepared, OP);
    } else {
        SKIP38.set(left38 - 1);
    }
""" + key)
    for p, text in source.items():
        p.write_text(text, encoding="utf8")
    print("Instrumented short handlers at", rev)


def windows(folder):
    origin, marks = json.loads((folder / "timeline.json").read_text(), parse_float=Decimal)
    raw = json.loads((folder / "raw.json").read_text())
    suites = list(raw[0]["tests"])
    names = {f"{s}.{case}-{phase.lower()}": (s, case, phase) for s in suites
             for case in raw[0]["tests"][s]["tests"] for phase in ("Sync", "Async")}
    counts, spans = Counter(), []
    for name, start, duration in marks:
        if name not in names:
            continue
        s, case, phase = names[name]
        i = counts[name]
        counts[name] += 1
        measured = raw[i]["tests"][s]["tests"][case]["tests"][phase]
        require(abs(float(duration) - measured) < 1, "Unexpected action duration")
        first = round((origin + start) * 1000000)
        spans.append((first, first + round(duration * 1000000), s, i, phase))
    spans.sort()
    require(len(suites) == 20 and len(raw) == 10 and len(spans) == 1160 and len(counts) == 116
            and all(n == 10 for n in counts.values()), "Bad action windows")
    require(sum(max(0, a[1]-b[0]) for a, b in zip(spans, spans[1:])) < 40000000, "Overlapping windows")
    return spans, suites, raw


def review(folder):
    spans, suites, raw = windows(folder)
    starts = [r[0] for r in spans]
    cells = defaultdict(Counter)
    sampled = timed = 0
    with gzip.open(folder / "short38.log.gz", "rt", encoding="ascii") as f:
        for line in f:
            prefix, stamp, op, stage, size, flags, waits, looks = line.split()
            require(prefix == "J8SHORT38", "Bad marker")
            stamp, op, stage, size, flags, waits, looks = map(int, (stamp, op, stage, size, flags, waits, looks))
            require(0 <= stage < len(STAGES) and size > 0 and 0 <= flags < 16, "Bad counters")
            sampled += 1
            j = bisect_right(starts, stamp) - 1
            if j < 0 or stamp >= spans[j][1]:
                continue
            timed += 1
            _, _, suite, i, phase = spans[j]
            length = next(k for k in (16, 64, 256, 2**32) if size <= k)
            cells[suite, i][STAGES[stage], op, length, flags, waits, looks, phase] += 1
    require(timed > 0, "No timed dispatches. Check tail_calls and the log.")
    groups = {"all": range(10), "early": range(2), "warm": range(2,10)}
    def summarize(selection, iterations):
        total, stage_hits, weighted, ops, sizes, attributes = 0, Counter(), Counter(), Counter(), Counter(), Counter()
        for s in selection:
            for i in iterations:
                ms = raw[i]["tests"][s]["total"]
                for (phase, op, length, flags, waits, looks, part), n in cells[s, i].items():
                    total += n
                    stage_hits[phase] += n
                    weighted[phase] += n/ms
                    ops[phase, op] += n
                    sizes[phase, length] += n
                    attributes[phase, flags, bool(waits), bool(looks), part] += n
        denom = sum(weighted.values())
        return dict(samples=total, stages=dict(stage_hits),
                    dispatch_rate_pct={k: 100*n/denom for k,n in weighted.items()},
                    op=[(*k,n) for k,n in ops.most_common()],
                    size=[(*k,n) for k,n in sizes.most_common()],
                    attributes=[(*k,n) for k,n in attributes.most_common()])
    result = dict(sampled=sampled, timed=timed, windows=len(spans),
                  note="Entries sampled on average every 4096.5 short dispatches. Dispatch rate weights each suite and iteration equally by its entries per elapsed millisecond. Never use these rates as CPU shares.",
                  attributes_columns=["stage", "flags", "waited", "polled", "action_phase", "samples"],
                  flag_bits=["has_machine", "cache_hit", "call_feedback_table", "simple"],
                  size_upper_bounds=[16,64,256,2**32],
                  groups={k: summarize(suites, its) for k,its in groups.items()},
                  suites={s: {k: summarize([s], its) for k,its in groups.items()} for s in suites})
    for group, data in result["groups"].items():
        print(group, data["samples"], {k:round(v,2) for k,v in data["dispatch_rate_pct"].items()})
    return result


def run(app):
    from bench_speedometer import Browser, Page, REVISION, Server, export, verify
    from trace_linux import timeline
    out = Path("results/short38")
    out.mkdir(parents=True)
    require(REVISION == "1386415be8fef2f6b6bbdbe1828872471c5d802a", "Wrong Speedometer release")
    page_log = (out / "page.log").resolve()
    browser_log = out / "browser.log"
    env = dict(os.environ, SANDERLING_PAGE_ERRORS=str(page_log))
    with tempfile.TemporaryDirectory() as root, browser_log.open("wb") as log:
        expected = export(Path("benchmark"), Path(root))
        def serve(*args):
            return Page(*args, directory=root)
        with Server(("127.0.0.1", 0), serve) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with subprocess.Popen([str(app.resolve()), "--mcp", "--show"], env=env, stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf8") as proc:
                    try:
                        browser = Browser(proc)
                        start = time.time_ns() - time.monotonic_ns()
                        rows, info = browser.measure(f"http://127.0.0.1:{server.server_port}/", out)
                        end = time.time_ns() - time.monotonic_ns()
                        timeline(browser, out)
                        (out / "offsets.json").write_text(json.dumps([start, end]) + "\n")
                        require(abs(start-end) < 10000000, "Host clock changed during the run")
                        require(info["viewport"] == [1280,900,1] and abs(float(info["display"]) - verify(rows, expected)) < .055,
                                "Unexpected viewport or incomplete benchmark")
                    finally:
                        proc.stdin.close()
                        try:
                            proc.wait(timeout=45)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            raise
            finally:
                server.shutdown()
        require(proc.returncode == 0, "Browser failed")
    require(page_log.is_file(), "Missing content process stderr")
    channels = Counter()
    with gzip.open(out / "short38.log.gz", "wb") as stream:
        for path in (browser_log, page_log):
            with path.open("rb") as lines:
                for line in lines:
                    require(b"panicked at" not in line and b"network error:" not in line, f"Failure in {path}")
                    if b"J8SHORT38 " in line:
                        require(line.startswith(b"J8SHORT38 ") and line.endswith(b"\n"), "Interleaved marker")
                        channels[path.name] += 1
                        stream.write(line)
    data = review(out)
    require(channels[page_log.name] > 0 and sum(channels.values()) == data["sampled"], "Lost page samples")
    data.update(channels=dict(channels), source=SOURCE,
                benchmark=REVISION, actions=580, viewport=info["viewport"])
    with app.open("rb") as src:
        digest = sha256()
        for chunk in iter(lambda: src.read(1048576), b""):
            digest.update(chunk)
    data["binary"] = digest.hexdigest()
    (out / "short38.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=("instrument","run","review"))
    cli.add_argument("path", nargs="?", type=Path)
    args = cli.parse_args()
    if args.command == "review":
        review(args.path or Path("results/short38"))
    else:
        require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and sys.platform == "linux",
                "Use a clean hosted Linux checkout")
        if args.command == "instrument":
            instrument()
        else:
            run(args.path or Path("engines/C/sanderling"))
