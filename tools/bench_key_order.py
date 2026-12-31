"""Hosted-only gate and assigned timing block for key-order, --count and --pr studies."""
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

import review_combined_calls as base
from review_combined_calls import check, parse
from review_key_order import COUNT, PR, RESUME, STUDY, cfg, digest, receipt, verify_behavior, verify_inputs

OUT = Path("results")
PROOF = OUT / "proof"
ROOT = Path(__file__).resolve().parents[1]
APPS = {k: Path("engines") / k / "sanderling" for k in STUDY.keys}


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf8")


def files():
    return {p.relative_to(OUT).as_posix(): p.read_bytes() for p in OUT.rglob("*") if p.is_file()}


def api(suffix):
    return parse(subprocess.check_output(["gh", "api", f"repos/{cfg.REPO}/actions/runs/{suffix}"]))


def build(k):
    run, artifact, expected = cfg.BUILDS[k]
    conclusion = "failure" if PR and k == "W" else "success"
    while True:
        data = api(run)
        check(data["head_sha"] == expected and data["path"] == cfg.WORKFLOW
              and data["id"] == run, f"Unexpected {k} build source")
        print(k, run, data["conclusion"] or data["status"], flush=True)
        if data["status"] == "completed":
            check(data["conclusion"] == conclusion, f"Unexpected build result for {k}")
            break
        check(data["status"] in {"queued", "in_progress", "waiting", "pending", "requested"}, "Bad run")
        time.sleep(40)
    jobs = api(f"{run}/attempts/{data['run_attempt']}/jobs?per_page=100")["jobs"]
    job, = [j for j in jobs if len(jobs) == 1 or artifact.removeprefix("linux-") in j["name"]]
    step, = [s for s in job["steps"] if s["name"] == cfg.TEST]
    check(job["conclusion"] == conclusion and step["conclusion"] == "success", f"Missing {k} Rust tests")
    row = dict({n: data[n] for n in ("id", "head_sha", "path", "run_attempt", "conclusion")},
               artifact=artifact, job_id=job["id"], job=job["conclusion"], test=[step["name"], step["conclusion"]])
    if PR and k == "W":
        row["steps"] = [[s["name"], s["conclusion"]] for s in job["steps"]]
        cfg.verify_clean(row)
    dst = Path("packages") / k
    subprocess.run(["gh", "run", "download", str(run), "-R", cfg.REPO, "-n", artifact, "-D", dst], check=True)
    check((dst / "revision.txt").read_text().strip() == base.REVISIONS[k]
          and (dst / "builds.sha256").read_text().splitlines()[0].split() == [base.PINNED[k], "sanderling"],
          f"Unexpected {k} package")
    for src, name in (("builds.sha256", f"{k}.sha256"), ("revision.txt", f"{k}-revision.txt")):
        shutil.copyfile(dst / src, PROOF / name)
    for name in ("rust.txt", "inputs.sha256"):
        target = PROOF / ("H-inputs.sha256" if k == "H" and name == "inputs.sha256" else name)
        if target.exists():
            check(target.read_bytes() == (dst / name).read_bytes(), f"{k} differs on {name}")
        else:
            shutil.copyfile(dst / name, target)
    shutil.copyfile(dst / "sanderling", APPS[k])
    return row


