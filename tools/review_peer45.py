"""Replay peer45-first.zip and peer45-second.zip locally with Python 3.11+.

python tools/review_peer45.py peer45-first.zip peer45-second.zip NEW_DIRECTORY
"""

import argparse
import csv
from hashlib import sha256
from pathlib import Path
import re
from statistics import mean, median
from zipfile import ZipFile

from review_linux_reference import (REPO, REVISION, VIEWPORT, check, chrome_window, iteration,
                                    number, read_json, require, screen_size, table)


# Pin the inputs here so offline replay needs no hosted browser or page fixtures.
ORDERS = {"first": ["WC", "CW"], "second": ["CW", "WC"]}
SOURCE = "5ad306456edb9e5407ea2d3be5456102018d737c"
W = "3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6"
BUILD = 52978640310
RELEASE_SHA = "caf26c3413da9a7a10f5637a0e47ad2d321b7e9c5ee84053a7aefe9c574f4f7e"
# Hosted Ubuntu images reused a hostname. The two concurrently running jobs
# recorded distinct Worker IDs and these upload digests in their GitHub logs.
RUN = "52987010861"
HARNESS = "ca7e69137d632a82a8bb9ecd76646f457b5ea6e3"
JOBS = {
    "first": (164059909868, "53a5c226-232b-4431-be2f-90d38f3c9bfc",
              "61d3e79f3db3f086414f55104aeef923af57db275f3fbcbdb1e9afe1856b4c19"),
    "second": (164059909392, "bfd1241e-c8c7-4e3a-a655-c013a7b6b0e2",
               "51e234f2f1a592a8b570ca110bf76de26c164ab1559e4aadf3efa82f4229cc2c"),
}
PHASES = ("sync", "async", "total")


def session(z, folder, job, seen):
    info = read_json(z, folder + "score.json")
    rows = read_json(z, folder + "raw.json")
    require(info["revision"] == REVISION and info["viewport"] == VIEWPORT and len(rows) == 10,
            f"Session mismatch in {folder}")
    chrome = folder.endswith("-C/")
    if chrome:
        require(info["reference"] == "chrome" and info["version"] == job["version"] and
                info["app_window"] is False and type(info["popup"]) is bool, "Chrome mismatch")
        chrome_window(z, folder)
    else:
        require(info["sha256"] == W and info["executable"] == "sanderling", "PR mismatch")
        log = z.read(folder + "browser.log")
        require(b"panicked at" not in log and b"network error:" not in log, "Browser error")
    frame = z.read(folder + ("screen.png" if chrome else "screen.jpg"))
    require(screen_size(frame, chrome) == tuple(VIEWPORT[:2]), "Frame size changed")
    # The shared verifier checks the pinned ordered 20-suite, 58-action fingerprint,
    # all durations and totals, and a unique raw iteration across every session.
    scores, times = zip(*(iteration(row, seen) for row in rows))
    score = mean(scores)
    check(info["score"], score, "Session score")
    require(abs(float(info["display"]) - score) < .055, "Display mismatch")
    means = {k: tuple(mean(t[k][j] for t in times) for j in range(3)) for k in times[0]}
    totals = [sum(t[k][j] for t in times for k in t if not k[1]) / 1000 for j in range(3)]
    return means, totals


def load(paths):
    jobs, sessions, totals, seen = [], {}, [], set()
    for block, path in zip(ORDERS, paths, strict=True):
        with ZipFile(path) as z:
            names = z.namelist()
            require(len(names) == len(set(names)) and z.testzip() is None, "Invalid ZIP")
            job = read_json(z, "job.json")
            require(job["block"] == block and job["orders"] == ORDERS[block] and job["software"] is True
                    and job["revision"] == REVISION and job["source"] == SOURCE and job["build"] == BUILD
                    and job["resources"] == RELEASE_SHA and job["image"] and job["host"], "Wrong job")
            hashes = job["hashes"]
            require(hashes["W"] == W and set(hashes) == {"chrome", "driver", "W"} and
                    len(set(hashes.values())) == 3 and all(re.fullmatch("[0-9a-f]{64}", x)
                                                          for x in hashes.values()), "Bad digests")
            driver = re.search(r"\bChromeDriver\s+(\d+(?:\.\d+){3})\b", job["driver"])
            version = re.search(r"\bGoogle Chrome\s+(\d+(?:\.\d+){3})\b", job["chrome"])
            require(driver and version and version[1] == job["version"] and
                    driver[1].split(".")[0] == version[1].split(".")[0], "Chrome/driver mismatch")
            job["cpu"] = re.search(r"^Model name:\s*(.+)$", z.read("cpu.txt").decode(), re.M)[1].strip()
            job["archive"] = sha256(path.read_bytes()).hexdigest()
            job["id"], job["worker"], digest = JOBS[block]
            require(job["archive"] == digest and job["run"] == RUN and job["harness"] == HARNESS,
                    "Unexpected hosted receipt")
            require(z.read("graphics.txt").strip(), "Missing graphics record")
            jobs.append(job)
            plan = [(pair, order, label) for pair, order in enumerate(ORDERS[block], 1) for label in order]
            folders = [f"round-{pair}-{label}" for pair, _, label in plan]
            require([s["folder"] for s in job["sessions"]] == folders and
                    {name.split("/")[0] for name in names if name.startswith("round-")} == set(folders),
                    "Missing or misordered sessions")
            for (pair, order, label), meta in zip(plan, job["sessions"], strict=True):
                require(number(meta["harness_s"]) and meta["harness_s"] > 0, "Missing harness time")
                data, values = session(z, meta["folder"] + "/", job, seen)
                sessions.setdefault((block, pair), {})[label] = data
                totals.append(dict(block=block, pair=pair, order=order, engine=label, sync_s=values[0],
                                   async_s=values[1], total_s=values[2], harness_s=meta["harness_s"]))
    first, second = jobs
    require(first["worker"] != second["worker"] and len(seen) == 80, "Worker or iteration mismatch")
    return jobs, sessions, totals


