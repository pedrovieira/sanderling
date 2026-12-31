"""Recheck saved perf samples, lifetimes and action windows without executing archive code.

python -B tools/review_jit_methods.py linux-methods34.zip linux-process25.zip [--report PATH] [--json PATH]
"""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from decimal import Decimal
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import geometric_mean
from zipfile import ZipFile


REV = "1eb38e59ca34a7b86825eaf6f80773492eac2180"
PERIOD_MS = 1_000_003 / 1_000_000
LINE = re.compile(r"^\s*(.+?)\s+(\d+)\s+(\d+)\.(\d{9}):\s+([a-fA-F0-9]+)\s+(.+) \((.*)\)$")
PHASES = {"all": range(10), "early": range(2), "warm": range(2, 10)}
STUBS = "launch careful call construct getter direct direct_far append reach".split()


def check(test, message):
    if not test:
        raise ValueError(message)


def lines(z, path):
    with gzip.open(z.open(path), "rt", encoding="utf8", errors="replace") as f:
        yield from f


def leases(z):
    """Cross-check each saved record against its creation and, if present, retirement."""
    process = json.loads(z.read("profile/jit-process.json"))
    pid, end = process["pid"], process["until_ns"]
    live, entries, last, seq = {}, {}, 0, 0
    for line in lines(z, "jit-events.log.gz"):
        if "J8MAP34 " not in line:
            continue
        tag, p, n, ns, op, *args = line.split()
        if int(p) != pid:
            continue
        seq += 1
        check(tag == "J8MAP34" and int(n) == seq and int(ns) >= last, "Lost or reordered event")
        last = int(ns)
        if op == "-":
            token, = args
            entry = live.pop(int(token))
            check(entry["kind"] != "stub", "Unexpected stub retirement")
            entry.update(retired_ns=last, until_ns=min(last, end))
            continue
        addr, size, kind, function, first, final, sites, name, path = args
        start, size = int(addr, 16), int(size)
        check(op == "+" and size > 0 and start > 0, "Unknown installation")
        if kind == "stub":
            check(name in STUBS, "Unknown launcher")
            path = "<launcher>"
        else:
            check(name.startswith("x") and path.startswith("x"), "Invalid hex encoding")
            name, path = (bytes.fromhex(v[1:]).decode() for v in (name, path))
        live[seq] = entries[seq] = dict(token=seq, pid=pid, start=start, end=start + size,
            kind=kind, function=int(function), first=int(first), last=int(final), sites=int(sites),
            name=name, source=path, installed_ns=last, retired_ns=None, until_ns=end)
    buckets = defaultdict(list)
    saved = map(json.loads, lines(z, "jit-methods.jsonl.gz"))
    for r, copy in zip(entries.values(), saved, strict=True):
        check(r == copy, f"Lease metadata mismatch for {r['token']}")
        if r["installed_ns"] < r["until_ns"]:
            for page in range(r["start"] >> 12, ((r["end"] - 1) >> 12) + 1):
                buckets[page].append(r)
    return pid, end, buckets, len(entries), len(entries) - len(live)


def classify(index, ip, ns):
    matches = []
    for m in index[ip >> 12]:
        if m["start"] <= ip < m["end"]:
            check(ns not in (m["installed_ns"], m["until_ns"]), "Boundary sample cannot be attributed")
            if m["installed_ns"] < ns < m["until_ns"]:
                matches.append(m)
    check(matches, "No live interval")
    tokens = [m["token"] for m in matches]
    # Hex decoding already normalizes the serialized name. Preserve case, spacing,
    # full script path and source offsets. Never infer a label from the active suite.
    keys = {(m["name"], m["source"], m["first"], m["last"]) for m in matches}
    if len(matches) > 1:
        if len(keys) > 1 or len({(m["start"], m["end"], m["sites"]) for m in matches}) > 1:
            return "ambiguous", tokens, ("opaque", None)
        key, = keys
        if not key[1] or not 0 <= key[2] < key[3] < 2**32 - 1:
            return "ambiguous", tokens, ("opaque", None)
        return "ambiguous", tokens, ("shared_named" if key[0] else "shared_unnamed", key)
    key, = keys
    kind = "stub" if matches[0]["kind"] == "stub" else "named" if key[0] else "anonymous"
    return kind, tokens, (kind, key)


