"""Reconstruct the current J8 versus Chrome paired actions from the hosted archives."""
import argparse
import csv
from collections import defaultdict
from hashlib import sha256
import json
from math import isclose, log
from pathlib import Path
import re
from statistics import mean, median
from zipfile import ZipFile

from review_linux_reference import REVISION, VIEWPORT, check, chrome_window, iteration, read_json, require, screen_size


ROOT = Path(__file__).resolve().parent
SRC = ROOT / "receipts"
OUT = ROOT / "report"
RUN = 53080637684
HARNESS = "c32736a54ee4d89ba5ee790436ebf1474257c227"
E_SHA = "50866a3e95c5afce07d8d216c179d8ebaeb8a0042ecb787b165edb50cbac4377"
SOURCE = "9b0a91640b2799a2930e94f52d353e6ca477ba76"
ORDERS = {"first": [["E", "Chrome"], ["Chrome", "E"]], "second": [["Chrome", "E"], ["E", "Chrome"]]}


def csvout(name, rows):
    with (OUT / name).open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)


def logmean(a, b):
    return (a - b) / log(a / b) if a != b else a


def log_gaps():
    by_action = defaultdict(dict)
    for block, orders in ORDERS.items():
        with ZipFile(SRC / ("preview27-chrome-" + block + ".zip")) as z:
            for n, order in enumerate(orders, 1):
                raw = {label: read_json(z, f"round-{n}-{label}/raw.json") for label in order}
                totals = {label: sum(r["score"] for r in rows) for label, rows in raw.items()}
                parts = defaultdict(float)
                for e, chrome in zip(raw["E"], raw["Chrome"], strict=True):
                    w = logmean(chrome["score"], e["score"]) / logmean(totals["Chrome"], totals["E"]) / 20
                    for name, suite in e["tests"].items():
                        peer = chrome["tests"][name]
                        factor = w / logmean(suite["total"], peer["total"])
                        for action, item in suite["tests"].items():
                            for phase, duration in item["tests"].items():
                                parts[name, action, phase] += (duration - peer["tests"][action]["tests"][phase]) * factor
                require(isclose(sum(parts.values()), log(totals["Chrome"] / totals["E"]), rel_tol=1e-10), "Score gap identity")
                for key,value in parts.items():
                    by_action[key][block,n] = value
    overall = sum(mean(samples.values()) for samples in by_action.values())
    return sorted((dict(suite=name, action=action, phase=phase, log_gap_pct=100*mean(samples.values())/overall)
                   for (name,action,phase),samples in by_action.items()), key=lambda r: -r["log_gap_pct"])