def gaps(sessions):
    rows = []
    for suite, action in next(iter(sessions.values()))["W"]:
        item = dict(suite=suite, action=action)
        for j, phase in enumerate(PHASES):
            pairs = [(pair["W"][suite, action][j], pair["C"][suite, action][j])
                     for pair in sessions.values()]
            for i, label in enumerate("WC"):
                item[f"{label}_{phase}_ms"] = median(p[i] for p in pairs)
            differences = [w - c for w, c in pairs]
            item[f"gap_{phase}_ms"] = median(differences)
            item[f"mean_gap_{phase}_ms"] = mean(differences)
            for block in ORDERS:
                item[f"{block}_gap_{phase}_ms"] = median(
                    d for (b, _), d in zip(sessions, differences, strict=True) if b == block)
        item["W_over_C_time"] = median(pair["W"][suite, action][2] / pair["C"][suite, action][2]
                                      for pair in sessions.values())
        rows.append(item)
    return sorted(rows, key=lambda x: x["gap_total_ms"], reverse=True)


def report(jobs, totals, rows):
    first, second = jobs
    lines = [
        "# PR 9 and Chrome action times on Linux", "",
        f"[Run {first['run']}]({REPO}/actions/runs/{first['run']}) compared "
        f"[PR 9 at {SOURCE[:8]}]({REPO}/commit/{SOURCE}) (W) with the image's Chrome (C) using "
        f"[Speedometer 3.1](https://github.com/WebKit/Speedometer/tree/{REVISION}). "
        "Each session used a fresh profile and a visible 1280 × 900 viewport at scale 1 on software graphics. "
        "These cross-browser durations diagnose where the time goes. They provide no release gain estimate.", "",
    ]
    for job in jobs:
        lines.append(f"- [{job['block'].title()}]({REPO}/actions/runs/{RUN}/job/{job['id']}) "
                     f"ran {job['chrome']} and {job['driver'].split()[1]} "
                     f"(driver) on {job['cpu']}, image {job['image']}.")
    lines.extend(["", "Both VMs used the same hostname. The concurrent GitHub jobs recorded distinct "
                  "worker IDs in the setup logs. The archive hashes match the upload logs."])
    if first["hashes"] != second["hashes"]:
        lines.extend(["", "**Reference binaries differ across hosts.** Use the host columns in the CSV files "
                      "to inspect each version separately."])
    lines.extend(["", "## Timed actions over all ten iterations", "",
                  "Each row sums the 580 measured actions in seconds. The separate harness_s column in "
                  "sessions.csv includes export, startup, polling and teardown.", "",
                  table("Host", "Pair", "Order", "Engine", "Sync s", "Async s", "Total s"),
                  "|---|---:|---|---|---:|---:|---:|"])
    for t in totals:
        lines.append(table(t["block"], t["pair"], t["order"], t["engine"],
                           *(f"{t[p + '_s']:.3f}" for p in PHASES)))
    lines.extend(["", "## Suite timings per iteration", "",
                  "Each session contributes the mean of ten iterations. The table gives medians across "
                  "four pairs on two hosts. Gaps are paired W minus C and the ratio uses paired W divided by C. "
                  "Positive gaps mean W took longer. Each median is calculated separately. "
                  "The mean_gap columns in the CSV files allow additive phase and action breakdowns. "
                  "Ranking by elapsed time gives larger suites more weight than the official geometric mean.", "",
                  table("Suite", "W ms", "C ms", "W/C", "Sync gap ms", "Async gap ms", "Total gap ms"),
                  "|---|---:|---:|---:|---:|---:|---:|"])
    for r in rows:
        if not r["action"]:
            lines.append(table(r["suite"], f"{r['W_total_ms']:.2f}", f"{r['C_total_ms']:.2f}",
                               f"{r['W_over_C_time']:.2f}×", *(f"{r['gap_' + p + '_ms']:+.2f}" for p in PHASES)))
    lines.extend(["", f"[Build {BUILD}]({REPO}/actions/runs/{BUILD}) used executable SHA-256 `{W}`.", ""])
    for job in jobs:
        for label in ("archive", "chrome", "driver"):
            digest = job["archive"] if label == "archive" else job["hashes"][label]
            lines.append(f"- {job['block']} {label} SHA-256 `{digest}`")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, nargs=2)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    jobs, sessions, totals = load(args.archives)
    rows = gaps(sessions)
    text = report(jobs, totals, rows)
    args.output.mkdir(parents=True)
    for name, data in [("sessions", totals), ("suites", [r for r in rows if not r["action"]]),
                       ("actions", [r for r in rows if r["action"]])]:
        with (args.output / (name + ".csv")).open("w", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    (args.output / "peer45.md").write_text(text, encoding="utf8")


if __name__ == "__main__":
    main()