def prepare():
    PROOF.mkdir(parents=True)
    if COUNT:
        cfg.collect_prior(api, PROOF)
    for exe in APPS.values():
        exe.parent.mkdir(parents=True)
    builds = {k: build(k) for k in STUDY.keys if k != "R"}
    subprocess.run(["sha256sum", "-c", (PROOF / "inputs.sha256").resolve()], cwd=ROOT, check=True)
    url = f"https://github.com/{cfg.REPO}/releases/download/v0.1.0-preview.25/{cfg.RELEASE}"
    subprocess.run(["curl", "-fsSL", "--retry", "3", url, "-o", cfg.RELEASE], check=True)
    check(digest(Path(cfg.RELEASE).read_bytes()) == cfg.RELEASE_SHA, "Wrong published archive")
    (PROOF / "releases.txt").write_text(f"{cfg.RELEASE_SHA}  {cfg.RELEASE}\n")
    release = Path("release25")
    release.mkdir()
    subprocess.run(["tar", "-xJf", cfg.RELEASE, "-C", release], check=True)
    stock, = [p for p in release.rglob("sanderling") if p.is_file()]
    shutil.copyfile(stock, APPS["R"])
    (PROOF / "R-revision.txt").write_text(base.REVISIONS["R"] + "\n")
    (PROOF / "R.sha256").write_text(f"{base.PINNED['R']}  {APPS['R']}\n")
    for exe in APPS.values():
        exe.chmod(0o755)
        shutil.copytree(stock.parent / "lists", exe.parent / "lists")
        if (stock.parent / "extensions").exists():
            shutil.copytree(stock.parent / "extensions", exe.parent / "extensions")
    (PROOF / "executables.txt").write_bytes(subprocess.check_output(["sha256sum", *APPS.values()]))
    save(PROOF / "gates.json", dict(keys=STUDY.keys, run=int(os.environ["GITHUB_RUN_ID"]),
         harness=os.environ["GITHUB_SHA"], builds=builds, benchmark=base.UPSTREAM))
    verify_inputs(files(), pending_integration=PR)


def reference():
    # Run each exact expression on a fresh blank page. Save failure text too.
    out = OUT / "chrome"
    out.mkdir()
    (out / "version.txt").write_bytes(subprocess.check_output(["google-chrome", "--version"]))
    (out / "binary.sha256").write_bytes(subprocess.check_output(["sha256sum", "/opt/google/chrome/chrome"]))
    for name, (answer, _) in cfg.CASES.items():
        expr = (OUT / name).read_text(encoding="utf-8-sig")
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "test.html"
            page.write_text("<!doctype html><meta charset=utf-8><body><script>"
                            "try {document.body.textContent = (\n" + expr + "\n)}"
                            "catch (e) {document.body.textContent = String(e.stack || e)}</script>", encoding="utf8")
            with (out / (name + ".log")).open("wb") as log:
                dom = subprocess.check_output(["google-chrome", "--headless", "--no-first-run",
                    f"--user-data-dir={tmp}/profile", "--dump-dom", page.as_uri()], stderr=log, timeout=90)
            (out / (name + ".html")).write_bytes(dom)
            check(f"<body>{answer}</body>".encode() in dom, f"Chrome failed {name}: {dom[-800:]!r}")


def behavior(hashes):
    import bench_images
    import bench_shapes
    import bench_targeted as boxes
    for name, (answer, sha) in cfg.CASES.items():
        src = ROOT / "tests" / name
        check(digest(src.read_bytes()) == sha, f"Unpinned fixture {name}")
        shutil.copyfile(src, OUT / name)
        bench_shapes.CASES.append((name, answer))
    save(OUT / "cases.json", bench_shapes.CASES)
    reference()
    same = {k: APPS[k] for k in STUDY.same_base}
    head = {"H": APPS["H"]}
    with (OUT / "checks.log").open("x", encoding="utf8") as f, redirect_stdout(f):
        for group in (same, head):
            bench_shapes.verify_apps(group)
            bench_images.compare(group)
    boxes.compare(same, rgb=True)
    # Single-build equivalent of boxes.compare. No Preview 22/25 pixel equality.
    folder = OUT / "head" / "targeted"
    with boxes.HTTPServer(("127.0.0.1", 0), boxes.Page) as server:
        server.pages = {"/": boxes.PAGE}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            logs = boxes.capture(APPS["H"], "H", f"http://127.0.0.1:{server.server_port}/", folder / "H", True)
            check(b"TARGETED34 " not in logs, "Coverage binary")
        finally:
            server.shutdown()
    save(folder / "builds.json", {"H": hashes["H"]})
    evidence = files()
    verify_behavior(evidence, hashes)
    save(PROOF / "receipt.json", receipt(evidence))
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as f:
        print("blocks=" + json.dumps(cfg.BLOCKS), file=f)


