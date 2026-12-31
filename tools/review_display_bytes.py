"""Supplementary analysis of verified hosted run 52969374924. No browser required."""
from collections import defaultdict
import csv
from hashlib import sha256
from io import BytesIO, TextIOWrapper
from itertools import permutations
import json
from pathlib import Path
import sys
from zipfile import ZipFile


def require(value):
    if not value:
        raise ValueError("Archived display evidence disagrees with the declared assumptions")


def grouped(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["pipeline"], row["epoch"]].append(row)
    return groups


def compatible(sent, received):
    return (all(sent[k] == received[k] for k in ("items", "spatial", "wire"))
            and int(sent["os_start"]) <= int(received["start"]))


def action(row):
    return tuple(row[k] for k in ("iteration", "suite", "action", "phase"))


def analyze(archive):
    data = Path(archive).read_bytes()
    require(sha256(data).hexdigest() == "1f08791580543d85a87d39873c8e11f78a449b585d6b77f35dd60745419399d6")
    with ZipFile(BytesIO(data)) as z:
        def rows(name):
            with z.open("analysis/"+name+".csv") as file:
                return list(csv.DictReader(TextIOWrapper(file, encoding="utf-8", newline="")))

        actions, sends, receives = map(rows, ("actions", "sends", "receives"))
        summary = json.loads(z.read("analysis/summary.json"))
    require(summary["unresolved_sender"] == dict.fromkeys(("overlap_ns", "simultaneous_same_kind_ns", "partial_ns"), 0))
    require(summary["unresolved_decoder"]["simultaneous_same_kind_ns"] == 0)
    wall = defaultdict(int)
    for row in actions:
        wall[action(row)[:2]] += int(row["end"]) - int(row["start"])
    require(len(wall) == 200 and len(actions) == 1160 and min(wall.values()) > 0)

    def pct(rows, field):
        return 100 * sum(int(r[field]) / wall[action(r)[:2]] for r in rows) / len(wall)

    timed = [s for s in sends if s["phase"]]
    selected = [s for s in timed if s["eligible"] == "True"]
    small, large = [], []
    for s in timed:
        if s["eligible"] == "False":
            require(int(s["items"]) <= 512 << 20)
            (small if int(s["items"]) < 128 << 10 else large).append(s)
    require(len(small)+len(large)+len(selected) == len(timed))
    for label, records in [("all", timed), ("eligible", selected), ("small", small), ("large tree", large)]:
        print(label, len(records), sum(int(r["raw"]) for r in records),
              {stage: round(pct(records, stage+"_ns"), 6) for stage in ("send", "encode", "os_send", "other")})
    for suite in sorted({r["suite"] for r in selected}):
        records = [r for r in selected if r["suite"] == suite]
        print(suite, len(records), sum(int(r["raw"]) for r in records),
              round(pct(records, "encode_ns"), 6), round(100*pct(records, "encode_ns")/pct(selected, "encode_ns"), 3))

    reserve = [s for s in selected if s["needs_reserve"] == "True"]
    slices = lambda n: (int(n)+65535)//65536
    print("reserves, larger slice count", len(reserve), sum(slices(s["item_capacity"]) < slices(s["raw"]) for s in reserve))
    print("fragment thresholds, smallest eligible length", {int(s["threshold"]) for s in sends},
          min(int(s["raw"]) for s in selected))

    # Check all possible assignments for duplicate keys. There are at most two of each.
    left, right = grouped(sends), grouped(receives)
    require(left.keys() == right.keys())
    paired = []
    for key, group in left.items():
        require(len(group) == len(right[key]) <= 2)
        options = [p for p in permutations(right[key]) if all(compatible(a, b) for a, b in zip(group, p, strict=True))]
        require(len(options) == 1)
        paired.extend(zip(group, options[0], strict=True))
    print("pairs, repeated keys", len(paired), sum(len(g) == 2 for g in left.values()))
    tracked = [(a, b) for a, b in paired if a["phase"] and a["eligible"] == "True"]
    print("receipts in same phase, elsewhere, incomplete",
          sum(action(a) == action(b) for a, b in tracked),
          sum(bool(b["phase"]) and action(a) != action(b) for a, b in tracked),
          sum(not b["phase"] for a, b in tracked))
    print("decoder ns of paired lists, capacity mismatches, trim estimates", sum(int(r["decode_ns"]) for _, r in tracked),
          sum(r["observed_capacity_matches"] != "True" for _, r in tracked),
          sum(r["trim_estimate"] == "True" for _, r in tracked))

    # Sweep receiver intervals separately, including receipts crossing window edges.
    durations = []
    for r in receives:
        if r["eligible"] != "True":
            continue
        begin, end = int(r["start"]), int(r["end"])
        for w in actions:
            ns = min(end, int(w["end"])) - max(begin, int(w["start"]))
            if ns > 0:
                durations.append(ns/wall[action(w)[:2]])
    print("eligible receiver overlap incl. partial intervals", round(100*sum(durations)/len(wall), 6))


if __name__ == "__main__":
    analyze(sys.argv[1])
