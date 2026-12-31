"""Verify the clean PR executable against Q, Preview 25 and the original PR 9."""
import key_order_study as prior
from key_order_study import CASES, HEAD_LOCK, LOCK, PAGES, PROFILE, RELEASE, RELEASE_SHA, REPO, RUST, TEST, WORKFLOW
import review_combined_calls as base
from review_combined_calls import check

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


def verify_clean(row):
    """The sole allowed failure is W's expected mismatch against Q's digest."""
    check(row["id"] == BUILDS["W"][0] and row["job_id"] == 163966891437
          and row["conclusion"] == row["job"] == "failure", "Unexpected clean PR job")
    steps = row["steps"]
    check([name for name, status in steps if status != "success"] == [DIGEST]
          and [status for name, status in steps if name == DIGEST] == ["failure"]
          and [name for name, _ in steps if name in (SOURCE, BUILD, TEST, INTEGRATION, DIGEST)]
          == [SOURCE, BUILD, TEST, INTEGRATION, DIGEST], "Missing build, Rust or browser tests, or unexpected failure")


def explanation():
    return (f"W and Q have separate executable hashes. The [clean PR build]"
            f"(https://github.com/{REPO}/actions/runs/{BUILDS['W'][0]}) passed the Rust and browser integration "
            "tests. Its final digest comparison with Q failed. This study measures both executables directly. "
            "W vs H includes changes since Preview 22. W vs R compares with published Preview 25. ")
