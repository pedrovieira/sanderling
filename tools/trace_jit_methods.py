"""Instrument the disposable Preview 25 checkout or resolve its captured J8 samples.

python3 harness/tools/trace_jit_methods.py instrument
python3 harness/tools/trace_jit_methods.py resolve results

The recorder writes to the existing SANDERLING_PAGE_ERRORS channel. Its scope is
only this Linux x86-64 diagnostic build. It never changes a scored executable.
"""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import re
import sys


REV = "1eb38e59ca34a7b86825eaf6f80773492eac2180"


def require(ok, message):
    if not ok:
        raise ValueError(message)


RUST = r"""
// Diagnostic build only. perf record --clockid mono uses CLOCK_MONOTONIC.
fn j8_map_event(message: std::string::String) -> u64 {
    use std::io::Write as _;
    #[repr(C)]
    struct Stamp { seconds: i64, nanos: i64 }
    unsafe extern "C" {
        fn clock_gettime(clock: i32, tp: *mut Stamp) -> i32;
    }
    static SEQUENCE: std::sync::Mutex<u64> = std::sync::Mutex::new(0);
    let mut seq = SEQUENCE.lock().expect("J8 map ordering");
    *seq += 1;
    let mut stamp = Stamp { seconds: 0, nanos: 0 };
    // SAFETY: a writable Linux x86-64 timespec and CLOCK_MONOTONIC.
    assert_eq!(unsafe { clock_gettime(1, &raw mut stamp) }, 0);
    let ns = stamp.seconds * 1_000_000_000 + stamp.nanos;
    let line = std::format!("J8MAP34 {} {} {ns} {message}\n", std::process::id(), *seq);
    std::io::stderr().lock().write_all(line.as_bytes()).expect("write J8 map");
    *seq
}

// A Machine owns a reference to its executable batch. This field drops before
// the memory owner, so no address can be recycled before its retirement record.
struct J8Lease(u64);

impl Drop for J8Lease {
    fn drop(&mut self) {
        j8_map_event(std::format!("- {}", self.0));
    }
}

impl Machine {
    // Launcher stubs are owned by the process-wide static LAUNCHER.
    pub fn map_stub(start: usize, bytes: usize, name: &str) {
        j8_map_event(std::format!("+ {start:x} {bytes} stub 0 0 0 0 {name} -"));
    }
}

fn j8_map_text(s: &str) -> std::string::String {
    use std::fmt::Write as _;
    let mut text = std::string::String::from("x");
    for b in s.bytes() {
        write!(text, "{b:02x}").expect("hex string");
    }
    text
}
"""


INSTALL = r"""                if machine.j8_extent.0 != 0 {
                machine.j8_map.get_or_init(|| {
                    let url = self.referrer(loaded.base);
                    // Retain just the local benchmark path, without query, source text or fragment.
                    let path = url.strip_prefix("http://127.0.0.1:").and_then(|s| s.split_once('/'))
                        .map_or("", |(_, s)| s.split(['?', '#']).next().unwrap_or(""));
                    let (length, kind) = machine.j8_extent;
                    J8Lease(j8_map_event(std::format!(
                        "+ {:x} {length} {kind} {} {} {} {} {} {}",
                        machine.enter.0.get(), loaded.id.0, loaded.source.start, loaded.source.end,
                        machine.sites.len(), j8_map_text(loaded.info.name.as_str()), j8_map_text(path)
                    )))
                });
                }
"""


