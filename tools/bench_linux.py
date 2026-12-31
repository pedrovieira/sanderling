"""Compare Linux executables on a single VM with balanced run orders."""
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import statistics
import subprocess
import sys

from bench_speedometer import REVISION, require, run


def timeout(*_):
    raise TimeoutError("Single session exceeded 20 minutes")


def compare(mode):
    tiers = mode != '--tags'
    names = {"R": "Preview 25", "J": "PR on Preview 25"}
    if mode in ("--paths", "--dispatch", "--host", "--arrays", "--geometry", "--runtime", "--confirm"):
        names["J"] = "Depth and size"
    if tiers:
        extra = {"D": "Stack depth", "S": "Depth and size"} if mode == "--tiers" else {
            "L": "Later compile", "H": "Also shared code",
        }
        if mode == "--paths":
            extra = {"P": "Cached paths", "F": "Four calls"}
        if mode == "--dispatch":
            extra = {"P": "Guarded reads", "F": "Closure calls"}
        if mode == "--host":
            extra = {"P": "Short frames", "F": "DOM wrappers"}
        if mode == "--arrays":
            extra = {"P": "Slice", "F": "Slice and splice"}
        if mode == "--geometry":
            extra = {"P": "Origins", "F": "Direct traversal"}
        if mode == "--runtime":
            extra = {"P": "Direct pages", "F": "Object.is"}
        if mode == "--confirm":
            extra = {"P": "Inlining", "F": "Direct traversal"}
        names.update(extra)
        # Two balanced rotations. Each binary starts twice in each position.
        trials = ("RJSD", "JDRS", "DSJR", "SRDJ", "RSJD", "SDRJ", "DJSR", "JRDS")
        aliases = str.maketrans("DS", "".join(extra))
        orders = tuple(trial.translate(aliases) for trial in trials)
    else:
        names["T"] = "Six-bit tags"
        orders = ("RTJ", "JTR", "TJR", "RJT", "JRT", "TRJ")
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and sys.platform == "linux" and platform.machine() == "x86_64", "Expected hosted Linux")
    signal.signal(signal.SIGALRM, timeout)
    out = Path("results")
    cpus = subprocess.check_output(["lscpu"], text=True)
    host = dict(cpu=cpus, processes=os.cpu_count(), image=os.environ.get("ImageVersion"),
                arch=platform.machine(), system=sys.platform)
    (out / "host.json").write_text(json.dumps(host, indent=2))
    executables = {k: Path("engines") / k / "sanderling" for k in names}
    hashes = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k,p in executables.items()}
    require(len(set(hashes.values())) == len(names), "Duplicate executable")
    require(hashes["J"] == (out/"builds.sha256").read_text().split()[0], "Wrong J8 control executable")
    require(hashes["R"] == "2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79",
            "Expected the published Preview 25 Linux x64 executable")
    if not tiers:
        require(hashes["T"] == (out/"tags.sha256").read_text().split()[0], "Wrong tag build")
    if tiers:
        for k in extra:
            require(hashes[k] == (out/f"{k}.sha256").read_text().split()[0], "Wrong tier executable")
        for four in (orders[:4], orders[4:]):
            require(all(set(column) == set(names) for column in zip(*four)), "Unbalanced starting positions")
            require(len({row[i:i+2] for row in four for i in range(3)}) == 12, "Unbalanced adjacencies")
    first = 1
    if mode in ("--geometry", "--arrays", "--runtime", "--confirm"):
        # Keep each four-round rotation intact on one machine.
        block = os.environ["SPEEDOMETER_BLOCK"]
        require(block in ("first", "second"), "Unknown rotation")
        first = 1 if block == "first" else 5
        # Give the replication each rotation in reverse chronological order.
        if mode == "--confirm":
            orders = orders[::-1]
        orders = orders[first-1:first+3]
    scores = {k: [] for k in names}
    lines = ["## Speedometer 3.1 on Linux x64", "",
             "| Round | Order | " + " | ".join(names.values()) + " |",
             "| ---: | --- |" + " ---: |" * len(names)]
    for i, order in enumerate(orders, first):
        for k in order:
            folder = out/f"round-{i}-{k}"
            print(folder, names[k], flush=True)
            try:
                signal.alarm(1200)
                run(executables[k], Path("benchmark"), folder)
            except Exception:
                if (folder/"browser.log").exists():
                    print((folder/"browser.log").read_text(errors="replace")[-700:])
                raise
            finally:
                signal.alarm(0)
            info = json.loads((folder/"score.json").read_bytes())
            require(info["viewport"] == [1280, 900, 1], "Unexpected window")
            require(info["sha256"] == hashes[k] and info["revision"] == REVISION, "Inputs changed")
            scores[k].append(info["score"])
        lines.append(f"| {i} | {order} | " + " | ".join(f"{scores[k][-1]:.5f}" for k in names) + " |")
    lines += ["", "| Comparison | Paired change | Wins |", "| --- | ---: | ---: |"]
    pairs = ["JR", "TR", "TJ"]
    if tiers:
        pairs = [p.translate(aliases) for p in ("JR", "DR", "SR", "DJ", "SJ", "SD")]
    for a,b in pairs:
        ratios = [x/y for x,y in zip(scores[a], scores[b], strict=True)]
        change = statistics.geometric_mean(ratios) - 1
        lines.append(f"| {a} vs {b} | {change:+.2%} | {sum(x>1 for x in ratios)}/{len(ratios)} |")
    text = "\n".join(lines) + "\n"
    print(text)
    (out/"summary.md").write_text(text)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as file:
        file.write(text)


if __name__ == "__main__":
    require(sys.argv[1:] in (["--tags"], ["--tiers"], ["--cold"], ["--paths"], ["--dispatch"], ["--host"], ["--arrays"], ["--geometry"], ["--runtime"], ["--confirm"]), "Specify --tags, --tiers, --cold, --paths, --dispatch, --host, --arrays, --geometry, --runtime or --confirm")
    compare(sys.argv[1])
