"""Verify the two Linux reference artifacts from run 52933415861 offline.

python tools/review_linux_reference.py first.zip second.zip [output_directory]
The inputs are the original linux-chrome-preview25-{first,second} archives.
"""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path, PurePosixPath
import re
from statistics import geometric_mean, mean, median
import struct
from zipfile import ZipFile
import zlib


RUN = 52933415861
REPO = "https://github.com/sanderlingbrowser/sanderling"
REVISION = "1386415be8fef2f6b6bbdbe1828872471c5d802a"
# Ordered (suite, list of actions) pairs verified against resources/tests.mjs.
FINGERPRINT = "b5e56fdac8e979dda3ec8b0516b7fcbcc53cb16ebae79cac80b796ed545477c8"
EXPECTED = {
    "R": "2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79",
    "F": "e720c8412f6ebe9915b89c68dcaa8dcdca80706b40e3f6ec49b7aabb2448e455",
}
ORDERS = ("RFC", "FCR", "CRF", "CFR", "FRC", "RCF")
GROUPS = [("Host 1", range(1, 4)), ("Host 2", range(4, 7)), ("Combined", range(1, 7))]
PAIRS = ("RC", "FC", "FR")
PHASES = ("sync", "async", "total")
STEM = "linux-reference25"
VIEWPORT = [1280, 900, 1]
DEFAULT_DIR = Path(__file__).resolve().parents[1] / "outputs" / "speedometer31"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON key")
    return obj


def read_json(z, name):
    return json.loads(z.read(name), object_pairs_hook=unique_object)


def number(n):
    return type(n) in (float, int) and math.isfinite(n) and n >= 0


def check(n, expected, where):
    require(number(n) and math.isclose(n, expected, rel_tol=1e-9), f"{where} got {n}, expected {expected}")


