"""Verify the paired release tables, including the order of every timed run."""
import argparse
import csv
from itertools import combinations, pairwise, permutations
import math
from pathlib import Path
import statistics


DOCS = Path(__file__).resolve().parents[1] / "docs"
WINDOWS = {
    "R": "6f2e32a83296f6afaf3416efe859d411d4eba61a464ddf26ca24dbea70b427e7",
    "A": "4e2453bf3ff6f1b05edfd7aae9198d0a69f464e35ff79c67875f20cb86271c79",
    "B": "28796b19439f6184bc5020806d799977c37a11cb51044ccea4cbcea7627f925c",
    "C": "c101cc5faaee91ddae113eb925369bdfd1cd81d1043d4678ae26aa590d777c0c",
}
LINUX = {
    "R": "bd904f75ba31c6380b5aa270880f0f6297a175bd2b7da692442d82d80c74d3d2",
    "J": "1b9ae5bc080047e227d0e4db5e06a40067706e55e687ee732f6ebe78bc1fddde",
    "T": "fc5f1ae400b591d4bb86db3fb5b1d5209d1f1e42fc08197cc14116048585f62d",
    "D": "426e197065da023ecb3cbf968a127845bd98c264c6edde2755589e505c3c9663",
    "S": "fc56f97663e3c4cd4120f7b95967bb9e35838dd435ccd20284baa343e57be08c",
    "L": "8f7e17c6dde0f2df00d29e23de1d539a270fac69519779ac5c81c05ed3f25770",
    "H": "97c1bad191eb1902758d981dc12f386eab16d0d272f2d51bd0886d4fd5ee168b",
}
LABELS = {"R": "Preview 23", "J": "PR 9 on 23", "T": "Six-bit tags", "A": "PR 9 on 22",
          "B": "PR 9 on 23", "C": "Six-bit tags", "D": "Depth", "S": "Depth and size",
          "L": "Later compile", "H": "Also shared"}
FIELDS = {"pricing": {"load_ms": "Pricing load", "calls": "Cold pricing call", "repeated": "Warmed calls"},
          "reports": {"load_ms": "Report load", "metrics": "Aggregation"}}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_rows(stem, run):
    with (DOCS / (stem + ".csv")).open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    require(all(int(row["run"]) == run for row in rows), "Wrong job")
    return rows


def valid(times):
    return all(math.isfinite(x) and x > 0 for x in times)


def compare(lhs, rhs, *, times=False):
    changes = [math.log(a/b) for a, b in zip(lhs, rhs, strict=True)]
    if times:
        samples = [statistics.mean(z) for z in zip(changes[::2], changes[1::2], strict=True)]
    else:
        samples = changes
    n = len(samples)
    critical = {4: 3.182446, 6: 2.570582, 8: 2.364624, 12: 2.200985,
                18: 2.109816, 20: 2.093024, 30: 2.04523, 36: 2.030108, 60: 2.000995}[n]
    mean = statistics.mean(samples)
    radius = statistics.stdev(samples) * critical / math.sqrt(n)
    wins = sum((d < 0 if times else d > 0) for d in changes)
    interval = f"{math.expm1(mean - radius):+.2%} to {math.expm1(mean + radius):+.2%}"
    return f"{math.expm1(mean):+.2%}", interval, f"{wins}/{len(changes)}"


RELEASE24 = {
    "windows-tier24": {
        "R": "c57079b710bea561902e43140ab23e622eb4c7c9b0ae2f87d19c8737a26ea359",
        "A": "1e78209de069f7285f25060ac6fc6a2b66037fbdff951f2aaf4fd1d12c618cba",
        "B": "34cfa36c954625b38752762a40a0d14f178c647fa999136dbe548be2e4e06d00",
        "C": "507e7d07a777b81ba41bf60c08eeefe773687497327b0f7bd4429585a01417f7",
    },
    "linux-tier24": {
        "R": "0075eba9ff85c0012e62ac9beb8681572b3117753a62925dc4ef1168f08da332",
        "J": "634fdfb7688b75accf13c90cc8a7319527a84898c401d87c70e776b1d561a832",
        "D": "67273caf2728ad990603b4397ff4248619b4c845507ff3b5171cd565081d95a1",
        "S": "19ad59685d88f895ea02acd74ca1afe6a1bcb08bd2563d9739f80e2f8555a3bb",
    },
}