def windows(z):
    origin, marks = json.loads(z.read("profile/timeline.json"), parse_float=Decimal)
    offsets = json.loads(z.read("profile/offsets.json"))
    offset = Decimal(sum(offsets)) / 2
    raw = json.loads(z.read("profile/raw.json"))
    suites = list(raw[0]["tests"])
    keys = {f"{s}.{case}-{p.lower()}": (s, case, p) for s in suites
            for case in raw[0]["tests"][s]["tests"] for p in ("Sync", "Async")}
    wall = {(s, i): row["tests"][s]["total"] for i, row in enumerate(raw) for s in suites}
    check(len(raw) == 10 and len(suites) == 20 and len(keys) == 116, "Unexpected suite set")
    for i, row in enumerate(raw):
        check(math.isclose(row["score"], 1000 / geometric_mean(wall[s, i] for s in suites)), "Score mismatch")
    counts, spans = Counter(), []
    for name, start, length in marks:
        if name not in keys:
            continue
        suite, case, phase = keys[name]
        i = counts[name]
        counts[name] += 1
        t = raw[i]["tests"][suite]["tests"][case]["tests"][phase]
        a = round((origin + start) * 1_000_000 - offset)
        spans.append((a, a + round(length * 1_000_000), suite, i, case, phase, abs(float(length) - t)))
    spans.sort()
    check(len(spans) == 1160 and all(counts[k] == 10 for k in keys), "Missing windows")
    overlap = sum(max(0, a[1] - b[0]) for a, b in zip(spans, spans[1:]))
    check(overlap < 40_000_000, "Overlapping markers")
    return suites, wall, spans, dict(offset_range_ns=abs(offsets[1]-offsets[0]),
        overlap_ms=overlap/1e6, max_marker_difference_ms=max(s[-1] for s in spans))


def load(path, mapped):
    cells = defaultdict(Counter)
    with ZipFile(path) as z:
        check(z.read("revision.txt").decode().strip() == REV, "Unexpected revision")
        suites, wall, spans, meta = windows(z)
        starts = [s[0] for s in spans]
        if mapped:
            pid, end, index, count, retired = leases(z)
            audit = map(json.loads, lines(z, "jit-resolutions.jsonl.gz"))
            coverage = json.loads(z.read("jit-coverage.json"))
            check((pid, count, retired) == (coverage["pid"], coverage["registrations"], coverage["retirements"]),
                  "Invalid method totals")
            meta.update(registrations=count, retirements=retired)
        statuses = Counter()
        stream = "samples-original.txt.gz" if mapped else "samples.txt.gz"
        for n, line in enumerate(lines(z, stream), 1):
            if not line.strip():
                continue
            match = LINE.match(line)
            check(match, f"Unknown perf line {n}")
            comm, tid, sec, ns, addr, sym, dso = match.groups()
            stamp = int(sec) * 10**9 + int(ns)
            hit = ("other", None)
            if dso.startswith("/tmp/perf-"):
                check(comm.startswith("Script#") and sym == "[unknown]", "Unexpected pre-resolved sample")
                hit = ("unknown_map", None)
                if mapped:
                    check(dso == f"/tmp/perf-{pid}.map" and stamp < end, "Wrong PID or time range")
                    ip = int(addr, 16)
                    status, tokens, hit = classify(index, ip, stamp)
                    statuses[status] += 1
                    if hit[0].startswith("shared_"):
                        meta["whole_trace_agreement"] = meta.get("whole_trace_agreement", 0) + 1
                    check(next(audit) == dict(line=n, tid=int(tid), ip=ip, time_ns=stamp, status=status,
                                             tokens=tokens), f"Resolution mismatch at sample {n}")
            if not comm.startswith("Script#"):
                continue
            j = bisect_right(starts, stamp) - 1
            if j >= 0 and stamp < spans[j][1]:
                _, _, suite, i, case, phase, _ = spans[j]
                cells[suite, i, tid][hit + (case, phase)] += 1
        if mapped:
            check(next(audit, None) is None and all(coverage[k] == v for k, v in statuses.items()),
                  "Resolution count mismatch")
            meta["whole_trace_counts"] = dict(statuses)
    meta.update(file=path.name, sha256=sha256(path.read_bytes()).hexdigest(), windows=len(spans))
    return suites, cells, wall, meta


