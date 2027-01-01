"""Summarize pass timings and exact map comparisons from the unscored browser."""
import csv
import json
from pathlib import Path
import re
from statistics import median
import sys

FIELDS = ["pid", "call", "instructions", "registers", "blocks", "jumps", "facts", "dead",
          "facts_base", "facts_trial", "live_base", "live_trial"]
ROW = re.compile(r"J8-PASS27,((?:[0-9]+,){11}[0-9]+)(?![0-9,])")


def main(folder):
    rows = {}
    for path in folder.rglob("*.log"):
        raw = path.read_text(errors="replace")
        assert "panicked at" not in raw, path
        for record in ROW.findall(raw):
            fields = list(map(int, record.split(",")))
            key = tuple(fields[:2])
            assert len(fields) == len(FIELDS) and fields[1] % 8 == 0
            assert rows.setdefault(key, dict(zip(FIELDS, fields))) == dict(zip(FIELDS, fields))
    assert len(rows) >= 20 and len({r["instructions"] for r in rows.values()}) >= 4
    ordered = [rows[k] for k in sorted(rows)]
    with (folder / "passes.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(ordered)
    result = {"matching_jobs": len(rows), "processes": len({pid for pid, _ in rows})}
    for key in ["facts", "live"]:
        summary = {}
        for mode in ["all", "trial-first", "stock-first"]:
            samples = [r for r in ordered if mode == "all" or
                       (mode == "trial-first") == bool((r["call"] // 8) % 2 if key == "facts" else 1 - (r["call"] // 8) % 2)]
            exact = [r for r in samples if r[key+"_base"] > 0 and r[key+"_trial"] > 0]
            assert exact
            base = sum(r[key+"_base"] for r in samples)
            changed = sum(r[key+"_trial"] for r in samples)
            summary[mode] = dict(jobs=len(samples), stock_ns=base, trial_ns=changed,
                                 total_change_pct=100*(changed/base-1),
                                 median_job_ratio=median(r[key+"_trial"]/r[key+"_base"] for r in exact))
        result[key] = summary
    (folder / "analysis.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
