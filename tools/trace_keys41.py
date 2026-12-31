"""Hosted-only unscored probe of the pinned Object.keys length shortcut.
Replay the raw counters after extraction with python3 trace_keys41.py review keys41.
"""
import argparse
from bisect import bisect_right
from collections import Counter
from hashlib import sha256
from http.server import HTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time

K = "c324edd7a4b4e193425f78b424246d0d495e6e42"
B = "925ac2103327811f8f17d56c62ecfa4452b9a328"
FIXTURE = "501b5db8d2a743e1c41e560b79ad8cea35645b0d1a1d206352520d2b619cd481"
EXPECTED = {"semantics": ["keys length ok"], "reports": [[6000,1000,2000,600]], "pricing": [1771685,35433700]}
REASONS = ("no_successor","other_consumer","move","live_array","debug","tier","profiler","generation",
           "tick","interrupted","terminated","handler","length_ic","wrong_name","callee","primitive",
           "foreign_callee","foreign_argument","identity","exotic","no_shape","cache_miss","not_dense","stop","untagged_length")
NAMES = ["realm","quick_array","regular_array","exception","ordinary_hit","short_hit"] + [
    p+"_"+v for p in ("ordinary","short") for v in REASONS]


def check(ok, message):
    if not ok:
        raise ValueError(message)


RUST = r"""
// Probe only. Realm stamps prove that even pages without an Object.keys call reported.
pub mod keys41 {
    use std::cell::RefCell;
    use std::sync::atomic::{AtomicU64, Ordering};
    struct Counts {
        id: u64, sequence: u64, logical: u64, misses: u64,
        bins: [[u64;2]; NUM_BINS], first: u128,
    }
    std::thread_local! {
        static COUNTS: RefCell<Counts> = {
            static NEXT: AtomicU64 = AtomicU64::new(1);
            RefCell::new(Counts { id: NEXT.fetch_add(1, Ordering::Relaxed), sequence: 0,
                logical: 0, misses: 0, bins: [[0;2]; NUM_BINS], first: 0 })
        };
    }
    impl Counts {
        fn now() -> u128 {
            std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_micros()
        }
        #[cold]
        fn flush(&mut self, done: u8) {
            use std::io::Write as _;
            let last = Self::now();
            let mut rows = std::vec::Vec::new();
            for (i, bin) in self.bins.iter_mut().enumerate() {
                if bin[0] != 0 {
                    rows.push([i as u64, bin[0], bin[1]]);
                    *bin = [0;2];
                }
            }
            self.sequence += 1;
            let row = std::format!("KEYS41 {} {} {} {} {} {} {} {} {:?}\n", std::process::id(),
                self.id, self.sequence, done, self.logical, self.misses, self.first, last, rows);
            self.first = 0;
            std::io::stderr().lock().write_all(row.as_bytes()).expect("keys41 stderr");
        }
    }
    impl Drop for Counts {
        fn drop(&mut self) { self.flush(1); }
    }
    pub fn note(i: usize, len: usize) {
        COUNTS.with(|cell| {
            let mut c = cell.borrow_mut();
            if c.first == 0 { c.first = Counts::now(); }
            c.bins[i][0] += 1;
            c.bins[i][1] += len as u64;
            let emit = if i == 0 { true } else if i <= 5 {
                c.logical += 1;
                c.logical == 1 || c.logical % 32 == 0
            } else {
                c.misses += 1;
                c.misses == 1 || c.misses % 128 == 0
            };
            if emit { c.flush(0); }
        });
    }
    pub fn miss(route: Option<bool>, i: usize) {
        if let Some(short) = route {
            note(6 + usize::from(short) * NUM_REASONS + i, 0);
        }
    }
}
"""


