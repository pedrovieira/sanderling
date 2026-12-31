"""Offline only. No binary, shared object, or archive-supplied code is executed."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
from decimal import Decimal
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import mean
from zipfile import ZipFile

REV = "bc814c5513e34ce88f1eb15756bf1b88374352f0"
SP = "1386415be8fef2f6b6bbdbe1828872471c5d802a"
PERIOD = 1_000_003
OLD = {"1eb38e59ca34a7b86825eaf6f80773492eac2180": ("samples.txt.gz", PERIOD),
       "79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d": ("leaves.txt.gz", 5_025_125)}
HEAD = re.compile(r"^(.+?)\s+(\d+)\s+(\d+)\.(\d{9}):\s*(.*)$")
FRAME = re.compile(r"^(?:0x)?([\da-fA-F]+)\s+(.+?)\s+\((.*)\)$")
HASH = re.compile(r"::h[0-9a-f]{16}\b")
GC = re.compile(r"(?:^|::)(?:_?trace(?:_object)?|relocate|visit_as|drop_as|finish_marking|start_marking)(?:::|$)")
REFLOW = re.compile(r"::(?:handle_reflow|layout_reflow(?:_deprecated)?|reflow|perform_reflow|force_reflow)(?:::|$)")
ENG = {"paragc", "GC", "layout", "bridge", "DOM", "J8 runtime", "interpreter", "allocator", "parser", "reflow"}
JS = {"J8 runtime", "interpreter", "JIT range"}
DOM = {"bridge", "DOM"}
LAYOUT = {"layout", "reflow"}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def frames(data):
    key = None
    with gzip.GzipFile(fileobj=data) as fp:
        for b in fp:
            line = b.decode(errors="replace").strip()
            if not line:
                continue
            m = HEAD.fullmatch(line)
            if m:
                if key is not None:
                    yield key, stack
                thread, tid, sec, frac, line = m.groups()
                key = (thread, int(tid), int(sec)*10**9 + int(frac))
                stack = []
                if not line:
                    continue
            m = FRAME.fullmatch(line)
            require(m and key is not None, "Unknown perf syntax " + line[:150])
            ip, name, mod = m.groups()
            stack.append((int(ip, 16), HASH.sub("", name), mod))
    if key is not None:
        yield key, stack


def times(read):
    load = lambda fn: json.loads(read("profile/" + fn + ".json"), parse_float=Decimal)
    origin, marks = load("timeline")
    offsets, raw = load("offsets"), load("raw")
    require(len(raw) == 10 and len(offsets) == 2 and abs(offsets[0]-offsets[1]) < 10**7, "Timing dimensions")
    labels = {f"{s}.{a}-{p}": (s, a, p) for s, row in raw[0]["tests"].items()
              for a in row["tests"] for p in ("sync", "async")}
    require(len(labels) == 116 and len(raw[0]["tests"]) == 20, "Suite count")
    counts, ranges, errors, wall = Counter(), [], [], Counter()
    for label, start, dur in marks:
        if label not in labels:
            continue
        s, a, p = labels[label]
        i = counts[label]
        counts[label] += 1
        official = raw[i]["tests"][s]["tests"][a]["tests"][p.title()]
        require(official >= 0 and dur >= 0, "Negative time")
        errors.append(abs(dur-official))
        t = round((origin+start)*10**6) - sum(offsets)//2
        ranges.append((t, t+round(dur*10**6), s, i, a, p))
        wall[s, i, a, p] = float(official)*10**6
    require(counts == Counter(dict.fromkeys(labels, 10)), "Missing or repeated events")
    ranges.sort()
    overlap = sum(max(0, a[1]-b[0]) for a, b in zip(ranges, ranges[1:]))
    require(overlap < 40_000_000, "Timeline overlap")
    for i, row in enumerate(raw):
        require(len(row["tests"]) == 20, "Unexpected suite")
        for s, suite in row["tests"].items():
            total = sum(wall[s, i, a, p] for a in suite["tests"] for p in ("sync", "async"))
            require(total > 0 and math.isclose(total, float(suite["total"])*10**6), "Suite total")
    meta = dict(overlap_ms=overlap/1e6, drift_ns=abs(offsets[0]-offsets[1]), marks=len(ranges),
                max_marker_error_ms=float(max(errors)), errors_over_025_ms=sum(d>Decimal("0.25") for d in errors))
    return ranges, wall, meta


def family(f):
    ip, sym, mod = f
    if sym == "[unknown]":
        return "JIT range" if mod.startswith("/tmp/perf-") else "unresolved"
    c = sym.lstrip("<").removeprefix("&mut ").split("::", 1)[0]
    if c == "paragc" and (sym.lstrip("<").startswith(("paragc::mark::", "paragc::sweep::")) or
                          "::collect" in sym) or (c in {"paragc", "script", "mozjs", "script_bindings"}
                          or c.startswith("j8")) and GC.search(sym):
        return "GC"
    if c in {"layout", "style", "selectors", "servo_arc", "cssparser", "layout_api"}:
        return "layout"
    if c == "script" and REFLOW.search(sym):
        return "reflow"
    if c in {"script_bindings", "mozjs", "mozjs_sys"}:
        return "bridge"
    if c == "script":
        return "parser" if "::servoparser::" in sym else "DOM" if "::dom::" in sym else "other script"
    if c.startswith("j8"):
        return "interpreter" if c == "j8executor" and "::interp::" in sym else "J8 runtime"
    if c in {"sanderling_memory", "paragc"}:
        return "allocator" if c != "paragc" else c
    return "other native"


def views(stack):
    names = [f[1] for f in stack]
    tags = list(map(family, stack))
    leaf = tags[0]
    yield "leaf", leaf
    yield "function", names[0] if leaf not in {"unresolved", "JIT range"} else leaf
    if len(stack) == 1:
        yield "path", "no visible caller"
        return
    # Unknown frames and JIT addresses terminate attribution. Do not join unrelated fragments.
    n = next((k for k,t in enumerate(tags) if t in {"unresolved", "JIT range"}), len(tags))
    if n < len(tags) and tags[n] == "JIT range":
        n += 1
    tags, names = tags[:n], names[:n]
    if not tags:
        yield "path", "unresolved"
        return
    def first(types, start=0):
        return next((i for i,t in enumerate(tags) if i>=start and t in types), None)
    gc, layout, dom = first({"GC"}), first(LAYOUT), first(DOM)
    js = first(JS)
    if gc is not None:
        group = "collector and tracing"
    elif layout is not None:
        dom_above = first(DOM, layout+1)
        group = ("JS to DOM to layout" if dom_above is not None and first(JS, dom_above+1) is not None
                 else "DOM to layout" if dom_above is not None else "other layout path")
    elif dom is not None:
        group = ("DOM to JS reentry" if js is not None and js<dom else
                 "JS to DOM" if first(JS, dom+1) is not None else "DOM without visible JS")
    elif js is not None:
        group = "JS without visible DOM"
    else:
        group = "other path"
    yield "path", group
    # Inclusive rows can overlap. Count each node and boundary once per sampled call chain.
    seen = set()
    for i,t in enumerate(tags):
        if t not in ENG or names[i] in seen:
            continue
        seen.add(names[i])
        yield "inclusive", names[i]
    if leaf == "allocator":
        owner = first(ENG-{"allocator"}, 1)
        yield "allocator owner", names[owner] if owner is not None else "no visible engine caller"
    for start, kinds, view in ((gc, {"paragc", "GC"}, "GC caller"),
                               (layout, LAYOUT, "layout caller")):
        if start is not None:
            idx = first(ENG-kinds, start+1)
            yield view, names[idx] if idx is not None else "no visible engine caller"
    # Innermost boundary with visible engine frames on both sides, tolerating native std frames.
    active = [i for i,t in enumerate(tags) if t in JS|DOM|LAYOUT]
    for i,j in zip(active, active[1:]):
        if tags[i] in DOM and tags[j] in JS:
            yield "JS to DOM entry", names[i]
            break
    for i,j in zip(active, active[1:]):
        if tags[i] in LAYOUT and tags[j] in DOM:
            yield "DOM to layout query", names[j]
            break


def profile(read, op, out):
    rev = read("revision.txt").decode().strip()
    current = rev == REV
    if current:
        name, period = "leaves.txt.gz", PERIOD
        rec = json.loads(read("recorder.json"))
        require(read("benchmark.txt").decode().strip()==SP and rec["period"]==PERIOD
                and rec["method"]=="fp", "Wrong benchmark or perf recorder")
    else:
        require(rev in OLD and len(set(row.split()[0] for row in read("text.sha256").splitlines())) == 1,
                "Unknown archived capture or mismatched executable")
        name, period = OLD[rev]
    ranges, wall, meta = times(read)
    starts = [r[0] for r in ranges]
    guard = 1_000_000 + meta["drift_ns"]
    leaves, chosen, stacks = {}, {}, {}
    with op(name) as f:
        for key, sample in frames(f):
            if not key[0].startswith("Script#"):
                continue
            require(key not in leaves and len(sample)==1, "Duplicate or missing leaf")
            leaves[key] = sample
            t = key[2]
            j = bisect_right(starts,t)-1
            if j>=0 and t < ranges[j][1]:
                lo,hi,s,i,a,p = ranges[j]
                chosen[key] = ((s,i,a,p), min(t-lo, hi-t) > guard)
    require(len(chosen)>1000, "Too few timed script samples")
    if current:
        with op("stacks.txt.gz") as f:
            for key, stack in frames(f):
                if not key[0].startswith("Script#"):
                    continue
                require(key in leaves and key not in stacks, "Mismatched stack event")
                require(not stack or stack[0]==leaves[key][0], "Mismatched sampled IP")
                stacks[key] = stack
        require(stacks.keys()==leaves.keys(), "Missing callchain events")
    totals, active, action = Counter(), Counter(), Counter()
    for (s,i,a,p),ns in wall.items():
        totals[s,i] += ns
        active[s,i,p] += ns
        action[s,i,a] += ns
    count = Counter(v[0] for v in chosen.values())
    per_phase = Counter()
    for (s,i,a,p),n in count.items():
        per_phase[s,i,p]+=n
    rows = defaultdict(Counter)
    actions = defaultdict(Counter)
    coverage = Counter()
    for k, (cell, interior) in chosen.items():
        s,i,a,p = cell
        chain = stacks.get(k) or leaves[k]
        browser = any(f[2].endswith("/sanderling") and f[1]!="[unknown]" for f in chain[1:])
        coverage["interior"] += interior
        coverage["browser_callers"] += browser
        coverage["at_least_5_frames"] += len(chain)>=5
        coverage["empty"] += not stacks.get(k)
        coverage["multi"] += len(chain)>1
        unit = min(period,active[s,i,p]/per_phase[s,i,p])
        pct = unit*100/(totals[s,i]*200)
        eq = min(period,wall[cell]/count[cell])*100/(action[s,i,a]*580)
        for view, group in views(chain):
            r = rows[view,group]
            r["samples"]+=1
            r["suite_wall_pct"]+=pct
            r["interior_pct"]+=pct*interior
            r["equal_action_pct"]+=eq
            r[p+"_pct"]+=pct
            r["early_pct" if i<2 else "warm_pct"]+=pct
            if view not in {"function","inclusive"}:
                x = actions[view,group,s,a,p]
                x["suite_wall_pct"]+=pct
                x["samples"]+=1
    meta.update(revision=rev,period_ns=period,timed_samples=len(chosen),coverage=coverage,
                script_threads=sorted(set(k[1] for k in chosen)),
                max_score_weighted_cpu_pct=sum(r["suite_wall_pct"] for (v,g),r in rows.items() if v=="leaf"),
                sync_wall_pct=mean(100*active[s,i,"sync"]/ns for (s,i),ns in totals.items()))
    out.mkdir(exist_ok=True)
    (out/"coverage.json").write_text(json.dumps(meta,indent=2))
    order = lambda d: sorted(d.items(),key=lambda e:(e[0][0], -e[1]["suite_wall_pct"],e[0]))
    with (out/"attribution.csv").open("w",newline="",encoding="utf8") as fp:
        w=csv.writer(fp)
        fields="samples suite_wall_pct sync_pct async_pct early_pct warm_pct interior_pct equal_action_pct".split()
        w.writerow(["view","name",*fields])
        for (view,group),r in order(rows):
            w.writerow([view,group,*(r[f] for f in fields)])
    with (out/"actions.csv").open("w",newline="",encoding="utf8") as fp:
        w=csv.writer(fp)
        w.writerow(["view","name","suite","action","phase","samples","suite_wall_pct"])
        for key,r in order(actions):
            w.writerow([*key,r["samples"],r["suite_wall_pct"]])
    print(json.dumps(meta,indent=2))
    for (view,g),r in order(rows):
        if view in {"leaf","path"}:
            print(view,g,r["samples"],round(r["suite_wall_pct"],2))
    if current:
        require(coverage["browser_callers"] > len(chosen)*.50 and coverage["at_least_5_frames"] > len(chosen)*.3,
                "Inadequate call chains. Do not interpret paths.")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    if a.source.is_dir():
        profile(lambda n:(a.source/n).read_bytes(), lambda n:(a.source/n).open("rb"),a.out)
    else:
        with ZipFile(a.source) as z:
            require(len(set(z.namelist()))==len(z.namelist()), "Duplicate archive member")
            profile(z.read,z.open,a.out)


if __name__=="__main__":
    main()