def instrument():
    import os
    import subprocess
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and sys.platform == "linux"
            and os.uname().machine == "x86_64", "Use the hosted Linux x86-64 checkout")
    require(subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip() == REV, "Wrong source revision")
    root = Path("js/crates")
    machine = root / "j8executor/src/machine.rs"
    compiler = root / "j8cranelift/src/lib.rs"
    shelf = root / "j8cranelift/src/kept.rs"
    files = {p: p.read_text() for p in (machine, compiler, shelf)}

    def replace(path, target, source):
        require(files[path].count(target) == 1, f"Expected one {target!r} in {path}")
        files[path] = files[path].replace(target, source)

    replace(machine, "/// The machine code of a function.\npub struct Machine {",
            RUST + "\n/// The machine code of a function.\npub struct Machine {")
    replace(machine, "    sites: Box<[Site]>,\n", "    sites: Box<[Site]>,\n"
            "    j8_map: std::sync::OnceLock<J8Lease>,\n    j8_extent: (usize, &'static str),\n")
    replace(machine, "enter: usize, entries: &[u32], sites:", "enter: usize, j8_extent: (usize, &'static str), entries: &[u32], sites:")
    replace(machine, "entries: numbers.into(), sites, memory", "entries: numbers.into(), sites, j8_map: std::sync::OnceLock::new(), j8_extent, memory")
    # Replaced generations retain site numbers only. Their memory owner and lease drop together.
    replace(machine, "sites: old.sites.iter().map(Site::again).collect(), memory: Box::new(())",
            'sites: old.sites.iter().map(Site::again).collect(), j8_map: Default::default(), j8_extent: (0, "retired"), memory: Box::new(())')
    replace(machine, "            Some(Some(machine)) => {\n", "            Some(Some(machine)) => {\n" + INSTALL)
    replace(compiler, "Machine::new(launcher, at[0], &entries", 'Machine::new(launcher, at[0], (size, if job.again { "again" } else { "new" }), &entries')
    replace(shelf, "memory.base() + function.at, &function.entries", 'memory.base() + function.at, (function.size, "cache"), &function.entries')
    replace(compiler, "        let places = codes.map(|c| {", """        let mut labels = ["launch", "careful", "call", "construct", "getter", "direct", "direct_far", "append", "reach"].into_iter();
        let places = codes.map(|c| {
            Machine::map_stub(at, c.len(), labels.next().expect("one label per stub"));""")
    for path, source in files.items():
        path.write_text(source)


def intervals(path, pid, horizon):
    """Reconstruct install/drop leases. A repeated address is never a permanent key."""
    live, records = {}, {}
    last_seq = last_stamp = 0
    with gzip.open(path, "rt", errors="replace") as log:
        for line in log:
            if "J8MAP34 " not in line:
                continue
            require(line.startswith("J8MAP34 ") and line.endswith("\n"), "Truncated or interleaved J8 record")
            _, process, seq, stamp, op, *fields = line.split()
            if int(process) != pid:
                continue
            seq, stamp = int(seq), int(stamp)
            require(seq == last_seq + 1 and stamp >= last_stamp, "J8 event gap or clock regression")
            last_seq, last_stamp = seq, stamp
            if op == "-":
                token, = map(int, fields)
                require(token in live and live[token]["kind"] != "stub", f"Unknown retirement {token}")
                live.pop(token)["retired_ns"] = stamp
                continue
            require(op == "+", f"Unknown event {op}")
            addr, length, kind, function, left, right, sites, name, source = fields
            lo, length = int(addr, 16), int(length)
            require(lo > 0 and length > 0 and kind in {"new", "again", "cache", "stub"}, "Invalid J8 extent")
            if kind == "stub":
                source = "<launcher>"
            else:
                require(name.startswith("x") and source.startswith("x"), "Bad J8 labels")
                name, source = (bytes.fromhex(v[1:]).decode() for v in (name, source))
            records[seq] = live[seq] = dict(token=seq, pid=pid, start=lo, end=lo + length, kind=kind,
                                            function=int(function), first=int(left), last=int(right), sites=int(sites),
                                            name=name, source=source, installed_ns=stamp, retired_ns=None)
    require(last_seq and any(r["kind"] != "stub" for r in records.values()), "No method records for profiled process")
    # End the analysis while the sampled process is still known to be alive.
    # Never extrapolate a lease without a drop beyond the harness's end marker.
    for r in records.values():
        r["until_ns"] = min(horizon, r["retired_ns"] if r["retired_ns"] is not None else horizon)
    return records


