"""Unscored W leaf census. Offline replay after extraction uses python3 trace_leaf44.py review leaf44."""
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


W = "45c4b10be6f8ce4ddcad5684e91c78c9f7a8ad81"
PARENT = "e2734ad1944acaa8c1a323ccc18d28c2add69269"
EXPECTED = {"semantics": ["leaf ok"], "reports": [[6000,1000,2000,600]], "pricing": [1771685,35433700]}
FIXTURE = r"""(() => {
    function id(x) { return x }
    function get(x) { return x.n }
    function put(x, n) { x.n = n; return x }
    function capture(n) { return () => n }
    const obj = { n: 11 }, a = capture(17), b = capture(19)
    let reads = 0, traps = 0, thrown = 0
    const inherited = Object.create({ n: 3 })
    const getter = { get n() { reads++; return get(obj) } }
    const proxy = new Proxy(obj, { get(o, k) { traps++; return o[k] } })
    for (let i = 0; i < 384; i++) {
        if (id(obj) !== obj || a() !== 17 || b() !== 19 || put(obj, i) !== obj ||
            get(obj) !== i || get(getter) !== i || get(proxy) !== i || get(inherited) !== 3)
            throw Error("changed read")
    }
    Object.defineProperty(obj, "n", { get() { throw 23 } })
    try { get(obj) } catch (e) { if (e === 23) thrown++ }
    if (reads !== 384 || traps !== 384 || thrown !== 1) throw Error("changed effects")
    return "leaf ok"
})()"""
ELIGIBLE = {"plain","own","closure"}
BINS = ("complete","static_exclusion","other_entry","stage","budget","handler","receiver","short_miss","return_check")
ROUTES = ("short","in_place","regular")
STAGES = ("other","interpreted","asked")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def instrument():
    def git(*args):
        return subprocess.check_output(["git", *args]).decode("utf8")
    check(git("rev-parse","HEAD").strip()==W and git("rev-parse","HEAD^").strip()==PARENT, "Unexpected source")
    paths = [Path("js/crates/j8executor/src") / name for name in ("lib.rs","machine.rs","ic.rs","interp.rs")]
    lib,machine,ic,interp = paths
    texts = {p:p.read_text(encoding="utf8") for p in paths}
    for p,s in texts.items():
        check(s==git("show","HEAD:"+p.as_posix()), f"Modified input {p}")

    def sub(p,old,new):
        check(texts[p].count(old)==1, f"Invalid anchor in {p} at {old}")
        texts[p]=texts[p].replace(old,new)

    texts[lib] += Path(__file__).with_name("leaf44.rs").read_text().rstrip()+"\n"
    sub(lib,"    records: Cell<bool>,","    records: Cell<bool>,\n    leaf44: Cell<(u64, usize)>,")
    sub(lib,"            records: Cell::new(false),","            records: Cell::new(false),\n            leaf44: Cell::new((0, 0)),")
    anchor = "        st.regs[base + 2 + passed..top].fill(Value::Undefined);"
    sub(lib,anchor,anchor+"\n        if matches!(how, Opening::Call) { leaf44::enter(loaded.prepared(), 2, 0, None); }")
    anchor = "        st.frames.push(Frame { func, loaded: LoadedRef::from(loaded), pc: 0, insn: 0, base, registers: top - base, ret, side, argc, note: Frame::SLOW, construct: matches!(how, Opening::Construct(_)) });"
    sub(lib,anchor,anchor+"\n        if matches!(how, Opening::Call) { leaf44::enter(prepared, 1, 0, None); }")
    anchor = "            put(&mut st.frames, Frame { func: closure.func, loaded: LoadedRef::from(loaded), pc, insn: 0, base, registers, ret, side, argc, note: Frame::SLOW, construct: false });\n        }"
    sub(lib,anchor,anchor+"\n        leaf44::enter(own, 0, pc, Some(budget));")
    anchor = "    pub(crate) fn is_made(&self) -> bool {\n        self.enter.get().is_some()\n    }"
    sub(machine,anchor,anchor+"""
    pub(crate) fn leaf44_stage(&self) -> u8 {
        match self.stage.try_borrow().ok().as_deref() {
            Some(Stage::Interpreted) => 1, Some(Stage::Asked(_)) => 2, _ => 0,
        }
    }""")
    anchor = "    /// As [`Self::get`], if that takes no call."
    sub(ic,anchor,"""    pub(crate) fn leaf44_own(&self, o: JsObject<'_>) -> bool {
        let d = o.get();
        d.is_plain() && d.has_ordinary_properties() && self.depth.get() == 0 &&
            self.shape.get() > DICT && d.props().shape_id() == Some(self.shape.get())
    }

"""+anchor)
    anchor = """                    Some(o) => ic.get_near(o).or_else(|| if ic.met_list() { o.get().length_near().map(|n| Value::Number(n.into())) } else { None }),
                    None => from.as_string().and_then(|s| ic.text_near(&s, a.context.string_proto)),"""
    sub(interp,anchor,"""                    Some(o) => {
                        let actual = ic.get_near(o);
                        if crate::leaf44::active() && (actual.is_none() || o.get().owner() != a.mc.owner() || !ic.leaf44_own(o)) {
                            crate::leaf44::end(prepared, 6);
                        }
                        actual.or_else(|| if ic.met_list() { o.get().length_near().map(|n| Value::Number(n.into())) } else { None })
                    }
                    None => {
                        crate::leaf44::end(prepared, 6);
                        from.as_string().and_then(|s| ic.text_near(&s, a.context.string_proto))
                    },""")
    anchor = "                if done {\n                    // SAFETY: there is a running frame"
    sub(interp,anchor,"""                if const { OP == Op::Return.code() } {
                    if crate::leaf44::active() {
                        let ok = done && core.a.mc.generation() == core.generation && !core.budget.terminated &&
                            !core.budget.interrupted && !core.budget.stop.is_set();
                        crate::leaf44::end(prepared, if ok { 0 } else { 8 });
                    }
                }
"""+anchor)
    anchor = "    if const { Executor::is_light(Executor::op_of(OP)) } {"
    sub(interp,anchor,"    crate::leaf44::end(prepared, if OP == Op::Return.code() { 8 } else { 7 });\n"+anchor)
    for anchor in ("    let own = HandlerIndex::of(w, prepared.records.get());",
                   "    let flow = core.exe.run_machine(core.a, st, loaded, prepared, core.budget, &mut core.machine)?;"):
        sub(interp,anchor,"    crate::leaf44::end(prepared, 5);\n"+anchor)
    for p,s in texts.items():
        p.write_text(s,encoding="utf8")


