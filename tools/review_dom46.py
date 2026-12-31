"""Hosted capture and offline DOM exposure replay. No release score is produced.

From results/tools run python3 review_dom46.py review RUN.zip NEW_DIRECTORY
"""
import argparse
from bisect import bisect_right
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

from review_combined_calls import UPSTREAM, check, parse, read_zip
from review_display39 import read_logs, windows

PIN = "bc814c5513e34ce88f1eb15756bf1b88374352f0"
ROLES = "getter setter method generic".split()
LEAVES = "character detached_leaf connected_leaf".split()
SCANS = "detached_empty detached_work connected_empty connected_work".split()
KINDS = ROLES + LEAVES + SCANS + ["nested_insert"]
NATIVE = "calls nested elsewhere failed js_call js_construct samples setup_ns native_ns return_ns floor_ns max_native_ns".split()
INSERT = "roots visits scoped reactions post lookups add_ns scan_ns scan_floor_ns max_scan_ns floor_ns max_visits".split()

# Exercise both outcomes of connected and detached nonleaf scans, post-connection
# recording and a synchronous callback. Mark drains the small independent fixture.
FIXTURE = b"""<!doctype html><body><script>
const el = tag => document.createElement(tag);
let seen = 0;
for (let i=0;i<64;i++) {
  const root = el('div'), parent = el('p'), child = el(i%2?'x-dom-census':'span');
  child.id = String(i);
  parent.appendChild(child);
  root.appendChild(parent);
  if (i%2) {
    const s = el('script');
    s.type = 'text/plain';
    root.appendChild(s);
  }
  document.body.appendChild(root);
  child.addEventListener('observe', () => { if (child.id === String(i)) seen++ });
  child.dispatchEvent(new Event('observe'));
  root.remove();
}
performance.mark('drain');
document.title = JSON.stringify([[0,seen]]);
</script>"""


