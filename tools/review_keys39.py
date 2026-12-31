"""Replay three hosted Object.keys censuses without extracting archives.

Place next to trace_keys39.py from 53451fe. Run with Python 3.11 or newer.
python3 tools/review_keys39.py keys39-R.zip keys39-C.zip keys39-Q.zip --markdown docs/keys39.md
"""
import argparse
from bisect import bisect_right
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, Path as ZipPath

import trace_keys39 as recorder


OLD = "3ee7febb7a30a9609ad1f3472d041b9d4d267e7e19e55148c25e6aafbe38dcb3"
NEW = "13d04a9915e0ed2b2ba595488452407d1757b71fe14fd180a8d790ae193272c2"
SPEEDOMETER = "1386415be8fef2f6b6bbdbe1828872471c5d802a"
HARNESS = "2dbd9ad3de142a253906da31cf775ceb6b83a381"
UPDATED = "53451fe6e2847ba94e8ef6e2ba9bc38bf92294a2"
INPUTS = {
    "inputs.sha256": "89ab8261c714416735ead68042eb0cd35ef38f91c7e5ab401f0ef17098833c47",
    "rust.txt": "207dcb69f7a69702b89e101b09e48662187e98692b9515cd77ed355fbc81cdef",
    "releases.txt": "7ebd2012eab24d17ab3abbd558c0fc315964611a3383de18cd80b5410b65ebd7",
    "graphics.txt": "db9d3452bd48cd57b594918a03b93d2e94401d3ab9b69de8a2e33f0d55549a50",
}
BINARIES = {
    "R": "118987e0db032128a1e136aa6cf7fc8fe72b035b5c0c5f73dfd34c807277b38c",
    "C": "bdaceba9d009fbaef79cb90df74b37cc50a9c42f916447e453ad2cef46531e58",
    "Q": "99ea624752764d15cc0d8929fbd2993bfa3390e76c13ed54f13a56970858bd44",
}
TRACES = {
    "R": "c63a856f2c099d304f9b485a3ac750612ec79aca99455a3ad9ec5f3bf81b814a",
    "C": "ee8dced9f2747ce1dd24f5c806029e4a4ca3e58d2d59b154386b171f5a32ea21",
    "Q": "0251d17c7585bab5d0bb83eca745e39f3d74bfecd53ec3eac21d4cb9490e1d87",
}
REPORT = "f1020c58a62618bd8376b1fd2d49837d79e8695e112fbe429f18302e550e0edb"
LABELS = "93f547db1efd8fd4c27238557db51d85fd6c385b8ebafb19c6b9b9baa846d6c9"


def require(ok, name):
    if not ok:
        raise ValueError(name)


def digest(data):
    return sha256(data).hexdigest()


def validate(z, key):
    prefix = "keys39-" + key + "/"
    files = {prefix + name for name in ("windows.json", "summary.json")}
    files.update(prefix + w + "." + stream + ".log" for w in ("observable", "reports", "speedometer")
                 for stream in ("page", "browser"))
    files.update(("instrumentation.patch", "trace_keys39.py"))
    entries = z.namelist()
    require(len(entries) == len(set(entries)) and z.testzip() is None, "Invalid ZIP")
    require(digest(z.read("trace.sha256")) == TRACES[key], "Wrong trace manifest")
    for line in z.read("trace.sha256").decode().splitlines():
        expected, name = line.split()
        require(name in files and digest(z.read(name)) == expected, name)
        files.remove(name)
    require(not files, "Incomplete trace manifest")
    expected = dict(INPUTS)
    expected["trace_keys39.py"] = NEW if key == "Q" else OLD
    expected["harness.sha256"] = ("b6c77ba3fc5f925482da3d1c5ccf339a8308a49e578ef48d15004f3209f33884"
                                 if key == "Q" else "bfa4c564ceb1add8da0d959cdacd9f471796897466be8c8bedeb74ded43cf980")
    expected["instrumentation.patch"] = ("40037f0343d9890bb77ca74d844b2f3a7d33c8059d5237acae7aea0eea43880e"
                                          if key == "R" else "73105ca7d4b20a7ba30a481ac282335a74ae3f872716c8dcbb412f1a4441438c")
    for name, sha in expected.items():
        require(digest(z.read(name)) == sha, name)
    for name, revision in (("harness", UPDATED if key == "Q" else HARNESS), ("benchmark", SPEEDOMETER),
                           ("revision", recorder.BASE[key])):
        require(z.read(name + ".txt").decode().strip() == revision, name)
    root = ZipPath(z) / prefix
    data = json.loads((root / "summary.json").read_bytes())
    require(data["label"] == key and data["source"] == recorder.BASE[key]
            and data["diagnostic_sha256"] == expected["trace_keys39.py"], "Wrong source or label")
    binary, path = z.read("executables.txt").decode().split()
    require(binary == data["executable_sha256"] == BINARIES[key] and path == f"engines/{key}/sanderling",
            "Instrumented executable manifest")
    return root, data["workloads"]


