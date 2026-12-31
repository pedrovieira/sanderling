"""Review ZIPs offline in order: behavior, 0..5, pricing, pricing-2, pricing-3,
reports, reports-2, reports-3, followed by a new output directory.
"""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import mean, stdev
from types import SimpleNamespace

import key_order_study as cfg
from key_order_study import BLOCKS, STUDY
import review_combined_calls as base
from review_combined_calls import check, parse


def digest(b):
    return sha256(b).hexdigest()


def verify_inputs(files):
    proof = {n[6:]: b for n, b in files.items() if n.startswith("proof/")}
    hashes = base.manifest(proof, STUDY.keys)
    for name, lock in (("inputs.sha256", cfg.LOCK), ("H-inputs.sha256", cfg.HEAD_LOCK)):
        check(proof[name].decode().split() == [lock, "Cargo.lock", cfg.PROFILE, "packaging/profile/often.profdata.xz"],
              f"Wrong input manifest {name}")
    check(f"commit-hash: {cfg.RUST}" in proof["rust.txt"].decode().splitlines(), "Compiler drift")
    gate = parse(proof["gates.json"])
    check(gate["keys"] == STUDY.keys and gate["benchmark"] == base.UPSTREAM
          and gate["run"] > 0 and re.fullmatch("[0-9a-f]{40}", gate["harness"]), "Wrong study")
    check(set(gate["builds"]) == set(STUDY.keys) - {"R"}, "Missing build evidence")
    for k, row in gate["builds"].items():
        run, artifact, ci = cfg.BUILDS[k]
        check((row["id"], row["artifact"], row["head_sha"]) == (run, artifact, ci)
              and row["path"] == cfg.WORKFLOW and row["run_attempt"] > 0 and row["conclusion"] == "success"
              and row["job_id"] > 0 and row["job"] == "success" and row["test"] == [cfg.TEST, "success"],
              f"Missing pinned successful build and Rust tests for {k}")
    return hashes, gate


def verify_behavior(files, hashes):
    base.check_behavior(files, hashes, STUDY)
    # H uses a different release and must independently supply every capture.
    head = {n.removeprefix("head/"): b for n, b in files.items() if not n.startswith("targeted/")}
    base.check_behavior(head, hashes, SimpleNamespace(same_base="H", targeted="H"))
    cases = parse(files["cases.json"])
    check(len(cases) == 23 and len({x[0] for x in cases}) == 23, "Wrong JS case set")
    check(files["chrome/version.txt"].startswith(b"Google Chrome ") and
          re.fullmatch(rb"[a-f0-9]{64}  /opt/google/chrome/chrome\n", files["chrome/binary.sha256"]),
          "Missing Chrome semantic reference")
    for name, (expected, pin) in cfg.CASES.items():
        check([name, expected] in cases and digest(files[name]) == pin, f"Wrong fixture {name}")
        check(f"<body>{expected}</body>".encode() in files[f"chrome/{name}.html"], f"Chrome failed {name}")
    lines = files["checks.log"].decode().splitlines()
    for k in STUDY.keys:
        for name, answer in cases:
            prefix = f"{k} {name} "
            check([parse(line[len(prefix):]) for line in lines if line.startswith(prefix)] == [answer],
                  f"Missing or incorrect JS result {k} {name}")
        check(lines.count(f"{k} line_clamp lines ready") == 1
              and lines.count(f"{k} root_container container ready") == 1, f"Missing layout checks for {k}")
        for visit in range(6):
            check(lines.count(f"{k} tiers ok {visit}") == 1, f"Missing tier check {k} {visit}")


def receipt(files):
    return {n: digest(b) for n, b in files.items() if not n.startswith("proof/")}


