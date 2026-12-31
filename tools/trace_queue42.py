"""Unscored queue observation on C. No alternative winner is ever executed in place of the original."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

from review_combined_calls import ACTION_LIST, UPSTREAM, check, parse, read_zip

PIN = "79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d"
PAGES = ["pricing", "reports", "speedometer"]
CLOCK = r'''
fn stamp42() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_nanos() as u64
}

macro_rules! event42 {
    ($($x:expr),+) => {{
        let mut line = std::format!("Q42 {}", std::process::id());
        use std::fmt::Write as _;
        $(let _ = write!(line, " {}", $x);)+
        line.push('\n');
        let _ = std::io::Write::write_all(&mut std::io::stderr().lock(), line.as_bytes());
    }};
}
'''


def instrument():
    machine = Path("js/crates/j8executor/src/machine.rs")
    tier = Path("js/crates/j8cranelift/src/lib.rs")
    check(subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == PIN, "Wrong source")
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", machine, tier], check=True)
    src = {p: p.read_text(encoding="utf8") for p in (machine, tier)}

    def edit(p, old, new):
        check(src[p].count(old) == 1, f"Expected one {old!r}")
        src[p] = src[p].replace(old, new)

    # Process-local IDs never contain a pointer. Reading a cached job leaves id zero.
    edit(machine, "/// A function to compile, for any thread.", CLOCK + """
std::thread_local! {
    static POLL42: core::cell::Cell<u32> = const { core::cell::Cell::new(196613) };
}

/// A function to compile, for any thread.""")
    edit(machine, "pub struct MachineJob {", "pub struct MachineJob {\n    pub qid42: u64,")
    edit(machine, "pub(crate) struct Heat {", "pub(crate) struct Heat {\n    qid42: Cell<u64>,")
    edit(machine, "Self { batched: Cell::new(0)", "Self { qid42: Cell::new(0), batched: Cell::new(0)")
    edit(machine, "let job = MachineJob { shelf:", """static NEXT42: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);
        let qid42 = NEXT42.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        heat.qid42.set(qid42);
        let job = MachineJob { qid42, shelf:""")
    edit(machine, "let mut machine = Some(machine);", """let ok42 = machine.is_some();
        let mut machine = Some(machine);""")
    key = "self.made.get_or_init(|| machine.take().unwrap_or_default());"
    edit(machine, key, key + '\n        event42!("R", self.qid42, stamp42(), ok42 as u8);')
    key = "let Stage::Asked(made) = &*stage else { return };"
    edit(machine, key, key + """
        let seed42 = POLL42.get().wrapping_mul(1664525).wrapping_add(1013904223);
        POLL42.set(seed42);
        let sample42 = (seed42 >> 28 == 0 && heat.qid42.get() != 0).then(stamp42);""")
    key = "                    t.hurry(MachineJob::key_of(made));\n                }"
    edit(machine, key, key + """
                if let Some(at) = sample42 {
                    event42!("P", heat.qid42.get(), at, looks, stamp42());
                }""")
    key = "made.get_or_init(|| machine);"
    edit(machine, key, "heat.qid42.set(0);\n                " + key)
    key = "let entries = machine.entries.iter().copied()"
    edit(machine, key, """if heat.qid42.get() != 0 {
                    event42!("A", heat.qid42.get(), stamp42(), heat.looks.get());
                }
                """ + key)

    # The worker stores its decision in TLS before releasing the existing queue lock.
    # No formatting or I/O in the lock. Keep the real min_by_key and remove(i) unchanged.
    key = "impl Tier for Cranelift {"
    edit(tier, key, CLOCK + """
std::thread_local! {
    static PICK42: std::cell::Cell<[u64; 11]> = const { std::cell::Cell::new([0; 11]) };
}
""" + key)
    key = "let key = job.key();"
    edit(tier, key, key + """
        let id42 = job.qid42;
        let class42 = (job.again as u8) + 2 * (self.behind as u8);""")
    key = "match job.is_wanted().then(|| c.script(isa, &job)).flatten() {"
    edit(tier, key, """match {
            let start42 = stamp42();
            let wanted42 = job.is_wanted();
            let compiled42 = wanted42.then(|| c.script(isa, &job)).flatten();
            let finish42 = stamp42();
            event42!("W", id42, start42, finish42, wanted42 as u8, compiled42.is_some() as u8);
            compiled42
        } {""")
    edit(tier, "let accepted = Workers::take(Waiting::new(key, work, job));", """let mut at42 = 0;
        let waiting42 = Waiting { id42, demand42: (class42 == 0).then_some(0), ..Waiting::new(key, work, job) };
        let accepted = Workers::take42(waiting42, &mut at42);
        event42!("E", id42, at42, class42, insns, work, accepted as u8);""")
    edit(tier, "            job.work /= 4;", """            if job.work == 0 && let Some(n) = &mut job.demand42 {
                *n = n.saturating_add(1);
            }
            job.work /= 4;""")
    edit(tier, "struct Waiting {", "struct Waiting {\n    id42: u64,\n    demand42: Option<u8>,")
    edit(tier, "Self { key, work, since:", "Self { id42: 0, demand42: None, key, work, since:")
    edit(tier, "struct Workers {", "struct Workers {\n    order42: u64,\n    ordinary42: bool,")
    edit(tier, "Mutex::new(Workers { jobs:", "Mutex::new(Workers { order42: 0, ordinary42: false, jobs:")
    key = "fn take(job: Waiting) -> bool {"
    edit(tier, key, key + """
        Self::take42(job, &mut 0)
    }

    fn take42(job: Waiting, at: &mut u64) -> bool {""")
    edit(tier, "workers.jobs.push(job);", "*at = stamp42();\n        workers.jobs.push(job);")
    key = "        Some(self.jobs.remove(i).job)"
    edit(tier, key, """        let eligible = |j: &Waiting| j.work == 0 && j.demand42.is_some();
        let old = &self.jobs[i];
        let rank = old.rank(now);
        let mut alt = old;
        let mut peers42 = 0;
        if eligible(old) {
            for candidate in &self.jobs[i+1..] {
                if candidate.rank(now) != rank { continue; }
                if !eligible(candidate) { break; }
                peers42 += 1;
                if candidate.demand42 > alt.demand42 { alt = candidate; }
            }
        }
        let limited = if self.ordinary42 {old} else {alt};
        self.order42 += 1;
        PICK42.set([self.order42, stamp42(), old.id42, alt.id42, limited.id42,
            self.ordinary42 as u64, old.demand42.unwrap_or(0) as u64, alt.demand42.unwrap_or(0) as u64,
            self.jobs.len() as u64, old.work as u64, peers42]);
        self.ordinary42 = old.id42 != limited.id42;
""" + key)
    key = "            // A function that Cranelift fails on stays with the interpreter."
    # Log after releasing the mutex. W measures the compilation separately from dequeue overhead.
    edit(tier, key, """            let [seq, at, old, alt, limited, ordinary, first, second, depth, work, peers] = PICK42.get();
            event42!("D", seq, at, old, alt, limited, ordinary, first, second, depth, work, peers);
""" + key)
    for p, data in src.items():
        p.write_text(data, encoding="utf8")


