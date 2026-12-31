"""Verify the combined and portable call studies from hosted Linux artifacts.

python tools/review_combined_calls.py HOST0.zip HOST1.zip HOST2.zip HOST3.zip HOST4.zip HOST5.zip PRICING.zip REPORTS.zip NEW_DIR [--behavior BEHAVIOR.zip]
python tools/review_combined_calls.py --portable HOST0.zip HOST1.zip HOST2.zip HOST3.zip HOST4.zip PRICING.zip REPORTS.zip NEW_DIR --behavior BEHAVIOR.zip
"""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import pairwise
import json
import math
from pathlib import Path, PurePosixPath
from random import Random
import re
from statistics import geometric_mean, mean, stdev
from zipfile import ZipFile
import zlib


LABELS = {
    "R": "Published Preview 25", "I": "PR 9 rebased on 25", "F": "Direct traversal",
    "N": "Native calls", "C": "Direct traversal with native calls",
    "H": "PR 9 head on Preview 22",
    "P": "Shared call records on C",
}
REVISIONS = {
    "R": "6889cf77503a0725d4bed18a0093929ae17cbb46",
    "I": "4ccb13ad40c4c2ed16f8ba26089b798c4a0cbdf0",
    "F": "bcb27c15adc7790ab41f73fdeae8f90d94e0e165",
    "N": "a175fb8d6fc2db3ff2912088e9a5ae2f4dbaf7a3",
    "C": "79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d",
    "H": "e1de3a4ff8606faebd056083de5b9434bb12655f",
    "P": "66b876e86339bd0698edd9c191e66dc3234b14f6",
}
PINNED = {
    "R": "2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79",
    "I": "bf6163628a58b7224c827adacc54a3b521080e7b7f38fd86ade361ace2472326",
    "F": "e720c8412f6ebe9915b89c68dcaa8dcdca80706b40e3f6ec49b7aabb2448e455",
    "N": "84bfd67dfa2fca914c55c0cdf4cba5c4880bbaddac4e274f4e56031f47b4512e",
    "C": "86c6370e3e20c74166551c9c5576dd7df602e8fa5b292c922c25c480f0199e39",
    "H": "ccbc17878370b551c882b91a521aa111bdb974bf0bdfded45471c752ba116bf2",
    "P": "b07591667a74d614c6525e0a61624fe6feaa78a0b951e13de1fda7f22c9f1c22",
}
UPSTREAM = "1386415be8fef2f6b6bbdbe1828872471c5d802a"
ACTION_LIST = "b5e56fdac8e979dda3ec8b0516b7fcbcc53cb16ebae79cac80b796ed545477c8"
T95 = {5: 2.77644511, 6: 2.57058184, 20: 2.09302405, 30: 2.04522964}
GATES = {
    52941043179: "speedometer-linux-build.yml",
    52941476341: "speedometer-portable-checks.yml",
    52941932427: "speedometer-portable-probe.yml",
    52942960291: "speedometer-kept-compat.yml",
}


class Study:
    def __init__(self, same_base, offsets, targeted):
        self.same_base = same_base
        self.keys = same_base + "H"
        self.hosts = len(self.keys)
        self.targeted = targeted
        forward = ["".join(self.keys[(k+n) % self.hosts] for n in offsets) for k in range(self.hosts)]
        self.orders = forward + [row[::-1] for row in forward]
        self.pairs = [(a, b) for a in reversed(same_base) for b in same_base[:same_base.index(a)] + "H"]

    def rounds(self, host):
        return host+1, host+1+self.hosts

    def validate(self):
        for k in self.keys:
            check(re.fullmatch("[0-9a-f]{64}", PINNED[k]), f"Pin the {k} executable SHA-256 first")
        check(all(Counter(row) == Counter(self.keys) for row in self.orders), "Invalid build order")
        check(all(Counter(col) == Counter(self.keys*2) for col in zip(*self.orders, strict=True)), "Unbalanced positions")
        neighbors = Counter(pair for row in self.orders for pair in pairwise(row))
        check(neighbors == Counter({(a, b): 2 for a in self.keys for b in self.keys if a != b}), "Unbalanced adjacencies")
        check(all(self.orders[i] == self.orders[i+self.hosts][::-1] for i in range(self.hosts)), "Wrong host pairs")


