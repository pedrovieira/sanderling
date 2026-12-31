"""Run one hosted Speedometer block with tools/bench_combined_calls.py.

Set SPEEDOMETER_BLOCK to the host index from 0 to 5. Each host completes
its assigned six-build row and then the reverse of that row.
"""
from collections import Counter
import hashlib
from itertools import pairwise
import json
import os
from pathlib import Path
import platform
import re
import signal

from bench_speedometer import REVISION, require, run


KEYS = "RIFNCH"
NAMES = {
    "R": "Published Preview 25", "I": "PR 9 rebased on 25", "F": "Direct traversal",
    "N": "Native calls", "C": "Direct traversal with native calls",
    "H": "PR 9 head on Preview 22",
}
REVISIONS = {
    "R": "6889cf77503a0725d4bed18a0093929ae17cbb46",
    "I": "4ccb13ad40c4c2ed16f8ba26089b798c4a0cbdf0",
    "F": "bcb27c15adc7790ab41f73fdeae8f90d94e0e165",
    "N": "a175fb8d6fc2db3ff2912088e9a5ae2f4dbaf7a3",
    "C": "79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d",
    "H": "e1de3a4ff8606faebd056083de5b9434bb12655f",
}
PINNED = {
    "R": "2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79",
    "I": "bf6163628a58b7224c827adacc54a3b521080e7b7f38fd86ade361ace2472326",
    "F": "e720c8412f6ebe9915b89c68dcaa8dcdca80706b40e3f6ec49b7aabb2448e455",
    "N": "84bfd67dfa2fca914c55c0cdf4cba5c4880bbaddac4e274f4e56031f47b4512e",
    "C": "86c6370e3e20c74166551c9c5576dd7df602e8fa5b292c922c25c480f0199e39",
    "H": "ccbc17878370b551c882b91a521aa111bdb974bf0bdfded45471c752ba116bf2",
}
UPSTREAM = "1386415be8fef2f6b6bbdbe1828872471c5d802a"
FORWARD = ["".join(KEYS[(k + n) % 6] for n in (0, 1, 5, 2, 4, 3)) for k in range(6)]
ROWS = FORWARD + [row[::-1] for row in FORWARD]


def read_builds(out=Path("results")):
    for k in ("C", "H"):
        require(re.fullmatch("[0-9a-f]{64}", PINNED[k]), f"Pin the {k} executable SHA-256 first")
    for name in ("inputs.sha256", "H-inputs.sha256"):
        rows = [line.split() for line in (out / name).read_text().splitlines()]
        require(sum(path == "Cargo.lock" and bool(re.fullmatch("[0-9a-f]{64}", digest))
                    for digest, path in rows) == 1, f"Invalid lockfile manifest in {name}")
    builds = {k: Path("engines") / k / "sanderling" for k in KEYS}
    hashes = {}
    for k, exe in builds.items():
        revision = (out / f"{k}-revision.txt").read_text().strip()
        require(revision == REVISIONS[k], f"Wrong source revision for {k}")
        expected = (out / f"{k}.sha256").read_text().split()[0]
        digest = hashlib.sha256(exe.read_bytes()).hexdigest()
        require(digest == expected == PINNED[k], f"Wrong benchmark binary for {k}")
        hashes[k] = digest
    require(len(set(hashes.values())) == len(KEYS), "Duplicate executables")
    recorded = [line.split() for line in (out / "executables.txt").read_text().splitlines()]
    require(sorted(recorded) == sorted([hashes[k], str(p)] for k, p in builds.items()),
            "Execution manifest differs from the installed builds")
    return builds, hashes


def timeout(*_):
    raise TimeoutError("Single session exceeded 20 minutes")


def main():
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and platform.system() == "Linux",
            "Run on hosted Linux")
    require(REVISION == UPSTREAM, "Wrong Speedometer revision")
    signal.signal(signal.SIGALRM, timeout)
    index = int(os.environ["SPEEDOMETER_BLOCK"])
    require(0 <= index < 6, "Invalid rotation")
    require(all(Counter(col) == Counter(KEYS * 2) for col in zip(*ROWS, strict=True)), "Unbalanced positions")
    neighbors = Counter(pair for row in ROWS for pair in pairwise(row))
    require(neighbors == Counter({(a, b): 2 for a in KEYS for b in KEYS if a != b}), "Unbalanced neighbors")
    require(ROWS[index] == ROWS[index + 6][::-1], "Unbalanced host")
    out = Path("results")
    builds, hashes = read_builds(out)
    progress = out / "orders.json"
    require(not progress.exists(), "Existing rotation evidence")
    records = []
    for i in (index, index + 6):
        print("Round", i + 1, ROWS[i], flush=True)
        for position, k in enumerate(ROWS[i], 1):
            folder = out / f"round-{i+1}-{k}"
            print(k, NAMES[k], flush=True)
            signal.alarm(1200)
            try:
                run(builds[k], Path("benchmark"), folder)
            finally:
                signal.alarm(0)
            record = json.loads((folder / "score.json").read_bytes())
            require(record["viewport"] == [1280, 900, 1] and record["revision"] == REVISION
                    and record["sha256"] == hashes[k], "Scored inputs changed")
            records.append({"round": i + 1, "label": k, "position": position, "score": record["score"]})
            progress.write_text(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