RELEASE25 = {
    "windows-tier25": {
        "R": "3faeeee6983212ec3096d33c403a805d3e16d65d150d673536e89ee6ea38492f",
        "A": "476ed4d7dcd1aa76e85eba4d65f1a87e4f51d1647c17a296d9fe70e7ace2ebdc",
        "B": "1a5dfd72a993342a7c3428b4e25b4b18952ad40ea78f8334951aff550dde27d0",
        "C": "6fdb145a028c04f059aeb907f3b8bf2dad7120fa52d4d916fb9df27a0cc53393",
    },
    "linux-tier25": {
        "R": "2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79",
        "J": "bf6163628a58b7224c827adacc54a3b521080e7b7f38fd86ade361ace2472326",
        "D": "89bddd7e7e4383bdc60962265a178f3103abf44b47f3612d0fc20b0cc8b27fa4",
        "S": "127f18ca57c7c64d22a6b8e5bfa1492462fd96fde6e67f22fabd758589e7a62b",
    },
}


def page_timings(stem, run, names, page_counts, *, balanced=False):
    keys = tuple(names)
    nav = read_rows(stem + "-pages", run)
    require(len(nav) == len(keys) * sum(n for _, n in page_counts), "Missing navigations")
    timings = {}
    for page, n in page_counts:
        previous = []
        rotation = set()
        for i in range(n):
            group = [x for x in nav if x["page"] == page and int(x["round"]) == i]
            order = [x["build"] for x in group]
            require(sorted(order) == sorted(names.values()), "Bad navigation group")
            require(i % 2 == 0 or order == previous[::-1], "Missing reverse order")
            previous = order
            if balanced:
                rotation.add(tuple(order))
                if (i + 1) % 24 == 0:
                    require(rotation == set(permutations(names.values())), "Unbalanced orders")
                    rotation.clear()
            for field, label in FIELDS[page].items():
                times = timings.setdefault(label, {k: [] for k in keys})
                values = {x["build"]: float(x[field]) for x in group}
                require(valid(values.values()), "Invalid time")
                for key in keys:
                    times[key].append(values[names[key]])

    return timings


def linux_comparisons():
    """Compare the same two executables across hosts, giving each VM equal weight."""
    jobs = [
        ("linux-tier24", 52865707631, "S"),
        ("linux-paths24", 52882720973, "J"),
        ("linux-dispatch24", 52889986779, "J"),
        ("linux-repeat24", 52875567584, "S"),
    ]
    changes = {}
    for stem, run, candidate in jobs:
        if stem != "linux-repeat24":
            rows = read_rows(stem, run)
            order = RELEASE24["linux-tier24"]
            scores = {}
            for key, sha in (("R", order["R"]), (candidate, order["S"])):
                readings = sorted((int(row["round"]), float(row["score"]))
                                  for row in rows if row["key"] == key and row["sha256"] == sha)
                require([r for r, _ in readings] == list(range(1, 9)), "Missing match on " + stem)
                scores[key] = [value for _, value in readings]
            changes.setdefault("Speedometer 3.1", []).append((scores[candidate], scores["R"]))
        rows = read_rows(stem + "-pages", run)
        for page, fields in FIELDS.items():
            groups = [row for row in rows if row["page"] == page]
            for field, name in fields.items():
                values = {key: [float(row[field]) for row in groups if row["build"] == key]
                          for key in ("R", candidate)}
                changes.setdefault(name, []).append((values[candidate], values["R"]))

    for name, samples in changes.items():
        logs = [[math.log(x/y) for x, y in zip(a, b, strict=True)] for a, b in samples]
        means = [statistics.mean(row) for row in logs]
        n = len(means)
        mean = statistics.mean(means)
        radius = statistics.stdev(means) * {3: 4.302653, 4: 3.182446}[n] / math.sqrt(n)
        interval = f"{math.expm1(mean - radius):+.2%} to {math.expm1(mean + radius):+.2%}"
        direction = 1 if name == "Speedometer 3.1" else -1
        wins = sum(direction * value > 0 for row in logs for value in row)
        total = sum(map(len, logs))
        yield f"| {name} | {n} | {math.expm1(mean):+.2%} | {interval} | {wins}/{total} |"