COMBINED = Study("RIFNC", (0, 1, 5, 2, 4, 3), "FC")
PORTABLE = Study("RICP", (0, 1, 4, 2, 3), "CP")


def check_gates(evidence):
    check([r["id"] for r in evidence] == list(GATES), "Missing portable prerequisites")
    for row in evidence:
        check(row["path"] == ".github/workflows/" + GATES[row["id"]] and row["conclusion"] == "success"
              and row["run_attempt"] > 0 and re.fullmatch("[0-9a-f]{40}", row["head_sha"]), "Failed prerequisite")


def check(ok, why):
    if not ok:
        raise ValueError(why)


def unique(pairs):
    result = {}
    for key, value in pairs:
        check(key not in result, f"Duplicate JSON key {key!r}")
        result[key] = value
    return result


def parse(text):
    return json.loads(text, object_pairs_hook=unique)


def number(t, *, zero=False):
    return type(t) in (int, float) and math.isfinite(t) and (t >= 0 if zero else t > 0)


def same(x, y):
    return number(y) and math.isclose(x, y, rel_tol=1e-10)


def read_zip(path):
    files = {}
    with ZipFile(path) as z:
        for member in z.infolist():
            if member.is_dir():
                continue
            name = member.filename.removeprefix("results/")
            check(name not in files and not re.search(r"[:\\]", name)
                  and not {"", ".", ".."}.intersection(name.split("/")), f"Duplicate or unsafe path {name} in {path}")
            files[name] = z.read(member)
    return files


def lockfile(files, name):
    rows = [line.split() for line in files[name].decode().splitlines()]
    digests = {path: digest for digest, path in rows}
    check(len(rows) == len(digests) and "Cargo.lock" in digests
          and all(re.fullmatch("[0-9a-f]{64}", digest) for digest in digests.values()),
          f"Invalid input manifest in {name}")
    return digests["Cargo.lock"]


def manifest(files, keys):
    hashes = {}
    for k in keys:
        rev = files[f"{k}-revision.txt"].decode().strip()
        check(rev == REVISIONS[k], f"{k} revision mismatch {rev!r}")
        digest = files[f"{k}.sha256"].decode().split()[0]
        check(PINNED[k] == digest, f"Bad {k} digest")
        hashes[k] = digest
    check(len(set(hashes.values())) == len(keys), "Two labels share an executable")
    lines = [line.split() for line in files["executables.txt"].decode().splitlines()]
    check(sorted(lines) == sorted([hashes[k], f"engines/{k}/sanderling"] for k in keys),
          "Execution manifest differs from build manifests")
    check(files["releases.txt"].split()[0].decode() == "caf26c3413da9a7a10f5637a0e47ad2d321b7e9c5ee84053a7aefe9c574f4f7e",
          "Wrong published package")
    return hashes


def session(files, host, r, pos, key, completed, digest, seen):
    root = f"round-{r}-{key}/"
    info, raw = (parse(files[root + f + ".json"]) for f in ("score", "raw"))
    check(info["revision"] == UPSTREAM and info["sha256"] == digest and info["viewport"] == [1280, 900, 1],
          f"{root} wrong benchmark, executable or viewport")
    log = files[root + "browser.log"]
    check(b"panicked at" not in log and b"network error:" not in log, f"{root} browser error")
    screen = files[root + "screen.jpg"]
    check(screen.startswith(b"\xff\xd8") and screen.endswith(b"\xff\xd9"), f"{root} incomplete screen capture")
    check(len(raw) == 10, f"{root} expected ten iterations")
    fingerprint = sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
    check(fingerprint not in seen, f"{root} repeats {seen.get(fingerprint)}")
    seen[fingerprint] = root
    scores, suites = [], {}
    for it, row in enumerate(raw, 1):
        labels = [(s, list(d["tests"])) for s, d in row["tests"].items()]
        check(sha256(json.dumps(labels).encode()).hexdigest() == ACTION_LIST, f"{root} suite/action mismatch {it}")
        totals = []
        for suite, data in row["tests"].items():
            sync = async_ms = total = 0
            for step, action in data["tests"].items():
                t = action["tests"]
                check(set(t) == {"Sync", "Async"} and all(number(x, zero=True) for x in t.values())
                      and same(sum(t.values()), action["total"]), f"{root} {it} {suite} {step} bad duration")
                sync += t["Sync"]
                async_ms += t["Async"]
                total += sum(t.values())
            check(same(total, data["total"]), f"{root} {it} {suite} total")
            totals.append(total)
            suites.setdefault(suite, []).append((total, sync, async_ms))
        gm = geometric_mean(totals)
        check(same(sum(totals), row["total"]) and same(gm, row["geomean"]) and same(1000 / gm, row["score"]),
              f"{root} iteration {it} score")
        scores.append(1000 / gm)
    score = mean(scores)
    check(same(score, info["score"]) and same(score, completed["score"])
          and abs(float(info["display"]) - score) < .055, f"{root} score mismatch")
    common = dict(host=host, round=r, position=pos, key=key)
    row = dict(**common, sha256=digest, score=score, early=mean(scores[:2]), late=mean(scores[2:]),
               **{f"iteration_{i}": x for i, x in enumerate(scores, 1)})
    detail = {}
    for name, durations in suites.items():
        total, sync, async_ms = zip(*durations, strict=True)
        detail[name] = dict(**common, suite=name, geomean_ms=geometric_mean(total), mean_ms=mean(total),
                            sync_ms=mean(sync), async_ms=mean(async_ms))
    return row, detail