def summarize(data, iterations, suites):
    _, cells, wall, _ = data
    raw, cost = Counter(), Counter()
    pool = len(iterations) * len(suites)
    for (s, i, tid), counts in cells.items():
        if s not in suites or i not in iterations:
            continue
        weight = min(PERIOD_MS / wall[s, i], 1/counts.total()) * 100 / pool
        for (kind, key, case, phase), n in counts.items():
            labels = ["script", kind]
            if kind != "other":
                labels += ["map", ("case", case, phase)]
            if kind in ("shared_named", "shared_unnamed", "opaque"):
                labels.append("shared")
            if kind in ("shared_named", "shared_unnamed"):
                labels.append("agreement")
            if kind in ("named", "shared_named"):
                labels += ["all_named", ("method", *key)]
            if kind == "stub":
                labels.append(("stub", key[0]))
                if key[0] == "call":
                    labels.append(("call_case", case, phase))
            for label in labels:
                raw[label] += n
                cost[label] += n * weight

    def share(k):
        return dict(n=raw[k], core=cost[k], script=100*cost[k]/cost["script"] if cost["script"] else 0,
                    map=100*cost[k]/cost["map"] if cost["map"] and k not in ("script", "other") else None)

    summary = {k: share(k) for k in ("script", "map", "stub", "named", "anonymous", "shared", "agreement",
                                    "shared_named", "shared_unnamed", "opaque", "all_named")}
    summary["stubs"] = {name: share(("stub", name)) for name in STUBS}
    summary["methods"], summary["cases"], summary["call_cases"] = [], [], []
    for key, _ in cost.most_common():
        if isinstance(key, tuple) and key[0] == "method":
            _, name, source, start, end = key
            summary["methods"].append(dict(name=name, source=source, first=start, last=end, **share(key)))
        if isinstance(key, tuple) and key[0] in ("case", "call_case"):
            summary[key[0]+"s"].append(dict(case=key[1], phase=key[2], **share(key)))
    return summary


def analyze(current, old):
    data = {"mapped": load(current, True), "prior": load(old, False)}
    suites = data["mapped"][0]
    check(suites == data["prior"][0], "Different benchmarks")
    out = {"archives": {k: v[3] for k, v in data.items()}, "groups": {}}
    for label, it in PHASES.items():
        def compare(selected):
            return {k: summarize(v, it, selected) for k, v in data.items()}
        out["groups"][label] = {**compare(suites), "suites": {s: compare([s]) for s in suites}}
    return out


