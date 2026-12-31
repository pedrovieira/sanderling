"""Hosted W diagnostic. Keep both real typed IPC paths. Offline replay accepts the results ZIP."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import mean, median
import subprocess
import sys
import tempfile
import threading
import zlib

import review_display39 as display
from review_combined_calls import UPSTREAM, check, parse, read_zip

W = "45c4b10be6f8ce4ddcad5684e91c78c9f7a8ad81"
CONTROL = "a7205d81debfd2a96c7b0b5b8265705b32691c3393979b09f82a7f417dc0348c"
RELEASE = "caf26c3413da9a7a10f5637a0e47ad2d321b7e9c5ee84053a7aefe9c574f4f7e"

IPC = r'''
// Scoped to the data call alone, excluding the control and metadata channels.
std::thread_local! {
    static TIMER44: std::cell::Cell<Option<fn() -> u64>> = const { std::cell::Cell::new(None) };
    static TIMES44: std::cell::Cell<[u64; 7]> = const { std::cell::Cell::new([0; 7]) };
}

pub fn measure44<T>(clock: fn() -> u64, call: impl FnOnce() -> T) -> (T, [u64; 7]) {
    TIMES44.set([0; 7]);
    TIMER44.set(Some(clock));
    let result = call();
    TIMER44.set(None);
    (result, TIMES44.get())
}
'''

API = r'''
pub fn clock44() -> u64 {
    use servo_base::cross_process_instant::CrossProcessInstant as Clock;
    (Clock::now() - Clock::epoch()).whole_nanoseconds() as u64
}

pub fn emit44(kind: &str, info: &PaintDisplayListInfo, fields: &[u64], measured: [u64; 7]) {
    use std::sync::atomic::{AtomicU64, Ordering};
    static SEQ: AtomicU64 = AtomicU64::new(0);
    let serial = SEQ.fetch_add(1, Ordering::Relaxed) + 1;
    let id = info.pipeline_id;
    let line = format!("WIRE44 {} {} {} {} {} {} {:?} {:?}\n",
        std::process::id(), serial, kind, id.0, id.1, info.epoch.0, fields, measured);
    let _ = std::io::Write::write_all(&mut std::io::stderr().lock(), line.as_bytes());
}
'''


def instrument():
    check(subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == W, "Wrong source")
    ipc = Path("engine/ipc-channel/src/ipc.rs")
    base = Path("engine/servo-base/generic_channel/mod.rs")
    api = Path("engine/servo-paint-api/lib.rs")
    paint = Path("engine/servo-paint/painter.rs")
    perf = Path("engine/servo-script/dom/performance/performance.rs")
    src = {p: p.read_text() for p in (ipc, base, api, paint, perf)}
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", *src], check=True)

    def edit(p, key, replacement):
        check(src[p].count(key) == 1, f"Source mismatch at {p} {key}")
        src[p] = src[p].replace(key, replacement)

    # As in trace_display39, capture the native timestamps before DOM rounding.
    key = "        // Step 12. Return entry.\n        Ok(entry)\n    }\n\n    /// <https://w3c.github.io/user-timing/#dom-performance-clearmeasures>"
    edit(perf, key, """        let ns39 = |t: CrossProcessInstant| (t - CrossProcessInstant::epoch()).whole_nanoseconds();
        let _ = std::io::Write::write_all(&mut std::io::stderr().lock(),
            format!("MEASURE39 {} {} {} {}\\n", std::process::id(), ns39(self.time_origin),
                    ns39(start_time), ns39(end_time)).as_bytes());
""" + key)
    key = "        since_unix_epoch(self.time_origin).to_dom_high_res_time_stamp()"
    edit(perf, key, """        let wall39 = since_unix_epoch(self.time_origin);
        let _ = std::io::Write::write_all(&mut std::io::stderr().lock(),
            format!("ORIGIN39 {} {} {}\\n", std::process::id(),
                    (self.time_origin - CrossProcessInstant::epoch()).whole_nanoseconds(),
                    wall39.whole_nanoseconds()).as_bytes());
        wall39.to_dom_high_res_time_stamp()""")

    src[ipc] += IPC
    src[api] += API
    src[base] += "\npub use ipc_channel::ipc::measure44;\n"
    key = "                    let bytes = postcard::to_stdvec(&data).map_err(SerDeError)?;"
    edit(ipc, key, """                    let timer44 = TIMER44.get();
                    let t44 = timer44.map_or(0, |clock| clock());
