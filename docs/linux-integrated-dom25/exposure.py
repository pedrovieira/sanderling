"""Offline companion. Run after review_dom46.py, from the directory holding this file."""
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

from review_dom46 import KINDS, ROLES, SCANS, add, exposure, records, total

root = Path(__file__).parent
out = root / "replay"
zipfile = root / "linux-dom46-V.zip"
with ZipFile(zipfile) as z:
    raw = z.read("page.log")
    summary = json.loads((out / "summary.json").read_text())
    if "analysis/summary.json" in z.namelist():
        assert json.loads(z.read("analysis/summary.json")) == summary
        assert z.read("analysis/actions.csv") == (out / "actions.csv").read_bytes()

rows = list(csv.DictReader((out / "actions.csv").read_text().splitlines()))
for row in rows:
    row["counts"] = Counter({k:int(row.pop(k)) for k in list(row)
                             if k not in "iteration suite action phase start end".split()})
starts = [int(r["start"]) for r in rows]
ends = [int(r["end"]) for r in rows]
assert len(rows)==1160 and all(a<=b for a,b in zip(ends,starts[1:]))

# A record carries the immediately preceding flush time, so attach the actual
# interval to the previous record's end before doing the interval intersection.
prev, main = None, tuple(summary["script"])
for stream, lo, hi, c in records(raw):
    if stream != main:
        continue
    if prev is not None:
        i = bisect_right(ends,prev)
        stop = prev+c["previous_log_ns"]
        while i<len(rows) and starts[i]<stop:
            rows[i]["counts"]["emit_ns"] += max(0,min(ends[i],stop)-max(starts[i],prev))
            i+=1
    prev=hi

def measures(c):
    q = exposure(c)
    q["log"] = c["emit_ns"]
    for k in ROLES:
        q[k+"_x32"] = 32*(c[k+"_setup_ns"]+c[k+"_return_ns"])
        q[k+"_floor_x32"] = 64*c[k+"_floor_ns"]
    q["second_scan_floor"] = sum(c[k+"_scan_floor_ns"] for k in SCANS)
    return q

def report(window, phase, label, counts, denom):
    row = dict(cohort=window, phase=phase, suite=label, wall_ms=round(denom/1e6,3))
    row.update({k+"_pct":round(100*v/denom,5) for k,v in measures(counts).items()})
    row.update(native_calls=sum(counts[k+"_calls"] for k in ROLES),
               nested=sum(counts[k+"_nested"] for k in ROLES),
               jsapi_reentries=sum(counts[k+"_js_call"]+counts[k+"_js_construct"] for k in ROLES),
               sampled=sum(counts[k+"_samples"] for k in ROLES),
               scans=sum(counts[k+"_roots"] for k in SCANS),
               visits=sum(counts[k+"_visits"] for k in SCANS),
               empty_scans=sum(counts[k+"_roots"] for k in SCANS[::2]),
               empty_visits=sum(counts[k+"_visits"] for k in SCANS[::2]))
    return row

records_by_suite=[]
for name, cohort in (("first",[1]),("steady",range(3,11)),("all",range(1,11))):
    for phase in ("sync","async","both"):
        grouped = defaultdict(Counter)
        for r in rows:
            if int(r["iteration"]) in cohort and (phase=="both" or r["phase"]==phase):
                add(grouped[r["suite"]],r["counts"])
        assert len(grouped)==20
        per_suite=[report(name,phase,k,c,c["wall_ns"]) for k,c in grouped.items()]
        records_by_suite.extend(per_suite)
        c=total(grouped.values())
        avg=report(name,phase,"ALL",c,c["wall_ns"])
        avg.update({k:round(mean(s[k] for s in per_suite),5) for k in avg if k.endswith("_pct")})
        records_by_suite.append(avg)
        print(name,phase," ".join(f"{k}={avg[k]}" for k in (
            "wall_ms","log_pct","sampled_bridge_x32_pct","paired_bridge_floor_x32_pct",
            "add_child_pct","add_child_floor_pct","second_scan_pct","second_scan_floor_pct",
            "empty_scan_pct","empty_scan_floor_pct","native_calls","nested","jsapi_reentries",
            "sampled","scans","visits","empty_scans","empty_visits")))

with (out/"exposure.csv").open("w",encoding="utf8",newline="") as f:
    writer = csv.DictWriter(f,fieldnames=list(records_by_suite[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(records_by_suite)
for name, numbers in summary["excluded"].items():
    print(name, report("all","both","ALL",Counter(numbers),1e9)["native_calls"],
          sum(numbers.get(k+"_visits",0) for k in SCANS))
