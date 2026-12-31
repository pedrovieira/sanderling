"""Run only in hosted CI. Offline: python tools/review_display39.py review RUN.zip NEW_DIR."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from statistics import mean
import sys
import tempfile
import threading

from bench_speedometer import verify
from review_combined_calls import ACTION_LIST, UPSTREAM, check, parse, read_zip

PIN = "79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d"
WORK = "style box local failed full stack hit build send".split()
MARKS = "caret external highlight top damage reset empty retain moves frame close".split()
COLUMNS = WORK + ["skipped", "request_rest", "concurrent", "unobserved", "window_overlap"]
SHAPE = dict(style=3, box=2, moves=1, build=8, request=7)
GEN = dict(style=0, local=1, full=1, stack=2, send=3)


def run(app, root):
    check(sys.platform == "linux" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted only")
    import bench_targeted as fixture
    from trace_keys39 import speedometer_run
    app = app.resolve(strict=True)
    out = root / "fixture"
    with fixture.HTTPServer(("127.0.0.1", 0), fixture.Page) as server:
        server.pages = {"/": fixture.PAGE}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            fixture.capture(app, "C", f"http://127.0.0.1:{server.server_port}/", out, False)
        finally:
            server.shutdown()
    # The driver uses Browser.measure, the pinned export, verify and trace_linux.timeline.
    # Both stderr streams are files. stdout remains the MCP protocol.
    with tempfile.TemporaryDirectory() as tmp:
        child = Path(tmp) / "child.log"
        try:
            log, info = speedometer_run(app, root / "official", child, root)
        finally:
            if child.exists():
                (root / "page.log").write_bytes(child.read_bytes())
    (root / "browser.log").write_bytes(log)
    info.update(executable=sha256(app.read_bytes()).hexdigest(), viewport=[1280, 900, 1])
    (root / "run.json").write_text(json.dumps(info, indent=2))


def read_logs(raw):
    check(b"panicked at" not in raw and b"network error:" not in raw, "Browser error")
    streams, origins, measures = defaultdict(list), set(), defaultdict(list)
    for line in raw.splitlines():
        if not any(tag in line for tag in (b"LIST39 ", b"ORIGIN39 ", b"MEASURE39 ")):
            continue
        if line.startswith(b"ORIGIN39 "):
            pid, origin, wall = map(int, line.split()[1:])
            origins.add((pid, origin, wall))
        elif line.startswith(b"MEASURE39 "):
            pid, origin, lo, hi = map(int, line.split()[1:])
            measures[pid, origin].append((lo, hi))
        else:
            m = re.fullmatch(rb"LIST39 (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) (\w+) (\d+) (\d+) (\[.*?\]) (\[.*\])", line)
            check(m, "Malformed or interleaved diagnostic")
            pid, lid, seq, req, epoch, goal = map(int, m.groups()[:6])
            kind, end, ns = m[7].decode(), int(m[8]), int(m[9])
            gen, fields = parse(m[10]), parse(m[11])
            check(len(gen) == 4 and all(type(x) is int and x >= 0 for x in gen + fields)
                  and kind in WORK + MARKS + ["request"] and len(fields) == SHAPE.get(kind, 0)
                  and (kind not in MARKS or ns == 0) and 0 <= goal <= 22
                  and (req == 0) == (goal == 0) and 0 < end-ns <= end, f"Malformed {kind}")
            events = streams[pid, lid]
            check(seq == len(events)+1 and (not events or events[-1][4] <= end), "Lost or unordered events")
            events.append((req, goal, epoch, kind, end, ns, gen, fields))
    return streams, origins, measures


def windows(files, origins, measures):
    info, saved = parse(files["run.json"]), parse(files["windows.json"])
    check(info["actions"] == 580 and info["revision"] == UPSTREAM and info["iterations"] == 10
          and info["viewport"] == [1280, 900, 1] and info["executable"] == files["executables.txt"].decode().split()[0]
          and info["windows_sha256"] == sha256(files["windows.json"]).hexdigest()
          and 0 <= saved["clock_drift_us"] < 10000, "Wrong run or clock drift")
    raw = parse(files["official/raw.json"])
    labels = [(s, list(t["tests"])) for s, t in raw[0]["tests"].items()]
    check(sha256(json.dumps(labels).encode()).hexdigest() == ACTION_LIST, "Suite fingerprint changed")
    verify(raw, dict(labels))
    screen = files["official/screen.jpg"]
    check(screen.startswith(b"\xff\xd8") and screen.endswith(b"\xff\xd9"), "Missing screenshot")
    origin_ms, marks = parse(files["official/timeline.json"])
    # Servo exposes origin, start and duration floored separately to 10 microseconds.
    # Native endpoints and layout spans share CLOCK_MONOTONIC, independent of wall drift.
    candidates = {(p, o) for p, o, wall in origins if wall // 10000 == round(origin_ms * 100)}
    check(len(candidates) == 1, "No unique native time origin")
    key, = candidates
    exact = defaultdict(list)
    for lo, hi in measures[key]:
        exact[(lo-key[1])//10000, (hi-lo)//10000].append((lo, hi))
    names = {f"{s}.{a}-{p}": (s, a, p) for s, steps in labels for a in steps for p in ("sync", "async")}
    seen, rows, rounded = Counter(), [], []
    for label, begin, ms in marks:
        if label not in names:
            continue
        s, a, p = names[label]
        matches = exact[round(begin*100), round(ms*100)]
        check(len(matches) == 1, f"No unique native measure for {label} {begin}")
        lo, hi = matches.pop()
        check(lo <= hi and (not rows or lo >= rows[-1]["start"]), "Disordered marks")
        rows.append(dict(iteration=seen[label]+1, suite=s, action=a, phase=p, start=lo, end=hi))
        rounded.append([round((origin_ms+begin)*1000), round((origin_ms+begin+ms)*1000), s, a, p, seen[label]])
        seen[label] += 1
    check(len(rows) == 1160 and len(seen) == 116 and set(seen.values()) == {10}
          and rounded == saved["windows"], "Incomplete official timeline")
    return rows, saved["clock_drift_us"]


def decode(streams):
    spans, lists, counts = [], [], Counter()
    for (pid, lid), events in streams.items():
        gen = [0]*4
        pending, last, prior, masks, dirty, moved = [], 0, None, [], Counter(), 0
        triggers = set()
        closed = False
        for ev in events:
            req, goal, epoch, kind, end, ns, generations, f = ev
            check(not closed, "Events after close")
            if kind in GEN:
                gen[GEN[kind]] += 1
            check(gen == generations, "Generation mismatch")
            if req:
                check(req == last+1 and (not pending or pending[0][:3] == ev[:3]), "Broken request identity")
                pending.append(ev)
                if kind != "request":
                    continue
                last = req
                batch, pending = pending[:-1], []
            else:
                check(not pending and kind in ["stack", "hit", *MARKS], "Unexpected external event")
                batch = [ev]
            cursor, build, sent = end-ns, None, False
            residual = "skipped" if req and f[4] else "request_rest"
            if req:
                check(not f[4] or not batch, "Skipped request did layout")
                counts["request"] += 1
            for _, _, _, k, stop, cost, g, data in batch:
                counts[k] += 1
                if k in WORK:
                    start = stop-cost
                    if req:
                        check(cursor <= start <= stop <= end, "Nested or overlapping child spans")
                        if cursor < start:
                            spans.append((cursor, start, residual, goal, None))
                        cursor = stop
                    spans.append((start, stop, k, goal, len(lists) if k in ("build", "send") else None))
                if k == "box":
                    masks.append(data[0])
                elif k in ("caret", "external", "highlight", "top", "damage"):
                    dirty[k] += 1
                    triggers.add((req, goal, f[1] if req else 0))
                elif k == "reset":
                    prior, masks, dirty, moved = None, [], Counter(), 0
                    triggers.clear()
                elif k == "moves":
                    moved += 1
                    masks, dirty = [], Counter()
                    triggers.clear()
                elif k == "close":
                    closed = True
                elif k == "build":
                    check(build is None and not sent and req, "Duplicate build")
                    build = (start, stop, data, g)
                elif k == "send":
                    check(build is not None and not sent and f[6] & 8, "Orphan submission")
                    begin, built, stats, before = build
                    check(g[:3] == before[:3] and g[3] == before[3]+1, "Build/send generation changed")
                    new, style, desc, clean, text, clean_text, whole, moves = stats
                    changed = new + style + desc
                    check(clean_text <= min(clean, text) and text-clean_text <= changed and whole in (0, 1),
                          "Invalid visit partition")
                    visits = ("mixed" if changed else "clean") if clean else ("dirty" if changed else "empty")
                    state = "first" if prior is None else ("same" if prior == g[1] else "changed")
                    lists.append(dict(pid=pid, layout=lid, request=req, goal=goal, epoch=epoch,
                        style_gen=g[0], layout_gen=g[1], stack_gen=g[2], sent_gen=g[3], layout_since_full=state,
                        restyle_bits=f[1], entry_flags=f[2], damage=json.dumps(masks), causes=json.dumps(dirty),
                        triggers=json.dumps(sorted(triggers)), deferred=any(0 < x[0] < req for x in triggers),
                        prior_moves=moved, whole=whole, moves=moves, visits=visits, new=new, style=style,
                        descendants=desc, dirty=changed, clean=clean, text=text, clean_text=clean_text,
                        start=begin, end=stop, build_ns=built-begin, send_ns=cost,
                        exclusive_build_ns=0, exclusive_send_ns=0))
                    prior, masks, dirty, moved = g[1], [], Counter(), 0
                    triggers.clear()
                    build, sent = None, True
            check(build is None, "No send for completed build")
            if req:
                check(sent == bool(f[6] & 8 and not any(e[3] == "empty" for e in batch)), "Wrong display phase")
                if cursor < end:
                    spans.append((cursor, end, residual, goal, None))
        counts["unclosed_streams"] += int(not closed)
        counts["uncommitted_tail_events"] += len(pending)
    check(lists and counts["stack"] and counts["request"], "No completed rendering evidence")
    return spans, lists, counts


def partition(rows, spans, lists):
    # Sweep half-open endpoints once globally. Nested request envelopes were removed in decode.
    cuts = defaultdict(list)
    for which, pairs in enumerate(([(r["start"], r["end"]) for r in rows], [(s[0], s[1]) for s in spans])):
        for i, (lo, hi) in enumerate(pairs):
            if lo < hi:
                cuts[lo].append((which, i, True))
                cuts[hi].append((which, i, False))
    actions, work = set(), set()
    costs = [Counter() for _ in rows]
    assigned, goals = defaultdict(set), Counter()
    totals, prev = Counter(), None
    for t in sorted(cuts):
        if prev is not None and actions:
            ns = t-prev
            totals["window_union_ns"] += ns
            if len(actions) > 1:
                totals["window_overlap_ns"] += ns
                for a in actions:
                    costs[a]["window_overlap"] += ns
            else:
                a, = actions
                if len(work) == 1:
                    j, = work
                    _, _, kind, goal, item = spans[j]
                    goals[rows[a]["phase"], goal, kind] += ns
                    if item is not None:
                        lists[item]["exclusive_"+kind+"_ns"] += ns
                        assigned[item].add(a)
                else:
                    kind = "concurrent" if work else "unobserved"
                costs[a][kind] += ns
                totals[kind+"_ns"] += ns
        for which, i, add in cuts[t]:
            active = (actions, work)[which]
            (active.add if add else active.remove)(i)
        prev = t
    check(sum(totals[k+"_ns"] for k in COLUMNS) == totals["window_union_ns"], "Union mismatch")
    for r, c in zip(rows, costs, strict=True):
        check(sum(c.values()) == r["end"]-r["start"], "Unbalanced action")
        r.update({k+"_ns": c[k] for k in COLUMNS})
    for i, item in enumerate(lists):
        matched = assigned[i]
        complete = (len(matched) == 1 and all(item["exclusive_"+k+"_ns"] == item[k+"_ns"] for k in ("build", "send")))
        row = rows[next(iter(matched))] if complete else {}
        item.update({k: row.get(k, "") for k in ("iteration", "suite", "action", "phase")})
    grouped = [dict(phase=p, goal=g, kind=k, ns=v) for (p, g, k), v in sorted(goals.items())]
    for k in ("build", "send"):
        check(sum(r["exclusive_"+k+"_ns"] for r in lists) == totals[k+"_ns"], "Generation sum mismatch")
    return totals, grouped


def shares(actions):
    # Every suite-iteration contributes one fraction. Overlapping windows carry no work attribution.
    result = {}
    for phase in ("all", "sync", "async"):
        cells = defaultdict(Counter)
        for r in actions:
            if phase == "all" or r["phase"] == phase:
                cells[r["iteration"], r["suite"]].update({k: r[k+"_ns"] for k in COLUMNS[:-1]})
        check(len(cells) == 200 and all(sum(c.values()) for c in cells.values()), "Unresolved timing cell")
        result[phase] = {k: round(100*mean(c[k]/sum(c.values()) for c in cells.values()), 5) for k in COLUMNS[:-1]}
    return result


def review(files, out):
    from bench_targeted import verify as verify_stage
    for line in files["evidence.sha256"].decode().splitlines():
        expected, name = line.split("  ", 1)
        check(sha256(files[name]).hexdigest() == expected, f"Evidence changed in {name}")
    check(files["releases.txt"].split()[0] == b"caf26c3413da9a7a10f5637a0e47ad2d321b7e9c5ee84053a7aefe9c574f4f7e",
          "Wrong resources")
    check(files["revision.txt"].decode().strip() == PIN and files["benchmark.txt"].decode().strip() == UPSTREAM,
          "Unpinned revision")
    for i in range(3):
        verify_stage(files[f"fixture/{i}.json"].decode(), i)
    check(len({files[f"fixture/{i}.jpg"] for i in range(3)}) == 3, "Static fixture")
    _, _, fixture = decode(read_logs(files["fixture/page.log"])[0])
    check(fixture["full"] and fixture["style"], "Missing fixture coverage")
    check(b"panicked at" not in files["browser.log"] and b"network error:" not in files["browser.log"], "Parent error")
    streams, origins, marks = read_logs(files["page.log"])
    actions, drift = windows(files, origins, marks)
    spans, lists, counts = decode(streams)
    totals, goals = partition(actions, spans, lists)
    complete = [r for r in lists if r["phase"]]
    check(complete and totals["build_ns"] and totals["send_ns"], "No timed lists")
    summary = dict(clock_drift_us=drift, official_phases=len(actions), streams=len(streams), events=counts,
                   equal_suite_wall_pct=shares(actions),
                   fixture=fixture, wall=totals, completed_pairs=len(lists), attributed_pairs=len(complete),
                   outside_or_ambiguous_pairs=len(lists)-len(complete))
    cohorts = defaultdict(Counter)
    for r in complete:
        c = cohorts[r["phase"], r["layout_since_full"], r["visits"]]
        c["lists"] += 1
        c.update({k:r[k] for k in ("build_ns","send_ns","new","style","descendants","clean","text","clean_text")})
    groups = [dict(phase=p, layout_since_full=s, visits=v, **c) for (p,s,v),c in sorted(cohorts.items())]
    out.mkdir(parents=True)
    for name, data in (("actions", actions), ("generations", lists), ("goals", goals), ("cohorts", groups)):
        with (out / (name+".csv")).open("x", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["run", "review"])
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    if args.mode == "run":
        run(args.source, args.output)
    else:
        source = args.source
        raw = read_zip(source) if source.is_file() else {
            p.relative_to(source).as_posix(): p.read_bytes() for p in source.rglob("*") if p.is_file()}
        review(raw, args.output)