def inside(page, root):
    """Independently classify batches against all intersecting sync or async intervals."""
    data = json.loads((root / "windows.json").read_bytes())
    marks = sorted(data["windows"])
    labels = sorted({tuple(w[2:5]) for w in marks})
    require(digest(json.dumps(labels, separators=(",", ":")).encode()) == LABELS, "Changed action labels")
    drift = data["clock_drift_us"]
    require(type(drift) is int and 0 <= drift < 10000, "Bad clock drift")
    guard = 1000 + drift
    starts = [m[0] for m in marks]
    # Every earlier interval must have ended by the time its prefix maximum ends.
    ends = []
    for _, hi, *_ in marks:
        ends.append(max(hi, ends[-1] if ends else 0))
    counts = Counter()
    for row in page.splitlines():
        _, _, _, _, _, lo, hi, payload = row.split(b" ", 7)
        lo, hi = int(lo) - guard, int(hi) + guard
        j = bisect_right(starts, hi)
        k = j
        hits = []
        while k and ends[k-1] >= lo:
            k -= 1
            if marks[k][1] >= lo:
                hits.append(marks[k])
        if not hits:
            group = "outside_actions"
        elif len(hits) == 1 and hits[0][0] <= lo <= hi <= hits[0][1]:
            group = "inside_action"
        else:
            group = "boundary_or_gap"
        for idx, n, length in json.loads(payload):
            require(idx != 102, "Unexpected Speedometer exception")
            counts[group] += n
            if group != "inside_action":
                continue
            counts["elements"] += length
            if idx >= 98:
                counts["regular"] += n
            elif idx % 2 == 0:
                counts["new"] += n
            else:
                counts["hit"] += n
                counts["hit_elements"] += length
                dispatch, use = divmod(idx // 2, 7)
                if dispatch < 3 and use in (0, 2):
                    counts["direct" if use == 0 else "move"] += n
                if dispatch == 2 and use == 4:
                    counts["jit_other"] += n
                if hits[0][2] in ("TodoMVC-React-Redux", "TodoMVC-React-Complex-DOM"):
                    counts["react"] += n
    return counts


def read(path, key):
    with ZipFile(path) as z:
        root, cases = validate(z, key)
        result = {}
        for name in ("observable", "reports", "speedometer"):
            saved = cases[name]
            browser, page = [(root / f"{name}.{stream}.log").read_bytes() for stream in ("browser", "page")]
            require(not browser and page and saved["browser_batches"] == 0
                    and saved["page_batches"] == len(page.splitlines()), "Unexpected log channels")
            locate = recorder.partition(root) if name == "speedometer" else None
            replay = recorder.review(browser, page, locate)
            require(replay == saved["counts"], f"{name} summary mismatch")
            if name == "observable":
                require(saved["answers"] == [True] and saved["document_sha256"] == digest(recorder.OBSERVABLE)
                        and replay["exceptions"] == 2, "Observability checks")
            elif name == "reports":
                require(saved["answers"] == [[6000, 1000, 2000, 600]] and saved["document_sha256"] == REPORT
                        and saved["expected_report_arrays"] == 12000 and saved["expected_report_elements"] == 101945
                        and saved["exact_report_totals"] and replay["missing_calls_at_most"] == replay["exceptions"] == 0
                        and (replay["result_arrays"], replay["elements"]) == (12000, 101945), "Report invariant")
                report = Counter(arrays=replay["result_arrays"], elements=replay["elements"])
                for r in replay["breakdown"]:
                    category = "regular" if r["dispatch"] == "regular" else r["cache"]
                    report[category] += r["calls"]
                    report[category + "_elements"] += r["elements"]
                    if category == "hit" and r["use"] == "direct_overwrite":
                        report["direct"] += r["calls"]
                require(report["regular"] + report["new"] + report["hit"] == report["arrays"], "Report bins")
                # The first two batches end after calls 1 and 32. All private
                # name lists in these recordings were built by that point.
                first = [line.split(b" ", 7) for line in page.splitlines()[:2]]
                require([int(row[3]) for row in first] == [1, 32] and replay["observed_threads"] == 1
                        and sum(n for row in first for idx, n, _ in json.loads(row[-1])
                                if idx < 98 and idx % 2 == 0) == report["new"], "Unexpected cache refill")
                result["reports"] = report
            else:
                require(saved["revision"] == SPEEDOMETER and saved["iterations"] == 10 and saved["actions"] == 580
                        and digest((root/"windows.json").read_bytes()) == saved["windows_sha256"], "Action manifest")
                counts = inside(page, root)
                parts = replay["partitions"]
                for group in ("inside_action", "boundary_or_gap", "outside_actions"):
                    require(counts[group] == parts[group]["arrays"], group)
                timed = parts["inside_action"]
                require(counts["elements"] == timed["elements"] and counts["direct"] == timed["direct_cache_hits"]
                        and counts["move"] == timed["move_cache_hits"]
                        and counts["hit"] + counts["new"] + counts["regular"] == counts["inside_action"],
                        "Independent timing partition")
                counts.update(total=replay["result_arrays"], missing=replay["missing_calls_at_most"])
                result["speedometer"] = counts
        return result


def table(data, scope, rows):
    lines = ["| Count | R | C | Q |", "| --- | ---: | ---: | ---: |"]
    for title, metric in rows:
        values = [f"{data[key][scope][metric]:,}" for key in "RCQ"]
        lines.append("| " + " | ".join([title, *values]) + " |")
    return "\n".join(lines)


def markdown(data):
    reports = table(data, "reports", (
        ("Fresh JavaScript result arrays", "arrays"),
        ("Elements in those arrays", "elements"),
        ("Quick calls reusing cached names", "hit"),
        ("Quick calls building a name list", "new"),
        ("Regular builtin calls", "regular"),
        ("Elements in results from cache hits", "hit_elements"),
    ))
    speed = table(data, "speedometer", (
        ("Full process arrays observed", "total"),
        ("Outside actions", "outside_actions"),
        ("Unresolved at boundaries or across gaps", "boundary_or_gap"),
        ("Inside an action", "inside_action"),
        ("Cached names inside actions", "hit"),
        ("New name lists inside actions", "new"),
        ("Regular calls inside actions", "regular"),
        ("Cached, immediate length overwrite", "direct"),
        ("Cached, move before length overwrite", "move"),
        ("Cached, compiled quick call with another use", "jit_other"),
    ))
    c, q = (data[key]["reports"] for key in "CQ")
    require(data["R"]["reports"] == c, "R and C report paths differ")
    cspeed, qspeed = (data[key]["speedometer"] for key in "CQ")
    return f"""# Object.keys cache reuse

[R and C](https://github.com/sanderlingbrowser/sanderling/actions/runs/52947000770) are instrumented builds of Preview 25 and the combined change. [Q](https://github.com/sanderlingbrowser/sanderling/actions/runs/52950667492) adds [one change to C](https://github.com/sanderlingbrowser/sanderling/commit/{recorder.BASE["Q"]}). It checks whether a digit-leading name is an array index before sending enumeration to the sorting path. Version strings such as `0.1.0-preview.7` stay in insertion order.

## Report aggregation

Q recorded **{q["hit"] - c["hit"]:,} additional cache hits** over C and {c["regular"] - q["regular"]:,} fewer regular calls. All three runs returned `[6000, 1000, 2000, 600]` and allocated the same number of JavaScript result arrays. The cache keeps a private name list. Each successful `Object.keys` still returns a fresh copy.

{reports}

The fixture enumerates a report and a version map on every pass. Both controls recorded {c["regular_elements"]:,} elements on the regular path, exactly the total expected for the nonempty map. Q built {q["new"] - c["new"]} additional private lists, all within the first 32 calls. That fits the map growing to ten keys. The trace contains no key strings or shape identifiers.

## Speedometer 3.1

{speed}

Inside actions, {cspeed["hit"]/cspeed["inside_action"]:.2%} of result arrays on C and {qspeed["hit"]/qspeed["inside_action"]:.2%} on Q used cached names. TodoMVC React Redux and React Complex DOM accounted for {qspeed["react"]/qspeed["hit"]:.1%} of those hits on Q. The last three rows describe selected bytecode uses inside actions. An intervening move can leave another reference to the array.

Each run covered 580 actions in 10 iterations. The reviewer assigns an entire page batch to an action only when its timestamps fit one of the 1,160 sync or async marks with a margin of 1 ms plus measured clock drift. The unresolved share varies by run. Up to {max(d["speedometer"]["missing"] for d in data.values())} trailing calls per run may be absent. These allocation counts cannot establish a speed change.

## Offline replay

From the repository root run `python3 tools/review_keys39.py keys39-R.zip keys39-C.zip keys39-Q.zip` with the three downloaded artifacts. The reviewer checks the recorded executable hashes, inputs, trace hashes, fixture answers and saved summaries, then independently assigns batches to action intervals.
"""


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archives", nargs=3, type=Path, metavar="ZIP", help="R, C and Q in order")
    cli.add_argument("--markdown", type=Path, help="Write a new Markdown file instead of stdout")
    args = cli.parse_args()
    require(digest(Path(recorder.__file__).read_bytes()) == NEW, "Use the pinned Q recorder from " + UPDATED)
    data = {key: read(path, key) for key, path in zip("RCQ", args.archives, strict=True)}
    evidence = markdown(data)
    if args.markdown is None:
        print(evidence, end="")
    else:
        with args.markdown.open("x", encoding="utf8", newline="\n") as f:
            f.write(evidence)


if __name__ == "__main__":
    main()