def measure(block, hashes):
    if block in cfg.PAGE_JOBS:
        import bench_engine
        page, _, initial = cfg.PAGE_JOBS[block]
        bench_engine.compare({k: (APPS[k], {}) for k in initial}, cfg.PAGES[page][0],
                             OUT / f"{page}.jsonl", page_name=page)
        base.check_page(files(), page, socket.gethostname(), initial)
        return
    from bench_combined_calls import timeout
    from bench_speedometer import REVISION, run
    check(REVISION == base.UPSTREAM, "Speedometer revision drift")
    signal.signal(signal.SIGALRM, timeout)
    host, order = int(block), []
    for r in STUDY.rounds(host):
        print("Round", r, STUDY.orders[r-1], flush=True)
        for pos, k in enumerate(STUDY.orders[r-1], 1):
            folder = OUT / f"round-{r}-{k}"
            signal.alarm(1200)
            try:
                run(APPS[k], Path("benchmark"), folder)
            finally:
                signal.alarm(0)
            info = parse((folder / "score.json").read_bytes())
            check(info["sha256"] == hashes[k] and info["revision"] == REVISION
                  and info["viewport"] == [1280, 900, 1], f"Scoring inputs changed for {k}")
            order.append(dict(round=r, label=k, position=pos, score=info["score"]))
            save(OUT / "orders.json", order)
    base.check_host(files(), host, hashes, {}, {}, {}, STUDY)


def main(block):
    check(os.getenv("RUNNER_ENVIRONMENT") == "github-hosted" and sys.platform == "linux"
          and os.getenv("GITHUB_REPOSITORY") == cfg.REPO, "Use the hosted study workflow")
    cfg.configure()
    if RESUME and block == "restore":
        prepare()
        cfg.collect_prior(api, PROOF)
        evidence = files()
        hashes, _ = verify_inputs(evidence)
        archived = base.read_zip(PROOF / "behavior.zip")
        verify_behavior(archived, hashes)
        check(parse(archived["proof/receipt.json"]) == receipt(archived), "Wrong behavior receipt")
        for name, body in archived.items():
            if not name.startswith("proof/"):
                path = OUT / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(body)
        with Path(os.environ["GITHUB_OUTPUT"]).open("a") as f:
            print("blocks=" + json.dumps(cfg.BLOCKS), file=f)
        return
    if RESUME:
        check(block in cfg.BLOCKS, "Only restoration and measurements are allowed")
    if block == "prepare":
        return prepare()
    if PR and block == "integration":
        check((PROOF / "receipt.json").is_file(), "Missing browser checks")
        cfg.collect_prior(api, PROOF)
        evidence = files()
        _, gate = verify_inputs(evidence)
        check(gate["run"] == int(os.environ["GITHUB_RUN_ID"]) and gate["harness"] == os.environ["GITHUB_SHA"]
              and parse(evidence["proof/receipt.json"]) == receipt(evidence), "Wrong conformance evidence")
        return
    check(block in ["behavior", *cfg.BLOCKS], "Unknown block")
    hashes, gate = verify_inputs(files(), pending_integration=PR and block == "behavior")
    check(gate["run"] == int(os.environ["GITHUB_RUN_ID"]) and gate["harness"] == os.environ["GITHUB_SHA"]
          and (PROOF / "receipt.json").is_file() == (block != "behavior"), "Wrong gate or study run")
    save(OUT / "job.json", dict(block=block, run=gate["run"], harness=gate["harness"],
         hostname=socket.gethostname(), image=os.environ["ImageVersion"], attempt=int(os.environ["GITHUB_RUN_ATTEMPT"])))
    (OUT / "cpu.txt").write_bytes(subprocess.check_output(["lscpu"]))
    (OUT / "graphics.txt").write_bytes(subprocess.check_output(["dpkg-query", "-W", "libegl1", "libgl1", "libgl1-mesa-dri"]))
    subprocess.run(["sha256sum", "-c", PROOF / "executables.txt"], check=True)
    if block == "behavior":
        behavior(hashes)
    else:
        measure(block, hashes)
    subprocess.run(["sha256sum", "-c", PROOF / "executables.txt"], check=True)


if __name__ == "__main__":
    main(*(sys.argv[2:] if COUNT or PR else sys.argv[1:]))