def check_host(files, host, hashes, seen, scores, suites, study):
    expected = [(r, pos, k) for r in study.rounds(host) for pos, k in enumerate(study.orders[r-1], 1)]
    order = parse(files["orders.json"])
    check([(row["round"], row["position"], row["label"]) for row in order] == expected,
          f"Host {host} completion order mismatch")
    roots = {f"round-{r}-{k}" for r, _, k in expected}
    actual = {path.split("/")[0] for path in files if path.startswith("round-")}
    check(roots == actual, f"Missing or extra sessions on host {host} {roots ^ actual}")
    for name in ("raw.json", "score.json"):
        check({path for path in files if PurePosixPath(path).name == name} == {p + "/" + name for p in roots},
              f"Unexpected {name} on host {host}")
    check(not any(PurePosixPath(f).name in {"pricing.jsonl", "reports.jsonl"} for f in files),
          "Page samples in score archive")
    for (r, pos, k), completed in zip(expected, order, strict=True):
        check((r, k) not in scores, f"Duplicate score {r} {k}")
        scores[r, k], details = session(files, host, r, pos, k, completed, hashes[k], seen)
        for suite, record in details.items():
            suites.setdefault(suite, {})[r, k] = record


def check_page(files, page, hostname, keys):
    check(not any(f.startswith("round-") or PurePosixPath(f).name in {"score.json", "raw.json", "orders.json"}
                  for f in files), f"Scored session in {page} archive")
    name = page + ".jsonl"
    check({f for f in files if f.endswith(".jsonl")} == {name}, f"Expected only {name} in {page} archive")
    if page == "pricing":
        # Fold the 128 rules over 256 input rows. The digest covers 12 warmup
        # calls and eight timed calls, excluding the first cold call.
        cold = sum(price * qty + rule for rule in range(128) for i in range(256)
                   if (qty := 1 + i % 5) > rule % 4 and (price := i % 87) >= rule)
        check(cold == 1771685, "Pricing fixture drift")
        count, answer, fields = 60, [cold, cold * 20], {"calls", "repeated"}
    else:
        check(page == "reports", "Unknown page job")
        count, answer, fields = 40, [[6000, 1000, 2000, 600]], {"metrics"}
    rows = [parse(line) for line in files[name].decode("utf-8-sig").splitlines()]
    check(len(rows) == len(keys) * count, f"{page} sample count")
    sample = {}
    rng, planned = Random(11), list(keys)
    for i in range(count):
        group = rows[i*len(keys):(i+1)*len(keys)]
        order = [x["build"] for x in group]
        if i % 2 == 0:
            rng.shuffle(planned)
        else:
            planned.reverse()
        check(order == planned, f"{page} round {i} expected {planned}, got {order}")
        for pos, x in enumerate(group, 1):
            k = x["build"]
            check(x["round"] == i and (i, k) not in sample and x["results"] == answer,
                  f"{page} round {i} {k} duplicate, out of order or incorrect JS answer")
            check(set(x["ms"]) == fields and all(number(t) for t in [x["load_ms"], *x["ms"].values()]),
                  f"{page} round {i} {k} invalid timing")
            sample[i, k] = dict(page=page, hostname=hostname, round=i, position=pos, key=k, load_ms=x["load_ms"],
                                **{f: x["ms"].get(f, "") for f in ("calls", "repeated", "metrics")})
    return sample


