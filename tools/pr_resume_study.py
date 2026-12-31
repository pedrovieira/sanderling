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


BEHAVIOR = 52964785150
BEHAVIOR_JOB = 163986122599
BEHAVIOR_SHA = "d32cfbd2d5b5b8fc3b390ee1ae3f5d20a1840018"
BEHAVIOR_PATH = ".github/workflows/speedometer-pr-confirm.yml"
BEHAVIOR_ARTIFACT = "linux-pr-confirm-behavior"
CHECK = "Check Chrome key semantics, Sanderling JS, geometry and rendered frames"
LATER = "Require the complete W integration rerun with Mesa before measurement"
RETRY_DIGEST = "d3347d2d385811f271a56b706e11b6901e7c13fe37a7d5ea54f360699f0025d8"
MESA = ("libEGL warning: DRI3 error: Could not get DRI3 device\n"
        "libEGL warning: Ensure your X server supports DRI3 to get accelerated rendering\n")
COLLECTOR = ["agent 0 passed of 15", "line_clamp 0 passed of 1", "root_container 0 passed of 1",
             "Traceback (most recent call last):", 'File "<stdin>", line 21, in <module>',
             "AssertionError: ['agent', 'line_clamp', 'root_container']", "##[error]Process completed with exit code 1."]


def rust_passes(data, group):
    """Accept the entire single-thread Rust transcript, including only the exact optional DRI3 pair."""
    expected = CASES_BY_TEST[group]
    count = len(expected)
    text = data.decode("utf8")
    header = f"\nrunning {count} test" + ("s" if count > 1 else "") + "\n"
    entry = r"test (\w+) \.\.\. (?:" + re.escape(MESA) + r")?ok\n"
    footer = (rf"\ntest result: ok\. {count} passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; "
              r"finished in \d+\.\d+s\n\n")
    check(re.fullmatch(re.escape(header) + "(?:" + entry + "){" + str(count) + "}" + footer, text),
          f"Unexpected warning, error, panic or result in {group}")
    check(sorted(re.findall(entry, text)) == expected, f"Missing, duplicate or incorrect {group} tests")


def verify_prior(proof):
    prior = parse(proof["prior.json"])
    check(prior["original_job"] == ORIGINAL_JOB and sorted(prior["missing_egl"]) == CASES_BY_TEST["agent"]
          and prior["failed"] == ["15"], "Wrong original EGL failures")
    for key, run, sha, path, job, name in (
        ("integration", RETRY, RETRY_SHA, RETRY_PATH, RETRY_JOB, ARTIFACT),
        ("behavior", BEHAVIOR, BEHAVIOR_SHA, BEHAVIOR_PATH, BEHAVIOR_JOB, BEHAVIOR_ARTIFACT),
    ):
        row = prior[key]
        check((row["id"], row["head_sha"], row["path"], row["job"], row["artifact"]) == (run, sha, path, job, name)
              and row["conclusion"] == row["job_result"] == "failure" and row["run_attempt"] == 1
              and row["artifact_id"] > 0 and row["digest"] == "sha256:" + sha256(proof[key + ".zip"]).hexdigest(),
              f"Wrong {key} archive or job")
    steps = prior["integration"]["steps"]
    check([n for n, _ in steps if n in REQUIRED] == list(REQUIRED)
          and [(n, s) for n, s in steps if s != "success"] == [(REQUIRED[-1], "failure")]
          and prior["collector"] == COLLECTOR, "Unexpected integration job failure")
    check(prior["integration"]["digest"] == "sha256:" + RETRY_DIGEST, "Wrong raw Rust evidence")
    with ZipFile(BytesIO(proof["integration.zip"])) as z:
        check(len(z.namelist()) == len(set(z.namelist())), "Duplicate integration files")
        check(z.read("source.txt").decode().strip() == EXTRA["W"][1]
              and z.read("executable.sha256").decode().split() == [EXTRA["W"][2], "package/sanderling"]
              and z.read("stock.sha256").decode().split() == [RELEASE_SHA, RELEASE]
              and z.read("rust.txt") == proof["rust.txt"], "Rerun build or release drift")
        libraries = {line.split()[0].split(":")[0] for line in z.read("graphics.txt").decode().splitlines()}
        check({"libegl1", "libgl1", "libgl1-mesa-dri"} <= libraries, "Missing Mesa libraries")
        check(parse(z.read("tests.json")) == {name: [] for name in CASES_BY_TEST}, "Unexpected original counter result")
        for name in CASES_BY_TEST:
            rust_passes(z.read(name + ".log"), name)
    steps = prior["behavior"]["steps"]
    check([s for n, s in steps if n == CHECK] == ["success"]
          and [n for n, s in steps if s == "failure"] == [LATER], "Conformance did not reach the prior gate")
    archived = base.read_zip(BytesIO(proof["behavior.zip"]))
    original = parse(archived["proof/gates.json"])
    gate = parse(proof["gates.json"])
    check(original == dict(gate, run=BEHAVIOR, harness=BEHAVIOR_SHA) and gate["run"] != BEHAVIOR,
          "New executable evidence differs from the checked build")
    old = {n[6:]: b for n, b in archived.items() if n.startswith("proof/") and n != "proof/gates.json"}
    current = {n: b for n, b in proof.items() if n not in ("gates.json", "prior.json", "behavior.zip", "integration.zip")}
    check(old == current, "Conformance manifests or behavior receipt changed")
    job = parse(archived["job.json"])
    check((job["run"], job["harness"], job["block"]) == (BEHAVIOR, BEHAVIOR_SHA, "behavior"),
          "Unexpected original behavior job")
    check(parse(proof["receipt.json"]) == {n: sha256(data).hexdigest() for n, data in archived.items()
                                         if not n.startswith("proof/")}, "Incomplete original behavior receipt")


