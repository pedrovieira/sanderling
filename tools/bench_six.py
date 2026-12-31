"""Run balanced six-browser rotations on the hosted comparison VMs."""

import hashlib
import json
import os
from pathlib import Path
import platform
import signal

from bench_speedometer import REVISION, require, run


NAMES = {
    "R": "Published Preview 25", "I": "PR 9 rebased on 25", "J": "Scheduling control",
    "F": "Direct traversal", "N": "Native calls", "T": "Targeted border queries",
}
# Each build occupies every position, and every ordered neighbor occurs once.
# A host runs a row and its reversal.
KEYS = tuple(NAMES)
DESIGN = [0, 1, 5, 2, 4, 3]
ROWS = [tuple(KEYS[(n + shift) % 6] for n in DESIGN) for shift in range(6)]


def read_builds():
    out = Path("results")
    builds = {k: Path("engines") / k / "sanderling" for k in KEYS}
    hashes = {}
    for k, exe in builds.items():
        digest = hashlib.sha256(exe.read_bytes()).hexdigest()
        expected = (out / f"{k}.sha256").read_text().split()[0]
        require(digest == expected, f"Wrong benchmark binary for {k}")
        hashes[k] = digest
    require(len(set(hashes.values())) == len(builds), "Duplicate executables")
    return builds, hashes


def timeout(*_):
    raise TimeoutError("Single session exceeded 20 minutes")


def main():
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and platform.system() == "Linux",
            "Run on hosted Linux")
    signal.signal(signal.SIGALRM, timeout)
    index = int(os.environ["SPEEDOMETER_BLOCK"])
    require(0 <= index < 3, "Invalid rotation")
    require(all(set(col) == set(KEYS) for col in zip(*ROWS, strict=True)), "Unbalanced positions")
    require(len({(a, b) for row in ROWS for a, b in zip(row, row[1:])}) == 30, "Unbalanced neighbors")
    require(ROWS[index] == ROWS[index + 3][::-1], "Unbalanced host")
    builds, hashes = read_builds()
    out = Path("results")
    records = []
    for i in (index, index + 3):
        order = ROWS[i]
        print("Round", i + 1, "".join(order), flush=True)
        for k in order:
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
            records.append({"round": i + 1, "label": k, "position": order.index(k) + 1, "score": record["score"]})
            (out / "orders.json").write_text(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