def markdown(out):
    groups = out["groups"]
    m = groups["all"]["mapped"]
    early, warm = [groups[k]["mapped"] for k in ("early", "warm")]
    prior = groups["all"]["prior"]["map"]["script"]
    trace = out["archives"]["mapped"]
    a, s = m["agreement"]["n"], m["shared"]["n"]
    stubs = sorted(STUBS, key=lambda k: -m["stubs"][k]["n"])
    rows = ["# Linux J8 method samples, hosted run 52934177347", "",
            f"Unresolved perf-map addresses consumed {prior:.2f}% of timed script CPU in the prior run. "
            f"The instrumented run places {m['map']['script']:.2f}% there. The largest part is compiled "
            f"JavaScript. The shared call stub accounts for {warm['stubs']['call']['script']:.2f}% of warm "
            f"script CPU and {warm['stubs']['call']['core']:.2f}% of one core over warm action windows. "
            "These are leaf samples. They do not identify the target or cache eligibility of each call.", "",
            f"All {m['map']['n']:,} timed perf-map samples were on script threads. "
            f"{m['stub']['n']:,} landed in launcher stubs, including {m['stubs']['call']['n']:,} in call. "
            f"Single live methods account for {m['named']['n']:,} named hits and {m['anonymous']['n']:,} "
            f"unnamed hits. The remaining {s:,} landed at shared addresses.", "",
            f"Of {s:,} shared hits, {a:,} ({100*a/s:.2f}%) agree on recorded identity across all live entries. "
            f"{m['shared_named']['n']:,} have names and {m['shared_unnamed']['n']:,} have only a path and span. "
            f"The other {s-a:,} remain opaque. Early agreement is {early['agreement']['n']}/{early['shared']['n']}, "
            f"warm agreement is {warm['agreement']['n']:,}/{warm['shared']['n']:,}. Including untimed samples, "
            f"{trace['whole_trace_agreement']:,}/{trace['whole_trace_counts']['ambiguous']:,} agree. "
            "No shared token was selected. First and last mark source-text "
            "offsets in Loaded.source. Machine-code bounds and site counts also agree. The trace contains no "
            "independent bytecode bounds.", "",
            "## Share of timed script CPU (%)", "",
            "Early covers iterations 1–2 and warm covers 3–10. Prior and mapped are separate diagnostic runs of "
            "revision 1eb38e59. Equal suite and iteration weighting uses a 1.000003 ms sample period and caps "
            "each thread at one core within its suite and iteration. Core % divides estimated script CPU by "
            "timed wall duration. Other percentages divide by weighted script CPU. Counts are unweighted.", "",
            "| Group | Prior map | Mapped | All named | Unnamed | Opaque | Stubs | call | Map core % |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for group, run in groups.items():
        cur = run["mapped"]
        values = [run["prior"]["map"]["script"], cur["map"]["script"], cur["all_named"]["script"],
                  cur["anonymous"]["script"]+cur["shared_unnamed"]["script"], cur["opaque"]["script"],
                  cur["stub"]["script"], cur["stubs"]["call"]["script"], cur["map"]["core"]]
        rows.append(f"| {group} | " + " | ".join(f"{v:.2f}" for v in values) + " |")
    rows += ["", "## Launcher stubs", "", "| Stub | Hits | All % | Early % | Warm % |",
             "|---|---:|---:|---:|---:|"]
    for name in stubs:
        values = [b["mapped"]["stubs"][name]["script"] for b in groups.values()]
        rows.append(f"| {name} | {m['stubs'][name]['n']} | " + " | ".join(f"{n:.3f}" for n in values) + " |")
    rows += ["", "## Suite evidence", "",
             "Prior and mapped include all iterations. The last five columns use warm iterations. "
             "Rankings group equal names, paths and source spans. A nonempty recorded name counts as named, "
             "including the literal name anonymous. Full paths where available and action "
             "breakdowns appear in the JSON output.", "",
             "| Suite | Prior % | Mapped % | Warm map % | Stub % | call % | Opaque % | Leading named method (% script, hits) |",
             "|---|---:|---:|---:|---:|---:|---:|---|"]
    for suite, both in groups["all"]["suites"].items():
        r = groups["warm"]["suites"][suite]["mapped"]
        values = [both["prior"]["map"]["script"], both["mapped"]["map"]["script"], r["map"]["script"],
                  r["stub"]["script"], r["stubs"]["call"]["script"], r["opaque"]["script"]]
        hot = next(iter(r["methods"]), None)
        name = f"{hot['name']} ({hot['script']:.2f}%, {hot['n']})" if hot else "—"
        rows.append(f"| {suite} | " + " | ".join(f"{v:.2f}" for v in values) + f" | {name} |")
    rows += ["", "Window membership uses monotonic time, the average measured clock offset and the most recent "
             "start in overlapping windows. Every registration and retirement was replayed and every saved "
             "sample token set checked. The maps identify sampled instruction locations. These two traces "
             "cannot establish a speedup or retroactively name addresses in the prior run.", ""]
    return "\n".join(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("current", type=Path)
    p.add_argument("old", type=Path)
    p.add_argument("--report", type=Path)
    p.add_argument("--json", type=Path)
    args = p.parse_args()
    result = analyze(args.current, args.old)
    report = markdown(result)
    if args.report:
        args.report.write_text(report, encoding="utf8")
    else:
        print(report)
    if args.json:
        args.json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