def collect(app, root):
    import bench_engine
    from trace_keys39 import speedometer_run, page_run
    app = app.resolve(strict=True)
    details = dict(sha256=sha256(app.read_bytes()).hexdigest(), pages={})
    for name in PAGES:
        out = root / name
        out.mkdir()
        with tempfile.TemporaryDirectory() as temp:
            child = Path(temp) / "page.log"
            try:
                if name == "speedometer":
                    stderr, meta = speedometer_run(app, out / "official", child, out)
                else:
                    html, _, answers = bench_engine.workload(name)
                    stderr, meta = page_run(app, html, answers, child)
            finally:
                (out / "page.log").write_bytes(child.read_bytes() if child.exists() else b"")
        (out / "browser.log").write_bytes(stderr)
        details["pages"][name] = meta
    (root / "run.json").write_text(json.dumps(details, indent=2))



def windows(files, meta):
    from bench_speedometer import verify
    from trace_keys39 import partition
    raw = parse(files["speedometer/official/raw.json"])
    labels = [(s, list(d["tests"])) for s, d in raw[0]["tests"].items()]
    check(sha256(json.dumps(labels).encode()).hexdigest() == ACTION_LIST, "Wrong suites")
    verify(raw, dict(labels))
    target = files["speedometer/windows.json"]
    check(meta == dict(revision=UPSTREAM, actions=580, iterations=10,
                       windows_sha256=sha256(target).hexdigest()), "Wrong workload")
    data = parse(target)
    check(0 <= data["clock_drift_us"] < 10000, "Clock jump")
    origin, entries = parse(files["speedometer/official/timeline.json"])
    expected = {f"{s}.{a}-{p}": (s, a, p) for s, actions in labels for a in actions for p in ("sync", "async")}
    hits, rebuilt = Counter(), []
    for name, start, ms in entries:
        if name in expected:
            rebuilt.append([round((origin+start)*1000), round((origin+start+ms)*1000), *expected[name], hits[name]])
            hits[name] += 1
    check(data["windows"] == rebuilt and len(hits) == 116 and set(hits.values()) == {10}, "Timeline mismatch")
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "windows.json").write_bytes(target)
        return partition(Path(t))