def report_remainder25():
    """Compare depth and size with Preview 25 outside the timed report script."""
    jobs = [
        ("Windows", "windows-tier25", 52904855680, 36, "preview25", "size25"),
        ("Linux", "linux-tier25", 52904423298, 36, "R", "S"),
        ("Linux replication", "linux-repeat25", 52912062640, 72, "R", "S"),
        ("Linux host calls", "linux-host25", 52913706467, 36, "R", "J"),
    ]

    for label, stem, run, count, ref, candidate in jobs:
        rows = read_rows(stem + "-pages", run)
        groups = [{} for _ in range(count)]
        for row in rows:
            if row["page"] != "reports":
                continue
            i, key = int(row["round"]), row["build"]
            require(0 <= i < count and key not in groups[i], "Bad report round in " + stem)
            load, script = float(row["load_ms"]), float(row["metrics"])
            require(valid((load, script, load - script)), "Bad report timing in " + stem)
            groups[i][key] = (load, script, load - script)

        deltas = []
        for i, group in enumerate(groups):
            require(len(group) == 4 and {candidate, ref} <= group.keys(), "Missing build in " + stem)
            if i % 2:
                require(list(group) == list(reversed(groups[i - 1])), "Missing reverse order in " + stem)
            deltas.append([a - b for a, b in zip(group[candidate], group[ref], strict=True)])

        mean_ms = [f"{statistics.mean(column):+.3f}" for column in zip(*deltas, strict=True)]
        change = compare([g[candidate][2] for g in groups], [g[ref][2] for g in groups], times=True)
        yield "| " + " | ".join((label, *mean_ms, *change)) + " |"


def check_replication(preview, run):
    keys = "RJDS"
    names = {k: k for k in keys}
    labels = dict(zip(keys, (f"Preview {preview}", f"PR 9 on {preview}", "Depth", "Depth and size"), strict=True))
    timings = page_timings(f"linux-repeat{preview}", run, names, (("pricing", 120), ("reports", 72)), balanced=True)
    rows = (DOCS / f"linux-repeat{preview}.md").read_text(encoding="utf8").splitlines()
    for base, candidate in combinations(keys, 2):
        pair = labels[candidate] + " vs " + labels[base]
        for name, group in timings.items():
            comparison = compare(group[candidate], group[base], times=True)
            line = "| " + " | ".join((pair, name, *comparison)) + " |"
            require(rows.count(line) == 1, f"Check replication against {line}")
    print("\nVerified 768 additional navigations and every four-browser order.")


def check_suites(platforms, preview):
    report = (DOCS / f"release-{preview}.md").read_text(encoding="utf8").splitlines()
    table = {}
    for stem, run, keys in platforms:
        rows = read_rows(stem + "-suites", run)
        sessions = read_rows(stem, run)
        require(len(rows) == 32 * 20, "Incomplete suites")
        times = {}
        for row in rows:
            key = row["key"], int(row["round"])
            times.setdefault(key, {})[row["suite"]] = float(row["geomean_ms"])
        for row in sessions:
            group = times[row["key"], int(row["round"])]
            require(len(group) == 20 and valid(group.values()), "Bad suite duration")
            score = statistics.geometric_mean(float(row[f"iteration_{i}"]) for i in range(1, 11))
            require(math.isclose(score, 1000 / statistics.geometric_mean(group.values())), "Suite totals changed")
        for suite in times[keys[0], 1]:
            columns = table.setdefault(suite, [])
            for ref in keys[:2]:
                ratios = [times[keys[-1], i][suite] / times[ref, i][suite] for i in range(1, 9)]
                columns.append(f"{statistics.geometric_mean(ratios)-1:+.2%}")
    require(len(table) == 20, "Different suites")
    for suite, columns in table.items():
        line = "| " + " | ".join((suite, *columns)) + " |"
        require(report.count(line) == 1, f"Check {line}")


