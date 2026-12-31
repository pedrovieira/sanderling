"""Verify the clean PR executable against Q, Preview 25 and the original PR 9."""
from hashlib import sha256
from io import BytesIO
import json
import re
import subprocess
import time
from zipfile import ZipFile

import key_order_study as prior
from key_order_study import CASES, HEAD_LOCK, LOCK, PAGES, PROFILE, RELEASE, RELEASE_SHA, REPO, RUST, TEST, WORKFLOW
import review_combined_calls as base
from review_combined_calls import check, parse

BUILDS = {
    "Q": prior.BUILDS["Q"],
    "W": (52958987957, "linux-prconfirmed25", "67f95570e1a89c15f286cd454dc18437bd037431"),
    "H": prior.BUILDS["H"],
}
EXTRA = {
    "Q": ("Six-host candidate", *prior.EXTRA["Q"][1:]),
    "W": ("Clean PR build", "45c4b10be6f8ce4ddcad5684e91c78c9f7a8ad81",
          "a7205d81debfd2a96c7b0b5b8265705b32691c3393979b09f82a7f417dc0348c"),
}
STUDY = base.Study("RQW", (0, 1, 3, 2), "RQW")
PAGE_JOBS = {
    (page if i == 0 else f"{page}-{i+1}"): (page, i+1, STUDY.keys[i:] + STUDY.keys[:i])
    for page in PAGES for i in range(3)
}
BLOCKS = [str(h) for h in range(STUDY.hosts)] + list(PAGE_JOBS)
SOURCE = "Verify the source revision and Linux toolchain"
BUILD = "Build the locked Linux browser using the shared preview compiler record"
INTEGRATION = "Run the PR browser integration tests with the packaged executable"
DIGEST = "Compare the clean PR executable with the six-host scored candidate"


def configure():
    check(set(BUILDS) == set(STUDY.keys) - {"R"}, "Wrong build list")
    for key, (_, revision, digest) in EXTRA.items():
        check(base.REVISIONS.setdefault(key, revision) == revision
              and base.PINNED.setdefault(key, digest) == digest, f"Conflicting pins for {key}")
    check(base.T95.setdefault(4, 3.182446305284263) == 3.182446305284263, "Wrong t critical value")
    STUDY.validate()


ORIGINAL_JOB = 163966891437
RETRY = 52964503132
RETRY_JOB = 163985174201
RETRY_SHA = "b650b905d01b55f3ce600c26985708990a89da58"
RETRY_PATH = ".github/workflows/speedometer-pr-browser-tests.yml"
ARTIFACT = "linux-clean-pr-integration"
REQUIRED = (
    "Verify the original PR executable and its release resources",
    "Install the same graphics libraries as the scored hosts",
    "Compile the unchanged repository integration tests",
    "Run all 15 agent tests and both layout tests on the pinned PR executable",
)
CASES_BY_TEST = {
    "agent": """an_agent_takes_several_steps an_agent_uses_pages branches_calls_and_exception_continuations
        cold_calls_and_numeric_conversions deep_answers_do_not_end_the_browser devtools_layout_reports
        element_upgrades_and_slot_assignment geometry_reads_follow_ancestor_mutations host_strings_keep_their_contents
        hot_callers_follow_target_changes_and_unwind javascript_property_and_call_feedback
        native_calls_follow_receiver_and_realm_changes one_page_is_printed pages_cannot_pass_for_the_browser
        small_loop_calls_follow_changed_targets""".split(),
    "line_clamp": ["line_clamp_counts_the_lines_of_blocks_inside"],
    "root_container": ["a_page_can_be_a_container_as_a_whole"],
}


def verify_clean(row):
    check(row["id"] == BUILDS["W"][0] and row["job_id"] == ORIGINAL_JOB
          and row["conclusion"] == row["job"] == "failure", "Unexpected clean PR job")
    steps = row["steps"]
    check([(n, status) for n, status in steps if status != "success"] ==
          [(INTEGRATION, "failure"), (DIGEST, "skipped")]
          and [n for n, _ in steps if n in (SOURCE, BUILD, TEST, INTEGRATION, DIGEST)]
          == [SOURCE, BUILD, TEST, INTEGRATION, DIGEST], "Unexpected original build or test result")