def screen_size(raw, chrome):
    if chrome:
        require(raw.startswith(b"\x89PNG\r\n\x1a\n"), "Missing PNG header")
        pos, size, compressed = 8, None, bytearray()
        while pos + 12 <= len(raw):
            length, kind = struct.unpack_from(">I4s", raw, pos)
            end = pos + 8 + length
            require(end + 4 <= len(raw), "Truncated PNG chunk")
            data = raw[pos + 8:end]
            require(zlib.crc32(kind + data) == struct.unpack_from(">I", raw, end)[0], "PNG CRC mismatch")
            if kind == b"IHDR":
                require(pos == 8 and length == 13, "Invalid PNG header")
                size = struct.unpack_from(">II", data)
            elif kind == b"IDAT":
                compressed.extend(data)
            elif kind == b"IEND":
                require(size and not length and end + 4 == len(raw), "Invalid PNG end")
                require(compressed and len(zlib.decompress(compressed)) > 0, "Missing PNG pixels")
                return size
            pos = end + 4
        raise ValueError("Missing PNG end")
    require(raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"), "Incomplete JPEG")
    pos, size = 2, None
    while pos + 4 < len(raw):
        require(raw[pos] == 255, "Broken JPEG marker")
        while pos < len(raw) and raw[pos] == 255:
            pos += 1
        marker, length = struct.unpack_from(">BH", raw, pos)
        pos += 1
        require(length >= 2 and pos + length <= len(raw), "Invalid JPEG segment")
        if marker in (0xc0, 0xc1, 0xc2):
            require(length >= 8, "Missing JPEG dimensions")
            h, w = struct.unpack_from(">HH", raw, pos + 3)
            size = w, h
        if marker == 0xda:
            require(size and pos + length < len(raw) - 2, "Missing JPEG scan")
            return size
        pos += length
    raise ValueError("No JPEG image")


def metadata(z):
    def text(name):
        return z.read(name + ".txt").decode("utf-8-sig").strip()

    names = z.namelist()
    require(len(names) == len(set(names)) and z.testzip() is None, "Repeated or corrupt ZIP entry")
    expected = {f"round-{n}-{key}" for n in range(1, 4) for key in "RFC"}
    require({s.split("/")[0] for s in names if s.startswith("round-")} == expected, "Wrong session folders")
    for suffix in ("score.json", "raw.json"):
        require({s for s in names if s.endswith("/" + suffix)} ==
                {f"{folder}/{suffix}" for folder in expected}, "Wrong session set for " + suffix)
    for suffix in ("window.txt", "active-window.txt"):
        require({s for s in names if s.endswith("/" + suffix)} ==
                {f"round-{n}-C/{suffix}" for n in range(1, 4)}, "Wrong session set for " + suffix)
    expected_frames = {f"{folder}/screen." + ("png" if folder.endswith("-C") else "jpg")
                       for folder in expected}
    require({s for s in names if s.endswith(("/screen.jpg", "/screen.png"))} == expected_frames,
            "Wrong screenshot set")

    hashes = {}
    for entry in text("executables").splitlines():
        digest, file = entry.split(None, 1)
        key = {"engines/R/sanderling": "R", "engines/F/sanderling": "F",
               "/opt/google/chrome/chrome": "C"}.get(file)
        if PurePosixPath(file).name == "chromedriver":
            key = "driver"
        require(key and key not in hashes and re.fullmatch("[0-9a-f]{64}", digest),
                "Unexpected executable entry " + entry)
        hashes[key] = digest
    require(len(set(hashes.values())) == 4 and all(hashes.get(k) == h for k, h in EXPECTED.items()),
            "Unexpected Sanderling or reference binaries")
    chrome = re.search(r"\bGoogle Chrome\s+(\d+(?:\.\d+){3})\b", text("chrome"))
    driver = re.search(r"\bChromeDriver\s+(\d+(?:\.\d+){3})\b", text("driver"))
    require(chrome and driver and chrome[1].split(".")[0] == driver[1].split(".")[0],
            "Missing Chrome version or incompatible ChromeDriver")
    cpu = re.search(r"^Model name:\s*(.+)$", text("cpu"), re.M)
    require(cpu and text("image") and text("graphics"), "Missing hosted runner details")
    return dict(hashes=hashes, chrome=chrome[1], driver=driver[1], cpu=cpu[1].strip(), image=text("image"))


def iteration(row, seen):
    tests = row["tests"]
    labels = [(name, list(suite["tests"])) for name, suite in tests.items()]
    require(len(labels) == 20 and sum(len(a) for _, a in labels) == 58 and
            sha256(json.dumps(labels).encode()).hexdigest() == FINGERPRINT, "Suite or action mismatch")
    times = {}
    totals = []
    for name, suite in tests.items():
        sync = asynchronous = 0.0
        for action, item in suite["tests"].items():
            phases = item["tests"]
            require(set(phases) == {"Sync", "Async"} and all(map(number, phases.values())),
                    f"Invalid phase in {name}/{action}")
            s, a = phases["Sync"], phases["Async"]
            require(s + a > 0, f"Empty action in {name}/{action}")
            check(item["total"], s + a, f"{name}/{action}")
            times[name, action] = (s, a, s + a)
            sync += s
            asynchronous += a
        total = sync + asynchronous
        times[name, ""] = (sync, asynchronous, total)
        totals.append(total)
        check(suite["total"], total, name)
    fingerprint = tuple(times.values())
    require(fingerprint not in seen, "Repeated raw iteration")
    seen.add(fingerprint)
    g = geometric_mean(totals)
    score = 1000 / g
    check(row["total"], sum(totals), "Iteration total")
    check(row["geomean"], g, "Iteration geometric mean")
    check(row["score"], score, "Iteration score")
    return score, times


def chrome_window(z, folder):
    def lines(name):
        return [s.strip() for s in z.read(folder + name + ".txt").decode("utf-8-sig").splitlines()]

    events = lines("active-window")
    require(len(set(events)) == 1, "Missing or changing active X11 window")
    window = re.fullmatch(r"_NET_ACTIVE_WINDOW\(WINDOW\):\s*window id #\s*(0x[0-9a-fA-F]+)", events[0])
    require(window and int(window[1], 16) > 0, "Invalid active X11 window ID")
    detail = lines("window")
    require(len(detail) == 2, "Missing Chrome window properties")
    wm = re.fullmatch(r'WM_CLASS\(STRING\)\s*=\s*"([^"]+)",\s*"([^"]+)"', detail[0])
    pid = re.fullmatch(r"_NET_WM_PID\(CARDINAL\)\s*=\s*([1-9][0-9]*)", detail[1])
    require(wm and "google-chrome" in {s.lower() for s in wm.groups()} and pid,
            "Invalid Chrome window class or PID")
    return window[1], int(pid[1]), len(events)


def session(z, host, local, key, meta, seen):
    folder = f"round-{local}-{key}/"
    data = read_json(z, folder + "score.json")
    raw = read_json(z, folder + "raw.json")
    require(data["revision"] == REVISION and data["viewport"] == VIEWPORT and
            all(map(number, data["viewport"])) and len(raw) == 10, "Wrong session inputs")
    window = pid = events = ""
    if key == "C":
        require(data["reference"] == "chrome" and data["version"] == meta["chrome"] and
                data["app_window"] is False and type(data["popup"]) is bool, "Wrong reference browser")
        window, pid, events = chrome_window(z, folder)
    else:
        require(data["sha256"] == EXPECTED[key] and data["executable"] == "sanderling", "Build mismatch")
        log = z.read(folder + "browser.log")
        require(b"panicked at" not in log and b"network error:" not in log, "Browser error")
    frame = z.read(folder + ("screen.png" if key == "C" else "screen.jpg"))
    require(screen_size(frame, key == "C") == tuple(VIEWPORT[:2]), "Screenshot dimensions changed")
    scores, timings = zip(*(iteration(r, seen) for r in raw))
    score = mean(scores)
    check(data["score"], score, "Session score")
    require(abs(float(data["display"]) - score) < .055, "Displayed score mismatch")
    number_ = (host - 1) * 3 + local
    order = ORDERS[number_ - 1]
    record = dict(run=RUN, host=host, round=number_, local_round=local, order=order,
                  position=order.index(key) + 1, key=key, sha256=meta["hashes"][key],
                  revision=REVISION, chrome_version=meta["chrome"], driver_version=meta["driver"],
                  width=1280, height=900, scale=1, screen_sha256=sha256(frame).hexdigest(),
                  raw_sha256=sha256(z.read(folder + "raw.json")).hexdigest(),
                  native_window=window, native_pid=pid, native_window_events=events,
                  display=data["display"], score=score)
    record.update({f"iteration_{i}": s for i, s in enumerate(scores, 1)})
    return record, timings


def load(paths):
    hosts, rows, sessions, seen = [], [], {}, set()
    for host, path in enumerate(paths, 1):
        if path.stem in ("linux-chrome-preview25-first", "linux-chrome-preview25-second"):
            require(path.stem.endswith(("first", "second")[host - 1]), "Archive order reversed")
        with ZipFile(path) as z:
            meta = metadata(z)
            meta["archive"] = sha256(path.read_bytes()).hexdigest()
            hosts.append(meta)
            for local in range(1, 4):
                n = (host - 1) * 3 + local
                for key in ORDERS[n - 1]:
                    try:
                        row, timings = session(z, host, local, key, meta, seen)
                    except Exception as exc:
                        raise ValueError(f"{path.name} round {local} {key} failed with {exc}") from exc
                    rows.append(row)
                    sessions[n, key] = timings
    for field in ("hashes", "chrome", "driver"):
        require(hosts[0][field] == hosts[1][field], f"Host mismatch in {field}")
    require(len(seen) == 180 and len(sessions) == len(rows) == 18, "Missing sessions or iterations")
    return hosts, rows, sessions


def mixed(sync, asynchronous, suites):
    # Match iterations within a paired round, then run the published aggregation.
    return mean(1000 / geometric_mean(x[k][0] + y[k][1] for k in suites)
                for x, y in zip(sync, asynchronous, strict=True))


def gm(values):
    values = list(values)
    return geometric_mean(values) if min(values) > 0 else 0.0


def times_row(timings, indices, ident):
    # Each session has one 10-iteration mean per suite/action and phase.
    row = {}
    for j, phase in enumerate(PHASES):
        for k in "RFC":
            row[f"{k}_{phase}_ms"] = gm(timings[n, k][ident][j] for n in indices)
        for a, b in PAIRS:
            pairs = [(timings[n, a][ident][j], timings[n, b][ident][j]) for n in indices]
            row[f"{a}_over_{b}_{phase}_time"] = (gm(x / y for x, y in pairs)
                                                 if all(y for _, y in pairs) else None)
    return row


def calculate(records, sessions):
    keys = list(sessions[1, "R"][0])
    suites = [k for k in keys if not k[1]]
    scores = {(r["round"], r["key"]): r["score"] for r in records}
    ms = {nk: {k: tuple(mean(t[k][j] for t in times) for j in range(3)) for k in keys}
          for nk, times in sessions.items()}
    for data in ms.values():
        data[None] = tuple(gm(data[k][j] for k in suites) for j in range(3))
    rounds, tables = [], {False: [], True: []}
    for n, order in enumerate(ORDERS, 1):
        host = 1 if n <= 3 else 2
        row = dict(host=host, round=n, local_round=(n - 1) % 3 + 1, order=order)
        row.update({k + "_score": scores[n, k] for k in "RFC"})
        row.update({f"{a}_over_{b}_score": scores[n, a] / scores[n, b] for a, b in PAIRS})
        for s, a in ("FC", "CF"):
            row[f"hypothetical_{s}_sync_{a}_async"] = mixed(sessions[n, s], sessions[n, a], suites)
        row.update(times_row(ms, [n], None))
        rounds.append(row)
    blocks = [("Round", [r["round"]]) for r in rounds] + GROUPS
    for scope, indices in blocks:
        for ident in keys:
            suite, action = ident
            row = dict(scope=scope, host="" if scope == "Combined" else (1 if indices[0] <= 3 else 2),
                       round=indices[0] if scope == "Round" else "", suite=suite)
            if action:
                row["action"] = action
            row.update(times_row(ms, indices, ident))
            tables[bool(action)].append(row)
    return rounds, tables[False], tables[True], ms


def table(*cells):
    return "| " + " | ".join(str(x).replace("|", "\\|") for x in cells) + " |"


def ratio(value):
    return "—" if value is None else f"{value:.2f}×"


def report(hosts, rounds, suites, ms):
    best = max(r["F_score"] for r in rounds)
    top = max(median(rounds[i - 1]["F_score"] for i in ids) for _, ids in GROUPS[:2])
    lines = [
        "# Speedometer 3.1 on Linux with Chrome as a reference", "",
        f"[Run {RUN}]({REPO}/actions/runs/{RUN}) compared Preview 25 (R), "
        f"[direct traversal]({REPO}/commit/bcb27c15adc7790ab41f73fdeae8f90d94e0e165) (F) and "
        f"Chrome {hosts[0]['chrome']} (C) on two hosted Linux VMs. All sessions used "
        f"[the same benchmark](https://github.com/WebKit/Speedometer/tree/{REVISION}) at 1280 × 900 CSS pixels and scale 1.", "",
        f"**F’s best host median was {top:.3f}.** Its highest individual score was {best:.3f}. "
        f"The 30-point target is {30 / top:.2f}× that median. Only measured Sanderling scores count toward the target.", "",
        "## Measured scores", "",
        table("Host", "Round", "Order", "R", "F", "C", "R / C", "F / C", "F vs R"),
        table("---", "---:", "---", *(["---:"] * 6)),
    ]
    for r in rounds:
        lines.append(table(r["host"], r["round"], r["order"], *(f"{r[k + '_score']:.5f}" for k in "RFC"),
                           f"{r['R_over_C_score']:.2%}", f"{r['F_over_C_score']:.2%}",
                           f"{r['F_over_R_score'] - 1:+.2%}"))
    lines += ["", "The first three score columns below are session medians. Comparisons use the geometric mean "
              "of paired score ratios within each host and round. Higher scores are faster.", "",
              table("Group", "R", "F", "C", "R / C", "F / C", "F vs R", "F wins vs R"),
              table("---", *(["---:"] * 7))]
    for scope, ids in GROUPS:
        group = [rounds[i - 1] for i in ids]
        rc, fc, fr = [gm(r[f"{a}_over_{b}_score"] for r in group) for a, b in PAIRS]
        lines.append(table(scope, *(f"{median(r[k + '_score'] for r in group):.4f}" for k in "RFC"),
                           f"{rc:.2%}", f"{fc:.2%}", f"{fr - 1:+.2%}",
                           f"{sum(r['F_score'] > r['R_score'] for r in group)}/{len(group)}"))
    lines += ["", "## Where elapsed time differs", "",
              "Each duration ratio divides the first browser’s time by the second’s. A value above 1 means the first took longer. "
              "Each suite has equal weight. We sum actions within each suite and iteration, average ten iterations per "
              "session, then take geometric means of paired ratios across suites and rounds.", "",
              table("Group", "Phase", "R / C time", "F / C time", "F / R time"), table("---", "---", "---:", "---:", "---:")]
    for scope, ids in GROUPS:
        times = times_row(ms, ids, None)
        for phase in PHASES:
            lines.append(table(scope, phase.capitalize(), *(ratio(times[f"{a}_over_{b}_{phase}_time"]) for a, b in PAIRS)))
    lines += ["", "## Hypothetical phase swaps", "",
              "Each column combines synchronous durations from one browser and asynchronous durations from the other, "
              "matched by round, iteration, suite and action. We recompute all 20 suite totals and average the ten iteration scores. "
              "These calculations cannot predict a browser score. The phases interact, and asynchronous work includes script and scheduling.", "",
              table("Host", "Round", "F sync + C async (hypothetical)", "C sync + F async (hypothetical)"),
              table("---", "---:", "---:", "---:")]
    for r in rounds:
        lines.append(table(r["host"], r["round"], f"{r['hypothetical_F_sync_C_async']:.4f}",
                           f"{r['hypothetical_C_sync_F_async']:.4f}"))
    lines += ["", "## Suite time across six paired rounds", "",
              table("Suite", "R / C total", "F / C total", "F / R total", "F / C sync", "F / C async"),
              table("---", *(["---:"] * 5))]
    for s in sorted((r for r in suites if r["scope"] == "Combined"), key=lambda r: -r["F_over_C_total_time"]):
        lines.append(table(s["suite"], *(ratio(s[k]) for k in (
            "R_over_C_total_time", "F_over_C_total_time", "F_over_R_total_time", "F_over_C_sync_time", "F_over_C_async_time"))))
    lines += ["", f"[Sessions]({STEM}.csv) · [Paired rounds]({STEM}-rounds.csv) · [Suite durations]({STEM}-suites.csv) · "
              f"[Action durations]({STEM}-actions.csv)", "",
              "The duration files show each round, each host and both hosts combined. Each action is summarized on its own. "
              "Grouped durations use geometric means across rounds. Ratios with a zero denominator are blank. "
              "Phase summaries can differ from the score ratios because the benchmark computes a score separately for each iteration.", "",
              "## Checks and provenance", "",
              "All 18 session scores were recomputed from 180 distinct iterations, each with the same ordered 20 suites and 58 actions. "
              "Checks covered both phase durations, all totals, the geometric mean, displayed scores and screenshot dimensions. "
              "The [harness](https://github.com/sanderlingbrowser/sanderling/blob/b40c41a/tools/bench_reference_linux.py) "
              "defines the execution order. Archive arguments identify the two hosts. The Chrome reference used WebDriver "
              "and Sanderling used MCP. Two hosts give limited information about other machines.", "",
              "Each Chrome session’s X11 log had one nonzero active window ID throughout, with a Chrome window class "
              "and positive process ID. The [collector](https://github.com/sanderlingbrowser/sanderling/blob/b40c41a/tools/bench_references.py) "
              "checked that process’s executable on the host. It required page visibility, a stable viewport and document "
              "focus at checks during the run. Chrome could report lost document focus on the summary page only after all "
              "ten iterations had completed. The archives contain native window events. Page focus checks ran on the host.", ""]
    for i, h in enumerate(hosts, 1):
        lines.append(f"- Host {i} used {h['cpu']} on runner image {h['image']}. Archive SHA-256 was {h['archive']}.")
    lines += ["", f"Both hosts used ChromeDriver {hosts[0]['driver']} and reported identical executable hashes.", "",
              table("Executable", "SHA-256"), table("---", "---")]
    for key in ("R", "F", "C", "driver"):
        lines.append(table(key, hosts[0]["hashes"][key]))
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("directory", nargs="?", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    if args.output and args.directory:
        parser.error("Use either the directory argument or --output")
    out = args.output or args.directory or DEFAULT_DIR
    hosts, sessions, timings = load([args.first, args.second])
    rounds, suites, actions, ms = calculate(sessions, timings)
    text = report(hosts, rounds, suites, ms)
    out.mkdir(parents=True, exist_ok=True)
    for suffix, rows in (("", sessions), ("-rounds", rounds), ("-suites", suites), ("-actions", actions)):
        with (out / f"{STEM}{suffix}.csv").open("w", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    target = out / f"{STEM}.md"
    target.write_text(text, encoding="utf8")
    print("Verified 18 sessions, 6 Chrome window logs, 180 iterations and 10,440 actions")
    print(target)


if __name__ == "__main__":
    main()