def label(record):
    if record["kind"] == "stub":
        return "j8stub::" + record["name"]
    where = record["source"] or "<script>"
    fn = record["name"] or "<anonymous>"
    return f"j8method::{fn}@{where}:{record['first']}-{record['last']}"


def index_methods(records):
    # Bucket by address, retaining all generations of a page. Indices use the
    # exact emitted byte length, so a padding byte never picks up a neighbor.
    pages, stats = defaultdict(list), Counter()
    for r in records.values():
        if r["installed_ns"] >= r["until_ns"]:
            continue
        reused = alias = False
        for page in range(r["start"] >> 12, ((r["end"] - 1) >> 12) + 1):
            for prev in pages[page]:
                if prev["end"] <= r["start"] or r["end"] <= prev["start"]:
                    continue
                if prev["until_ns"] <= r["installed_ns"]:
                    reused = True
                else:
                    require((prev["start"], prev["end"]) == (r["start"], r["end"]),
                            "Partially overlapping live methods")
                    alias = True
            pages[page].append(r)
        stats["reused_ranges"] += reused
        stats["shared_live_ranges"] += alias
    return pages, stats


def lookup(index, ip, t):
    matches = []
    for r in index.get(ip >> 12, ()):
        if not r["start"] <= ip < r["end"]:
            continue
        if t in (r["installed_ns"], r["until_ns"]):
            return "boundary", [], None
        if r["installed_ns"] < t < r["until_ns"]:
            matches.append(r)
    if not matches:
        return "unmapped", [], None
    if len(matches) > 1:
        # A common code address cannot distinguish concurrent cache clients.
        return "ambiguous", [r["token"] for r in matches], None
    r = matches[0]
    kind = "stub" if r["kind"] == "stub" else ("named" if r["name"] else "anonymous")
    return kind, [r["token"]], label(r)


SAMPLE = re.compile(r"^\s*(.+?)\s+(\d+)\s+(\d+)\.(\d{9}):\s+([a-fA-F0-9]+)\s+(.+) \((.*)\)$")


def resolve(out):
    trace = json.loads((out / "profile/jit-process.json").read_text())
    pid, horizon = trace["pid"], trace["until_ns"]
    records = intervals(out / "jit-events.log.gz", pid, horizon)
    pages, stats = index_methods(records)
    stats["registrations"] = len(records)
    stats["retirements"] = sum(r["retired_ns"] is not None for r in records.values())
    with gzip.open(out / "jit-methods.jsonl.gz", "wt") as methods:
        for r in records.values():
            print(json.dumps(r), file=methods)
    with (gzip.open(out / "samples-original.txt.gz", "rt", errors="replace") as source,
          gzip.open(out / "samples.txt.gz", "wt") as dest,
          gzip.open(out / "jit-resolutions.jsonl.gz", "wt") as audit):
        for line_no, line in enumerate(source, 1):
            m = SAMPLE.match(line.rstrip("\n"))
            if not m:
                require(not line.strip(), "Unexpected perf script format")
            elif m[7] == f"/tmp/perf-{pid}.map":
                stamp = int(m[3]) * 1_000_000_000 + int(m[4])
                ip = int(m[5], 16)
                if stamp < horizon:
                    status, tokens, symbol = lookup(pages, ip, stamp)
                else:
                    status, tokens, symbol = "outside", [], None
                stats[status] += 1
                if symbol:
                    # Escape arbitrary identifier text before writing a perf line.
                    safe = json.dumps(symbol, ensure_ascii=True)[1:-1].replace(" (", " \\x28")
                    line = line[:m.start(6)] + safe + line[m.end(6):]
                print(json.dumps(dict(line=line_no, tid=int(m[2]), ip=ip, time_ns=stamp, status=status,
                                      tokens=tokens)), file=audit)
            dest.write(line)
    stats["pid"] = pid
    (out / "jit-coverage.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(dict(stats))
    require(stats["named"] + stats["anonymous"] > 0, "No matching script method samples")


if __name__ == "__main__":
    if sys.argv[1:] == ["instrument"]:
        instrument()
    elif len(sys.argv) == 3 and sys.argv[1] == "resolve":
        resolve(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
