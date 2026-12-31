"""Inputs and mandatory prior evidence for the four-build key-count study."""
from hashlib import sha256
from io import BytesIO
import json
import re
import subprocess
from zipfile import ZipFile

import key_order_study as prior
from key_order_study import HEAD_LOCK, LOCK, PAGES, PROFILE, RELEASE, RELEASE_SHA, REPO, RUST, TEST, WORKFLOW
import review_combined_calls as base
from review_combined_calls import check, parse

BUILDS = {
    "B": prior.BUILDS["B"],
    "K": (52954338596, "linux-keycount25", "388af9313571eb5e404dc9a45c94d61b282a1d9d"),
    "H": prior.BUILDS["H"],
}
EXTRA = {
    "B": prior.EXTRA["B"],
    "K": ("B with interpreter key counting", "c324edd7a4b4e193425f78b424246d0d495e6e42",
          "43def86a5cdb0598d7313cb47531fcca5d998048a42128b1fc0cfd6e617c11be"),
}
FIXTURE = "j8-keys-count41.js"
CASES = {**prior.CASES, FIXTURE: ("keys length ok", "501b5db8d2a743e1c41e560b79ad8cea35645b0d1a1d206352520d2b619cd481")}
STUDY = base.Study("RBK", (0, 1, 3, 2), "RBK")
PAGE_JOBS = {
    (page if i == 0 else f"{page}-{i+1}"): (page, i+1, STUDY.keys[i:] + STUDY.keys[:i])
    for page in PAGES for i in range(3)
}
BLOCKS = [str(h) for h in range(STUDY.hosts)] + list(PAGE_JOBS)

ORDER_RUN = 52953767867
HIT_RUN = 52955107571  # PIN_HIT_RUN
PINS = {
    "order": (ORDER_RUN, "617c5b2876ef1d7579a768276b8d41bf8a1c89c1", "speedometer-key-order.yml"),
    "hits": (HIT_RUN, "2e66ce5461eea4ca06b50873707142bd74046b5f", "speedometer-keys41.yml"),
}
ARTIFACT = "linux-keys41-K"
GATE_STEP = "Check Chrome key semantics, Sanderling JS, geometry and rendered frames"


def configure():
    check(HIT_RUN > 0 and re.fullmatch("[0-9a-f]{40}", PINS["hits"][1]), "Pin the instrumented run")
    check(set(BUILDS) == set(STUDY.keys) - {"R"}, "Wrong build list")
    for key, (_, revision, digest) in EXTRA.items():
        check(base.REVISIONS.setdefault(key, revision) == revision
              and base.PINNED.setdefault(key, digest) == digest, f"Conflicting pins for {key}")
    check(base.T95.setdefault(4, 3.182446305284263) == 3.182446305284263, "Wrong t critical value")
    STUDY.validate()


def verify_prior(proof):
    evidence = parse(proof["prerequisites.json"])
    for name, (run, sha, workflow) in PINS.items():
        row = evidence[name]
        check((row["id"], row["head_sha"], row["path"]) == (run, sha, ".github/workflows/" + workflow)
              and row["run_attempt"] > 0, f"Wrong {name} workflow")
    # The earlier matrix can still be timing pages. Only its conformance job is required.
    job = evidence["conformance"]
    check(job["name"] == "conformance" and job["id"] > 0 and job["run_id"] == ORDER_RUN
          and job["run_attempt"] == evidence["order"]["run_attempt"]
          and job["conclusion"] == "success"
          and [s["conclusion"] for s in job["steps"] if s["name"] == GATE_STEP] == ["success"],
          "Missing Q/B conformance")
    artifact = evidence["artifact"]
    check(evidence["hits"]["conclusion"] == "success" and artifact["name"] == ARTIFACT
          and artifact["id"] > 0 and artifact["workflow_run"]["id"] == HIT_RUN
          and artifact["workflow_run"]["head_sha"] == PINS["hits"][1]
          and re.fullmatch("sha256:[0-9a-f]{64}", artifact["digest"]), "Missing K diagnostic")
    diagnostic = parse(proof["hits-summary.json"])
    check((diagnostic["source"], diagnostic["parent"]) == (EXTRA["K"][1], EXTRA["B"][1]),
          "Diagnostic source or parent changed")
    check(sha256(proof["hits-fixture.js"]).hexdigest() == diagnostic["fixture_sha256"] == CASES[FIXTURE][1]
          and re.fullmatch("[0-9a-f]{64}", diagnostic["executable_sha256"])
          and diagnostic["executable_sha256"] != EXTRA["K"][2], "Wrong diagnostic fixture or executable")
    cases = diagnostic["workloads"]
    check(set(cases) == {"semantics", "reports", "pricing", "speedometer"}
          and cases["semantics"]["answers"] == [CASES[FIXTURE][0]]
          and cases["pricing"]["answers"] == [1771685, 35433700]
          and cases["reports"]["answers"] == [[6000, 1000, 2000, 600]], "Wrong diagnostic answers")
    sp = cases["speedometer"]
    check((sp["revision"], sp["actions"], sp["iterations"]) == (base.UPSTREAM, 580, 10)
          and sp["counts"]["successes"] > 0, "Incomplete unscored diagnostic")
    counts = cases["reports"]["counts"]
    check(all(type(counts[k]) is int and counts[k] >= 0 for k in (
        "successes", "exceptions", "fresh_arrays", "ordinary_hit", "short_hit",
        "avoided_elements", "materialized_elements", "total_elements"))
        and min(counts["ordinary_hit"], counts["short_hit"], counts["avoided_elements"]) > 0
        and counts["successes"] == counts["fresh_arrays"] + counts["ordinary_hit"] + counts["short_hit"] == 12000
        and counts["total_elements"] == counts["avoided_elements"] + counts["materialized_elements"] == 101945
        and counts["exceptions"] == 0, "Missing interpreter hits or report count mismatch")


def collect_prior(api, folder):
    """Hosted only. Keep the job, diagnostic receipt and checked inputs with every block."""
    rows = {name: api(run) for name, (run, _, _) in PINS.items()}
    jobs = api(f"{ORDER_RUN}/attempts/{rows['order']['run_attempt']}/jobs?per_page=100")["jobs"]
    job, = [j for j in jobs if j["name"] == "conformance"]
    artifact, = [a for a in api(f"{HIT_RUN}/artifacts?per_page=100")["artifacts"] if a["name"] == ARTIFACT]
    blob = subprocess.check_output(["gh", "api", f"repos/{REPO}/actions/artifacts/{artifact['id']}/zip"])
    check(artifact["digest"] == "sha256:" + sha256(blob).hexdigest(), "Wrong hit artifact digest")
    fields = ("id", "head_sha", "path", "run_attempt", "conclusion")
    evidence = {name: {k: data[k] for k in fields} for name, data in rows.items()}
    evidence["conformance"] = {k: job[k] for k in ("id", "name", "run_id", "run_attempt", "conclusion", "steps")}
    evidence["artifact"] = {k: artifact[k] for k in ("id", "name", "digest", "workflow_run")}
    proof = {"prerequisites.json": (json.dumps(evidence, indent=2) + "\n").encode()}
    with ZipFile(BytesIO(blob)) as z:
        for name in ("summary.json", "fixture.js"):
            path = "keys41/" + name
            check(z.namelist().count(path) == 1, f"Missing or duplicate {path}")
            proof["hits-" + name] = z.read(path)
    verify_prior(proof)
    for name, body in proof.items():
        (folder / name).write_bytes(body)