""" + key + """
                    let u44 = timer44.map_or(0, |clock| clock());""")
    key = """                    Ok(self.os_sender.send(
                        &bytes[..],
                        os_ipc_channels,
                        os_ipc_shared_memory_regions,
                    )?)"""
    edit(ipc, key, """                    let v44 = timer44.map_or(0, |clock| clock());
                    self.os_sender.send(
                        &bytes[..],
                        os_ipc_channels,
                        os_ipc_shared_memory_regions,
                    )?;
                    if let Some(clock) = timer44 {
                        TIMES44.set([t44, u44, v44, clock(), bytes.len() as u64,
                            bytes.capacity() as u64, OsIpcSender::get_max_fragment_size() as u64]);
                    }
                    Ok(())""")
    key = "                    let result = postcard::from_bytes(&self.data).map_err(|e| e.into());"
    edit(ipc, key, """                    let timer44 = TIMER44.get();
                    let t44 = timer44.map_or(0, |clock| clock());
""" + key + """
                    if let Some(clock) = timer44 {
                        TIMES44.set([t44, clock(), 0, 0, self.data.len() as u64,
                            self.data.capacity() as u64, OsIpcSender::get_max_fragment_size() as u64]);
                    }""")
    key = "        let (display_list_data, display_list_descriptor) = list.into_data();"
    edit(api, key, "        let start44 = clock44();\n" + key)
    for name, key in (
        ("control", "        if let Err(e) = self.0.send(PaintMessage::SendDisplayList {"),
        ("metadata", "        if let Err(error) = display_list_info_sender.send(display_list_info.clone()) {"),
        ("data", "        let display_list_data = SerializableDisplayListPayload {"),
    ):
        edit(api, key, "        let " + name + "44 = clock44();\n" + key)
    key = """        if let Err(error) = display_list_data_sender.send(display_list_data) {
            warn!("Error sending display list: {error}");
        }"""
    edit(api, key, """        let items44 = display_list_data.items_data.len() as u64;
        let capacity44 = display_list_data.items_data.capacity() as u64;
        let tree44 = display_list_data.spatial_tree.len() as u64;
        let (sent44, measured44) = generic_channel::measure44(clock44, || {
            display_list_data_sender.send(display_list_data)
        });
        let end44 = clock44();
        emit44("S", display_list_info, &[items44, tree44, capacity44, start44, control44,
            metadata44, data44, end44, sent44.is_ok() as u64], measured44);
        if let Err(error) = sent44 {
            warn!("Error sending display list: {error}");
        }""")
    for key in ('warn!("Error sending display list: {}", e);',
                'warn!("Error sending display list info: {error}. Not sending the rest");'):
        edit(api, key, 'eprintln!("FAIL44 control or metadata");\n            ' + key)
    key = """        let Ok(display_list_data) = display_list_data_receiver.recv() else {
            return log::error!("Could not receive display list data");
        };"""
    edit(paint, key, """        let start44 = paint_api::clock44();
        let (received44, measured44) = servo_base::generic_channel::measure44(
            paint_api::clock44, || display_list_data_receiver.recv());
        let end44 = paint_api::clock44();
        let Ok(display_list_data) = received44 else {
            eprintln!("FAIL44 receive");
            return log::error!("Could not receive display list data");
        };
        paint_api::emit44("R", &display_list_info, &[display_list_data.items_data.len() as u64,
            display_list_data.spatial_tree.len() as u64, start44, end44], measured44);""")
    key = 'return log::error!("Could not receive display list info");'
    edit(paint, key, 'eprintln!("FAIL44 metadata");\n            ' + key)
    for path, data in src.items():
        path.write_text(data)


def collect(root):
    import bench_targeted as fixture
    from trace_keys39 import speedometer_run
    check(root == Path("results"), "Fixture output path")
    apps = {label: Path("engines") / label / "sanderling" for label in ("W", "D")}
    check(sha256(apps["W"].read_bytes()).hexdigest() == CONTROL, "Wrong W control")
    fixture.compare(apps, rgb=True)
    geometry = (root / "geometry-mutations.js").read_text()
    with fixture.HTTPServer(("127.0.0.1", 0), fixture.Page) as server:
        server.pages = {"/": b"<!doctype html><title>Geometry</title><body></body>"}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for label, app in apps.items():
                with (root / f"geometry-{label}.log").open("wb") as log:
                    env = dict(os.environ, SANDERLING_PAGE_ERRORS=str((root / f"geometry-{label}-page.log").resolve()))
                    with subprocess.Popen([str(app.resolve()), "--mcp"], env=env, stdin=subprocess.PIPE,
                                          stdout=subprocess.PIPE, stderr=log, encoding="utf8", text=True) as proc:
                        try:
                            browser = fixture.Browser(proc)
                            browser.call("open", url=f"http://127.0.0.1:{server.server_port}/")
                            snapshot = browser.evaluate(geometry)
                            check(len(parse(snapshot)["rows"]) == 59, "Geometry mutation coverage")
                            (root / f"geometry-{label}.json").write_text(snapshot)
                        finally:
                            proc.stdin.close()
                            try:
                                proc.wait(timeout=35)
                            except subprocess.TimeoutExpired:
                                proc.kill()
                                raise
                    check(proc.returncode == 0, "Geometry browser failed")
        finally:
            server.shutdown()
    check((root / "geometry-W.json").read_bytes() == (root / "geometry-D.json").read_bytes(), "Geometry mismatch")
    app = apps["D"].resolve()
    with tempfile.TemporaryDirectory() as tmp:
        child = Path(tmp) / "child.log"
        try:
            log, info = speedometer_run(app, root / "official", child, root)
        finally:
            if child.exists():
                (root / "page.log").write_bytes(child.read_bytes())
    (root / "browser.log").write_bytes(log)
    info.update(executable=sha256(app.read_bytes()).hexdigest(), viewport=[1280, 900, 1])
    (root / "run.json").write_text(json.dumps(info, indent=2))


def eligible(items, spatial):
    return 128*1024 <= items <= 512*1024**2 and spatial <= min(items//8, 64*1024)


def length_prefix(n):
    return max(1, (n.bit_length()+6)//7)


def events(page, browser):
    import re
    streams, sends, receives = defaultdict(set), [], []
    for channel, log in (("page", page), ("browser", browser)):
        check(not any(s in log for s in (b"panicked at", b"network error:", b"FAIL44 ")), "Browser or IPC failure")
        for line in log.splitlines():
            if b"WIRE44 " not in line:
                continue
            m = re.fullmatch(rb"WIRE44 (\d+) (\d+) ([SR]) (\d+) (\d+) (\d+) (\[.*?\]) (\[.*\])", line)
            check(m, "Interleaved payload record")
            pid, seq = int(m[1]), int(m[2])
            check(seq not in streams[pid], "Duplicate sequence number")
            streams[pid].add(seq)
            fields, timing = parse(m[7]), parse(m[8])
            check(all(type(v) is int and v >= 0 for v in fields+timing), "Invalid measurements")
            begin, end, os_start, os_end, wire, capacity, threshold = timing
            items, tree = fields[:2]
            raw = items+tree
            check(0 < threshold and capacity >= wire == raw+length_prefix(items)+length_prefix(tree),
                  "Typed packet length mismatch or instrumentation failed")
            r = dict(channel=channel, pid=pid, seq=seq, pipeline=f"{int(m[4])}.{int(m[5])}", epoch=int(m[6]),
                     items=items, spatial=tree, raw=raw, wire=wire, wire_capacity=capacity, threshold=threshold,
                     prefixes=wire-raw, eligible=eligible(items, tree))
            if m[3] == b"S":
                _, _, item_cap, start, control, metadata, data, done, ok = fields
                check(ok == 1 and item_cap >= items and 0 < start <= control <= metadata <= data <= begin
                      <= end <= os_start <= os_end <= done and start < done, "Invalid sender record")
                r.update(start=start, end=done, item_capacity=item_cap, needs_reserve=item_cap < raw,
                         setup_ns=control-start, control_ns=metadata-control, metadata_ns=data-metadata,
                         encode_ns=end-begin, os_send_ns=os_end-os_start, os_start=os_start,
                         other_ns=begin-data+os_start-end+done-os_end)
                sends.append(r)
            else:
                _, _, start, done = fields
                check(os_start == os_end == 0 and 0 < start <= begin <= end <= done, "Invalid receiver record")
                r.update(start=begin, end=end, recv_start=start, recv_done=done, receive_to_decode_ns=begin-start,
                         decode_ns=end-begin, observed_capacity_matches=capacity == max(threshold, wire),
                         trim_estimate=max(threshold, raw)-items > min(items//8, 64*1024))
                receives.append(r)
    for pid, seqs in streams.items():
        check(min(seqs) == 1 and max(seqs) == len(seqs), f"Lost records for PID {pid}")
    check(sends and receives and all(r["channel"] == "page" for r in sends)
          and all(r["channel"] == "browser" for r in receives), "Expected cross-process display payloads")

    # A repeated key is ambiguous. Keep it in timing and count it separately in pairing evidence.
    def indexed(rows):
        result = defaultdict(list)
        for row in rows:
            result[row["pipeline"], row["epoch"]].append(row)
            row["peer_seq"] = row["peer_pid"] = None
        return result

    left, right = indexed(sends), indexed(receives)
    counts = Counter()
    for key in left.keys() | right.keys():
        s, r = left[key], right[key]
        if len(s) != 1 or len(r) != 1:
            counts["unmatched_or_ambiguous_send"] += len(s)
            counts["unmatched_or_ambiguous_receive"] += len(r)
            continue
        a, b = s[0], r[0]
        check(all(a[x] == b[x] for x in ("items", "spatial", "wire")) and a["os_start"] <= b["start"],
              f"Wire size or clock mismatch on {key}")
        a.update(peer_pid=b["pid"], peer_seq=b["seq"])
        b.update(peer_pid=a["pid"], peer_seq=a["seq"])
        counts["unique_pairs"] += 1
    check(counts["unique_pairs"], "Missing paired display receipts")
    return sends, receives, counts


SEND = ("setup", "control", "metadata", "encode", "os_send", "other")
IDENTITY = ("iteration", "suite", "action", "phase")


def attribute(windows, records, sender):
    # Reuse the native interval sweep on one process at a time. Receiver decode overlaps
    # sender work and is an independent diagnostic. Never add them as action savings.
    rows = [row.copy() for row in windows]
    spans = []
    for i, rec in enumerate(records):
        rec.update(build_ns=0, exclusive_build_ns=0, send_ns=rec["end"]-rec["start"], exclusive_send_ns=0)
        if sender:
            check(sum(rec[k+"_ns"] for k in SEND) == rec["send_ns"], "Sender partition mismatch")
        spans.append((rec["start"], rec["end"], "send", 0, i))
    totals, _ = display.partition(rows, spans, records)
    by_id = {tuple(row[k] for k in IDENTITY): row for row in rows}
    check(len(by_id) == 1160, "Wrong action identities")
    for row in rows:
        row.update(complete_ns=0, eligible_ns=0, lists=0, eligible_lists=0)
        if sender:
            row.update({k+"_ns": 0 for k in SEND})
    for rec in records:
        if rec["phase"]:
            row = by_id[tuple(rec[k] for k in IDENTITY)]
            row["lists"] += 1
            row["complete_ns"] += rec["send_ns"]
            if rec["eligible"]:
                row["eligible_lists"] += 1
                row["eligible_ns"] += rec["send_ns"]
                if sender:
                    for k in SEND:
                        row[k+"_ns"] += rec[k+"_ns"]
        rec["exclusive_ns"] = rec.pop("exclusive_send_ns")
        rec.pop("exclusive_build_ns")
        rec.pop("build_ns")
        if not sender:
            rec.pop("send_ns")
    for row in rows:
        check(row["eligible_ns"] <= row["complete_ns"] <= row["send_ns"], "Invalid attribution")
    costs = ["send", "complete", "eligible", *(SEND if sender else [])]
    shares = {}
    for phase in ("all", "sync", "async"):
        cells = defaultdict(Counter)
        for row in rows:
            if phase in ("all", row["phase"]):
                cell = cells[row["iteration"], row["suite"]]
                cell["wall"] += row["end"]-row["start"]-row["window_overlap_ns"]
                for k in costs:
                    cell[k] += row[k+"_ns"]
        check(len(cells) == 200 and all(c["wall"] for c in cells.values()), "Missing timing cell")
        shares[phase] = {("decode" if k == "send" and not sender else k):
                         round(100*mean(c[k]/c["wall"] for c in cells.values()), 6) for k in costs}
    ambiguity = dict(overlap_ns=totals["window_overlap_ns"], simultaneous_same_kind_ns=totals["concurrent_ns"],
                     partial_ns=totals["send_ns"]-sum(row["complete_ns"] for row in rows))
    return rows, shares, ambiguity


def aggregate(sent, received):
    arrivals = {(r["pid"], r["seq"]): r for r in received}
    chosen = [r for r in sent if r["eligible"]]
    peers = [arrivals[r["peer_pid"], r["peer_seq"]] for r in chosen if r["peer_seq"]]
    check(len(peers) <= len(chosen), "Pair error")
    def total(key, rows):
        return sum(r[key] for r in rows)
    def pct(key):
        return round(100*total(key, chosen)/total(key, sent), 5) if total(key, sent) else None

    def metrics(rows):
        values = sorted(r["items"] for r in rows)
        result = dict(lists=len(rows), items_median=median(values) if values else None,
                      items_p90=values[(9*len(values)-1)//10] if values else None,
                      items_bytes=total("items", rows), spatial_bytes=total("spatial", rows),
                      raw_bytes=total("raw", rows), typed_bytes=total("wire", rows),
                      prefix_bytes=total("prefixes", rows), encoded_capacity=total("wire_capacity", rows),
                      paired=sum(bool(r["peer_seq"]) for r in rows),
                      over_first_fragment=sum(r["wire"] > r["threshold"] for r in rows))
        return dict(result, **{k+"_ns": total(k+"_ns", rows) for k in ("send", *SEND)})
    reserve = [r for r in chosen if r["needs_reserve"]]
    trim = [r for r in peers if r["trim_estimate"]]
    return dict(all=metrics(sent), eligible=metrics(chosen),
                eligible_list_pct=round(100*len(chosen)/len(sent), 5) if sent else None,
                eligible_byte_pct=pct("wire"), eligible_send_pct=pct("send_ns"),
                matched_eligible_decode_ns=total("decode_ns", peers),
                sender_reserve_lists=len(reserve), sender_possible_realloc_item_bytes=total("items", reserve),
                estimated_receiver_trim_lists=len(trim), estimated_receiver_trim_item_bytes=total("items", trim),
                measured_capacity_model_mismatches=sum(not r["observed_capacity_matches"] for r in peers),
                first_fragment_crossings=sum(r["raw"] <= r["threshold"] < r["wire"] for r in chosen),
                sender_payload_copy_bytes=total("raw", chosen), sender_append_bytes=total("spatial", chosen),
                receiver_payload_copy_bytes=total("raw", peers), receiver_split_bytes=total("spatial", peers))


def verify(files):
    import bench_targeted as fixture
    names = set()
    for line in files["evidence.sha256"].decode().splitlines():
        digest, name = line.split("  ", 1)
        name = name.removeprefix("./")
        check(name not in names and sha256(files[name]).hexdigest() == digest, f"Bad evidence for {name}")
        names.add(name)
    check(names == {n for n in files if not n.startswith("analysis/") and n != "evidence.sha256"},
          "Unexpected evidence files")
    check(files["revision.txt"].decode().strip() == W and files["benchmark.txt"].decode().strip() == UPSTREAM
          and files["releases.txt"].decode().split()[0] == RELEASE, "Source or release mismatch")
    hashes = parse(files["targeted/builds.json"])
    check(hashes["W"] == CONTROL and hashes["D"] != CONTROL and
          files["executables.txt"].decode().splitlines() ==
          [f"{hashes[k]}  engines/{k}/sanderling" for k in ("D", "W")], "Wrong binaries")
    check(files["targeted/fixture.html"] == fixture.PAGE and files["geometry-W.json"] == files["geometry-D.json"]
          and len(parse(files["geometry-D.json"])["rows"]) == 59, "Wrong geometry results")
    for stage in range(3):
        for ext in ("json", "rgb.zlib", "jpg"):
            data = files[f"targeted/D/{stage}.{ext}"]
            check(data == files[f"targeted/W/{stage}.{ext}"], "Fixture mismatch")
            if ext == "json":
                fixture.verify(data.decode(), stage)
            elif ext == "rgb.zlib":
                check(len(zlib.decompress(data)) == 1280*900*3, "Incomplete client frame")
            else:
                check(data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"), "Incomplete screenshot")
    check(len({files[f"targeted/D/{n}.rgb.zlib"] for n in range(3)}) == 3, "No stage changes")
    for name, data in files.items():
        if name.endswith(".log"):
            check(b"panicked at" not in data and b"FAIL44 " not in data, f"Error in {name}")


def review(files, out):
    verify(files)
    fs, fr, fp = events(files["targeted/D/page.log"], files["targeted/D/browser.log"])
    _, origins, marks = display.read_logs(files["page.log"])
    windows, drift = display.windows(files, origins, marks)
    sends, receives, pairs = events(files["page.log"], files["browser.log"])
    rows, send_pct, ambiguous = attribute(windows, sends, True)
    decode_rows, decode_pct, decode_ambiguous = attribute(windows, receives, False)
    complete = [r for r in sends if r["phase"]]
    check(complete and any(r["peer_seq"] for r in complete), "No matched action payloads")
    check(any(r["phase"] for r in receives), "No in-action decoder timing")
    for row, other in zip(rows, decode_rows, strict=True):
        for name in ("send", "complete", "eligible"):
            row["decode_"+name+"_ns"] = other[name+"_ns"]
    groups = {"whole_capture": sends, "official": complete,
              "sync": [r for r in complete if r["phase"] == "sync"],
              "async": [r for r in complete if r["phase"] == "async"]}
    summary = dict(benchmark=UPSTREAM, source=W, clock_drift_us=drift, windows=len(windows),
                   fixture=dict(sends=len(fs), receives=len(fr), pairing=fp), pairing=pairs,
                   send_wall_pct=send_pct, decode_wall_pct_separate=decode_pct,
                   unresolved_sender=ambiguous, unresolved_decoder=decode_ambiguous,
                   sizes_and_costs={key: aggregate(rows, receives) for key, rows in groups.items()},
                   notes=[
                       "The unmodified typed channels sent every list. Only the decision predicate is hypothetical.",
                       "Wire counts cover the serialized message supplied to the OS, excluding transport headers.",
                       "A complete list fits one exclusive action phase. Sender subphases cover eligible complete lists.",
                       "Each phase gives 200 suite-iteration cells equal weight. Decode uses its own clock intervals.",
                       "Sender and receiver execute concurrently. Matched decode can fall outside the sending action.",
                       "Encode and decode include allocation. OS send includes waits and kernel work.",
                       "Raw append may move items on reserve. Estimated trim uses Linux first-packet capacity.",
                       "Logical copy bytes exclude allocator moves. No predicted score or causal savings."])
    out.mkdir(parents=True)
    for name, data in (("sends", sends), ("receives", receives), ("actions", rows)):
        with (out / (name+".csv")).open("x", newline="") as f:
            writer = csv.DictWriter(f, list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    (out / "summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    print(json.dumps({"send_wall_pct": send_pct, "separate_decode": decode_pct, "pairing": pairs,
                      "official": summary["sizes_and_costs"]["official"]}, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(required=True, dest="action")
    commands.add_parser("instrument")
    commands.add_parser("run")
    parser = commands.add_parser("review")
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = cli.parse_args()
    if args.action == "review":
        root = args.source
        evidence = ({p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}
                    if root.is_dir() else read_zip(root))
        review(evidence, args.out)
    else:
        check(sys.platform == "linux" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted", "Hosted Linux only")
        if args.action == "instrument":
            instrument()
        else:
            collect(Path("results"))