def decode(raw):
    check(b"panicked at" not in raw and b"network error:" not in raw, "Browser error")
    records = defaultdict(lambda: dict(jobs=defaultdict(dict), decisions={}, polls=[]))
    seen = 0
    for line in raw.splitlines():
        if not line.startswith(b"Q42 "):
            continue
        seen += 1
        _, pid, kind, *args = line.decode("ascii").split()
        check(len(args) == dict(E=6, D=11, W=5, R=3, A=3, P=4)[kind]
              and all(v.isdigit() for v in [pid, *args]), "Malformed event")
        proc = records[int(pid)]
        key, *values = map(int, args)
        check(key > 0, "Bad job or decision identifier")
        if kind == "P":
            proc["polls"].append((key, *values))
        elif kind == "D":
            check(key not in proc["decisions"], "Duplicate decision")
            proc["decisions"][key] = values
        else:
            events = proc["jobs"][key]
            check(kind not in events, "Duplicate job event")
            events[kind] = values
    check(seen == raw.count(b"Q42 "), "Interleaved events")
    return records


def analyze(proc, where, add):
    jobs, decisions, polls = proc["jobs"], proc["decisions"], proc["polls"]
    old_at, opportunities, limited_at, demand = {}, {}, {}, {}
    ordinary, prev = 0, 0
    for seq in range(1, len(decisions)+1):
        t, old, alt, limited, turn, first, second, depth, work, peers = decisions[seq]
        check(t >= prev and 0 <= peers < depth and 0 <= first <= second <= 255,
              "Invalid queue record")
        check(turn == ordinary and limited == (old if turn else alt), "Invalid shadow turn")
        ordinary, prev = int(old != limited), t
        if old:
            check(old not in old_at, "Duplicate real dequeue")
            old_at[old] = t
            demand[old] = first
        if peers:
            check(old and work == 0 and jobs[old]["E"][1] == 0, "Invalid tie")
        if old != alt:
            enqueued, kind, _, _, taken = jobs[alt]["E"]
            check(peers and first < second and alt not in old_at and enqueued <= t and kind == 0 and taken,
                  "Invalid alternate winner")
            opportunities.setdefault(alt, t)
            if old != limited:
                limited_at.setdefault(alt, t)
        else:
            check(first == second, "Changed demand for same job")
    check(set(old_at) <= jobs.keys(), "Missing enqueue")

    def delta(end, start):
        return (end - start) / 1000 if end and start else None

    def status(query, t):
        # A missing dequeue may be a truncated final record. Count it as unresolved.
        _, d, start, finish, wanted, ready = query
        if not d:
            return "unresolved"
        if t < d:
            return "queued"
        if not start:
            return "worker_unresolved"
        if t < start:
            return "worker_before_compile"
        if t < finish:
            return "compiling" if wanted else "checking_interest"
        if not ready:
            return "publication_unresolved"
        if t < ready:
            return "awaiting_publication"
        return "after_ready"

    timelines = {}
    for k, events in sorted(jobs.items()):
        e, kind, units, initial, accepted = events["E"]
        d = old_at.get(k)
        s, f, wanted, emitted = events.get("W", [None]*4)
        r, ready = events.get("R", [None]*2)
        a, looks = events.get("A", [None]*2)
        check(e > 0 and initial == units * (1, 4, 4, 16)[kind] and accepted in (0, 1), "Invalid enqueue")
        check(not d or accepted and e <= d, "Bad dequeue")
        check(not s or d and d <= s <= f and 0 <= emitted <= wanted <= 1, "Bad worker timestamps")
        check(not r or f and f <= r and 0 <= ready <= emitted, "Bad publication")
        # A can race the worker's post-publication log. Retain a signed lag.
        check(not a or f and f <= a and emitted and ready != 0 and looks <= 8, "Bad adoption")
        timelines[k] = (e, d, s, f, wanted, r)
        add("jobs", where(e), job=k, kind=kind, insns=units, accepted=accepted, enqueue=e, dequeue=d,
            start=s, finish=f, wanted=wanted, compiled=emitted, publication=r, ok=ready, adoption=a, looks=looks,
            wait_us=delta(d, e), worker_start_us=delta(s, e), handoff_us=delta(s, d), compile_us=delta(f, s),
            publish_us=delta(r, f), total_us=delta(r, e), uptake_us=delta(a, r), adoption_us=delta(a, e),
            raw_alt=opportunities.get(k), limited_alt=limited_at.get(k))

    active = defaultdict(list)
    for k, t, looks, end in polls:
        q = timelines[k]
        check(q[0] <= t <= end and looks <= 8, "Invalid poll")
        phase = status(q, t)
        if phase != status(q, end):
            phase = "straddled"
        if phase == "queued":
            active[k].append((t, end))
        add("polls", where(t, end), job=k, kind=jobs[k]["E"][1], at=t, end=end, looks=looks,
            phase=phase, prior_raw=opportunities.get(k, t) < t, prior_limited=limited_at.get(k, t) < t)

    first_raw, first_limited = set(), set()
    for seq, (t, old, alt, limited, turn, first, second, depth, work, peers) in sorted(decisions.items()):
        d = old_at.get(alt) if alt != old else None
        later = [end for p, end in active[alt] if p > t] if d else []
        extra = demand[alt] - second if d else None
        check(extra is None or extra >= 0, "Demand counter decreased")
        add("decisions", where(t), seq=seq, at=t, actual=old, raw=alt, limited=limited, ordinary=turn,
            actual_extra=first, raw_extra=second, depth=depth, work=work, tied_peers=peers,
            first_raw=alt not in first_raw and old != alt, first_limited=alt not in first_limited and old != limited,
            extra_later_min=extra, saturated=bool(d and demand[alt] == 255),
            alt_actual_dequeue=d, residual_us=delta(d, t), later_sampled_queued=len(later),
            later_sampled_same_window=sum(where(t, end)[0] == "inside_action" for end in later),
            alt_adopted=alt != old and "A" in jobs[alt])
        if old != alt:
            first_raw.add(alt)
        if old != limited:
            first_limited.add(alt)