def instrument():
    def git(*args):
        return subprocess.check_output(["git", *args]).decode("utf8")
    check(git("rev-parse","HEAD").strip()==K and git("rev-parse","HEAD^").strip()==B, "Unexpected source")
    paths = [Path("js/crates") / p for p in (
        "j8framework/src/lib.rs", "j8framework/src/values/object.rs",
        "j8framework/src/semantics/iterate.rs", "j8builtins/src/object.rs", "j8executor/src/interp.rs")]
    lib, obj, iterate, built, interp = paths
    texts = {p:p.read_text(encoding="utf8") for p in paths}
    for p, s in texts.items():
        check(s==git("show","HEAD:"+p.as_posix()), f"Modified input {p}")

    def sub(p, old, new):
        check(texts[p].count(old)==1, f"Invalid anchor in {p} at {old}")
        texts[p] = texts[p].replace(old, new)

    texts[lib] += RUST.replace("NUM_BINS",str(len(NAMES))).replace("NUM_REASONS",str(len(REASONS)))
    sub(obj, "pub(crate) fn is_object_keys(&self)", "pub fn is_object_keys(&self)")
    anchor = "    pub(crate) fn object(&mut self) {"
    sub(built,anchor,anchor+"\n        j8framework::keys41::note(0, 0);")
    sub(built, """        let names = a.own_enumerable_array(args.at(0).as_object()?)?;
        Some(Self::copy_of(a, names).into())""", """        let names = a.own_enumerable_array(args.at(0).as_object()?)?;
        let result = Self::copy_of(a, names);
        j8framework::keys41::note(1, result.elements().len());
        Some(result.into())""")
    sub(built, "        Self::enumerable_own(a, args.at(0), IterKind::Keys)", """        let result = Self::enumerable_own(a, args.at(0), IterKind::Keys);
        match &result {
            Ok(v) => j8framework::keys41::note(2, v.as_object().expect("keys result").elements().len()),
            Err(_) => j8framework::keys41::note(3, 0),
        }
        result""")

    # Count only calls of the marked intrinsic. A cold miss can visit both interpreter entries.
    # Suppress unrelated callers' rejection records without altering their control flow.
    for condition, short in ((" && !RECORD", "false"), ("", "true")):
        anchor = "OP == Op::Call.code()"+condition+" } && w.a() == 1 && core.keys_length(st, prepared, w, insns)"
        sub(interp,anchor,anchor[:-1]+", "+short+")")
    def miss(reason, prefix="j8framework"):
        return f"{prefix}::keys41::miss(route41, {REASONS.index(reason)});"
    anchor = "fn keys_length(&mut self, st: &mut State<'scope>, prepared: &ExecutionData, w: Insn, insns: &[Insn]) -> bool {"
    sub(interp,anchor,anchor.replace("insns: &[Insn]", "insns: &[Insn], short41: bool")+"""
        let tagged = st.regs[st.f().base + usize::from(w.b())].as_object().is_some_and(|o| o.get().is_object_keys());
        let route41 = tagged.then_some(short41);""")
    sub(interp, """        let Some(&read) = insns.get(pc) else { return false };
        if read.op() != Some(Op::GetNamed) || read.a() != w.d() || read.d() != w.d() {
            return false;
        }
        self.try_keys_length(st, prepared, w, read)""",
        """        let Some(&read) = insns.get(pc) else { MISS_NO return false };
        if read.op() != Some(Op::GetNamed) || read.a() != w.d() || read.d() != w.d() {
            if read.op() == Some(Op::Mov) && read.a() == w.d() { MISS_MOV }
            else if read.op() == Some(Op::GetNamed) && read.a() == w.d() { MISS_LIVE }
            else { MISS_OTHER }
            return false;
        }
        if route41.is_none() && matches!(prepared.code.constants.get(usize::from(read.b())), Some(Constant::String(s)) if &**s == "length") {
            j8framework::keys41::miss(Some(short41), 24);
        }
        self.try_keys_length(st, prepared, w, read, route41)""".replace("MISS_NO",miss("no_successor"))
        .replace("MISS_MOV",miss("move")).replace("MISS_LIVE",miss("live_array")).replace("MISS_OTHER",miss("other_consumer")))
    anchor = "fn try_keys_length(&mut self, st: &mut State<'scope>, prepared: &ExecutionData, w: Insn, read: Insn) -> bool {"
    sub(interp,anchor,anchor.replace("read: Insn", "read: Insn, route41: Option<bool>"))
    start = texts[interp].index("        if self.exe.debug.is_some()",texts[interp].index(anchor.split("(")[0]))
    end = texts[interp].index("        let win = f.base",start)
    before = texts[interp][start:end]
    checks = before.split("\n        {")[0].strip().removeprefix("if ").split("\n            || ")
    check(len(checks)==10 and checks[8]=="!prepared.property_ic(f.pc).met_list()", "Guard order changed")
    sub(interp,before,"".join("        if "+condition+" { "+miss(reason)+" return false; }\n"
                              for condition,reason in zip(checks, REASONS[4:14], strict=True)))
    sub(interp, "self.a.cached_keys_length(callee, st.regs[win + 2])",
                "self.a.cached_keys_length(callee, st.regs[win + 2], route41)")
    anchor = """        if self.budget.stop.is_set() {
            return false;
        }
        // The call tick"""
    sub(interp,anchor,anchor.replace("return false;",miss("stop")+" return false;"))
    anchor = """        frame.pc = f.pc + 1;
        self.budget.tick -= 1;
        true"""
    sub(interp,anchor,anchor.replace("        true","""        let short41 = route41.expect("success on an untagged callee");
        j8framework::keys41::note(4 + usize::from(short41), count as usize);
        true"""))
    sig = "pub fn cached_keys_length(&self, callee: Value<'scope>, arg: Value<'scope>) -> Option<u32> {"
    start = texts[iterate].index(sig)
    end = texts[iterate].index("\n    }",start)
    body = texts[iterate][start:end]
    check(body.count("is_object_keys()")==1 and body.endswith("names.get().length_near()"), "Wrong cache guard")
    new = sig.replace("arg: Value<'scope>", "arg: Value<'scope>, route41: Option<bool>")
    def fail(reason):
        return "{ "+miss(reason,"crate")+" return None; }"
    new += "\n        let Some(function) = callee.as_object() else "+fail("callee")+";"
    new += "\n        let Some(o) = arg.as_object() else "+fail("primitive")+";"
    new += "\n        let here = self.mc.owner();"
    for expr,kind in zip(("function.get().owner() != here","o.get().owner() != here",
                          "!function.get().is_object_keys()","!o.has_ordinary_properties()"), REASONS[16:20],strict=True):
        new += "\n        if "+expr+" "+fail(kind)
    new += "\n        let Some(shape) = o.props().shape_id() else "+fail("no_shape")+";"
    new += "\n        let Some(names) = self.context.known_shapes.names(self.mc, shape) else "+fail("cache_miss")+";"
    new += "\n        let Some(n) = names.get().length_near() else "+fail("not_dense")+";\n        Some(n)"
    sub(iterate,body,new)
    for p,s in texts.items():
        p.write_text(s,encoding="utf8")


