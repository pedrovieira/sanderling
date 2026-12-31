"""Offline only. Recompute W's eight official sessions and classify C's short interpreter samples."""
from bisect import bisect_right
from collections import Counter, defaultdict
from decimal import Decimal
from gzip import decompress
import json
import math
from pathlib import Path
from statistics import geometric_mean, mean
import sys
from zipfile import ZipFile


def sessions(root):
    for h in range(4):
        with ZipFile(root / f"linux-pr-confirm-{h}.zip") as z:
            for r in (h + 1, h + 5):
                folder = f"round-{r}-W"
                info = json.loads(z.read(folder + "/score.json"))
                assert info["sha256"] == "a7205d81debfd2a96c7b0b5b8265705b32691c3393979b09f82a7f417dc0348c"
                assert info["revision"] == "1386415be8fef2f6b6bbdbe1828872471c5d802a"
                raw = json.loads(z.read(folder + "/raw.json"))
                assert len(raw) == 10
                iterations = []
                for it in raw:
                    tests = it["tests"]
                    assert len(tests) == 20 and sum(len(x["tests"]) for x in tests.values()) == 58
                    row = {name: tuple(sum(a["tests"][phase] for a in x["tests"].values())
                                       for phase in ("Sync", "Async")) for name, x in tests.items()}
                    assert math.isclose(1000/geometric_mean(a+b for a, b in row.values()), it["score"])
                    iterations.append(row)
                assert math.isclose(mean(i["score"] for i in raw), info["score"])
                yield iterations


def phases(all_sessions):
    def score(sync, asynchronous, select=lambda s: True):
        return [mean(1000 / geometric_mean(
            s / (sync if select(name) else 1) + a / asynchronous for name, (s, a) in row.items()
        ) for row in run) for run in all_sessions]
    for x, y in ((1, 1), (2, 1), (4, 1), (10, 1), (math.inf, 1), (1, math.inf), (5, 3)):
        v = score(x, y)
        print(x, y, f"mean {mean(v):.4f}, range {min(v):.4f}..{max(v):.4f}, below 30 {sum(t<30 for t in v)}")
    print("Zero synchronous cost in TodoMVC alone", mean(score(math.inf, 1, lambda n: n.startswith("TodoMVC"))))
    print("Zero synchronous cost in React, Vue, Angular alone",
          mean(score(math.inf, 1, lambda n: any(k in n for k in ("React", "Vue", "Angular")))))


def short(root):
    with ZipFile(root / "linux-short-dispatch38.zip") as z:
        assert z.read("revision.txt").decode().strip() == "79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d"
        origin, marks = json.loads(z.read("short38/timeline.json"), parse_float=Decimal)
        raw = json.loads(z.read("short38/raw.json"))
        hits = decompress(z.read("short38/short38.log.gz")).decode().splitlines()
    keys = {f"{s}.{a}-{p}": s for s, v in raw[0]["tests"].items() for a in v["tests"] for p in ("sync", "async")}
    counts, spans = Counter(), []
    for name, t, duration in marks:
        if name in keys:
            start = round((origin + t) * 1_000_000)
            spans.append((start, start+round(duration*1_000_000), keys[name], counts[name]))
            counts[name] += 1
    assert len(spans) == 1160 and counts == Counter(dict.fromkeys(keys, 10))
    spans.sort()
    starts = [r[0] for r in spans]
    n, rates, per_suite = Counter(), Counter(), defaultdict(Counter)
    largest = 0
    for row in hits:
        mark, *values = row.split()
        assert mark == "J8SHORT38"
        stamp, op, stage, length, flags, waits, looks = map(int, values)
        j = bisect_right(starts, stamp)-1
        if j < 0 or stamp >= spans[j][1]:
            continue
        _, _, suite, i = spans[j]
        largest = max(largest, length)
        part = "warm" if i >= 2 else "early"
        weight = 1 / raw[i]["tests"][suite]["total"]
        for tag, match in (("all", True), ("never", stage == 10), ("failed", stage == 6),
                           ("oversize", length > 8000), ("made", stage == 7),
                           ("small_before_first", length <= 64 and stage == 1),
                           ("small_including_deferred_and_pending", length <= 64 and stage in (1, 2, 4))):
            if match:
                n[part, tag] += 1
                rates[part, tag] += weight
                if i >= 2:
                    per_suite[suite][tag] += weight
    print("Largest function sampled", largest)
    for part in ("early", "warm"):
        for tag in ("all", "never", "failed", "oversize", "made", "small_before_first", "small_including_deferred_and_pending"):
            print(part, tag, n[part, tag], round(100*rates[part, tag]/rates[part, "all"], 3))
    return per_suite


if __name__ == "__main__":
    base = Path(sys.argv[1])
    recorded = list(sessions(base))
    phases(recorded)
    detail = short(base)
    print("Suite, W warm sync share, C small pre-first short dispatch rate share")
    for s in recorded[0][0]:
        share = mean(it[s][0]/sum(it[s]) for run in recorded for it in run[2:])
        print(s, round(100*share, 1), round(100*detail[s]["small_before_first"]/detail[s]["all"], 1))