def partition(folder):
    data = json.loads((folder / "windows.json").read_text())
    bounds = sorted(data["windows"])
    check(0 <= data["clock_drift_us"] < 10000 and len(bounds) == 1160
          and len(set((s, a, phase) for _, _, s, a, phase, _ in bounds)) == 116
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
        # Only assign complete observation spans to one interval. The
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
    locate = partition(folder) if name=="speedometer" else None
    windows = json.loads((folder/"windows.json").read_bytes())["windows"] if locate else []
    denominators = Counter()
    for lo,hi,suite,action,phase,index in windows:
        denominators["inside_action"] += hi-lo
        denominators[suite,phase,"first" if index==0 else "later"] += hi-lo
    raw_info,threads,groups,patterns = {},{},{},Counter()
    per_class,routes,exact = Counter(),Counter(),Counter()
    histogram = Counter()

    def add(where,body,ordinal,route,stage,status,folded,ns):
        g=groups.setdefault(where,Counter())
        g["samples"] += 1
        g["entry_"+ROUTES[route]] += 1
        g["stage_"+STAGES[stage]] += 1
        g["result_"+BINS[status]] += 1
        if body[1] in ELIGIBLE:
            g["structural"] += 1
        if status == 0:
            g["success_"+body[1]] += 1
            g["dispatches"] += body[0]-folded
            g["observed_ns"] += ns
            g["above_10us"] += ns>10000
            g["clipped_ns"] += min(ns,10000)
            for threshold in (1,8,32):
                if ordinal > threshold:
                    g[f"after_{threshold}"] += 1
                    g[f"after_{threshold}_ns"] += ns
            if where == ("inside_action" if locate else "page"):
                patterns[body[2]] += 1

    def checkpoint(s,channel,record):
        done,n,calls,count = record
        next_flush = (1 if not s["calls"] else
                      (s["calls"]//32+1)*32 if s["calls"]<1024 else (s["calls"]//4096+1)*4096)
        check(done in (0,1) and n>0 and calls>=1 and
              (s["calls"]<=calls<next_flush if done else calls==next_flush) and
              count==s["samples"]+len(s["events"]),
              "Bad checkpoint")
        changes=s["changes"]
        delta=0
        for i,body in changes.items():
            old=s["bodies"].get(i)
            check(0<=i<n and (not old or (old[:3]==body[:3] and all(u<=v for u,v in zip(old[3]+old[4],body[3]+body[4])))),
                  "Changed function identity or counts")
            delta += sum(body[3])-(sum(old[3]) if old else 0)
        check(calls==s["calls"]+delta,"Lost calls")
        used=Counter()
        for i,ordinal,route,stage,status,folded,ns,duration in s["events"]:
            old=s["bodies"].get(i)
            check(i in changes and (sum(old[3]) if old else 0)<ordinal<=sum(changes[i][3])
                  and ordinal>s["ordinal"].get(i,0), "Invalid sampled ordinal")
            s["ordinal"][i]=ordinal
            body=changes[i]
            check(route in range(3) and stage in range(3) and status in range(9) and
                  folded in (0,1) and (not folded or route==0) and ns>0 and duration>=0
                  and (not duration or status==0) and
                  ((body[1] in ELIGIBLE)==(status!=1)) and (status in (1,2) or route==0),
                  "Invalid sample")
            if status==0:
                check(stage in (1,2) and body[0]>folded and (not folded or body[2].startswith("c")), "False positive")
            for j,k in ((3,route),(4,status)):
                used[i,j,k]+=1
                check(used[i,j,k]<=body[j][k]-(old[j][k] if old else 0),"Overdrawn sample")
            where,timed=(locate(ns//1000,(ns+duration+999)//1000)
                         if locate and channel=="page" else (channel,None))
            add(where,body,ordinal,route,stage,status,folded,duration)
            if timed:
                add(timed,body,ordinal,route,stage,status,folded,duration)
        s["bodies"].update(changes)
        check(len(s["bodies"])==n,"Unidentified functions")
        s.update(done=done,calls=calls,samples=count,events=[],changes={})

    for channel in ("browser","page"):
        raw=(folder/f"{name}.{channel}.log").read_bytes()
        check(b"panicked at" not in raw and b"network error:" not in raw, f"{name} browser error")
        lines=[r for r in raw.splitlines() if r.startswith(b"LEAF44 ")]
        check(len(lines)==raw.count(b"LEAF44 ") and (channel!="page" or lines),"Missing or interleaved records")
        raw_info[channel]=dict(sha256=sha256(raw).hexdigest(),lines=len(lines))
        for line in lines:
            _,pid,tid,seq,kind,data=line.decode().split(maxsplit=5)
            s=threads.setdefault((channel,int(pid),int(tid)),dict(seq=0,done=0,calls=0,samples=0,bodies={},changes={},events=[],ordinal={}))
            s["seq"]+=1
            check(int(seq)==s["seq"] and not s["done"],"Missing records or premature thread exit")
            if kind=="B":
                idx,length,category,pattern,rest=data.split(maxsplit=4)
                i,n=int(idx),int(length)
                a,b=map(json.loads,rest.replace("] [","]|[").split("|"))
                check(len(a)==3 and len(b)==9 and all(type(k) is int and k>=0 for k in a+b) and
                      sum(a)==sum(b)>0 and i not in s["changes"],"Invalid body counts")
                check(category in ELIGIBLE|{"length","special","unknown","control","mutation","call","other","alias"} and
                      (category=="length")== (n>64 or n==0),"Invalid class")
                if category in ELIGIBLE|{"alias"}:
                    check(1<=n<=64 and len(pattern)==n and re.fullmatch("[mikuntfclphg]*r",pattern),
                          "Invalid pattern")
                else:
                    check(pattern=="-","Unexpected pattern")
                if category in ELIGIBLE:
                    check(not b[1] and b[2]==sum(a[1:]) and
                          category==("own" if "g" in pattern else "closure" if "p" in pattern or "l" in pattern else "plain"),
                          "Inconsistent structural entry")
                else:
                    check(b[1]==sum(a),"Bypassed static exclusion")
                s["changes"][i]=(n,category,pattern,a,b)
            elif kind=="T":
                s["events"].append(tuple(map(int,data.split())))
            else:
                check(kind=="C","Unknown log entry")
                checkpoint(s,channel,tuple(map(int,data.split())))
    unfinished=0
    for (channel,pid,tid),s in threads.items():
        check(s["calls"]>0,"Missing initial checkpoint")
        unfinished+=int(not s["done"])
        if channel!="page":
            continue
        for n,category,pattern,a,b in s["bodies"].values():
            per_class[category]+=sum(a)
            routes.update(dict(zip(ROUTES,a)))
            exact.update(dict(zip(BINS,b)))
            if category in ELIGIBLE:
                band = "1" if sum(a)==1 else "2_8" if sum(a)<=8 else "9_32" if sum(a)<=32 else "33_plus"
                histogram[band+"_bodies"]+=1
                histogram[band+"_entries"]+=sum(a)
                histogram[band+"_complete"]+=b[0]
    check(sum(exact.values())==sum(routes.values())==sum(per_class.values())>0,"Lost page calls")
    if name=="semantics":
        check(exact["complete"]>0 and exact["static_exclusion"]>0, "Missing positive or negative control")
    for where,us in denominators.items():
        g=groups.setdefault(where,Counter())
        g["all_action_us"]=us
        g["scaled_probe_ms"]=round(g["observed_ns"]*64/1e6,5)
        g["scaled_after_8_ms"]=round(g["after_8_ns"]*64/1e6,5)
        g["scaled_clipped_ms"]=round(g["clipped_ns"]*64/1e6,5)
    if locate:
        check(sum(groups[k]["samples"] for k in groups if isinstance(k,tuple))==groups["inside_action"]["samples"]>0,
              "Incomplete action allocation")
        check(sum(s["samples"] for s in threads.values())==sum(v["samples"] for k,v in groups.items() if isinstance(k,str)),
              "Unbalanced sample partitions")
    return dict(raw=raw_info,threads=len(threads),unfinished=unfinished,max_missing_entries=4096*unfinished,
                page_entries=dict(routes),page_outcomes=dict(exact),page_body_classes=dict(per_class),
                page_repetition=dict(histogram),top_complete_patterns=dict(patterns.most_common(20)),
                parts={k:dict(g) for k,g in groups.items() if isinstance(k,str)},
                by_suite=[dict(suite=k[0],phase=k[1],iterations=k[2],**groups[k])
                          for k in sorted(x for x in groups if isinstance(x,tuple))])


def reference(out,name):
    # Same page bytes in Chrome. Only compare returned values.
    html=(out/f"{name}.html").resolve()
    with tempfile.TemporaryDirectory() as tmp:
        p=subprocess.run(["google-chrome","--headless","--no-first-run",f"--user-data-dir={tmp}/profile",
                          "--dump-dom",html.as_uri()],capture_output=True,timeout=90,check=True)
    (out/f"{name}.chrome.html").write_bytes(p.stdout)
    (out/f"{name}.chrome.log").write_bytes(p.stderr)
    chrome_answers(out,name)


def chrome_answers(out,name):
    from html import unescape
    html=(out/f"{name}.chrome.html").read_text()
    values=json.loads(unescape(re.search(r"<title>(.*?)</title>",html,re.S)[1]))
    check([v for _,v in values]==EXPECTED[name],"Chrome reference mismatch")


def save(path,x):
    path.write_text(json.dumps(x,indent=2,sort_keys=True)+"\n",encoding="utf8")


def run(app):
    import bench_engine
    app=app.resolve()
    out=Path("results/leaf44")
    out.mkdir()
    check((out.parent/"revision.txt").read_text().strip()==W,"Wrong source")
    (out/"chrome-version.txt").write_bytes(subprocess.check_output(["google-chrome","--version"]))
    expr=FIXTURE
    (out/"fixture.js").write_text(expr)
    summary=dict(source=W,parent=PARENT,executable_sha256=sha256(app.read_bytes()).hexdigest(),
                 diagnostic_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                 rust_sha256=sha256(Path(__file__).with_name("leaf44.rs").read_bytes()).hexdigest(),
                 workloads={},scope="Counts are ordinary call openings without available machine code. "
                    "Only the short route can qualify dynamically. Exact page counts end at each thread checkpoint. "
                    "Timed entries use one-in-64 sampling. A completed body takes only short dispatches, and each "
                    "GetNamed has an actual ordinary own-data hit on the primary shape. The ordinal counts all "
                    "observed pre-machine openings of the same prepared function. Exclude action boundaries "
                    "within 1 ms plus drift. Elapsed spans include probe work, scheduling and short return. "
                    "Scaled values are descriptive diagnostic wall time, never CPU, scores or predicted savings.")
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
                    reference(out,name)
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
    check((summary["source"],summary["parent"])==(W,PARENT)
          and (folder.parent/"revision.txt").read_text().strip()==W and (folder.parent/"parent.txt").read_text().strip()==PARENT
          and summary["diagnostic_sha256"]==sha256(Path(__file__).read_bytes()).hexdigest()
          and summary["rust_sha256"]==sha256(Path(__file__).with_name("leaf44.rs").read_bytes()).hexdigest()
          and (folder/"fixture.js").read_text()==FIXTURE,
          "Revision or fixture mismatch")
    check(summary["executable_sha256"]==(folder.parent/"executables.txt").read_text().split()[0], "Wrong binary")
    for name in (*EXPECTED,"speedometer"):
        saved=summary["workloads"][name]
        if name in EXPECTED:
            chrome_answers(folder,name)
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
        print(name,info["page_entries"],info["page_outcomes"],info["parts"].get("inside_action",{}))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=("instrument","run","review"))
    cli.add_argument("path",type=Path,nargs="?")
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
            run(args.path)