def partition(folder):
    data = json.loads((folder / "windows.json").read_text())
    bounds = sorted(data["windows"])
    check(len(bounds) == 1160 and len(set((s, a, phase) for _, _, s, a, phase, _ in bounds)) == 116
          and len(set(s for _, _, s, *_ in bounds)) == 20
          and len(set(tuple(w[2:]) for w in bounds)) == 1160
          and all(0 < lo <= hi and p in ("sync", "async") and 0 <= i < 10 for lo, hi, _, _, p, i in bounds),
          "Bad action intervals")
    starts = [w[0] for w in bounds]
    guard = max(1000, data["clock_drift_us"] + 1000)
    latest = []
    for _, end, *_ in bounds:
        latest.append(max(end, latest[-1] if latest else end))

    def locate(lo, hi):
        # Only allocate whole content-process batches to one interval. The
        # extra margin accounts for timestamp precision and measured drift.
        lo, hi = lo - guard, hi + guard
        j = bisect_right(starts, hi) - 1
        if j < 0 or latest[j] < lo:
            return "outside_actions", None
        begin, end, suite, action, phase, i = bounds[j]
        if begin <= lo and hi <= end and (j == 0 or latest[j-1] < lo):
            return "inside_action", (suite, phase, "first" if i == 0 else "later")
        return "boundary_or_gap", None
    return locate


def env_for(path):
    env = dict(os.environ, SANDERLING_PAGE_ERRORS=str(path))
    for name in ("J8_TRACE_JIT", "J8_ADAPTIVE_JIT", "SANDERLING_SLOW_STEPS", "SANDERLING_PROCESSES"):
        env.pop(name, None)
    return env


