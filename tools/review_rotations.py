"""Recompute the split-host benchmark tables from session and suite records."""
from itertools import pairwise
import math
import statistics


def check_rotations(verify, sessions, orders, scores, early, late, labels, timings, compare, suites):
    keys = tuple(labels)
    pairs = ("JR", "PR", "FR", "PJ", "FJ", "FP")
    blocks = (("Host 1", slice(0, 4)), ("Host 2", slice(4, 8)))
    for host, span in blocks:
        for col in zip(*orders[span]):
            if set(col) != set(keys):
                raise ValueError(f"Unbalanced positions on {host}")
        if len({p for order in orders[span] for p in pairwise(order)}) != 12:
            raise ValueError(f"Unbalanced order on {host}")
        verify(host + " median", "", *(f"{statistics.median(scores[k][span]):.5f}" for k in keys))

    for i, order in enumerate(orders):
        verify(str(i+1), order, *(f"{scores[k][i]:.5f}" for k in keys))
    for a, b in pairs:
        pair = labels[a] + " vs " + labels[b]
        for host, span in (*blocks, ("Combined", slice(0, 8))):
            parts = [compare(v[a][span], v[b][span])[0] for v in (early, late)]
            verify(host, pair, *compare(scores[a][span], scores[b][span]), *parts)
        for name, group in timings.items():
            verify(pair, name, *compare(group[a], group[b], times=True))

    times = {}
    for row in suites:
        key = row["key"], int(row["round"])
        times.setdefault(key, {})[row["suite"]] = float(row["geomean_ms"])
    if len(suites) != 640 or len(times) != 32:
        raise ValueError("Missing suite sessions")
    names = times[keys[0], 1].keys()
    for row in sessions:
        group = times[row["key"], int(row["round"])]
        if len(group) != 20 or group.keys() != names or not all(x > 0 and math.isfinite(x) for x in group.values()):
            raise ValueError("Unexpected suite durations")
        score = statistics.geometric_mean(float(row[f"iteration_{i}"]) for i in range(1, 11))
        if not math.isclose(score, 1000 / statistics.geometric_mean(group.values())):
            raise ValueError("Suite totals changed")
    for name in names:
        changes = []
        for a, b in pairs:
            ratios = [times[a, i][name] / times[b, i][name] for i in range(1, 9)]
            changes.append(f"{statistics.geometric_mean(ratios)-1:+.2%}")
        verify(name, *changes)
    print("Verified 32 sessions on two hosts, all suite times and 384 additional page checks.")


def combined_linux(read_rows, runs):
    """Each benchmark VM contributes one average paired log ratio."""
    groups = {}
    def add(metric, rounds, key):
        changes = [math.log(pair[key] / pair["R"]) for pair in rounds.values()]
        groups.setdefault(metric, []).append(changes)

    fields = (("pricing", "load_ms", "Pricing load"), ("pricing", "calls", "Cold pricing call"),
              ("pricing", "repeated", "Warmed calls"), ("reports", "load_ms", "Report load"),
              ("reports", "metrics", "Aggregation"))
    for stem, run, key, block_size in runs:
        if block_size:
            by_host = {}
            for row in read_rows(stem, run):
                number = int(row["round"]) - 1
                host = by_host.setdefault(number // block_size, {})
                host.setdefault(number, {})[row["key"]] = float(row["score"])
            for host in by_host.values():
                add("Speedometer 3.1", host, key)
        rows = read_rows(stem + "-pages", run)
        for page, field, name in fields:
            rounds = {}
            for row in rows:
                if row["page"] == page:
                    rounds.setdefault(row["round"], {})[row["build"]] = float(row[field])
            add(name, rounds, key)
    for metric, blocks in groups.items():
        n = len(blocks)
        critical = {3: 4.302653, 4: 3.182446, 5: 2.776445, 6: 2.570582, 7: 2.446912, 8: 2.364624, 9: 2.306004, 10: 2.262157}[n]
        logs = [statistics.mean(block) for block in blocks]
        mean = statistics.mean(logs)
        margin = statistics.stdev(logs) * critical / math.sqrt(n)
        interval = f"{math.expm1(mean-margin):+.2%} to {math.expm1(mean+margin):+.2%}"
        sign = 1 if metric == "Speedometer 3.1" else -1
        wins = sum(sign * x > 0 for block in blocks for x in block)
        yield f"| {metric} | {n} | {math.expm1(mean):+.2%} | {interval} | {wins}/{sum(map(len, blocks))} |"


LINUX_RUNS = [
    ("linux-tier25", 52904423298, "S", 8),
    ("linux-repeat25", 52912062640, "S", 0),
    ("linux-host25", 52913706467, "J", 8),
    ("linux-arrays25", 52921605757, "J", 4),
    ("linux-geometry25", 52923700458, "J", 4),
    ("linux-runtime25", 52926600438, "J", 4),
    ("linux-confirm25", 52927465917, "J", 4),
]


TRIALS = {
    "linux-arrays25": (
        ("Slice", "861bdd81162f98c6b5ee0689b8f336f727e7fcc484b6efc0df341bd7dbadccc5"),
        ("Slice and splice", "7edfd63eef280736361d1b638a4d3f3b90790118d1a845fb4421c55dca252a2b"),
    ),
    "linux-geometry25": (
        ("Origins", "82c34f016ca086844498b3e53fb2fd9aa657a18b20a5893fce33ee20abd5f173"),
        ("Direct traversal", "e720c8412f6ebe9915b89c68dcaa8dcdca80706b40e3f6ec49b7aabb2448e455"),
    ),
    "linux-runtime25": (
        ("Direct pages", "6c68c68cc6581675905b68aff9b46c01c8c240d0f05cbf960518224bec372312"),
        ("Object.is", "9475ab9bf2d6cc12b70d5965b344e20dcc3038289dc30f688942e2839e3308fa"),
    ),
    "linux-confirm25": (
        ("Inlining", "bf6163628a58b7224c827adacc54a3b521080e7b7f38fd86ade361ace2472326"),
        ("Direct traversal", "e720c8412f6ebe9915b89c68dcaa8dcdca80706b40e3f6ec49b7aabb2448e455"),
    ),
}


def layout_confirmation(read_rows):
    """Each Linux host provides a log ratio for the tested layout candidate."""
    rows = []
    for stem, run, _, width in LINUX_RUNS:
        if stem not in ("linux-geometry25", "linux-confirm25"):
            continue
        scores = {}
        for row in read_rows(stem, run):
            n = int(row["round"]) - 1
            scores.setdefault(n, {})[row["key"]] = float(row["score"])
        for start in (0, width):
            rows.append([scores[i] for i in range(start, start+width)])
    if len(rows) != 4:
        raise ValueError("Expected four layout VMs")
    for key, name in (("R", "Preview 25"), ("J", "Depth and size")):
        logs = [[math.log(pair["F"] / pair[key]) for pair in host] for host in rows]
        samples = list(map(statistics.mean, logs))
        mean = statistics.mean(samples)
        radius = 3.182446 * statistics.stdev(samples) / 2
        interval = f"{math.expm1(mean-radius):+.2%} to {math.expm1(mean+radius):+.2%}"
        wins = sum(x > 0 for host in logs for x in host)
        hosts = sum(x > 0 for x in samples)
        yield f"| Direct traversal vs {name} | {math.expm1(mean):+.2%} | {interval} | {hosts}/4 | {wins}/16 |"