def verify_prior(proof):
    info = parse(proof["integration.json"])
    check((info["id"], info["head_sha"], info["path"], info["conclusion"]) ==
          (RETRY, RETRY_SHA, RETRY_PATH, "success") and info["job"] == RETRY_JOB
          and info["run_attempt"] > 0 and info["job_result"] == "success"
          and [n for n, _ in info["steps"] if n in REQUIRED] == list(REQUIRED)
          and all(status == "success" for _, status in info["steps"]), "Incomplete browser rerun")
    check(info["original_job"] == ORIGINAL_JOB and sorted(info["missing_egl"]) == CASES_BY_TEST["agent"]
          and info["failed"] == ["15"], "Original failures do not match missing EGL")
    body = proof["integration.zip"]
    check(info["artifact"] == ARTIFACT and info["artifact_id"] > 0
          and info["digest"] == "sha256:" + sha256(body).hexdigest(), "Wrong integration archive")
    with ZipFile(BytesIO(body)) as z:
        check(len(z.namelist()) == len(set(z.namelist())), "Duplicate integration files")
        check(z.read("source.txt").decode().strip() == EXTRA["W"][1]
              and z.read("executable.sha256").decode().split() == [EXTRA["W"][2], "package/sanderling"]
              and z.read("stock.sha256").decode().split() == [RELEASE_SHA, RELEASE]
              and z.read("rust.txt") == proof["rust.txt"], "Rerun build or release drift")
        libraries = {line.split()[0].split(":")[0] for line in z.read("graphics.txt").decode().splitlines()}
        check({"libegl1", "libgl1", "libgl1-mesa-dri"} <= libraries, "Missing Mesa libraries")
        results = parse(z.read("tests.json"))
        check(set(results) == set(CASES_BY_TEST), "Wrong set of integration harnesses")
        for name, expected in CASES_BY_TEST.items():
            log = z.read(name + ".log").decode(errors="replace")
            check(sorted(results[name]) == expected == sorted(re.findall(r"^test (\w+) \.\.\. ok$", log, re.M))
                  and f"test result: ok. {len(expected)} passed; 0 failed; 0 ignored; 0 measured; 0 filtered out;" in log
                  and "libEGL.so.1 is missing" not in log, f"Missing or failed integration case in {name}")


def collect_prior(api, folder):
    """Overlap the independent test job with conformance, then gate all timing jobs."""
    def fetch(path):
        return subprocess.check_output(["gh", "api", f"repos/{REPO}/actions/{path}"])

    original = fetch(f"jobs/{ORIGINAL_JOB}/logs").decode(errors="replace")
    while True:
        run = api(RETRY)
        check((run["id"], run["head_sha"], run["path"]) == (RETRY, RETRY_SHA, RETRY_PATH), "Wrong retry")
        if run["status"] == "completed":
            check(run["conclusion"] == "success", "W integration failed, do not measure")
            break
        print("Waiting for integration", RETRY, run["status"], flush=True)
        time.sleep(30)
    job, = api(f"{RETRY}/attempts/{run['run_attempt']}/jobs?per_page=100")["jobs"]
    artifact, = [a for a in api(f"{RETRY}/artifacts?per_page=100")["artifacts"] if a["name"] == ARTIFACT]
    info = {k: run[k] for k in ("id", "head_sha", "path", "run_attempt", "conclusion")}
    info.update(job=job["id"], job_result=job["conclusion"], original_job=ORIGINAL_JOB,
                missing_egl=re.findall(r"test (\w+) \.\.\. sanderling: libEGL\.so\.1 is missing", original),
                failed=re.findall(r"test result: FAILED\. 0 passed; (\d+) failed;", original),
                steps=[[s["name"], s["conclusion"]] for s in job["steps"]],
                artifact=artifact["name"], artifact_id=artifact["id"], digest=artifact["digest"])
    (folder / "integration.zip").write_bytes(fetch(f"artifacts/{artifact['id']}/zip"))
    (folder / "integration.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf8")


def explanation():
    return (f"The [original W build](https://github.com/{REPO}/actions/runs/{BUILDS['W'][0]}) passed Rust tests. "
            "All 15 agent launches failed because the host lacked libEGL.so.1. CI skipped its final digest "
            f"comparison. The [Mesa rerun](https://github.com/{REPO}/actions/runs/{RETRY}) passed all 15 agent "
            "tests and both layout tests on the exact W executable. W and Q have different hashes and were "
            "measured separately. W vs H includes changes since Preview 22. W vs R compares with Preview 25. ")
