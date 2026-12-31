"""Hosted trace_linux.py capture, or offline analysis of its extracted results.

The independent -G pass supplies the sampled instruction. Retain unresolved
samples in each denominator, even for truncated DWARF stacks. The views in
callers.csv overlap. A sample contributes at most once to any one view.
"""
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
import gzip
import json
import os
from pathlib import Path
import re
from statistics import mean
import subprocess
import sys


PERIOD_NS = 5_025_125  # cpu-clock, ~199 samples per user CPU second
REVISION = "79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d"
HEAD = re.compile(r"^(.+?)\s+(\d+)\s+(\d+\.\d+):\s*(.*)$")
FRAME = re.compile(r"^(?:0x)?([a-fA-F0-9]+)\s+(.+?)\s+\((.*)\)$")
HASH = re.compile(r"::h[0-9a-f]{16}\b")
BOUNDARY = re.compile(r"::(?:handle_reflow|layout_reflow(?:_deprecated)?|reflow)(?:::|$)")
QUERY = re.compile(r"::(?:[a-z0-9_]+_query|query_[a-z0-9_]+)(?:::|$)")
GETTER = re.compile(r"::(?:get_|[gG]et(?:Bounding|Client|Computed|Offset|Scroll)|[oO]ffset|[sS]croll|[cC]lient)")
UNKNOWN = "(unresolved)"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def capture():
    check(sys.platform == "linux" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted Linux only")
    tools = Path(__file__).resolve().parent
    driver = (tools / "trace_linux.py").read_text()
    old = '"-e", "cpu-clock:u", "-c", "1000003", "-p", targets'
    new = f'"-e", "cpu-clock:u", "-c", "{PERIOD_NS}", "--call-graph", "dwarf,16384", "-p", targets'
    check(driver.count(old) == 1, "Unexpected profiler recipe")
    copy = Path("results/trace_stacks_driver.py")
    copy.write_text(driver.replace(old, new))
    subprocess.run([sys.executable, "-u", str(copy), "--profile"],
                   env=dict(os.environ, PYTHONPATH=str(tools)), check=True)


def windows(root):
    def read(key):
        return json.loads((root / "profile" / (key + ".json")).read_text())
    origin, marks = read("timeline")
    raw, offsets = read("raw"), read("offsets")
    check(len(offsets) == 2 and len(raw) == 10 and len(raw[0]["tests"]) == 20, "Bad run dimensions")
    labels = {f"{s}.{a}-{p}": (s, a, p) for s, suite in raw[0]["tests"].items()
              for a in suite["tests"] for p in ("sync", "async")}
    seen, wall, intervals, deviations = Counter(), Counter(), [], []
    for label, start, ms in marks:
        if label not in labels:
            continue
        s, a, p = labels[label]
        i = seen[label]
        seen[label] += 1
        official = raw[i]["tests"][s]["tests"][a]["tests"][p.title()]
        check(ms >= 0 and official >= 0, "Negative interval")
        deviations.append(abs(ms - official))
        t = (origin + start) / 1000 - mean(offsets) / 1e9
        intervals.append((t, t + ms / 1000, s, a, i, p))
        wall[s, i, p] += official
        wall[s, i, "all"] += official
    check(len(intervals) == 1160 and len(labels) == 116 and set(seen.values()) == {10}, "Missing action marks")
    intervals.sort()
    overlap = sum(max(0, a[1] - b[0]) for a, b in zip(intervals, intervals[1:])) * 1000
    check(overlap < 40, "Unexpected timeline overlap")
    return intervals, wall, dict(overlap_ms=overlap, offset_difference_ms=abs(offsets[1]-offsets[0])/1e6,
                                 largest_marker_difference_ms=max(deviations),
                                 marker_differences_over_025_ms=sum(x > .25 for x in deviations))


def samples(path):
    key, frames = None, []
    with gzip.open(path, "rt", errors="replace") as stream:
        for line in stream:
            line = line.strip()
            if not line:
                continue
            header = HEAD.match(line)
            if header:
                if key is not None:
                    yield key, frames
                thread, tid, stamp, line = header.groups()
                key, frames = (thread, tid, stamp), []
                if not line:
                    continue
            frame = FRAME.match(line)
            check(frame and key is not None, f"Unexpected perf row {line[:100]!r}")
            ip, sym, dso = frame.groups()
            sym = HASH.sub("", sym)
            if sym == "[unknown]":
                sym = "[jit]" if dso.startswith("/tmp/perf-") else UNKNOWN
            frames.append((int(ip, 16), sym))
    if key is not None:
        yield key, frames


def crate(symbol):
    return symbol.lstrip("<").removeprefix("&mut ").split("::", 1)[0]


def attribution(chain):
    # Stop at gaps. An older surviving frame may be unrelated to the immediate caller.
    prefix = []
    for symbol in chain:
        if symbol in (UNKNOWN, "[jit]"):
            break
        prefix.append(symbol)
    leaf = crate(chain[0])
    if leaf == "sanderling_memory":
        owner = next((s for s in prefix[1:] if "::" in s and crate(s) not in
                      {"sanderling_memory", "alloc", "core", "std", "hashbrown", "smallvec"}), UNKNOWN)
        yield "allocator leaf by first visible caller", owner
    style_layout = leaf in {"style", "layout", "selectors", "servo_arc", "cssparser"}
    reflow = any(crate(s) in {"layout", "script"} and BOUNDARY.search(s) for s in prefix)
    if style_layout or reflow:
        scripts = [s for s in prefix if crate(s) in {"script", "script_bindings"}]
        initiator = next((s for s in scripts if QUERY.search(s)), None)
        if initiator is None:
            initiator = next((s for s in scripts if GETTER.search(s)), UNKNOWN)
        if style_layout:
            yield "style or layout leaf by visible query", initiator
        if reflow:
            yield "inclusive reflow by visible query", initiator


def analyze(root):
    check((root / "revision.txt").read_text().strip() == REVISION, "Wrong revision")
    spans, wall, meta = windows(root)
    starts = [r[0] for r in spans]
    leaves, stacks = {}, {}
    for key, frames in samples(root / "leaves.txt.gz"):
        if not key[0].startswith("Script#"):
            continue
        check(key not in leaves and len(frames) == 1, "Expected one authoritative leaf per sample")
        leaves[key] = frames[0]
    for key, frames in samples(root / "stacks.txt.gz"):
        if key in leaves:
            check(key not in stacks, "Duplicate stack")
            stacks[key] = frames
    counts, hits = Counter(), []
    for key, leaf in leaves.items():
        _, tid, stamp = key
        t = float(stamp)
        j = bisect_right(starts, t) - 1
        if j < 0 or t >= spans[j][1]:
            continue
        _, _, suite, action, i, phase = spans[j]
        frames = stacks.get(key, [])
        # Some perf versions print the return PC one byte earlier.
        def matches(frame):
            return frame[1] == leaf[1] and abs(frame[0] - leaf[0]) <= 1
        if frames and matches(frames[0]):
            order = "leaf first"
        elif frames and matches(frames[-1]):
            frames = list(reversed(frames))
            order = "leaf last"
        else:
            frames, order = [leaf], "missing or inconsistent"
        counts[suite, i, phase, tid] += 1
        hits.append((key, suite, action, i, phase, order, [s for ip, s in frames]))
    totals, named, order_counts, per_view = Counter(), Counter(), Counter(), defaultdict(Counter)
    costs, groupings = defaultdict(lambda: [0, 0., 0.]), defaultdict(set)
    with gzip.open(root / "matched.jsonl.gz", "wt") as f:
        for key, suite, action, i, phase, order, chain in hits:
            _, tid, stamp = key
            n = counts[suite, i, phase, tid]
            cpu = min(PERIOD_NS / 1e6, wall[suite, i, phase] / n)
            order_counts[order] += 1
            info = dict(at=float(stamp), tid=tid, phase=phase, suite=suite, action=action,
                        iteration=i+1, alignment=order, frames=chain)
            print(json.dumps(info, separators=(",", ":")), file=f)
            for view, caller in attribution(chain):
                k = phase + " / " + view
                totals[k] += 1
                named[k] += caller != UNKNOWN
                per_view[k][crate(caller)] += 1
                for level, label in [("symbol", caller), ("crate", crate(caller))]:
                    row = (phase, view, level, label)
                    groupings[row].add(suite)
                    values = costs[row]
                    values[0] += 1
                    values[1] += .5 * cpu / wall[suite, i, phase]
                    values[2] += .5 * cpu / wall[suite, i, "all"]
    with (root / "callers.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["phase", "view", "level", "caller", "suites", "hits", "phase_wall_pct", "total_wall_pct"])
        for row, values in sorted(costs.items(), key=lambda it: (it[0][:3], -it[1][2])):
            w.writerow([*row, len(groupings[row]), *values])
    meta.update(revision=REVISION, period_ns=PERIOD_NS, script_hits=len(hits), matched=order_counts,
                hits_per_view=totals, attributed=named, raw_crate_counts=per_view,
                method="Exclusive sampled leaf or inclusive reflow, views overlap. Script threads only. "
                       "User CPU capped per TID per suite, iteration and phase. Each of 200 cells has equal weight. "
                       "Callers are surviving native symbols. Inlining and missing unwind data limit coverage.")
    text = json.dumps(meta, indent=2, sort_keys=True)
    (root / "coverage.json").write_text(text + "\n")
    print(text)
    check(len(hits) > 0 and order_counts["missing or inconsistent"] < .1 * len(hits), "Stack alignment failed")
    check(any(k.startswith("sync / allocator") and v for k, v in named.items()), "No synchronous allocator callers")
    check(any(k.startswith("sync / inclusive") and v for k, v in named.items()), "No synchronous reflow initiators")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Use capture on the hosted runner, or supply an extracted result directory")
    if sys.argv[1] == "capture":
        capture()
    else:
        analyze(Path(sys.argv[1]))
