"""Offline bytecode attribution from a timed Linux recording, no engine execution."""
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
import sys

import review_gap47 as gp
from review_gap47 import require


def records(path, pid):
    live, extents = {}, {}
    pages, owners, physical = defaultdict(list), defaultdict(set), defaultdict(list)
    seq = stamp = skipped = 0
    with gzip.open(path, "rt", errors="replace") as stream:
        for line in stream:
            if "J8MAP34 " not in line:
                continue
            require(line.startswith("J8MAP34 ") and line.endswith("\n"), "interleaved map record")
            _, process, n, ns, op, *args = line.split()
            if int(process) != pid:
                continue
            require(int(n) == seq + 1 and int(ns) >= stamp, "missing or unordered event")
            seq, stamp = int(n), int(ns)
            if op == "+":
                addr, length, kind, function, left, right, sites, name, source = args
                lo, hi = int(addr, 16), int(addr, 16) + int(length)
                require(kind in ("new", "again", "cache", "stub") and hi > lo, "unknown lease")
                live[seq] = row = [lo, hi, stamp, 1 << 63, kind, name, source, left, right]
                for p in range(lo >> 12, 1 + ((hi-1) >> 12)):
                    pages[p].append(row)
            elif op == "-":
                row = live.pop(int(args[0]))
                require(row[4] != "stub", "retired launcher")
                row[3] = stamp
            elif op == "U":
                skipped += 1
            elif op == "D":
                base = int(args[0], 16)
                for addr in owners.pop(base, ()):
                    info = extents.pop(addr)
                    require(info["base"] == base, "batch mismatch")
                    info["until"] = stamp
            elif op == "B":
                base, addr = (int(v, 16) for v in args[:2])
                size, count, part = map(int, args[2:5])
                encoded = args[5]
                require(base <= addr and size > 0 and len(encoded) % 24 == 0 and
                        len(encoded) == 24 * min(count - 96 * part, 96), "truncated code map")
                if part == 0:
                    require(addr not in extents, "reused live code address")
                    entry = dict(base=base, addr=addr, from_ns=stamp, until=1<<63, size=size, count=count,
                                 starts=[], ends=[], tags=[])
                    physical[addr].append(entry)
                    extents[addr] = entry
                    owners[base].add(addr)
                table = extents[addr]
                require((table["size"], table["base"], table["count"], len(table["tags"])) ==
                        (size, base, count, 96 * part), "missing source ranges")
                for j in range(0, len(encoded), 24):
                    lo, hi, tag = (int(encoded[i:i+8], 16) for i in range(j, j+24, 8))
                    require(0 <= lo < hi <= size and tag < (1<<31), "invalid Cranelift range")
                    require(not table["ends"] or table["ends"][-1] <= lo, "overlapping locations")
                    table["starts"].append(lo)
                    table["ends"].append(hi)
                    table["tags"].append(tag)
            else:
                raise ValueError(op)
    maps = [e for tables in physical.values() for e in tables]
    require(maps and pages and all(len(e["tags"]) == e["count"] for e in maps), "incomplete maps")
    stats = dict(events=seq, code_maps=len(maps), ranges=sum(x["count"] for x in maps),
                 omitted_code_maps=skipped, mapped_bytes=sum(sum(x["ends"])-sum(x["starts"]) for x in maps),
                 code_bytes=sum(x["size"] for x in maps), reused_addresses=sum(len(v)>1 for v in physical.values()))
    return pages, physical, stats


def resolve(pages, physical, ip, t):
    # Leases can share a single body. Require agreement on its exact executable bounds.
    rows = [x for x in pages.get(ip >> 12, ()) if x[0] <= ip < x[1] and x[2] <= t < x[3]]
    if not rows:
        return ("unleased", "", 0, -1)
    if len({(r[0], r[1]) for r in rows}) != 1:
        return ("conflicting-bounds", "", 0, -1)
    lo, hi = rows[0][:2]
    if rows[0][4] == "stub":
        require(len(rows) == 1, "launcher conflict")
        return ("stub", rows[0][5], 0, -1)
    kinds = {row[4] for row in rows}
    phase = next(iter(kinds)) if len(kinds) == 1 else "shared"
    tables = [e for e in physical.get(lo, ()) if e["from_ns"] <= t < e["until"] and lo+e["size"] == hi]
    if len(tables) != 1:
        return ("no-physical-map", phase, 0, -1)
    table = tables[0]
    i = bisect_right(table["starts"], ip-lo) - 1
    if i < 0 or table["ends"][i] <= ip-lo:
        return ("code-gap", phase, 0, -1)
    return ("mapped", phase, table["tags"][i], table["from_ns"])


