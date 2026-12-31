"""Compare a published release and a candidate with the runner image's Chrome."""

import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess

from bench_references import reference
from bench_speedometer import REVISION, require, run


def main():
    require(platform.system() == "Linux" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted",
            "Run on a hosted Linux VM")
    executables = {k: Path("engines") / k / "sanderling" for k in "RF"}
    hashes = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in executables.items()}
    require(hashes == {
        "R": "2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79",
        "F": "e720c8412f6ebe9915b89c68dcaa8dcdca80706b40e3f6ec49b7aabb2448e455",
    }, "Sanderling executable changed")
    block = os.environ["REFERENCE_BLOCK"]
    orders = {"first": ("RFC", "FCR", "CRF"), "second": ("CFR", "FRC", "RCF")}[block]
    out = Path("results")
    chrome_version = None
    for number, order in enumerate(orders, 1):
        scores = {}
        for label in order:
            folder = out / f"round-{number}-{label}"
            print(f"{block} {number} {order} {label}", flush=True)
            if label == "C":
                reference("chrome", folder, (1600, 1120), (1280, 900))
            else:
                run(executables[label], Path("benchmark"), folder)
            info = json.loads((folder / "score.json").read_bytes())
            require(info["viewport"] == [1280, 900, 1] and info["revision"] == REVISION,
                    "Viewport or benchmark mismatch")
            if label == "C":
                chrome_version = chrome_version or info["version"]
                require(info["version"] == chrome_version, "Chrome version changed between sessions")
            else:
                require(info["sha256"] == hashes[label], "Executable mismatch")
            scores[label] = info["score"]
        print("Verified round", number, scores, flush=True)


if __name__ == "__main__":
    main()