def page_effects(pages):
    """Preserve each VM's reverse-pair analysis and give each VM one vote in the pooled interval."""
    combined, individual = [], []
    for page, (rounds, fields) in cfg.PAGES.items():
        jobs = [(block, i) for block, (kind, i, _) in cfg.PAGE_JOBS.items() if kind == page]
        check([i for _, i in jobs] == [1, 2, 3], f"Expected three independent {page} jobs")
        for a, b in STUDY.pairs:
            for field in fields:
                label = dict(candidate=a, reference=b, group=page, field=field)
                means = []
                for block, i in jobs:
                    records = pages[block]
                    within = base.effect(records, field, a, b, pages=True)
                    check(within["blocks"] == rounds // 2, f"Wrong reverse pairs for {block}")
                    individual.append(dict(**label, block=block, page_host=i,
                                           hostname=records[0, a]["hostname"], **within))
                    # All rounds enter as paired log ratios. Each VM supplies
                    # exactly one unrounded mean to the across-host analysis.
                    means.append(mean(math.log(records[r, a][field] / records[r, b][field])
                                      for r in range(rounds)))
                center = mean(means)
                margin = 4.302652729696142 * stdev(means) / math.sqrt(3)  # t(0.975, df=2)
                change, low, high = (100 * math.expm1(v) for v in (center, center-margin, center+margin))
                combined.append(dict(**label, change_pct=change, low_pct=low, high_pct=high,
                                     wins=sum(v < 0 for v in means), blocks=3,
                                     block_pct=json.dumps([100 * math.expm1(v) for v in means])))
    return combined, individual


def report(scores, effects, pages, gate, jobs):
    vals = {(v["candidate"], v["reference"], v["group"], v["field"]): v for v in effects}
    check(len(vals) == len(effects), "Multiple overall estimates for the same comparison")
    text = ["# Linux Speedometer 3.1, PR 9 promotion and property enumeration", "",
            f"Verified {len(scores)} sessions, {len(scores)*580:,} actions and "
            f"{sum(map(len, pages.values())):,} navigation answers. "
            f"All {STUDY.hosts} builds passed the 23 JS cases. Geometry and frames matched within "
            f"{STUDY.same_base}. H passed independently on Preview 22. Headless Chrome checked the two key "
            "fixtures separately and contributes no scores.", "",
            " · ".join(f"{k} = {cfg.EXTRA[k][0] if k in cfg.EXTRA else base.LABELS[k]}" for k in STUDY.keys), "",
            "B vs I isolates the key-order fix on the release-based PR. Q vs C tests the same fix "
            "on the experimental parent. B vs H compares the proposed update with the original PR head "
            "and includes upstream changes since Preview 22. B vs R compares it with the published release. "
            "Higher scores and shorter page times are faster.", "",
            "| Build | Mean score |", "| --- | ---: |"]
    for k in STUDY.keys:
        text.append(f"| {k} | {mean(v['score'] for (_, b), v in scores.items() if b == k):.5f} |")
    text += ["", "| Pair | Score | 95% interval | Wins | Pricing load | First call | Warm calls | Report load | Metrics |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    primary = [("B", "I"), ("Q", "C"), ("B", "H"), ("B", "R")]
    for a, b in [p for p in primary if p in STUDY.pairs] + [p for p in STUDY.pairs if p not in primary]:
        full = vals[a, b, "Speedometer", "score"]
        nav = [f"{vals[a,b,p,f]['change_pct']:+.2f}%" for p, f in (
            ("pricing", "load_ms"), ("pricing", "calls"), ("pricing", "repeated"),
            ("reports", "load_ms"), ("reports", "metrics"))]
        text.append(f"| {a} vs {b} | {full['change_pct']:+.2f}% | {full['low_pct']:+.2f}% to "
                    f"{full['high_pct']:+.2f}% | {full['wins']}/{len(STUDY.orders)} | " + " | ".join(nav) + " |")
    text += ["", f"Each of {STUDY.hosts} independent scoring jobs ran its assigned order and reverse. "
             "Score intervals use the six host means. Wins count score rounds. Suite and phase comparisons "
             "are exploratory. All page estimates above combine three jobs per page.", "",
             "## Navigation times across hosts", "",
             "Each pricing job ran 30 reversed pairs, each reports job 20. We paired the two builds within each "
             "round, then averaged log time ratios within each job. The combined estimate gives each of the three "
             "job means equal weight. Its 95% interval uses Student’s t with two degrees of freedom. "
             "Host numbers identify separate jobs within each page. The three pricing jobs and three reports "
             "jobs ran on separate VMs. Negative changes mean shorter times.", "",
             "| Pair | Measurement | Host 1 | Host 2 | Host 3 | Combined | Across-host 95% interval |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for a, b in primary:
        for page, field, name in (("pricing", "load_ms", "Pricing load"), ("pricing", "calls", "First call"),
                                  ("pricing", "repeated", "Warm calls"), ("reports", "load_ms", "Report load"),
                                  ("reports", "metrics", "Aggregation")):
            row = vals[a, b, page, field]
            changes = parse(row["block_pct"])
            check(len(changes) == row["blocks"] == 3, "Missing host mean")
            hosts = " | ".join(f"{v:+.2f}%" for v in changes)
            text.append(f"| {a} vs {b} | {name} | {hosts} | {row['change_pct']:+.2f}% | "
                        f"{row['low_pct']:+.2f}% to {row['high_pct']:+.2f}% |")
    text += ["", "`pages.csv` identifies each observation by job and round. `page-host-effects.csv` reports "
             "within-job intervals from the reversed pairs. In `effects.csv`, page wins count faster jobs "
             "out of three and page intervals use those three independent job means. "
             "The initial build list rotates by zero, two and four places before the same seeded shuffle."]
    repeats = sorted({r["hostname"] for r in jobs if r["repeated_hostname"]})
    if repeats:
        text += ["", "GitHub can reuse hostnames. The repeated names were " + ", ".join(repeats)
                 + ". See `archives.csv` for the distinct workflow jobs."]
    text += ["", f"[Hosted evidence](https://github.com/{cfg.REPO}/actions/runs/{gate['run']})"]
    return "\n".join(text) + "\n"


def main():
    cfg.configure()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archives", type=Path, nargs=1+len(BLOCKS))
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    check(not args.output.exists(), "Use a new output directory")
    scores, suites, pages, seen, jobs = {}, {}, {}, {}, []
    for block, path in zip(["behavior", *BLOCKS], args.archives, strict=True):
        files = base.read_zip(path)
        hashes, gate = verify_inputs(files)
        proof = {n: b for n, b in files.items() if n.startswith("proof/")}
        job = parse(files["job.json"])
        check(job["run"] == gate["run"] and job["harness"] == gate["harness"] and job["block"] == block
              and job["attempt"] > 0 and job["hostname"] and job["image"] and files["graphics.txt"].strip()
              and files["cpu.txt"].strip(), f"Wrong job evidence in {path.name}")
        check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", job["hostname"]), "Invalid hostname")
        jobs.append(dict(**job, archive=path.name, sha256=digest(path.read_bytes()),
                         initial_labels=cfg.PAGE_JOBS[block][2] if block in cfg.PAGE_JOBS else "",
                         cpu_sha256=digest(files["cpu.txt"]), graphics_sha256=digest(files["graphics.txt"])))
        if block == "behavior":
            reference = proof
            check(parse(proof["receipt.json"]) == receipt(files), "Incomplete behavior evidence")
            verify_behavior(files, hashes)
            continue
        check(proof == reference, f"Conformance evidence differs for {block}")
        if block.isdecimal():
            base.check_host(files, int(block), hashes, seen, scores, suites, STUDY)
        else:
            page, i, initial = cfg.PAGE_JOBS[block]
            records = base.check_page(files, page, job["hostname"], initial)
            pages[block] = {k: dict(block=block, page_host=i, **row) for k, row in records.items()}
    counts = Counter(row["hostname"].casefold() for row in jobs)
    for row in jobs:
        row["repeated_hostname"] = counts[row["hostname"].casefold()] > 1
    size = len(STUDY.orders) * STUDY.hosts
    check(len(scores) == size and len(suites) == 20 and all(len(x) == size for x in suites.values()),
          "Incomplete score set")
    check(set(pages) == set(cfg.PAGE_JOBS) and sum(map(len, pages.values())) == 1800,
          "Expected 1,080 pricing and 720 report navigations")
    effects = list(base.comparisons(scores, suites, {}, STUDY))
    overall, within = page_effects(pages)
    effects.extend(overall)
    builds = [dict(key=k, revision=base.REVISIONS[k], sha256=hashes[k],
                   build_run=cfg.BUILDS[k][0] if k != "R" else "release") for k in STUDY.keys]
    text = report(scores, effects, pages, gate, jobs)
    args.output.mkdir(parents=True)
    for name, rows in (("archives", jobs), ("builds", builds), ("sessions", list(scores.values())),
                       ("suites", [r for g in suites.values() for r in g.values()]),
                       ("pages", [r for g in pages.values() for r in g.values()]), ("effects", effects),
                       ("page-host-effects", within)):
        with (args.output / (name+".csv")).open("x", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    (args.output / "report.md").write_text(text, encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()
