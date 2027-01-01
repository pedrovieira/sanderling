"""Recompute the compiler-priority comparison from the six hosted worker archives."""
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import mean, median, stdev
import sys

from measure_compiler_priority28 import BINARY, SOURCE
from review_combined_calls import check, parse, read_zip, session
from review_release_variants import HOST_CRITICAL_VALUES


def review(root):
    meta = parse((root/"run.json").read_bytes())
    jobs = parse((root/"jobs.json").read_bytes())["jobs"]
    artifacts = parse((root/"artifacts.json").read_bytes())["artifacts"]
    check(meta["repository"]["full_name"] == "sanderlingbrowser/sanderling" and
          meta["path"] == ".github/workflows/measure-compiler-priority28.yml", "Wrong study")
    seen, runners = {}, set()
    scores = {"A": [], "B": []}
    hosts = []
    for i in range(6):
        job, = [j for j in jobs if j["name"] == f"observe ({i})"]
        artifact, = [a for a in artifacts if a["name"] == f"compiler-priority28-{i}"]
        check(job["conclusion"] == "success" and job["run_id"] == meta["id"] and "ubuntu-24.04" in job["labels"]
              and job["runner_id"] > 0 and job["runner_id"] not in runners, "Worker identity")
        runners.add(job["runner_id"])
        path = root/(artifact["name"]+".zip")
        check("sha256:"+sha256(path.read_bytes()).hexdigest() == artifact["digest"], "Worker archive digest")
        files = read_zip(path)
        data = parse(files["trials.json"])
        order = "ABBA" if i % 2 == 0 else "BAAB"
        check(data["order"] == order and data["block"] == i and len(data["trials"]) == 4 and
              data["sha"] == meta["head_sha"] and int(data["run"]) == meta["id"] and
              data["revision"] == SOURCE and data["binary"] == BINARY and
              files["builds.sha256"].decode().split() == [BINARY, "sanderling"], "Study inputs")
        delta, observed = [], []
        for pos, (label, trial) in enumerate(zip(order, data["trials"], strict=True), 1):
            check(trial["label"] == label and 0 <= trial["observer_cpu_s"] < trial["elapsed_s"] and
                  trial["scan_count"] > 0 and len(trial["workers"]) >= 2, "Thread monitor")
            for worker in trial["workers"]:
                check(worker["before"] == 0 and worker["after"] == (3 if label == "B" else 0) and
                      worker["comm"] == "Machine code" and worker["start_ticks"] > 0 and
                      0 <= worker["observed_s"] < trial["elapsed_s"], "Compiler worker policy")
            session(files, i, pos, pos, label, trial, BINARY, seen)
            scores[label].append(trial["score"])
            delta.append(math.log(trial["score"]) * (1 if label == "B" else -1))
            observed.append(len(trial["workers"]))
        hosts.append(dict(block=i, runner=job["runner_id"], log_ratio=sum(delta)/2, compiler_threads=observed))
    differences = [h["log_ratio"] for h in hosts]
    effect = mean(differences)
    half = HOST_CRITICAL_VALUES[6] * stdev(differences) / math.sqrt(6)
    return dict(run=meta["id"], hosts=hosts, sessions=len(seen), actions=580*len(seen),
                scores={k:median(v) for k,v in scores.items()},
                pct=[100*math.expm1(x) for x in (effect,effect-half,effect+half)])


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), indent=2))
