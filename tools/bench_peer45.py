"""Two balanced pairs on a hosted Linux desktop. Each invocation gets a fresh profile."""

import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time

from bench_release_variants import PR_CONTROLS, RELEASE, RELEASE_SHA, STOCK, digest, save
from bench_references import reference
from bench_speedometer import REVISION, require, run


ORDERS = {"first": ["WC", "CW"], "second": ["CW", "WC"]}
SOURCE = "5ad306456edb9e5407ea2d3be5456102018d737c"
W = PR_CONTROLS[SOURCE]
BUILD = 52978640310
OUT = Path("results")
APP = Path("candidate/sanderling")


def prepare():
    require(APP.with_name("revision.txt").read_text().strip() == SOURCE and digest(APP) == W and
            APP.with_name("builds.sha256").read_text().split() == [W, "sanderling"], "Wrong PR build")
    APP.chmod(0o755)
    url = f"https://github.com/sanderlingbrowser/sanderling/releases/download/v0.1.0-preview.25/{RELEASE}"
    subprocess.run(["curl", "-fsSL", "--retry", "3", url, "-o", RELEASE], check=True)
    require(digest(Path(RELEASE)) == RELEASE_SHA, "Release archive mismatch")
    stock = Path("stock")
    stock.mkdir()
    subprocess.run(["tar", "-xJf", RELEASE, "-C", stock], check=True)
    original, = (p for p in stock.rglob("sanderling") if p.is_file())
    require(digest(original) == STOCK, "Stock executable mismatch")
    for name in ("lists", "extensions"):
        src = original.parent / name
        if name == "lists" or src.is_dir():
            shutil.copytree(src, APP.parent / name)


def main():
    require(sys.platform == "linux" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted",
            "Use the hosted Linux desktop")
    require(os.getenv("LIBGL_ALWAYS_SOFTWARE") == "1" and not list(Path("/dev/dri").glob("renderD*"))
            and not list(Path("/dev").glob("nvidia[0-9]*")), "Expected a software-only VM")
    block = os.environ["PEER_BLOCK"]
    prepare()
    tools = {"W": APP, "chrome": Path("/opt/google/chrome/chrome"),
             "driver": Path(shutil.which("chromedriver"))}
    hashes = {key: digest(path) for key, path in tools.items()}
    chrome, driver = [subprocess.check_output([tool, "--version"], text=True).strip()
                      for tool in ("google-chrome", "chromedriver")]
    cv, dv = [re.search(r"\b\d+(?:\.\d+){3}\b", version)[0] for version in (chrome, driver)]
    require(cv.split(".")[0] == dv.split(".")[0], "Incompatible installed Chrome and driver")
    (OUT / "cpu.txt").write_bytes(subprocess.check_output(["lscpu"]))
    job = dict(block=block, orders=ORDERS[block], run=os.environ["GITHUB_RUN_ID"],
               harness=os.environ["GITHUB_SHA"], host=socket.gethostname(), image=os.environ["ImageVersion"],
               build=BUILD, source=SOURCE, resources=RELEASE_SHA, revision=REVISION,
               chrome=chrome, driver=driver, version=cv, hashes=hashes, software=True, sessions=[])
    save(OUT / "job.json", job)
    print(chrome, driver, hashes, flush=True)
    for pair, order in enumerate(job["orders"], 1):
        for label in order:
            folder = OUT / f"round-{pair}-{label}"
            print(block, pair, order, label, flush=True)
            start = time.monotonic()
            if label == "W":
                run(APP, Path("benchmark"), folder)
            else:
                reference("chrome", folder, (1600, 1120), (1280, 900))
            elapsed = time.monotonic() - start
            info = json.loads((folder / "score.json").read_bytes())
            require(info["viewport"] == [1280, 900, 1] and info["revision"] == REVISION,
                    "Wrong viewport or benchmark")
            require(info["sha256"] == W if label == "W" else info["version"] == cv, "Wrong browser")
            job["sessions"].append(dict(folder=folder.name, harness_s=elapsed))
            save(OUT / "job.json", job)
    require(hashes == {key: digest(path) for key, path in tools.items()}, "Executable changed during run")


if __name__ == "__main__":
    main()