def stats(data, include):
    jobs, decisions, polls = ([r for r in data[table] if include(r)] for table in ("jobs", "decisions", "polls"))
    def ids(rows):
        return {(r["pid"], r["raw"]) for r in rows}
    def describe(rows, key):
        values = [j[key] for j in rows if j[key] is not None]
        return dict(n=len(values), median=median(values) if values else None)
    def changed(key):
        rows = [d for d in decisions if d[key] != d["actual"]]
        unique = {}
        for d in rows:
            unique.setdefault((d["pid"], d["raw"]), d)
        return dict(decisions=len(rows), distinct_jobs=len(unique),
                    adopted=len(ids(d for d in rows if d["alt_adopted"])),
                    missing_dequeue=len(ids(d for d in rows if d["alt_actual_dequeue"] is None)),
                    later_hurry_min=len(ids(d for d in rows if d["extra_later_min"])),
                    later_queued_sample=len(ids(d for d in rows if d["later_sampled_queued"])),
                    later_sample_same_action=len(ids(d for d in rows if d["later_sampled_same_window"])),
                    residual_us=describe(unique.values(), "residual_us"))
    fg = [j for j in jobs if j["kind"] == 0]
    return dict(enqueues=len(jobs), foreground_first=len(fg), rejected=sum(not j["accepted"] for j in jobs),
                censored=dict(waiting=sum(bool(j["accepted"] and not j["dequeue"]) for j in jobs),
                              worker=sum(bool(j["dequeue"] and not j["finish"]) for j in jobs),
                              publication=sum(bool(j["finish"] and not j["publication"]) for j in jobs),
                              adoption=sum(bool(j["ok"] and not j["adoption"]) for j in jobs)),
                first_us={key: describe(fg, key+"_us") for key in
                          ("wait", "worker_start", "handoff", "compile", "publish", "total", "uptake", "adoption")},
                decisions=len(decisions), script=sum(bool(d["actual"]) for d in decisions),
                eligible_ties=sum(bool(d["tied_peers"]) for d in decisions),
                raw=changed("raw"), ordinary_shadow=changed("limited"),
                sampled_misses=len(polls), phases=Counter(p["phase"] for p in polls),
                first_phases=Counter(p["phase"] for p in polls if p["kind"] == 0),
                capped_first_phases=Counter(p["phase"] for p in polls if p["kind"] == 0 and p["looks"] == 8))


