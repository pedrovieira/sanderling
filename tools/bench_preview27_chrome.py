"""Run the same complete Speedometer workload in Preview 27 J8 and the installed Chrome."""
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time

from bench_references import reference
from bench_release_variants import digest, published_release, save
from bench_speedometer import REVISION, require, run
from navigation_controls import HASHES, RESOURCES
from preview27_cohorts import PUBLISHED27, REVISIONS
from preview28_release import PUBLISHED28


ORDERS = {"first": (("E", "Chrome"), ("Chrome", "E")), "second": (("Chrome", "E"), ("E", "Chrome"))}
RELEASE_ORDERS = {
    "first": (("28", "27", "Chrome"), ("27", "Chrome", "28"), ("Chrome", "28", "27")),
    "second": (("Chrome", "27", "28"), ("28", "Chrome", "27"), ("27", "28", "Chrome")),
}
OUT = Path("results")


if __name__ == "__main__":
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and
            os.environ.get("LIBGL_ALWAYS_SOFTWARE") == "1" and not list(Path("/dev/dri").glob("renderD*"))
            and not list(Path("/dev").glob("nvidia[0-9]*")), "Expected hosted software graphics")
    block = os.environ["PEER_BLOCK"]
    if os.environ.get("COMPARE_PUBLISHED_RELEASES") == "28":
        browsers = {"27": published_release(PUBLISHED27, "C"), "28": published_release(PUBLISHED28, "8")}
        orders = RELEASE_ORDERS[block]
        inputs = {"releases": {"27": PUBLISHED27, "28": PUBLISHED28}}
    else:
        browser = Path("engines/E/sanderling").resolve(strict=True)
        require(digest(browser) == HASHES["E"], "Wrong Sanderling")
        for name, sha in RESOURCES.items():
            require(digest(browser.parent / name) == sha, "Different browser resource")
        browsers = {"E": browser}
        orders = ORDERS[block]
        inputs = {"source": REVISIONS["E"]}
    chrome = Path("/opt/google/chrome/chrome").resolve(strict=True)
    driver = Path(shutil.which("chromedriver")).resolve(strict=True)
    binaries = {**browsers, "Chrome": chrome, "driver": driver}
    hashes = {label: digest(exe) for label, exe in binaries.items()}
    versions = {label: subprocess.check_output([exe, "--version"], text=True).strip()
                for label, exe in (("Chrome", chrome), ("driver", driver))}
    chrome_version = re.search(r"\b\d+(?:\.\d+){3}\b", versions["Chrome"])[0]
    driver_version = re.search(r"\b\d+(?:\.\d+){3}\b", versions["driver"])[0]
    require(chrome_version.split(".")[0] == driver_version.split(".")[0], "Version mismatch")
    (OUT / "cpu.txt").write_bytes(subprocess.check_output(["lscpu"]))
    job = dict(run=os.environ["GITHUB_RUN_ID"], harness=os.environ["GITHUB_SHA"], host=socket.gethostname(),
               image=os.environ["ImageVersion"], block=block, orders=orders, **inputs,
               speedometer=REVISION, versions=versions, hashes=hashes, resources=RESOURCES, sessions=[])
    save(OUT / "job.json", job)
    for i, order in enumerate(orders, 1):
        for label in order:
            folder = OUT / f"round-{i}-{label}"
            start = time.monotonic()
            if label in browsers:
                run(browsers[label], Path("benchmark"), folder)
            else:
                reference("chrome", folder, (1600, 1120), (1280, 900))
            info = json.loads((folder / "score.json").read_bytes())
            require(info["viewport"] == [1280, 900, 1] and info["revision"] == REVISION, "Benchmark or viewport")
            require(info["sha256"] == hashes[label] if label in browsers else info["version"] == chrome_version,
                    "Wrong browser")
            job["sessions"].append(dict(folder=folder.name, harness_s=time.monotonic()-start))
            save(OUT / "job.json", job)
    require(hashes == {label: digest(exe) for label, exe in binaries.items()}, "Browser changed")