def load():
    artifacts = json.loads((SRC / "artifacts.json").read_bytes())
    require(len(artifacts) == 2, "Both hosted archives required")
    authenticated = {
        x["name"]: x for x in json.loads((SRC / "jobs.json").read_bytes())["jobs"]
        if x["conclusion"] == "success" and x["run_id"] == RUN and x["head_sha"] == HARNESS
    }
    require(len(authenticated) == 2 and len({j["runner_id"] for j in authenticated.values()}) == 2, "Worker identity")
    actions, scored, seen, binaries = {}, [], set(), set()
    for block, orders in ORDERS.items():
        receipt, = [m for m in artifacts if m["name"] == "preview27-chrome-" + block]
        path = SRC / (receipt["name"] + ".zip")
        require(path.stat().st_size == receipt["size_in_bytes"] and
                "sha256:" + sha256(path.read_bytes()).hexdigest() == receipt["digest"], "GitHub digest")
        with ZipFile(path) as z:
            require(z.testzip() is None and len(z.namelist()) == len(set(z.namelist())), "Archive integrity")
            job = read_json(z, "job.json")
            require(job["source"] == SOURCE and job["hashes"]["E"] == E_SHA and job["harness"] == HARNESS and
                    job["run"] == str(RUN) and job["orders"] == orders and job["speedometer"] == REVISION and
                    job["block"] == block, "Wrong cohort")
            package = read_json(z, "artifact.json")
            require(package["id"] == 18359767753 and package["workflow_run"]["id"] == 53032646370 and
                    package["digest"] == "sha256:07945f9df4f3ec64c67eb5c9bf508645a70a67432db610b2c544a7f8f6a87937", "Source package")
            cpu = re.search(r"^Model name:\s*(.+)$", z.read("cpu.txt").decode(), re.M)[1].strip()
            require(cpu and z.read("graphics.txt").strip(), "Worker platform metadata")
            versions = [re.search(r"\b\d+(?:\.\d+){3}\b", job["versions"][s])[0] for s in ("Chrome", "driver")]
            require(versions[0].split(".")[0] == versions[1].split(".")[0] and all(
                re.fullmatch("[0-9a-f]{64}", j) for j in job["hashes"].values()), "Chrome identity")
            binaries.add(tuple(sorted(job["hashes"].items())))
            sequence = [f"round-{i}-{label}" for i, order in enumerate(orders, 1) for label in order]
            require([r["folder"] for r in job["sessions"]] == sequence and
                    {p.split("/")[0] for p in z.namelist() if p.startswith("round-")} == set(sequence), "Order")
            for item in job["sessions"]:
                path = item["folder"] + "/"
                _, n, label = item["folder"].split("-")
                chrome = label == "Chrome"
                info = read_json(z, path + "score.json")
                rows = read_json(z, path + "raw.json")
                require(info["viewport"] == VIEWPORT and info["revision"] == REVISION and len(rows) == 10, "Benchmark")
                if chrome:
                    require(info["reference"] == "chrome" and info["version"] == versions[0] and
                            info["app_window"] is False and type(info["popup"]) is bool, "Wrong comparison browser")
                    chrome_window(z, path)
                else:
                    require(info["executable"] == "sanderling" and info["sha256"] == E_SHA and
                            b"panicked at" not in z.read(path+"browser.log") and b"network error:" not in z.read(path+"browser.log"), "Browser failure")
                frame = z.read(path + ("screen.png" if chrome else "screen.jpg"))
                require(screen_size(frame, chrome) == (1280,900), "Viewport image")
                scores, times = zip(*(iteration(row, seen) for row in rows))
                score = mean(scores)
                check(info["score"], score, "Score does not replay")
                require(abs(float(info["display"]) - score) < .055, "Displayed score")
                actions[block,n,label] = {k: [mean(t[k][j] for t in times) for j in range(3)] for k in times[0]}
                scored.append(dict(host=block,worker=authenticated["compare ("+block+")"]["runner_id"],pair=n,
                                   label=label,score=score,cpu=cpu,chrome=versions[0],image=job["image"]))
    require(len(actions) == 8 and len(seen) == 80 and len(binaries) == 1, "Session coverage or executable drift")
    return actions, scored


def main():
    OUT.mkdir(exist_ok=True)
    actions, scored = load()
    rows = []
    pairs = [(b,n) for b in ORDERS for n in ("1","2")]
    for suite, action in next(iter(actions.values())):
        key = suite, action
        row = dict(suite=suite, action=action or "")
        for j, phase in enumerate(("sync", "async", "total")):
            e = [actions[b,n,"E"][key][j] for b,n in pairs]
            c = [actions[b,n,"Chrome"][key][j] for b,n in pairs]
            row["E_" + phase + "_ms"], row["Chrome_" + phase + "_ms"] = median(e), median(c)
            gaps = [x-y for x,y in zip(e,c)]
            row[phase + "_gap_ms"] = median(gaps)
            row[phase + "_first_gap_ms"], row[phase + "_second_gap_ms"] = median(gaps[:2]), median(gaps[2:])
            if j == 2:
                row["paired_time_ratio"] = median(x/y for x,y in zip(e,c))
        rows.append(row)
    suites = sorted((r for r in rows if not r["action"]), key=lambda r: r["total_gap_ms"], reverse=True)
    sub = sorted((r for r in rows if r["action"]), key=lambda r: r["total_gap_ms"], reverse=True)
    require(len(suites)==20 and len(sub)==58, "Suite/action coverage")
    csvout("sessions.csv",scored)
    csvout("suites.csv",suites)
    csvout("actions.csv",sub)
    parts = log_gaps()
    csvout("phase-gap.csv",parts)
    print("Synchronous share of log gap", sum(r["log_gap_pct"] for r in parts if r["phase"]=="Sync"))
    print("Sessions", [(l, median(r["score"] for r in scored if r["label"]==l)) for l in ("E","Chrome")])
    print("4,640 actions verified")
    for r in suites:
        print(r["suite"], *(round(r[k],2) for k in ("E_total_ms","Chrome_total_ms","paired_time_ratio","sync_gap_ms","async_gap_ms")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts",type=Path,nargs="?",default=SRC)
    parser.add_argument("output",type=Path,nargs="?",default=OUT)
    args = parser.parse_args()
    SRC, OUT = args.receipts, args.output
    main()
