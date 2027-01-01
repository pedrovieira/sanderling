"""Measure JIT worker scheduling on an ordinary Preview 28 binary, on hosted Linux."""
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from bench_speedometer import REVISION
from preview28_release import PREVIEW28_INPUTS

BINARY = "7b357831d83c37ea858d904068025df745ce3e26e93e7996887e7bb3c04a4151"
SOURCE = "20414e41bef50aa37f29c55dc0534ff372273e28"
PROC = Path("/proc")


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def process_folders(executable):
    # Only this job uses this exact executable on its private worker.
    for folder in PROC.iterdir():
        if folder.name.isdecimal():
            try:
                if (folder/"exe").readlink() == executable:
                    yield folder
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue


def visit_threads(folder, increment, touched, start):
    try:
        tids = list((folder/"task").iterdir())
    except (FileNotFoundError, ProcessLookupError):
        return
    for task in tids:
        try:
            tid = int(task.name)
            if tid in touched or (task/"comm").read_text().rstrip() != "Machine code":
                continue
            stat = (task/"stat").read_text()
            # Linux names in parentheses may contain spaces. Field 22 is starttime.
            born = int(stat[stat.rindex(")") + 2:].split()[19])
            prior = os.getpriority(os.PRIO_PROCESS, tid)
            assert prior == 0, (task, prior)
            os.setpriority(os.PRIO_PROCESS, tid, prior + increment)
            after = os.getpriority(os.PRIO_PROCESS, tid)
            assert after == prior + increment
            touched[tid] = dict(pid=int(folder.name), tid=tid, start_ticks=born, comm="Machine code",
                                before=prior, after=after, observed_s=time.monotonic()-start)
        except (FileNotFoundError, ProcessLookupError):
            continue


def sample(executable, round_dir, label):
    driver = Path(__file__).with_name("bench_speedometer.py")
    touched = {}
    started = time.monotonic()
    cpu = time.process_time()
    scans = 0
    with (round_dir.parent/(round_dir.name+".log")).open("w") as log:
        with subprocess.Popen([sys.executable, "-u", driver, executable, "benchmark", round_dir],
                              stdout=log, stderr=subprocess.STDOUT) as process:
            while process.poll() is None:
                for folder in process_folders(executable):
                    visit_threads(folder, 3 if label == "B" else 0, touched, started)
                scans += 1
                time.sleep(0.10)
            if process.returncode:
                raise RuntimeError(f"Speedometer failed in {round_dir}")
    assert len(touched) >= 2, "Missing compiler-worker observations"
    score = json.loads((round_dir/"score.json").read_text())
    assert score["sha256"] == BINARY and score["revision"] == REVISION and score["viewport"] == [1280,900,1]
    return dict(label=label, scan_count=scans, observer_cpu_s=time.process_time()-cpu,
                elapsed_s=time.monotonic()-started, workers=list(touched.values()), score=score["score"])


def main():
    assert os.environ["RUNNER_ENVIRONMENT"] == "github-hosted"
    block = int(os.environ["BLOCK"])
    assert block in range(6)
    out = Path("results")
    exe = Path("engine/sanderling").resolve(strict=True)
    assert digest(exe) == BINARY and (exe.parent/"revision.txt").read_text().strip() == SOURCE
    for path, expected in PREVIEW28_INPUTS["resources"].items():
        assert digest(exe.parent/path) == expected, path
    order = "ABBA" if block % 2 == 0 else "BAAB"
    trials = []
    for i, label in enumerate(order, 1):
        trials.append(sample(exe, out/f"round-{i}-{label}", label))
        (out/"trials.json").write_text(json.dumps(dict(block=block, order=order, run=os.environ["GITHUB_RUN_ID"],
            sha=os.environ["GITHUB_SHA"], revision=SOURCE, binary=BINARY, trials=trials), indent=2)+"\n")


if __name__ == "__main__":
    main()