def check_behavior(files, hashes, study):
    """Inspect the separate behavior job if supplied. Never execute JS or launch a browser."""
    check(not any(f.startswith("round-") or PurePosixPath(f).name in {
          "score.json", "raw.json", "orders.json", "pricing.jsonl", "reports.jsonl"
          } for f in files), "Unexpected scoring or page data in the behavior archive")

    def identical(template, keys=study.same_base):
        copies = {files[template.format(k)] for k in keys}
        check(len(copies) == 1 and b"" not in copies, f"Different or empty {template}")
        return copies.pop()

    check(all(b"panicked at" not in v for f, v in files.items() if f.endswith(".log")), "Behavior job panic")
    check(len(parse(identical("{}-geometry.json"))["rows"]) == 59, "Missing geometry mutations")
    check(len(parse(identical("{}-fragment.json"))[1]) >= 30, "Missing fragment geometry")
    check(identical("{}-fragment.jpg").startswith(b"\xff\xd8"), "Bad fragment JPEG")
    mixed = set()
    for i, count in enumerate((104, 160, 244)):
        frame = parse(identical(f"mixed/{{}}/{i}.json"))
        check(len(frame) == count and all(r[1:5] == [19+j%20*40, 19+j//20*40, 34, 34] and r[5] is True
                                          for j, r in enumerate(frame)), "Bad mixed-image geometry")
        mixed.add(identical(f"mixed/{{}}/{i}.jpg"))
    check(len(mixed) == 3, "Repeated mixed-image captures")
    if study is PORTABLE:
        # The head runs on Preview 22. Require complete independent captures and
        # avoid claiming that cross-version pixels should match Preview 25.
        check(len(parse(files["H-geometry.json"])["rows"]) == 59 and len(parse(files["H-fragment.json"])[1]) >= 30
              and files["H-fragment.jpg"].startswith(b"\xff\xd8"), "Missing PR head geometry")
        for i, count in enumerate((104, 160, 244)):
            check(len(parse(files[f"mixed/H/{i}.json"])) == count, "Missing PR head image geometry")
        check(len({files[f"mixed/H/{i}.jpg"] for i in range(3)}) == 3, "Repeated PR head images")
        expected = []
        for i in range(6):
            n = 51 + 6*i
            expected.append([f"portable {i}", *[32768*n]*3, 131071, 16384*n, "portable calls ok", "realms ok", 8192*n])
        for k in study.same_base:
            log = files[f"{k}-portable37-clean.log"]
            page_log = files[f"{k}-portable37-clean.page.log"]
            evidence = parse(files[f"{k}-portable37-clean.json"])
            check(evidence == dict(binary_sha256=hashes[k], log_sha256=sha256(log).hexdigest(),
                                   page_sha256=sha256(page_log).hexdigest(), visits=expected)
                  and b"PORTABLE37 " not in log + page_log, f"Invalid portable call checks for {k}")
    subset = study.targeted
    check(parse(files["targeted/builds.json"]) == {k: hashes[k] for k in subset}, "Wrong targeted executables")
    ids = "root panel relative leaf inline atomic turned item sticky scroll last bottom modal popup".split()
    rgb, jpeg = set(), set()
    for stage in range(3):
        stem = f"targeted/{{}}/{stage}."
        data = parse(identical(stem + "json", subset))
        check(data["stage"] == stage and data["open"] == (stage == 1), "Bad dialog state")
        check([r[0] for r in data["rows"]] == ids and len(data["singles"]) == 16
              and len({r[1] for r in data["singles"]}) > 1, "Missing or invariant rectangles")
        rows = {r[0]: r for r in data["rows"]}
        for name, first, again, neighbor, rects, offset, client, scroll, parent in data["rows"]:
            check(first == again and all(len(r) == 6 and all(map(math.isfinite, r)) for r in [first, neighbor, *rects])
                  and all(len(r) == 4 and all(map(math.isfinite, r)) for r in (offset, client, scroll)),
                  f"Bad {name} geometry at stage {stage}")
        check(len(rows["inline"][4]) > 1 and all(rows[k][1][2] > 0 for k in ("root", "leaf", "last", "bottom"))
              and bool(rows["popup"][4]) == (stage == 1) and (not stage or min(rows["scroll"][7][:2]) > 0),
              f"Missing targeted layout case at stage {stage}")
        jpeg.add(identical(stem + "jpg", subset))
        pixels = zlib.decompress(identical(stem + "rgb.zlib", subset))
        check(len(pixels) == 1280 * 900 * 3, "Incomplete targeted RGB frame")
        rgb.add(sha256(pixels).digest())
    check(len(rgb) == len(jpeg) == 3, "Repeated targeted captures")


def effect(records, field, a, b, *, pages=False):
    # Score rounds in the second half reverse the first half on each host.
    # Navigation times use consecutive reverse pairs.
    rounds = sorted({r for r, _ in records})
    ratios = [(records[i, a][field], records[i, b][field]) for i in rounds]
    if any(min(x, y) == 0 for x, y in ratios):
        return dict(change_pct="", low_pct="", high_pct="", wins="", blocks="", block_pct="")
    logs = [math.log(x/y) for x, y in ratios]
    mid = len(logs) // 2
    pairs = zip(logs[::2], logs[1::2], strict=True) if pages else zip(logs[:mid], logs[mid:], strict=True)
    blocks = list(map(mean, pairs))
    n = len(blocks)
    center = mean(blocks)
    margin = T95[n] * stdev(blocks) / math.sqrt(n)
    change, low, high = [math.expm1(x)*100 for x in (center, center-margin, center+margin)]
    sign = 1 if field in ("score", "early", "late") else -1
    return dict(change_pct=change, low_pct=low, high_pct=high, wins=sum(sign*v > 0 for v in logs),
                blocks=n, block_pct=json.dumps([math.expm1(x)*100 for x in blocks]))


def comparisons(scores, suites, pages, study):
    for a, b in study.pairs:
        for field in ("score", "early", "late"):
            yield dict(candidate=a, reference=b, group="Speedometer", field=field, **effect(scores, field, a, b))
        for page, records in pages.items():
            fields = ("load_ms", "calls", "repeated") if page == "pricing" else ("load_ms", "metrics")
            for field in fields:
                yield dict(candidate=a, reference=b, group=page, field=field, **effect(records, field, a, b, pages=True))
        for name, records in suites.items():
            for field in ("geomean_ms", "sync_ms", "async_ms"):
                yield dict(candidate=a, reference=b, group=name, field=field, **effect(records, field, a, b))


def report(scores, effects, suites, archives, study):
    values = {(v["candidate"], v["reference"], v["group"], v["field"]): v for v in effects}

    def pct(v):
        return f"{v:+.2f}%" if v != "" else "n/a"

    portable = study is PORTABLE
    count = "five" if portable else "six"
    title = "shared call records" if portable else "native calls and direct traversal"
    lines = [f"# Linux Speedometer 3.1 with {title}", "",
             f"Verified {len(scores)} sessions, {len(scores)*580:,} timed actions and {study.hosts*100} separate navigation answers. "
             f"Each of {count} scoring jobs ran a {count}-build order and its reverse. Pricing and reports each ran "
             "in a separate hosted VM job.", "",
             " · ".join(f"{k} = {LABELS[k]}" for k in study.keys), "",
             "H is the original PR 9 head on Preview 22. Comparisons against H include upstream version "
             "differences. I carries the inlining changes on Preview 25 for comparisons on that base.", "",
             "| Host | Round | Order | " + " | ".join(study.keys) + " |", "| --- | ---: | --- |" + " ---: |" * study.hosts]
    for h in range(study.hosts):
        for r in study.rounds(h):
            lines.append(f"| {h} | {r} | {study.orders[r-1]} | " + " | ".join(f"{scores[r,k]['score']:.5f}" for k in study.keys) + " |")
    lines += ["", "## Paired score changes", "",
              "Higher is faster. Each host contributes the mean of its two within-round log ratios. "
              f"The approximate 95% intervals use {count} host means and {'four' if portable else 'five'} degrees of freedom. "
              "Early covers iterations 1–2 and late covers 3–10.", "",
              "| Pair | Change | 95% interval | Wins | Early | Late |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for a, b in study.pairs:
        full, early, late = [values[a, b, "Speedometer", metric] for metric in ("score", "early", "late")]
        lines.append(f"| {a} vs {b} | {pct(full['change_pct'])} | {pct(full['low_pct'])} to {pct(full['high_pct'])} | "
                     f"{full['wins']}/{len(study.orders)} | {pct(early['change_pct'])} | {pct(late['change_pct'])} |")
    lines += ["", "## Navigation times", "",
              "Lower is faster. These geometric mean changes pair builds in each round. Page intervals in effects.csv "
              "use 30 reversed pairs from the pricing VM and 20 reversed pairs from the reports VM. "
              "Each page measures variation within its own job.", "",
              "| Pair | Pricing load | Cold call | Warm calls | Report load | Aggregation |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for a, b in study.pairs:
        parts = [pct(values[a, b, p, f]["change_pct"]) for p, f in (
            ("pricing", "load_ms"), ("pricing", "calls"), ("pricing", "repeated"),
            ("reports", "load_ms"), ("reports", "metrics"))]
        lines.append(f"| {a} vs {b} | " + " | ".join(parts) + " |")
    candidate, refs = ("P", "C") if portable else ("C", "FN")
    title = "Suite changes against the parent" if portable else "Suite changes against each component"
    lines += ["", "## " + title, "",
              f"These exploratory rows show the lowest and highest changes in suite time for {candidate} against {' and '.join(refs)}. "
              "Suite totals use geometric means over ten iterations. Sync and Async each use the mean of "
              "per-iteration phase sums. All changes use paired ratios. Zero phase means give n/a. "
              "Intervals in effects.csv have no adjustment for multiple comparisons.", "",
              "| Pair | Suite | Total | Sync | Async |", "| --- | --- | ---: | ---: | ---: |"]
    for b in refs:
        ranked = sorted(suites, key=lambda s: values[candidate, b, s, "geomean_ms"]["change_pct"])
        for s in (ranked[0], ranked[-1]):
            parts = [pct(values[candidate, b, s, k]["change_pct"]) for k in ("geomean_ms", "sync_ms", "async_ms")]
            lines.append(f"| {candidate} vs {b} | {s} | " + " | ".join(parts) + " |")
    lines += ["", f"All {count} source revisions and executable hashes are pinned. Each job's manifests and every "
              "scored session were checked against those values. The original PR head has a separate input "
              "manifest and lockfile. See builds.csv and archives.csv for provenance.",
              "", "Job identity comes from the hosted workflow. GitHub can reuse hostnames across jobs."]
    repeated = sorted({r["hostname"] for r in archives if r["repeated_hostname"]})
    if repeated:
        lines.append("Repeated hostnames include " + ", ".join(repeated) + ". See archives.csv for the affected jobs.")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portable", action="store_true", help="Review the five-build shared-call study")
    parser.add_argument("archives", type=Path, nargs="+", metavar="HOST_ZIP")
    parser.add_argument("pricing", type=Path, metavar="PRICING_ZIP")
    parser.add_argument("reports", type=Path, metavar="REPORTS_ZIP")
    parser.add_argument("output", type=Path, metavar="NEW_DIRECTORY")
    parser.add_argument("--behavior", type=Path, metavar="BEHAVIOR_ZIP", help="Also compare saved geometry and frames.")
    args = parser.parse_args()
    study = PORTABLE if args.portable else COMBINED
    study.validate()
    check(len(args.archives) == study.hosts, f"Expected {study.hosts} scoring archives")
    check(not args.portable or args.behavior, "Include the portable behavior archive")
    check(not args.output.exists(), "Output directory must be new")
    scores, suites, seen, archives, pages = {}, {}, {}, [], {}
    jobs = dict(enumerate(args.archives))
    jobs.update(pricing=args.pricing, reports=args.reports)
    if args.behavior:
        jobs["behavior"] = args.behavior
    for host, path in jobs.items():
        files = read_zip(path)
        keys = study.keys
        if args.portable:
            check_gates(parse(files["gates.json"]))
            if host == 0:
                gates = files["gates.json"]
            check(files["gates.json"] == gates, "Prerequisites differ across jobs")
        elif host == "behavior" and "H.sha256" not in files:
            keys = study.same_base
        hashes = manifest(files, keys)
        current_lock = lockfile(files, "inputs.sha256")
        head_lock = lockfile(files, "H-inputs.sha256") if "H" in keys or "H-inputs.sha256" in files else ""
        check(files["rust.txt"].strip(), f"Missing Rust version in {path}")
        if host == 0:
            reference = hashes
            common = {name: files[name] for name in ("rust.txt", "inputs.sha256", "H-inputs.sha256",
                      "releases.txt", *[f"{k}.sha256" for k in study.keys])}
        check(hashes == {k: reference[k] for k in keys}, f"Different executables in {path}")
        names = ["rust.txt", "inputs.sha256", "releases.txt", *[f"{k}.sha256" for k in keys]]
        if head_lock:
            names.append("H-inputs.sha256")
        check(all(files[k] == common[k] for k in names), f"Different package, profile or toolchain in {path}")
        cpu = next((s.split(":", 1)[1].strip() for s in files["cpu.txt"].decode().splitlines() if s.startswith("Model name:")), "")
        hostname = files["hostname.txt"].decode().strip()
        image = files["image.txt"].decode().strip()
        check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", hostname) and cpu and image and files["graphics.txt"].strip(),
              f"Missing or invalid host evidence in {path}")
        archives.append(dict(host=host, hostname=hostname, archive=path.name, sha256=sha256(path.read_bytes()).hexdigest(),
                             cpu=cpu, image=image, lock_sha256=current_lock, head_lock_sha256=head_lock,
                             rust_sha256=sha256(files["rust.txt"]).hexdigest(), cpu_sha256=sha256(files["cpu.txt"]).hexdigest(),
                             graphics_sha256=sha256(files["graphics.txt"]).hexdigest()))
        if isinstance(host, int):
            check_host(files, host, hashes, seen, scores, suites, study)
        elif host in ("pricing", "reports"):
            pages[host] = check_page(files, host, hostname, study.keys)
        else:
            check_behavior(files, reference, study)
    check(len({row["sha256"] for row in archives}) == len(archives), "Repeated job archive")
    counts = Counter(row["hostname"].casefold() for row in archives)
    for row in archives:
        row["repeated_hostname"] = counts[row["hostname"].casefold()] > 1
    size = len(study.orders)*len(study.keys)
    check(len(scores) == size and len(suites) == 20 and all(len(v) == size for v in suites.values()), "Missing sessions")
    effects = list(comparisons(scores, suites, pages, study))
    text = report(scores, effects, suites, archives, study)
    if args.portable:
        text += ("\nP vs C measures the change from adding guarded records to shared code. "
                 "R, I, C and P matched on six cross-navigation JS checks per build, fragment captures, "
                 "59 geometry records and 508 mixed-image targets. C and P matched on all three targeted RGB frames. "
                 "H ran its own JS and rendering checks on Preview 22.\n")
        text += "\nRecorded successful prerequisites include " + ", ".join(
            f"[{path}](https://github.com/sanderlingbrowser/sanderling/actions/runs/{run})"
            for run, path in GATES.items()) + ".\n"
    elif args.behavior:
        text += ("\nR, I, F, N and C matched on fragment captures, 59 geometry records and 508 mixed-image hit targets. "
                 "F and C also matched on three targeted geometry states and full RGB frames. "
                 "The browser job checks the other JS fixture answers inline and prints them to its log.\n")
    else:
        text += "\nThe behavior artifact was omitted. Geometry and pixel equality remain unverified.\n"
    if not args.portable:
        text += ("\nH has a separate CI job for its JavaScript and legacy rendering checks. "
                 "This report does not verify that job's result or claim cross-version pixel equality.\n")
    args.output.mkdir(parents=True)
    builds = [dict(key=k, label=LABELS[k], revision=REVISIONS[k], sha256=reference[k]) for k in study.keys]
    for name, rows in (("archives", archives), ("builds", builds), ("sessions", list(scores.values())),
                       ("suites", [v for group in suites.values() for v in group.values()]),
                       ("pages", [v for group in pages.values() for v in group.values()]), ("effects", effects)):
        with (args.output / f"{name}.csv").open("x", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    (args.output / "report.md").write_text(text, encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()