def check(stem, run, keys, rounds):
    windows = stem.startswith("windows")
    hashes = WINDOWS if windows else LINUX
    labels = LABELS
    page_counts = (("pricing", 40), ("reports", 24))
    split = stem in ("linux-arrays25", "linux-geometry25", "linux-runtime25")
    if split:
        hashes = {
            "R": RELEASE25["linux-tier25"]["R"],
            "J": RELEASE25["linux-tier25"]["S"],
            "P": "861bdd81162f98c6b5ee0689b8f336f727e7fcc484b6efc0df341bd7dbadccc5",
            "F": "7edfd63eef280736361d1b638a4d3f3b90790118d1a845fb4421c55dca252a2b",
        }
        labels = {"R": "Preview 25", "J": "Depth and size", "P": "Slice", "F": "Slice and splice"}
        if stem == "linux-geometry25":
            hashes.update(P="82c34f016ca086844498b3e53fb2fd9aa657a18b20a5893fce33ee20abd5f173", F="e720c8412f6ebe9915b89c68dcaa8dcdca80706b40e3f6ec49b7aabb2448e455")
            labels.update(P="Origins", F="Direct traversal")
        if stem == "linux-runtime25":
            hashes.update(P="6c68c68cc6581675905b68aff9b46c01c8c240d0f05cbf960518224bec372312", F="9475ab9bf2d6cc12b70d5965b344e20dcc3038289dc30f688942e2839e3308fa")
            labels.update(P="Direct pages", F="Object.is")
        page_counts = (("pricing", 60), ("reports", 36))
        names = {k: k for k in keys}
    elif stem == "linux-host25":
        hashes = {
            "R": RELEASE25["linux-tier25"]["R"],
            "J": RELEASE25["linux-tier25"]["S"],
            "P": "84a73e00dcc9c0d7325328d045d587df3de9e907656ff4ebfb891dc0dbfa6efe",
            "F": "19883013969602e4416fd796a61d77e5d9fe02024b14c6f31d067cc22897b43d",
        }
        labels = {"R": "Preview 25", "J": "Depth and size", "P": "Short frames", "F": "DOM wrappers"}
        page_counts = (("pricing", 60), ("reports", 36))
        names = {k: k for k in keys}
    elif stem in ("linux-paths24", "linux-dispatch24"):
        if stem == "linux-paths24":
            variants = {
                "P": ("Cached paths", "72ea3176ec8810c08f17be47959fe4a82c4056ec12ad6d3330cee2ea79d08629"),
                "F": ("Four calls", "66a124ef36fcea947e97ee8e2e017225ba7b5d78027e0847ab516c4d4fc1d3f8"),
            }
        else:
            variants = {
                "P": ("Guarded reads", "f92a6831b8de86c956314c74903ac00ba0453f63fc84794f80e456dde1f2b28f"),
                "F": ("Closure calls", "428d94ce25c079813a9b67b66fb0d9249ec8a0fa4a5fd6fc2a5131549b5d1602"),
            }
        hashes = {"R": RELEASE24["linux-tier24"]["R"], "J": RELEASE24["linux-tier24"]["S"]}
        labels = {"R": "Preview 24", "J": "Depth and size"}
        for key, (label, sha) in variants.items():
            hashes[key] = sha
            labels[key] = label
        page_counts = (("pricing", 60), ("reports", 36))
        names = {k: k for k in keys}
    elif stem in RELEASE24 or stem in RELEASE25:
        version, release = ("25", RELEASE25) if stem in RELEASE25 else ("24", RELEASE24)
        hashes = release[stem]
        labels = dict(zip(keys, (f"Preview {version}", f"PR 9 on {version}", "Depth", "Depth and size"), strict=True))
        page_counts = (("pricing", 60), ("reports", 36))
        builds = tuple(build + version for build in ("preview", "inline", "depth", "size")) if windows else keys
        names = dict(zip(keys, builds, strict=True))
    elif stem == "windows-tier23":
        hashes = {
            "R": WINDOWS["R"],
            "A": WINDOWS["B"],
            "B": "009747e8e7f8f918b65e7ae9553e7cfa1c97063330332966da3263ff02e12248",
            "C": "5ba550c80fdd7a58931a8a30701940e170d6e27f267f8a22ada44d34102a33d5",
        }
        labels = {**LABELS, "A": "PR 9 on 23", "B": "Depth", "C": "Depth and size"}
        page_counts = (("pricing", 60), ("reports", 36))
        names = dict(zip(keys, ("preview23", "inline23", "depth23", "size23"), strict=True))
    elif windows:
        names = dict(zip(keys, ("preview23", "inline22", "inline23", "byte23"), strict=True))
    else:
        names = {k: k for k in keys}
    viewport = (850, 650, 1) if windows else (1280, 900, 1)
    rows = read_rows(stem, run)
    size = len(keys)
    require(len(rows) == rounds * size, "Missing sessions")
    orders = []
    scores = {k: [] for k in keys}
    early = {k: [] for k in keys}
    late = {k: [] for k in keys}
    for i in range(rounds):
        group = rows[size*i:size*(i+1)]
        order = "".join(row["key"] for row in group)
        require(sorted(order) == sorted(keys), "Malformed round")
        orders.append(order)
        for j, row in enumerate(group):
            key = row["key"]
            require((int(row["round"]), int(row["position"])) == (i+1, j+1), "Order mismatch")
            require(tuple(int(row[f]) for f in ("width", "height", "scale")) == viewport, "Display changed")
            require(row["sha256"] == hashes[key], "Binary changed")
            values = [float(row[f"iteration_{n}"]) for n in range(1, 11)]
            score = statistics.mean(values)
            require(valid(values) and math.isclose(score, float(row["score"]), rel_tol=1e-12), "Bad score")
            scores[key].append(score)
            early[key].append(statistics.mean(values[:2]))
            late[key].append(statistics.mean(values[2:]))
    for column in zip(*orders):
        require(all(column.count(k) == rounds // size for k in keys), "Unbalanced positions")
    neighbors = [pair for order in orders for pair in pairwise(order)]
    for a in keys:
        for b in keys:
            if a != b:
                require(neighbors.count((a, b)) == rounds // size, "Unbalanced running order")

    timings = page_timings(stem, run, names, page_counts)

    report = (DOCS / (stem + ".md")).read_text(encoding="utf8").splitlines()

    def verify(*values):
        line = "| " + " | ".join(values) + " |"
        require(report.count(line) == 1, f"Check {stem} against {line}")
        return line

    if split:
        from review_rotations import check_rotations
        check_rotations(verify, rows, orders, scores, early, late, labels, timings,
                        compare, read_rows(stem + "-suites", run))
        return
    verify("Median", "", *(f"{statistics.median(scores[k]):.5f}" for k in keys))
    print(f"\n## {stem}\n")
    print("| Comparison | Score | 95% | Wins | First two | Last eight |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for base, candidate in combinations(keys, 2):
        pair = labels[candidate] + " vs " + labels[base]
        parts = [compare(v[candidate], v[base])[0] for v in (early, late)]
        print(verify(pair, *compare(scores[candidate], scores[base]), *parts))
        for name, group in timings.items():
            verify(pair, name, *compare(group[candidate], group[base], times=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", choices=("23", "24", "25"), help="Limit verification to one release.")
    args = parser.parse_args()
    if args.preview in (None, "23"):
        check("windows-release23", 52843069765, "RABC", 4)
        check("linux-release23", 52842931817, "RJT", 6)
        check("linux-tier23", 52846272446, "RJDS", 8)
        check("linux-cold23", 52847937717, "RJLH", 8)
        check("windows-tier23", 52859928071, "RABC", 4)
    if args.preview in (None, "24"):
        platforms = [("linux-tier24", 52865707631, "RJDS"), ("windows-tier24", 52867013891, "RABC")]
        for stem, run, keys in platforms:
            check(stem, run, keys, 8)
        check_suites(platforms, "24")
        check_replication("24", 52875567584)
        check("linux-paths24", 52882720973, "RJPF", 8)
        check("linux-dispatch24", 52889986779, "RJPF", 8)
        summary = (DOCS / "release-24.md").read_text(encoding="utf8").splitlines()
        for row in linux_comparisons():
            require(summary.count(row) == 1, f"Check the Linux summary against {row}")
            print(row)
    if args.preview in (None, "25"):
        platforms = [("linux-tier25", 52904423298, "RJDS"), ("windows-tier25", 52904855680, "RABC")]
        for stem, run, keys in platforms:
            check(stem, run, keys, 8)
        check_suites(platforms, "25")
        check_replication("25", 52912062640)
        check("linux-host25", 52913706467, "RJPF", 8)
        summary = (DOCS / "release-25.md").read_text(encoding="utf8").splitlines()
        for line in report_remainder25():
            require(summary.count(line) == 1, f"Check report time against {line}")
        check("linux-arrays25", 52921605757, "RJPF", 8)
        check("linux-geometry25", 52923700458, "RJPF", 8)
        check("linux-runtime25", 52926600438, "RJPF", 8)
        from review_rotations import LINUX_RUNS, combined_linux
        for row in combined_linux(read_rows, LINUX_RUNS):
            require(summary.count(row) == 1, f"Check Linux timing against {row}")
            print(row)