def page_run(app, html, expected, child, stdout):
    from bench_engine import Page
    with HTTPServer(("127.0.0.1", 0), Page) as server:
        server.pages = {"/suite": html}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run = subprocess.run([str(app), "--measure", f"http://127.0.0.1:{server.server_port}/suite"],
                                 capture_output=True, env=env_for(child), check=True, timeout=45)
        finally:
            server.shutdown()
    stdout.write_bytes(run.stdout)
    result = json.loads(json.loads(run.stdout)["title"])
    check(json.dumps([v for t, v in result]) == json.dumps(expected), "Page answers differ")
    return run.stderr, dict(document_sha256=sha256(html).hexdigest(), answers=[v for t, v in result])


def speedometer_run(app, folder, child, out):
    from bench_speedometer import Browser, Page, REVISION, Server, export, verify
    from trace_linux import timeline
    check(REVISION == "1386415be8fef2f6b6bbdbe1828872471c5d802a", "Wrong Speedometer")
    folder.mkdir()
    with tempfile.TemporaryDirectory() as root, tempfile.TemporaryFile() as log:
        expected = export(Path("benchmark"), Path(root))
        def serve(*args):
            return Page(*args, directory=root)
        with Server(("127.0.0.1", 0), serve) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with subprocess.Popen([str(app), "--mcp", "--show"], env=env_for(child),
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=log, text=True, encoding="utf8") as proc:
                    try:
                        browser = Browser(proc)
                        start = time.time_ns() - time.monotonic_ns()
                        rows, info = browser.measure(f"http://127.0.0.1:{server.server_port}/", folder)
                        end = time.time_ns() - time.monotonic_ns()
                        timeline(browser, folder)
                        check(abs(start-end) < 10_000_000, "Clock jump")
                        check(abs(float(info["display"]) - verify(rows, expected)) < .055, "Invalid run")
                    finally:
                        proc.stdin.close()
                        try:
                            proc.wait(timeout=45)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            raise
            finally:
                server.shutdown()
        check(proc.returncode == 0, "Browser failed")
        log.seek(0)
        stderr = log.read()
    actions = sum(len(s["tests"]) for row in rows for s in row["tests"].values())
    check(info["viewport"] == [1280, 900, 1] and len(rows) == 10 and actions == 580, "Incomplete workload")
    origin, marks = json.loads((folder / "timeline.json").read_text())
    names = {f"{s}.{a}-{p}": (s, a, p) for s, suite in rows[0]["tests"].items()
             for a in suite["tests"] for p in ("sync", "async")}
    seen, windows = Counter(), []
    for label, begin, ms in marks:
        if label in names:
            s, a, p = names[label]
            check(ms >= 0, "Invalid interval")
            windows.append([round((origin+begin)*1000), round((origin+begin+ms)*1000), s, a, p, seen[label]])
            seen[label] += 1
    check(len(names) == len(seen) == 116 and set(seen.values()) == {10}, "Missing action measurements")
    path = out / "windows.json"
    path.write_text(json.dumps(dict(clock_drift_us=abs(start-end)//1000, windows=windows)) + "\n")
    return stderr, dict(revision=REVISION, actions=580, iterations=10, windows_sha256=sha256(path.read_bytes()).hexdigest())


def parse_logs(folder,name):
    intervals = partition(folder) if name=="speedometer" else None
    totals, sizes, routes = Counter(), Counter(), {}
    segments = {}
    def add(where, idx, num, elements):
        group = segments.setdefault(where, Counter())
        if idx in (1,2):
            group["arrays"] += num
            group["elements"] += elements
        elif idx in (4,5):
            group[NAMES[idx]] += num
            group["avoided_elements"] += elements
        elif idx==3:
            group["exceptions"] += num
        elif idx>5:
            group["guard_rejections"] += num
    manifests = {}
    for channel in ("browser","page"):
        raw = (folder/f"{name}.{channel}.log").read_bytes()
        check(b"panicked at" not in raw and b"network error:" not in raw, f"{name} browser error")
        lines = [row for row in raw.splitlines() if row.startswith(b"KEYS41 ")]
        check(len(lines)==raw.count(b"KEYS41 "), "Interleaved probe")
        check(channel!="page" or lines, f"{name} lost page stderr")
        manifests[channel] = {"sha256":sha256(raw).hexdigest(),"batches":len(lines)}
        for line in lines:
            fields = line.split(maxsplit=9)
            check(len(fields)==10,"Incomplete counters")
            pid,tid,seq,done,logical,misses,lo,hi = map(int,fields[1:9])
            bins = json.loads(fields[-1])
            key = channel,pid,tid
            last,ended,old,prior = routes.get(key,(0,False,0,0))
            check(seq==last+1 and not ended and done in (0,1), "Missing or duplicate sequence")
            check((bins and 0<lo<=hi) or (not bins and done and lo==0),"Invalid counter range")
            seen=set()
            if intervals and bins:
                where,timed = intervals(lo,hi) if channel=="page" else ("browser",None)
            for idx,num,elements in bins:
                check(all(type(x) is int for x in (idx,num,elements)) and 0<=idx<len(NAMES)
                      and idx not in seen and num>0 and 0<=elements<=num*(2**32-1)
                      and (idx in (1,2,4,5) or not elements), "Invalid count bin")
                seen.add(idx)
                if 1<=idx<=5:
                    old+=num
                elif idx>5:
                    prior+=num
                totals[idx]+=num
                sizes[idx]+=elements
                if intervals:
                    add(where,idx,num,elements)
                    if timed:
                        add(timed,idx,num,elements)
            check(old==logical and prior==misses, "Counter totals disagree")
            routes[key]=seq,done,logical,misses
    unfinished=sum(1 for _,done,_,_ in routes.values() if not done)
    info = dict(raw=manifests,threads=len(routes),unfinished=unfinished,
                tail_bound_logical=31*unfinished,tail_bound_misses=127*unfinished,
                realms=totals[0],fresh_arrays=totals[1]+totals[2],materialized_elements=sizes[1]+sizes[2],
                ordinary_hit=totals[4],short_hit=totals[5],avoided_elements=sizes[4]+sizes[5],
                successes=totals[1]+totals[2]+totals[4]+totals[5],
                total_elements=sizes[1]+sizes[2]+sizes[4]+sizes[5],exceptions=totals[3],
                breakdown={NAMES[i]:[totals[i],sizes[i]] for i in sorted(totals) if totals[i]})
    check(info["realms"]>0,"No realm stamp")
    if intervals:
        info["parts"]={k:dict(v) for k,v in segments.items() if isinstance(k,str)}
        info["by_suite"]=[dict(suite=k[0],phase=k[1],iterations=k[2],**segments[k])
                          for k in sorted(x for x in segments if isinstance(x,tuple))]
        for name2, key2 in (("fresh_arrays","arrays"),("ordinary_hit","ordinary_hit"),("short_hit","short_hit"),
                            ("materialized_elements","elements"),("avoided_elements","avoided_elements")):
            check(sum(part.get(key2,0) for part in info["parts"].values())==info[name2], "Unreconciled windows")
        check(info["successes"]>0, "No official workload counters")
    if name=="reports":
        check((info["successes"],info["total_elements"],info["exceptions"])==(12000,101945,0),
              "Incomplete or unexpected report calls")
    return info


def reference(out, expr):
    html = "<!doctype html><meta charset=utf-8><body><script>try{document.body.textContent=(\n"+expr+\
           "\n)}catch(e){document.body.textContent=String(e.stack||e)}</script>"
    with tempfile.TemporaryDirectory() as tmp:
        page=Path(tmp)/"case.html"
        page.write_text(html,encoding="utf8")
        p=subprocess.run(["google-chrome","--headless","--no-first-run",f"--user-data-dir={tmp}/profile",
                          "--dump-dom", page.as_uri()],capture_output=True,timeout=90,check=True)
    (out/"chrome.html").write_bytes(p.stdout)
    (out/"chrome.log").write_bytes(p.stderr)
    (out/"chrome-version.txt").write_bytes(subprocess.check_output(["google-chrome","--version"]))
    check(b"<body>keys length ok</body>" in p.stdout, "Chrome fixture mismatch")


def save(path,x):
    path.write_text(json.dumps(x,indent=2,sort_keys=True)+"\n",encoding="utf8")


def run(app,fixture):
    import bench_engine
    app=app.resolve()
    out=Path("results/keys41")
    out.mkdir()
    check((out.parent/"revision.txt").read_text().strip()==K,"Wrong source")
    check(sha256(fixture.read_bytes()).hexdigest()==FIXTURE,"Fixture drift")
    expr=fixture.read_text(encoding="utf8")
    (out/"fixture.js").write_bytes(fixture.read_bytes())
    reference(out,expr)
    summary=dict(source=K,parent=B,executable_sha256=sha256(app.read_bytes()).hexdigest(),
                 diagnostic_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                 fixture_sha256=FIXTURE,workloads={},
                 scope="Process totals. Successes equal actual arrays plus the two interpreter elisions. "
                       "Rejections are guarded attempts of tagged one-argument interpreter calls. "
                       "An untagged immediate length read can also report with a separate label. "
                       "Retry can visit both handlers. Rejections are not result counts. "
                       "Compiled calls contribute arrays only. No timing comparisons. "
                       "Window counts require full page batches inside an action with a 1 ms plus drift margin. "
                       "Tail bounds apply to observed unfinished threads.")
    for name in (*EXPECTED,"speedometer"):
        with tempfile.TemporaryDirectory() as tmp:
            child=Path(tmp)/"child.log"
            try:
                if name=="speedometer":
                    stderr,meta=speedometer_run(app,Path(tmp)/"sp",child,out)
                else:
                    if name=="semantics":
                        html=("<!doctype html><meta charset=utf-8><body><script>try{document.title=JSON.stringify([[0,(\n"+
                              expr+"\n)]])}catch(e){document.title=JSON.stringify([[0,String(e.stack||e)]])}</script>").encode()
                        answers=EXPECTED[name]
                    else:
                        html,cases,answers=bench_engine.workload(name)
                        check(cases==(["metrics"] if name=="reports" else ["calls","repeated"])
                              and answers==EXPECTED[name],"Unexpected workload")
                    (out/f"{name}.html").write_bytes(html)
                    stderr,meta=page_run(app,html,answers,child,out/f"{name}.stdout.json")
                (out/f"{name}.browser.log").write_bytes(stderr)
            finally:
                if child.is_file():
                    (out/f"{name}.page.log").write_bytes(child.read_bytes())
        info=parse_logs(out,name)
        summary["workloads"][name]=dict(**meta,counts=info)
        print(name,json.dumps({k:v for k,v in info.items() if k!="by_suite"}),flush=True)
        save(out/"summary.json",summary)


def review(folder):
    summary=json.loads((folder/"summary.json").read_text())
    check((summary["source"],summary["parent"])==(K,B)
          and summary["diagnostic_sha256"]==sha256(Path(__file__).read_bytes()).hexdigest()
          and summary["fixture_sha256"]==sha256((folder/"fixture.js").read_bytes()).hexdigest()==FIXTURE,
          "Revision or fixture mismatch")
    check(b"<body>keys length ok</body>" in (folder/"chrome.html").read_bytes(), "Chrome reference failed")
    check(summary["executable_sha256"]==(folder.parent/"executables.txt").read_text().split()[0], "Wrong binary")
    for name in (*EXPECTED,"speedometer"):
        saved=summary["workloads"][name]
        if name in EXPECTED:
            stdout=json.loads((folder/f"{name}.stdout.json").read_bytes())
            values=[v for _,v in json.loads(stdout["title"])]
            check(values==EXPECTED[name]==saved["answers"] and
                  saved["document_sha256"]==sha256((folder/f"{name}.html").read_bytes()).hexdigest(), "Wrong answers")
        else:
            check(saved["windows_sha256"]==sha256((folder/"windows.json").read_bytes()).hexdigest()
                  and saved["actions"]==580 and saved["iterations"]==10
                  and saved["revision"]=="1386415be8fef2f6b6bbdbe1828872471c5d802a","Wrong action windows")
        info=parse_logs(folder,name)
        check(saved["counts"]==info,f"Replay differed for {name}")
        print(name,info["fresh_arrays"],info["ordinary_hit"],info["short_hit"],info["avoided_elements"])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=("instrument","run","review"))
    cli.add_argument("path",type=Path,nargs="?")
    cli.add_argument("fixture",type=Path,nargs="?")
    args=cli.parse_args()
    if args.mode=="review":
        review(args.path)
    else:
        check(sys.platform=="linux" and os.uname().machine=="x86_64"
              and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
              and os.getenv("GITHUB_REPOSITORY")=="sanderlingbrowser/sanderling"
              and os.getenv("J8_TAIL_CALLS")=="1","Hosted runner required")
        if args.mode=="instrument":
            instrument()
        else:
            run(args.path,args.fixture)