def review(source, out):
    files = ({p.relative_to(source).as_posix(): p.read_bytes() for p in source.rglob("*") if p.is_file()}
             if source.is_dir() else read_zip(source))
    verified = set()
    for line in files["evidence.sha256"].decode().splitlines():
        digest, name = line.split("  ", 1)
        name = name.removeprefix("./")
        check(name not in verified and sha256(files[name]).hexdigest() == digest, f"Bad digest for {name}")
        verified.add(name)
    check(verified == {k for k in files if not k.startswith("analysis/") and k != "evidence.sha256"},
          "Manifest mismatch")
    check(files["revision.txt"].decode().strip() == PIN and files["benchmark.txt"].decode().strip() == UPSTREAM,
          "Source mismatch")
    meta = parse(files["run.json"])
    check(meta["sha256"] == files["executables.txt"].decode().split()[0], "Wrong executable")
    info = meta["pages"]
    check(info["pricing"]["answers"] == [1771685, 35433700]
          and info["reports"]["answers"] == [[6000, 1000, 2000, 600]], "Incorrect navigation answers")
    locate = windows(files, info["speedometer"])
    summary = dict(scope="No score. Timing is for an instrumented process only. All actual selections use C. "
                   "Shadow ordinary turns alternate only after a change on the original queues. Jobs can recur. "
                   "Residuals are observed waits after the first opportunity in each group, never additive gains. "
                   "Hurry increases after a choice are lower bounds due to saturation. Polls sample 1/16 misses in expectation. "
                   "Jobs grouped by enqueue, choices by dequeue, polls by full check interval. "
                   "Only page events in a single guarded official action are included in inside_action. "
                   "Boundary and overlapping windows stay unresolved. Coincident activity may be unrelated. "
                   "Targeted pages include startup and teardown. Blank timestamps are censored. All event timestamps are Unix ns.",
                   pages={})
    tables = dict(jobs=[], decisions=[], polls=[])
    for name in PAGES:
        page = summary["pages"][name] = {}
        for channel in ("page", "browser"):
            def where(t, end=None):
                if name != "speedometer":
                    return "whole_process", None
                if channel != "page":
                    return "browser", None
                return locate(t // 1000, ((end or t)+999) // 1000)

            data = {k: [] for k in tables}
            for pid, proc in sorted(decode(files[f"{name}/{channel}.log"]).items()):
                def add(table, when, **kwargs):
                    part, detail = when
                    suite, phase, iteration = detail or ("", "", "")
                    data[table].append(dict(name=name, channel=channel, pid=pid, scope=part, suite=suite,
                                            action_phase=phase, iteration=iteration, **kwargs))
                analyze(proc, where, add)
            page[channel] = {"all": stats(data, lambda row: True)}
            if name == "speedometer" and channel == "page":
                for group in ("inside_action", "boundary_or_gap", "outside_actions"):
                    page[channel][group] = stats(data, lambda r: r["scope"] == group)
                for group in ("sync", "async"):
                    page[channel][group] = stats(data, lambda r: r["action_phase"] == group)
                inside = page[channel]["inside_action"]
                check(inside["script"] and inside["sampled_misses"], "No timed JS queue exposure")
            for table, items in data.items():
                tables[table].extend(items)
        check(any(v["all"]["script"] for v in page.values()), f"No worker activity for {name}")

    out.mkdir(parents=True)
    for name, rows in tables.items():
        with (out / (name + ".csv")).open("w", newline="", encoding="utf8") as sink:
            writer = csv.DictWriter(sink, list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary["pages"]["speedometer"]["page"]["inside_action"], indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(required=True, dest="cmd")
    commands.add_parser("instrument")
    for action in ("run", "review"):
        parser = commands.add_parser(action)
        parser.add_argument("source", type=Path)
        parser.add_argument("out", type=Path)
    args = cli.parse_args()
    if args.cmd == "review":
        review(args.source, args.out)
    else:
        check(sys.platform == "linux" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted Linux only")
        if args.cmd == "instrument":
            instrument()
        else:
            collect(args.source, args.out)
