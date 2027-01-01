"""Reconstruct the matched timings and wide-register checks from browser logs."""
import csv
import json
from pathlib import Path
import re
import sys


def analyze(folder):
    logs = "\n".join(path.read_text(errors="replace") for path in folder.rglob("*.log"))
    assert "panicked at" not in logs
    cases = {int(pid): int(n) for pid, n in re.findall(r"J8-MASK-CASES,(\d+),(\d+)", logs)}
    rows = {}
    for match in re.findall(r"J8-MASK-TIME,((?:\d+,){6}\d+)", logs):
        row = tuple(map(int, match.split(",")))
        assert row[0] in cases and row[1] % 8 == 0 and rows.setdefault(row[:2], row) == row
    assert cases and min(cases.values()) >= 10000 and len(rows) >= 20
    result = dict(complete_compilations=len(rows), boundary_checks=cases, orders={})
    for mode in ("all", "stock-first", "trial-first"):
        batch = [r for r in rows.values() if mode == "all" or ((r[1] % 16 == 0) == (mode == "stock-first"))]
        stock = sum(r[-2] for r in batch)
        trial = sum(r[-1] for r in batch)
        assert stock and trial
        result["orders"][mode] = dict(jobs=len(batch), stock_ns=stock, trial_ns=trial,
                                      change_pct=100 * (trial / stock - 1))
    with (folder / "passes.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["pid", "call", "instructions", "registers", "block_maps", "stock_ns", "trial_ns"])
        writer.writerows(sorted(rows.values()))
    (folder / "analysis.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    analyze(Path(sys.argv[1]))
