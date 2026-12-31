"""Break down the measured log gap by action and phase. Offline ZIP files only.

python phase_gap.py peer45-first.zip peer45-second.zip EXISTING_REPLAY_DIRECTORY
"""
import csv
from collections import defaultdict
from math import isclose, log
from pathlib import Path
from statistics import geometric_mean, mean
import sys
from zipfile import ZipFile

from review_peer45 import ORDERS, PHASES, load, read_json, require


def lm(a, b):
    """Logarithmic mean. (a-b)/lm(a,b) equals log(a/b)."""
    return (a-b) / log(a/b) if a != b else a


def breakdown(paths):
    jobs, sessions, totals = load(paths)
    parts = defaultdict(dict)
    for job, path in zip(jobs, paths, strict=True):
        host = job["block"]
        with ZipFile(path) as z:
            for n, order in enumerate(ORDERS[host], 1):
                raw = {k: read_json(z, f"round-{n}-{k}/raw.json") for k in order}
                scores = {k: sum(row["score"] for row in raw[k]) for k in order}
                pair = defaultdict(float)
                # A session score is the arithmetic mean of the ten reciprocal
                # geometric means times 1000. Distribute its log ratio exactly.
                for w, c in zip(raw["W"], raw["C"], strict=True):
                    weight = lm(c["score"], w["score"]) / lm(scores["C"], scores["W"]) / 20
                    for name, suite in w["tests"].items():
                        other = c["tests"][name]
                        scale = weight / lm(suite["total"], other["total"])
                        for action, values in suite["tests"].items():
                            for phase, elapsed in values["tests"].items():
                                delta = elapsed - other["tests"][action]["tests"][phase]
                                pair[name, action, phase] += delta * scale
                require(isclose(sum(pair.values()), log(scores["C"] / scores["W"]), rel_tol=1e-10),
                        "Contributions do not reconstruct the measured log ratio")
                for k, value in pair.items():
                    parts[k][host, n] = value
    data = []
    for name, action, phase in parts:
        row = dict(suite=name, action=action, phase=phase)
        for scope in [*ORDERS, "both"]:
            total = 0
            value = 0
            for k, pairs in parts.items():
                contribution = mean(v for (b, _), v in pairs.items() if scope in (b, "both"))
                total += contribution
                if k == (name, action, phase):
                    value = contribution
            row[f"{scope}_log_gap_pct"] = 100 * value / total
        data.append(row)
    return data, sessions, totals


def main():
    rows, sessions, totals = breakdown(list(map(Path, sys.argv[1:3])))
    rows.sort(key=lambda r: r["both_log_gap_pct"], reverse=True)
    with (Path(sys.argv[3]) / "phase-gap.csv").open("w", encoding="utf8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)
    for scope in [*ORDERS, "both"]:
        subset = [s for (b, _), s in sessions.items() if scope in (b, "both")]
        elapsed = [r for r in totals if scope in (r["block"], "both")]
        print(scope)
        for j, phase in enumerate(PHASES):
            g = geometric_mean(s["W"][key][j] / s["C"][key][j] for s in subset
                               for key in s["W"] if not key[1])
            w, c = [mean(r[phase+"_s"] for r in elapsed if r["engine"] == k) for k in "WC"]
            pct = sum(r[scope+"_log_gap_pct"] for r in rows if phase in (r["phase"].lower(), "total"))
            print(f"{phase} {g:.3f}x W {w:.3f}s C {c:.3f}s gap {w-c:.3f}s log gap {pct:.3f}%")
        print("actions", *[(r["suite"], r["action"], r["phase"], round(r[scope+"_log_gap_pct"], 2))
                           for r in rows[:8]], sep="\n")
    suites = {r["suite"] for r in rows}
    table = [(s, *(sum(r["both_log_gap_pct"] for r in rows if r["suite"] == s and
                       p in (r["phase"], "Total")) for p in ("Sync", "Async", "Total"))) for s in suites]
    for name, sync, asynchronous, total in sorted(table, key=lambda t: -t[-1]):
        print(f"{name:36} {sync:6.2f}% {asynchronous:6.2f}% {total:6.2f}%")


if __name__ == "__main__":
    main()
