"""Review the six-build Linux Speedometer 3.1 rotation, entirely from saved artifacts.

python tools/review_linux_calls_layout.py HOST0.zip HOST1.zip HOST2.zip PAGES.zip NEW_DIRECTORY [--behavior BEHAVIOR.zip]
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


KEYS = "RIJFNT"
LABELS = dict(zip(KEYS, ("Published Preview 25", "PR 9 on 25", "Scheduling", "Direct traversal",
                         "Native calls", "Targeted layout"), strict=True))
REVISIONS = {
    "R": "6889cf77503a0725d4bed18a0093929ae17cbb46",
    "I": "4ccb13ad40c4c2ed16f8ba26089b798c4a0cbdf0",
    "J": "1eb38e59ca34a7b86825eaf6f80773492eac2180",
    "F": "bcb27c15adc7790ab41f73fdeae8f90d94e0e165",
    "N": "a175fb8d6fc2db3ff2912088e9a5ae2f4dbaf7a3",
    "T": "56a8d92d208dbbcf9ed1c0841ce2bd0ffeb63e57",
}
PINNED = {
    "R": "2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79",
    "I": "bf6163628a58b7224c827adacc54a3b521080e7b7f38fd86ade361ace2472326",
    "J": "127f18ca57c7c64d22a6b8e5bfa1492462fd96fde6e67f22fabd758589e7a62b",
    "F": "e720c8412f6ebe9915b89c68dcaa8dcdca80706b40e3f6ec49b7aabb2448e455",
    "N": "84bfd67dfa2fca914c55c0cdf4cba5c4880bbaddac4e274f4e56031f47b4512e",
    "T": "2c7f754bbcbc77fda7d52fa67a6f1da6634517692826a51dbdb1750defab71c8",
}
UPSTREAM = "1386415be8fef2f6b6bbdbe1828872471c5d802a"
ACTION_LIST = "b5e56fdac8e979dda3ec8b0516b7fcbcc53cb16ebae79cac80b796ed545477c8"
ORDERS = ["".join(KEYS[(i + offset) % 6] for offset in (0, 1, 5, 2, 4, 3)) for i in range(6)]
PAIRS = [(a, b) for a in "NT" for b in "RIJF"]
T95 = {3: 4.30265273, 18: 2.10981558, 30: 2.04522964}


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


def manifest(files):
    hashes = {}
    for k in KEYS:
        rev = files[f"{k}-revision.txt"].decode().strip()
        check(rev == REVISIONS[k], f"{k} revision mismatch {rev!r}")
        digest = files[f"{k}.sha256"].decode().split()[0]
        check(PINNED[k] == digest, f"Bad {k} digest")
        hashes[k] = digest
    check(len(set(hashes.values())) == 6, "Two labels share an executable")
    lines = [line.split() for line in files["executables.txt"].decode().splitlines()]
    actual = {PurePosixPath(path).parent.name: digest for digest, path in lines}
    check(len(lines) == 6 and actual == hashes, "Execution manifest differs from build manifests")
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


def check_host(files, host, hashes, seen, scores, suites):
    expected = [(r, pos, k) for r in (host+1, host+4) for pos, k in enumerate(ORDERS[r-1], 1)]
    order = parse(files["orders.json"])
    check([(row["round"], row["position"], row["label"]) for row in order] == expected,
          f"Host {host} completion order mismatch")
    roots = {f"round-{r}-{k}" for r, _, k in expected}
    actual = {path.split("/")[0] for path in files if path.startswith("round-")}
    check(roots == actual, f"Missing or extra sessions on host {host} {roots ^ actual}")
    for name in ("raw.json", "score.json"):
        check({path for path in files if PurePosixPath(path).name == name} == {p + "/" + name for p in roots},
              f"Unexpected {name} on host {host}")
    check(not ({"pricing.jsonl", "reports.jsonl"} & files.keys()), "Page samples in score archive")
    for (r, pos, k), completed in zip(expected, order, strict=True):
        check((r, k) not in scores, f"Duplicate score {r} {k}")
        scores[r, k], details = session(files, host, r, pos, k, completed, hashes[k], seen)
        for suite, record in details.items():
            suites.setdefault(suite, {})[r, k] = record


def check_pages(files):
    check(not any(f.startswith("round-") or PurePosixPath(f).name in {"score.json", "raw.json"}
                  for f in files), "Scored session in pages archive")
    # Independently fold the 128 rules over 256 input rows. The page digest
    # covers 12 warmup calls and eight subsequent calls, excluding the cold call.
    cold = sum(price * qty + rule for rule in range(128) for i in range(256)
               if (qty := 1 + i % 5) > rule % 4 and (price := i % 87) >= rule)
    check(cold == 1771685, "Pricing fixture drift")
    report = [[6000, 1000, 2000, 600]]
    pages = {}
    for page, count, answer, fields in (("pricing", 60, [cold, cold * 20], {"calls", "repeated"}),
                                        ("reports", 36, report, {"metrics"})):
        rows = [parse(line) for line in files[page + ".jsonl"].decode("utf-8-sig").splitlines()]
        check(len(rows) == 6 * count, f"{page} sample count")
        sample = pages[page] = {}
        rng, planned = Random(11), list(KEYS)
        for i in range(count):
            group = rows[i*6:i*6+6]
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
                sample[i, k] = dict(page=page, round=i, position=pos, key=k, load_ms=x["load_ms"],
                                    **{f: x["ms"].get(f, "") for f in ("calls", "repeated", "metrics")})
    return pages


def check_behavior(files, hashes):
    """Inspect the separate behavior job if supplied. Never execute JS or launch a browser."""
    def identical(template, keys=KEYS):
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
    subset = "JFNT"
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
    # For scores, round numbers 1 and 4 share a VM, as do 2 and 5, 3 and 6.
    # For navigation times the independent blocks are successive reverse pairs.
    rounds = range(len(records) // 6) if pages else range(1, 7)
    ratios = [(records[i, a][field], records[i, b][field]) for i in rounds]
    if any(min(x, y) == 0 for x, y in ratios):
        return dict(change_pct="", low_pct="", high_pct="", wins="", blocks="", block_pct="")
    logs = [math.log(x/y) for x, y in ratios]
    pairs = zip(logs[::2], logs[1::2], strict=True) if pages else zip(logs[:3], logs[3:], strict=True)
    blocks = list(map(mean, pairs))
    n = len(blocks)
    center = mean(blocks)
    margin = T95[n] * stdev(blocks) / math.sqrt(n)
    change, low, high = [math.expm1(x)*100 for x in (center, center-margin, center+margin)]
    sign = 1 if field in ("score", "early", "late") else -1
    return dict(change_pct=change, low_pct=low, high_pct=high, wins=sum(sign*v > 0 for v in logs),
                blocks=n, block_pct=json.dumps([math.expm1(x)*100 for x in blocks]))


def comparisons(scores, suites, pages):
    for a, b in PAIRS:
        for field in ("score", "early", "late"):
            yield dict(candidate=a, reference=b, group="Speedometer", field=field, **effect(scores, field, a, b))
        for page, records in pages.items():
            fields = ("load_ms", "calls", "repeated") if page == "pricing" else ("load_ms", "metrics")
            for field in fields:
                yield dict(candidate=a, reference=b, group=page, field=field, **effect(records, field, a, b, pages=True))
        for name, records in suites.items():
            for field in ("geomean_ms", "sync_ms", "async_ms"):
                yield dict(candidate=a, reference=b, group=name, field=field, **effect(records, field, a, b))


def report(scores, effects, suites):
    values = {(v["candidate"], v["reference"], v["group"], v["field"]): v for v in effects}

    def pct(v):
        return f"{v:+.2f}%" if v != "" else "n/a"

    lines = ["# Linux Speedometer 3.1 rotation", "",
             "Verified 36 sessions, 20,880 timed actions and 576 separate navigation answers. "
             "Each of three scoring hosts ran a six-build order and its reverse. A fourth host ran the page fixtures.", "",
             " · ".join(f"{k} = {label}" for k, label in LABELS.items()), "",
             "| Host | Round | Order | " + " | ".join(KEYS) + " |", "| --- | ---: | --- |" + " ---: |" * 6]
    for h in range(3):
        for r in (h+1, h+4):
            lines.append(f"| {h} | {r} | {ORDERS[r-1]} | " + " | ".join(f"{scores[r,k]['score']:.5f}" for k in KEYS) + " |")
    lines += ["", "## Paired score changes", "",
              "Higher is faster. Each host contributes the mean of its two within-round log ratios. "
              "The approximate 95% intervals use three host means and two degrees of freedom. "
              "Early covers iterations 1–2 and late covers 3–10.", "",
              "| Pair | Change | 95% interval | Wins | Early | Late |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for a, b in PAIRS:
        full, early, late = [values[a, b, "Speedometer", metric] for metric in ("score", "early", "late")]
        lines.append(f"| {a} vs {b} | {pct(full['change_pct'])} | {pct(full['low_pct'])} to {pct(full['high_pct'])} | "
                     f"{full['wins']}/6 | {pct(early['change_pct'])} | {pct(late['change_pct'])} |")
    lines += ["", "## Navigation times", "",
              "Lower is faster. These geometric mean changes pair builds in each round. Page intervals in effects.csv "
              "use 30 reversed pricing pairs and 18 reversed report pairs on one host.", "",
              "| Pair | Pricing load | Cold call | Warm calls | Report load | Aggregation |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for a, b in PAIRS:
        parts = [pct(values[a, b, p, f]["change_pct"]) for p, f in (
            ("pricing", "load_ms"), ("pricing", "calls"), ("pricing", "repeated"),
            ("reports", "load_ms"), ("reports", "metrics"))]
        lines.append(f"| {a} vs {b} | " + " | ".join(parts) + " |")
    lines += ["", "## Largest suite changes against scheduling", "",
              "These exploratory rows show the lowest and highest changes in total time for each candidate. "
              "Suite totals use geometric means over ten iterations. Sync and Async each use the mean of "
              "per-iteration phase sums. All changes use paired ratios. Zero phase means give n/a. "
              "Intervals in effects.csv have no adjustment for multiple comparisons.", "",
              "| Pair | Suite | Total | Sync | Async |", "| --- | --- | ---: | ---: | ---: |"]
    for a in "NT":
        ranked = sorted(suites, key=lambda s: values[a, "J", s, "geomean_ms"]["change_pct"])
        for s in (ranked[0], ranked[-1]):
            parts = [pct(values[a, "J", s, k]["change_pct"]) for k in ("geomean_ms", "sync_ms", "async_ms")]
            lines.append(f"| {a} vs J | {s} | " + " | ".join(parts) + " |")
    lines += ["", "All six executable hashes are pinned. The new executable hashes match the manifests "
              "on all four hosts and were checked against every scored session. See builds.csv and archives.csv "
              "for provenance."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, nargs=4, metavar="ZIP")
    parser.add_argument("output", type=Path, metavar="NEW_DIRECTORY")
    parser.add_argument("--behavior", type=Path, metavar="BEHAVIOR_ZIP", help="Also compare saved geometry and frames.")
    args = parser.parse_args()
    check(not args.output.exists(), "Output directory must be new")
    check(all(set(col) == set(KEYS) for col in zip(*ORDERS, strict=True)), "Unbalanced positions")
    check(len(Counter(pair for row in ORDERS for pair in pairwise(row))) == 30, "Unbalanced adjacencies")
    check(all(ORDERS[i] == ORDERS[i+3][::-1] for i in range(3)), "Expected reversed host pairs")
    scores, suites, seen, archives = {}, {}, {}, []
    for host, path in enumerate(args.archives + ([args.behavior] if args.behavior else [])):
        files = read_zip(path)
        hashes = manifest(files)
        if host == 0:
            reference = hashes
            common = {k: files[k] for k in ("rust.txt", "inputs.sha256", "releases.txt")}
        check(hashes == reference, f"Different executables in {path}")
        check(all(files[k] == v for k, v in common.items()), f"Different package, profile or toolchain in {path}")
        cpu = next((s.split(":", 1)[1].strip() for s in files["cpu.txt"].decode().splitlines() if s.startswith("Model name:")), "")
        archives.append(dict(host=(0, 1, 2, "pages", "behavior")[host], archive=path.name,
                             sha256=sha256(path.read_bytes()).hexdigest(), cpu=cpu, image=files["image.txt"].decode().strip()))
        if host < 3:
            check_host(files, host, hashes, seen, scores, suites)
        elif host == 3:
            pages = check_pages(files)
        else:
            check_behavior(files, reference)
    check(len(scores) == 36 and len(suites) == 20 and all(len(v) == 36 for v in suites.values()), "Missing sessions")
    effects = list(comparisons(scores, suites, pages))
    text = report(scores, effects, suites)
    if args.behavior:
        text += ("\nAll six builds matched on fragment captures, 59 geometry records and 508 mixed-image hit targets. "
                 "J, F, N and T also matched on three targeted geometry states and full RGB frames. "
                 "The browser job checks the other JS fixture answers inline and prints them to its log.\n")
    args.output.mkdir(parents=True)
    builds = [dict(key=k, label=LABELS[k], revision=REVISIONS[k], sha256=reference[k]) for k in KEYS]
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