def collect_prior(api, folder):
    def fetch(path):
        return subprocess.check_output(["gh", "api", f"repos/{REPO}/actions/{path}"])

    original = fetch(f"jobs/{ORIGINAL_JOB}/logs").decode(errors="replace")
    lines = fetch(f"jobs/{RETRY_JOB}/logs").decode(errors="replace").splitlines()
    trace = [line.partition(" ")[2].strip() for line in lines]
    prior = dict(original_job=ORIGINAL_JOB,
                 missing_egl=re.findall(r"test (\w+) \.\.\. sanderling: libEGL\.so\.1 is missing", original),
                 failed=re.findall(r"test result: FAILED\. 0 passed; (\d+) failed;", original),
                 collector=[s for s in trace if s in COLLECTOR or s.startswith(("##[error]", "AssertionError:"))])
    for key, number, name in (("integration", RETRY, ARTIFACT), ("behavior", BEHAVIOR, BEHAVIOR_ARTIFACT)):
        run = api(number)
        while run["status"] != "completed":
            print("Waiting for archived evidence", number, run["status"], flush=True)
            time.sleep(30)
            run = api(number)
        wanted = RETRY_JOB if key == "integration" else BEHAVIOR_JOB
        jobs = api(f"{number}/attempts/{run['run_attempt']}/jobs?per_page=100")["jobs"]
        job, = [j for j in jobs if j["id"] == wanted]
        artifact, = [a for a in api(f"{number}/artifacts?per_page=100")["artifacts"] if a["name"] == name]
        row = {k: run[k] for k in ("id", "head_sha", "path", "run_attempt", "conclusion")}
        row.update(job=job["id"], job_result=job["conclusion"], artifact=name, artifact_id=artifact["id"],
                   digest=artifact["digest"], steps=[[s["name"], s["conclusion"]] for s in job["steps"]])
        prior[key] = row
        (folder / (key + ".zip")).write_bytes(fetch(f"artifacts/{artifact['id']}/zip"))
    (folder / "prior.json").write_text(json.dumps(prior, indent=2) + "\n", encoding="utf8")
    (folder / "receipt.json").write_bytes(base.read_zip(folder / "behavior.zip")["proof/receipt.json"])


def explanation():
    return (f"The [first build](https://github.com/{REPO}/actions/runs/{BUILDS['W'][0]}) passed Rust unit tests. "
            "A missing graphics library prevented browser startup. "
            f"The [Mesa run](https://github.com/{REPO}/actions/runs/{RETRY}) recorded 17 passing browser tests. "
            "The collector missed the pass markers after Mesa warnings and failed. We verified all 17 named "
            "results and the Rust summaries directly from the archived output. "
            f"We also replayed the [23-case checks](https://github.com/{REPO}/actions/runs/{BEHAVIOR}) "
            "and matched their executable hashes to the timing inputs. W and Q have different hashes. "
            "W vs H includes changes since Preview 22. W vs R compares with Preview 25. ")