def details(answer, names):
    status, kind, tag, body = answer
    if status != "mapped":
        return ("stub."+kind if status == "stub" else status, "-", "-", "-", kind, "-", "-")
    category, opcode = (tag >> 25) & 3, tag & 4095
    label = ("unmarked", names.get(str(opcode), "unknown-op"), "entry", "shared-exit")[category]
    site = "merged" if tag & (1 << 27) else "outer"
    transfer = ("ordinary", "interpreter-step", "merged-exit", "unrun")[tag >> 28 & 3]
    temperature = "cold" if tag & (1 << 30) else "normal"
    pc = (tag >> 12) & 8191 if category == 1 else "-"
    return (label, temperature, transfer, site, kind, body, pc)


def run(root, out):
    read = lambda fn: (root/fn).read_bytes()
    require(read("revision.txt").decode().strip() == gp.REV and read("benchmark.txt").decode().strip() == gp.SP,
            "unexpected diagnostic inputs")
    rec = json.loads(read("recorder.json"))
    require(rec["period"] == gp.PERIOD and rec["method"] == "fp", "wrong profiler")
    names = json.loads(read("ops48.json"))
    pages, physical, stats = records(root/"profile/child.log.gz", rec["pid"])
    ranges, wall, meta = gp.times(read)
    starts = [r[0] for r in ranges]
    active, totals, counts = Counter(), Counter(), Counter()
    for (s, i, action, p), ns in wall.items():
        active[s, i, p] += ns
        totals[s, i] += ns
    chosen = []
    with (root/"stacks.txt.gz").open("rb") as f:
        for key, chain in gp.frames(f):
            if not key[0].startswith("Script#"):
                continue
            stamp = key[2]
            j = bisect_right(starts, stamp)-1
            if j < 0 or stamp >= ranges[j][1]:
                continue
            lo, hi, s, i, action, p = ranges[j]
            counts[s, i, p] += 1
            if not chain:
                continue
            for depth, frame in enumerate(chain):
                family = gp.family(frame)
                if family == "JIT range":
                    ip = frame[0]
                    result = resolve(pages, physical, ip, stamp)
                    # A caller PC might be adjusted by perf. No choice between
                    # two different bytecodes at a return-address boundary.
                    if depth and resolve(pages, physical, ip-1, stamp) != result:
                        result = ("return-boundary", "", 0, -1)
                    owner = chain[depth-1][1] if depth else "-"
                    view = "native-J8" if depth else "JIT-leaf"
                    info = details(result, names)
                    chosen.append((s, i, action, p, view, info, owner, stamp, ip,
                                   min(stamp-lo, hi-stamp) > 1_000_000+meta["drift_ns"]))
                    break
                if family != "J8 runtime":
                    break
    rows = defaultdict(Counter)
    out.mkdir(exist_ok=True)
    with (out/"pcs.csv").open("w", newline="") as stream:
        w = csv.writer(stream)
        w.writerow("suite iteration action phase view opcode block path origin lease body_stamp pc owner sample_ns ip interior wall_pct".split())
        for s, i, action, p, view, info, owner, stamp, ip, interior in chosen:
            label, cold, route, origin, kind, _, _ = info
            weight = min(gp.PERIOD, active[s, i, p]/counts[s, i, p]) * 100 / (200 * totals[s, i])
            w.writerow([s, i+1, action, p, view, *info, owner, stamp, hex(ip), int(interior), weight])
            for split, name in (("operation", label), ("block", cold), ("path", route),
                                ("origin", origin), ("owner", owner), ("lease", kind),
                                ("detail", f"{label} {cold} {route} {origin}")):
                r = rows[view, split, name]
                r["samples"] += 1
                r["wall_pct"] += weight
                r["interior_pct"] += weight * interior
                r["warm_pct"] += weight * (i >= 2) / .8
                r["early_pct"] += weight * (i < 2) / .2
    with (out/"operations.csv").open("w", newline="") as stream:
        w = csv.writer(stream)
        fields = "samples wall_pct early_pct warm_pct interior_pct".split()
        w.writerow(["view", "split", "name", *fields])
        for key, value in sorted(rows.items(), key=lambda r: -r[1]["wall_pct"]):
            w.writerow([*key, *(value[f] for f in fields)])
    stats["timed_script"] = sum(counts.values())
    stats["JIT_leaf"] = sum(r[4] == "JIT-leaf" for r in chosen)
    stats["JIT_bytecode"] = sum(r[4] == "JIT-leaf" and r[5][-1] != "-" for r in chosen)
    stats["JIT_cold"] = rows["JIT-leaf", "block", "cold"]["samples"]
    stats["JIT_entry"] = rows["JIT-leaf", "operation", "entry"]["samples"]
    stats["native_J8"] = sum(r[4] == "native-J8" for r in chosen)
    stats["native_bytecode"] = sum(r[4] == "native-J8" and r[5][-1] != "-" for r in chosen)
    (out/"coverage.json").write_text(json.dumps(stats, indent=2))
    print(stats)
    require(stats["JIT_leaf"] > 1000 and stats["JIT_bytecode"] > 500, "too few attributed PCs")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