def run(app, root):
    check(sys.platform == "linux" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted only")
    from trace_keys39 import page_run, speedometer_run
    app = app.resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("fixture", "page"):
            child = Path(tmp) / (name + ".log")
            try:
                if name == "fixture":
                    log, meta = page_run(app, FIXTURE, [64], child)
                    (root / "fixture.json").write_text(json.dumps(meta))
                    (root / "fixture-browser.log").write_bytes(log)
                else:
                    log, meta = speedometer_run(app, root / "official", child, root)
                    meta.update(executable=sha256(app.read_bytes()).hexdigest(), viewport=[1280, 900, 1])
                    (root / "run.json").write_text(json.dumps(meta))
                    (root / "browser.log").write_bytes(log)
            finally:
                if child.exists():
                    (root / (name + ".log")).write_bytes(child.read_bytes())


def add(target, values):
    for name, n in values.items():
        if "_max_" in name:
            target[name] = max(target[name], n)
        else:
            target[name] += n


def records(raw):
    checks = {}
    lines = raw.splitlines()
    for tag in (b"DOM46 ", b"STREAM46 "):
        check(sum(x.startswith(tag) for x in lines) == raw.count(tag), "Interleaved marker")
    for line in lines:
        if not line.startswith(b"DOM46 "):
            continue
        fields = line.split(maxsplit=8)
        pid, thread, seq, done, lo, hi, write = map(int, fields[1:8])
        previous, last, closed = checks.get((pid, thread), (0, 0, False))
        check(not closed and done in (0, 1) and seq == previous + 1 and hi >= last and
              (last <= lo <= hi or (lo == 0 and done and len(fields) == 8)), "Lost or overlapping batches")
        checks[pid, thread] = seq, hi, done
        c = Counter(batches=1, previous_log_ns=write)
        if len(fields) == 9:
            pairs = re.findall(rb"(\d+) (\[[\d, ]+\])", fields[8])
            check(b" ".join(i+b" "+row for i, row in pairs) == fields[8] and
                  len(set(i for i, _ in pairs)) == len(pairs), "Bad detail")
            for key, values in pairs:
                k, v = int(key), parse(values)
                check(k < len(KINDS) and len(v) == 12 and all(type(n) is int and n >= 0 for n in v)
                      and v[0] > 0, "Bad counts")
                if k < 4:
                    check(v[1]+v[6] <= v[0] and max(v[2:4]) <= v[0] and v[11] <= v[8]
                          and (v[6] or not any(v[7:])), "Bad native sample")
                elif k < 7:
                    check(not any(v[1:6]+v[7:10]+v[11:]), "Leaf traversed")
                elif k < 11:
                    check(v[1] >= v[0] and (sum(v[2:6]) >= v[0] if k in (8, 10) else sum(v[2:6]) == 0)
                          and (k >= 9 or not any(v[2:5])) and (k <= 8 or not v[5])
                          and v[9] <= v[7] and v[11] <= v[1], "Bad second scan")
                c.update(dict(zip((KINDS[k] + "_" + n for n in (NATIVE if k < 4 else INSERT)), v)))
        yield (pid, thread), lo, hi, c


def total(rows):
    c = Counter()
    for row in rows:
        add(c, row)
    return c


def exposure(c):
    return dict(
        sampled_bridge_x32=32*sum(c[k+"_setup_ns"]+c[k+"_return_ns"] for k in ROLES),
        paired_bridge_floor_x32=64*sum(c[k+"_floor_ns"] for k in ROLES),
        add_child=sum(c[k+"_add_ns"] for k in LEAVES+SCANS),
        add_child_floor=sum(c[k+"_floor_ns"] for k in LEAVES+SCANS),
        second_scan=sum(c[k+"_scan_ns"] for k in SCANS),
        empty_scan=sum(c[k+"_scan_ns"] for k in SCANS[::2]),
        empty_scan_floor=sum(c[k+"_scan_floor_ns"] for k in SCANS[::2]))


def summarize(rows):
    grouped = defaultdict(Counter)
    for row in rows:
        add(grouped[row["suite"]], row["counts"])
    values = total(grouped.values())
    pct = {k: mean(100 * exposure(c)[k]/c["wall_ns"] for c in grouped.values())
           for k in exposure(values)}
    return dict(equal_suite_pct=pct, counts=values)


def review(files, out):
    for line in files["evidence.sha256"].decode().splitlines():
        digest, name = line.split("  ", 1)
        check(sha256(files[name]).hexdigest() == digest, "Digest mismatch in " + name)
    check(files["revision.txt"].decode().strip() == PIN and files["benchmark.txt"].decode().strip() == UPSTREAM
          and files["releases.txt"].split()[0] == b"caf26c3413da9a7a10f5637a0e47ad2d321b7e9c5ee84053a7aefe9c574f4f7e",
          "Wrong revision or resources")
    for name in ("fixture-browser", "browser", "fixture"):
        read_logs(files[name+".log"])
    check(parse(files["fixture.json"]) == dict(document_sha256=sha256(FIXTURE).hexdigest(), answers=[64]),
          "Fixture metadata")
    test = total(c for _, _, _, c in records(files["fixture.log"]))
    check(all(test[k+"_roots"] >= 32 for k in SCANS) and test["detached_work_lookups"] >= 32 and
          test["connected_work_reactions"] >= 32 and test["connected_work_post"] >= 32 and
          test["getter_calls"] >= 64 and test["setter_calls"] >= 64 and test["getter_nested"] >= 64,
          f"Fixture coverage missing {test}")
    raw = files["page.log"]
    _, origins, measures = read_logs(raw)
    actions, drift = windows(files, origins, measures)
    origin_ms = parse(files["official/timeline.json"])[0]
    pid, origin = next((p, o) for p, o, wall in origins if wall // 10000 == round(origin_ms * 100))
    threads = {int(x[3]) for line in raw.splitlines() if line.startswith(b"STREAM46 ")
               for x in [line.split()] if (int(x[1]), int(x[2])) == (pid, origin)}
    check(len(threads) == 1, "Ambiguous benchmark script thread")
    main = pid, threads.pop()
    starts = [r["start"] for r in actions]
    ends = []
    for row in actions:
        ends.append(max(row["end"], ends[-1] if ends else 0))
        row["counts"] = Counter(wall_ns=row["end"]-row["start"])
    excluded, all_rows = defaultdict(Counter), Counter()
    last_main = 0
    for stream, lo, hi, values in records(raw):
        add(all_rows, values)
        if stream != main:
            add(excluded["other_script_threads"], values)
            continue
        last_main = hi
        i = bisect_right(starts, hi)-1
        if lo == 0 or i < 0 or ends[i] <= lo:
            add(excluded["outside_or_final"], values)
        elif lo >= starts[i] and hi <= actions[i]["end"] and (i == 0 or ends[i-1] <= lo):
            add(actions[i]["counts"], values)
        else:
            add(excluded["boundary_or_overlap"], values)
    check(last_main >= ends[-1], "Truncated action capture")
    included = total(r["counts"] for r in actions)
    combined = total([included, *excluded.values()])
    combined.pop("wall_ns")
    check(all_rows == combined and all(included[k+"_samples"] for k in ROLES[:3])
          and sum(included[k+"_visits"] for k in SCANS) > 0, "No coverage or inconsistent split")
    groups = {}
    for phase in ("sync", "async"):
        for group, iterations in (("all", range(1,11)), ("first", (1,)), ("steady", range(3,11))):
            rows = [r for r in actions if r["phase"] == phase and r["iteration"] in iterations]
            group_name = phase + "_" + group
            groups[group_name] = summarize(rows)
            print(group_name, json.dumps(groups[group_name]["equal_suite_pct"]), flush=True)
    summary = dict(script=main, drift_us=drift, fixture=test, observed=all_rows, excluded=excluded, groups=groups)
    out.mkdir(parents=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    keys = ["iteration", "suite", "action", "phase", "start", "end"]
    fields = ["wall_ns", "batches", "previous_log_ns"] + [
        k+"_"+field for k in KINDS for field in (NATIVE if k in ROLES else INSERT)]
    with (out / "actions.csv").open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(keys + fields)
        for r in actions:
            w.writerow([r[k] for k in keys] + [r["counts"][k] for k in fields])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cmd", choices=("run", "review"))
    cli.add_argument("input", type=Path)
    cli.add_argument("output", type=Path)
    a = cli.parse_args()
    if a.cmd == "run":
        run(a.input, a.output)
    else:
        review(read_zip(a.input) if a.input.is_file() else {
            p.relative_to(a.input).as_posix(): p.read_bytes() for p in a.input.rglob("*") if p.is_file()}, a.output)
