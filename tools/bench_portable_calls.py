"""Hosted follow-up for shared J8 call records. The dashboard uses uninstrumented binaries only."""
from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from bench_combined_calls import timeout
from bench_speedometer import REVISION, require, run
from review_combined_calls import GATES, PORTABLE, UPSTREAM, check_gates, manifest


def gates():
    evidence = []
    for number in GATES:
        while True:
            data = json.loads(subprocess.check_output([
                "gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{number}"]))
            print(number, data["conclusion"] or data["status"], flush=True)
            if data["status"] == "completed":
                require(data["conclusion"] == "success", f"Required run {number} failed")
                evidence.append({k: data[k] for k in ("id", "path", "head_sha", "run_attempt", "conclusion")})
                break
            require(data["status"] in {"queued", "requested", "pending", "in_progress", "waiting"}, "Unknown run status")
            time.sleep(45)
    check_gates(evidence)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as f:
        print("evidence=" + json.dumps(evidence, separators=(",", ":")), file=f)


def behavior(apps):
    import bench_images
    import bench_shapes
    import bench_targeted
    same = {k: apps[k] for k in PORTABLE.same_base}
    fixture = Path(__file__).with_name("portable_gate37.py")
    subprocess.run([sys.executable, "-u", str(fixture), *[f"{k}={exe}" for k, exe in same.items()], "--shapes"],
                   check=True)
    bench_images.compare(same)
    bench_targeted.compare({k: apps[k] for k in PORTABLE.targeted}, rgb=True)
    # Preview 22 must pass the JS fixtures and make its own complete frames.
    # Never use its pixels as a reference for the Preview 25 comparison.
    head = {"H": apps["H"]}
    bench_shapes.verify_apps(head)
    bench_images.compare(head)


def study():
    out = Path("results")
    files = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
    check_gates(json.loads(files["gates.json"]))
    hashes = manifest(files, PORTABLE.keys)
    apps = {k: Path("engines") / k / "sanderling" for k in PORTABLE.keys}
    for k, exe in apps.items():
        require(sha256(exe.read_bytes()).hexdigest() == hashes[k], f"Different installed binary for {k}")
    block = os.environ["SPEEDOMETER_BLOCK"]
    if block == "behavior":
        return behavior(apps)
    if block in ("pricing", "reports"):
        import bench_engine
        return bench_engine.compare({k: (exe, {}) for k, exe in apps.items()}, 60 if block == "pricing" else 40,
                                    out / f"{block}.jsonl", page_name=block)

    require(REVISION == UPSTREAM, "Wrong Speedometer revision")
    PORTABLE.validate()
    index = int(block)
    require(0 <= index < PORTABLE.hosts, "Unknown rotation")
    signal.signal(signal.SIGALRM, timeout)
    progress = out / "orders.json"
    require(not progress.exists(), "Existing rotation evidence")
    records = []
    for r in PORTABLE.rounds(index):
        order = PORTABLE.orders[r-1]
        print("Round", r, order, flush=True)
        for position, k in enumerate(order, 1):
            folder = out / f"round-{r}-{k}"
            signal.alarm(1200)
            try:
                run(apps[k], Path("benchmark"), folder)
            finally:
                signal.alarm(0)
            record = json.loads((folder / "score.json").read_bytes())
            require(record["viewport"] == [1280, 900, 1] and record["revision"] == REVISION
                    and record["sha256"] == hashes[k], "Scored inputs changed")
            records.append(dict(round=r, position=position, label=k, score=record["score"]))
            progress.write_text(json.dumps(records, indent=2))


if __name__ == "__main__":
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and sys.platform == "linux",
            "Use hosted Linux")
    if sys.argv[1:] == ["gates"]:
        gates()
    else:
        require(len(sys.argv) == 1, "Unexpected arguments")
        study()
