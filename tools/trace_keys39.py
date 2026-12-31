"""Unscored Object.keys result allocation census, hosted Linux only.

In a disposable pinned checkout use python3 ../harness/tools/trace_keys39.py instrument C
Build with the normal release recipe. From the parent directory use
xvfb-run -a -s '-screen 0 1440x1000x24' python3 harness/tools/trace_keys39.py run C engines/C/sanderling
Review saved evidence with python3 trace_keys39.py review results/keys39-C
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


BASE = {"R": "6889cf77503a0725d4bed18a0093929ae17cbb46",
        "C": "79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d",
        "Q": "c5959a8627162732a10d40adb28c2d262196180b"}
TIERS = ("interp", "interp_short", "jit_quick", "jit_native", "call_from", "forwarded", "unknown")
USES = ("direct_overwrite", "length_live", "move_overwrite", "move_live", "other", "other_arity", "opaque")
SLOW = ("ordinary", "proxy", "other_object", "primitive", "exception")
PERIOD = 32


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


# Static consumer of the actual call. One Mov is deliberately separate, since
# its source may still be live. Classify without following any branch or name
# other than the exact bytecode constant for the subsequent property read.
SITE = r"""
#[inline]
pub fn keys39_site(code: &Code, pc: usize) -> usize {
    let Some(w) = code.insns.get(pc) else { return 6 };
    let mut r = match w.op() {
        Some(Op::Call) => w.d(),
        Some(Op::CallNamed) => w.b(),
        _ => return 6,
    };
    if w.a() != 1 { return 5; }
    let Some(mut next) = code.insns.get(pc + 1) else { return 4 };
    let moved = next.op() == Some(Op::Mov) && next.a() == r;
    if moved {
        r = next.d();
        let Some(after) = code.insns.get(pc + 2) else { return 4 };
        next = after;
    }
    if next.op() == Some(Op::GetNamed) && next.a() == r
        && matches!(code.constants.get(usize::from(next.b())), Some(Constant::String(s)) if &**s == "length")
    {
        2 * usize::from(moved) + usize::from(next.d() != r)
    } else { 4 }
}
"""


# No heap identity is recorded. Quick functions run no JS. The scoped tag
# handles nested Function.call/apply forwarding without attributing the
# inner allocation to a direct call. Each allocated result is counted once.
PROBE = r"""
pub mod keys39 {
    use std::cell::{Cell, RefCell};
    use std::sync::atomic::{AtomicU64, Ordering};

    struct Counts {
        id: u64,
        n: u64,
        first: u128,
        bins: [[u64; 2]; 103],
    }
    std::thread_local! {
        static SITE: Cell<usize> = const { Cell::new(48) };
        static COUNTS: RefCell<Counts> = {
            static NEXT: AtomicU64 = AtomicU64::new(1);
            RefCell::new(Counts { id: NEXT.fetch_add(1, Ordering::Relaxed), n: 0, first: 0, bins: [[0; 2]; 103] })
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
                if bin[0] > 0 {
                    rows.push([i as u64, bin[0], bin[1]]);
                    *bin = [0; 2];
                }
            }
            let row = std::format!("KEYS39 {} {} {} {} {} {} {:?}\n",
                std::process::id(), self.id, self.n, done, self.first, last, rows);
            self.first = 0;
            std::io::stderr().lock().write_all(row.as_bytes()).expect("keys39 stderr");
        }
    }
    impl Drop for Counts {
        fn drop(&mut self) { self.flush(1); }
    }
    #[inline]
    pub fn via<T>(tag: usize, run: impl FnOnce() -> T) -> T {
        let previous = SITE.replace(tag);
        let value = run();
        SITE.set(previous);
        value
    }
    fn count(bin: usize, len: usize) {
        COUNTS.with(|record| {
            let mut c = record.borrow_mut();
            if c.first == 0 { c.first = Counts::now(); }
            c.bins[bin][0] += 1;
            c.bins[bin][1] += len as u64;
            c.n += 1;
            if c.n == 1 || c.n % 32 == 0 { c.flush(0); }
        });
    }
    pub fn quick(hit: bool, len: usize) { count(SITE.get() * 2 + usize::from(hit), len); }
    pub fn regular(kind: usize, len: usize) { count(98 + kind, len); }
}
"""


def instrument(label):
    check(subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip() == BASE[label], "Wrong source")
    root = Path("js/crates")
    paths = [root / name for name in ("j8framework/src/lib.rs", "j8bytecode/src/lib.rs",
             "j8framework/src/semantics/iterate.rs", "j8builtins/src/object.rs", "j8executor/src/interp.rs",
             "j8executor/src/lib.rs", "j8executor/src/machine.rs", "j8cranelift/src/script.rs")]
    framework, code, iterate, objects, interp, exe, machine, script = paths
    texts = {p: p.read_text() for p in paths}
    for p, text in texts.items():
        check(text == subprocess.check_output(["git", "show", "HEAD:" + p.as_posix()]).decode(), str(p))

    def sub(path, before, after):
        check(texts[path].count(before) == 1, f"Source mismatch in {path} at {before}")
        texts[path] = texts[path].replace(before, after)

    texts[framework] += PROBE
    texts[code] += SITE
    # Expose the actual cache hit without probing or enumerating twice.
    start = "    pub fn own_enumerable_array(&self, o: JsObject<'scope>) -> Option<JsObject<'scope>> {"
    sub(iterate, start, start + """
        self.keys39_array(o).map(|(names, _)| names)
    }

    pub fn keys39_array(&self, o: JsObject<'scope>) -> Option<(JsObject<'scope>, bool)> {""")
    sub(iterate, "            return Some(names);", "            return Some((names, true));")
    sub(iterate, "\n        Some(names)\n", "\n        Some((names, false))\n")
    sub(objects, """        let names = a.own_enumerable_array(args.at(0).as_object()?)?;
        Some(Self::copy_of(a, names).into())""", """        let (names, hit) = a.keys39_array(args.at(0).as_object()?)?;
        let result = Self::copy_of(a, names);
        j8framework::keys39::quick(hit, result.elements().len());
        Some(result.into())""")
    sub(objects, "        Self::enumerable_own(a, args.at(0), IterKind::Keys)", """        let arg = args.at(0);
        let kind = match arg.as_object() {
            Some(o) if o.has_ordinary_properties() => 0,
            Some(o) if matches!(o.borrow().kind, ObjectKind::Proxy(_)) => 1,
            Some(_) => 2,
            None => 3,
        };
        let out = Self::enumerable_own(a, arg, IterKind::Keys);
        match &out {
            Ok(v) => j8framework::keys39::regular(kind, v.as_object().expect("keys result").elements().len()),
            Err(_) => j8framework::keys39::regular(4, 0),
        }
        out""")

    def wrap(path, expression, tag):
        sub(path, expression, f"j8framework::keys39::via({tag}, || {expression})")

    for args in ("args", "all"):
        wrap(objects, f"quick(a, this, {args})", "41")
    for receiver in ("this", "receiver"):
        call = f"Self::quickly(a, st, callee, {receiver}, win + 2, argc)"
        sub(interp, call, call[:-1] + ", prepared, f.insn)")
    sub(exe, "first: usize, count: usize) -> Option<Value<'scope>> {\n        let quick = callee.as_object()",
        "first: usize, count: usize, prepared: &ExecutionData, pc: usize) -> Option<Value<'scope>> {\n        let quick = callee.as_object()")
    sub(exe, "\n        quick(a, this, &st.regs[first..first + count])\n",
        "\n        j8framework::keys39::via(j8bytecode::keys39_site(&prepared.code, pc), || quick(a, this, &st.regs[first..first + count]))\n")
    sub(exe, "&& let Some(v) = quick(a, this, &st.regs[first..first + count])",
        "&& let Some(v) = j8framework::keys39::via(34, || quick(a, this, &st.regs[first..first + count]))")
    wrap(interp, "quick(core.a, this, window.list(w.b() + 2, w.a()))",
         "7 + j8bytecode::keys39_site(&prepared.code, unsafe { f.as_ref() }.insn)")
    # Encode the compile-time consumer in the unused high half of argc.
    # Lower 16 bits are exactly w.a(). Decode before building any slice.
    sub(script, "let argc = self.b.ins().iconst(I32, i64::from(w.a()));",
        """let site = j8bytecode::keys39_site(&self.source.code, self.pc);
        let argc = self.b.ins().iconst(I32, i64::from(w.a()) | ((site as i64) << 16));""")
    header = "fn machine_quick[](ctx: *mut MachineCtx, argc: u32, window: u64) -> u64 {"
    sub(machine, header, header + "\n            let site = (argc >> 16) as usize;\n            let argc = argc & 0xffff;")
    wrap(machine, "quick(a, *this, args)", "14 + site")
    # call_native includes forwarded calls. Keep this bin out of direct counts.
    wrap(machine, "quick(a, this, &st.regs[args.clone()])", """{
                // SAFETY: this active frame keeps its code alive.
                let loaded: &Loaded = unsafe { st.f().loaded.get() };
                21 + j8bytecode::keys39_site(&loaded.prepared().code, pc)
            }""")
    for path in paths:
        path.write_text(texts[path])
    print("Instrumented", label, BASE[label])


# Standalone observability checks. Never inserted into a benchmark document.
OBSERVABLE = b"""<!doctype html><script>
const orig=Object.keys, check=x=>{if(!x) throw Error("keys39")};
function size(x) { return Object.keys(x).length }
const sym=Symbol(), obj=Object.create({inherited:0});
let reads=0;
Object.defineProperty(obj,"getter",{configurable:true,enumerable:true,get(){reads++;}});
obj[3]=1; obj[sym]=1;
Object.defineProperty(obj,"hidden",{value:1});
for(let i=0;i<2048;i++) check(size(obj)===2);
check(reads===0);
delete obj[3]; check(size(obj)===1);
Object.defineProperty(obj,"getter",{enumerable:false}); check(size(obj)===0);
obj.extra=0; check(size(obj)===1);
let saved=Object.keys(obj); saved[0]="changed"; saved.push("x");
check(size(obj)===1 && Object.keys(obj)[0]==="extra" && saved.length===2);
check(size("abc")===3 && size([,,1])===1 && size(3)===0);
let traps="";
const p=new Proxy({x:1,y:2},{ownKeys(){traps+="k";return ["y","x"]},
  getOwnPropertyDescriptor(t,k){traps+=k; return Object.getOwnPropertyDescriptor(t,k)},
  get(){throw Error("getter")}});
check(size(p)===2 && traps==="kyx");
let caught=0;
try { size(null) } catch(e){ if(e instanceof TypeError) caught++ }
try { size(new Proxy({}, {ownKeys(){throw 19}})) } catch(e){if(e===19)caught++}
check(caught===2);
check(orig.call(null,obj).length===1 && orig.apply(null,[obj]).length===1);
let events="";
const desc=Object.getOwnPropertyDescriptor(Object,"keys");
Object.defineProperty(Object,"keys",{configurable:true,get(){
  events+="k"; return x=>{events+="c"; return {get length(){events+="l";return 43}}}
}});
try {
  check(size(obj)===43 && events==="kcl");
  events="";
  check(Object.keys((events+="a",obj)).length===43 && events==="kacl");
} finally { Object.defineProperty(Object,"keys",desc) }
check(size(obj)===1);
document.title=JSON.stringify([[0,true]]);
</script>"""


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


def review(browser, page, locate=None):
    threads, rows = {}, Counter()
    slots = Counter()
    groups = {}
    def add(key, i, count, elements):
        target = groups.setdefault(key, Counter())
        if i == 102:
            target["exceptions"] += count
            return
        target["arrays"] += count
        target["elements"] += elements
        if i < 42 and i // 2 % 7 in (0, 2):
            name = "direct" if i // 2 % 7 == 0 else "move"
            target[name] += count
            target[name + "_elements"] += elements
            if i % 2:
                target[name + "_cache_hits"] += count

    for is_page, line in [(flag, line) for flag, data in ((False, browser), (True, page)) for line in data.splitlines()]:
        m = re.fullmatch(rb"KEYS39 (\d+) (\d+) (\d+) ([01]) (\d+) (\d+) (\[.*\])", line)
        check(m, "Truncated or interleaved count")
        pid, tid, n, done, lo, hi = map(int, m.groups()[:6])
        key = pid, tid
        prev, ended = threads.get(key, (0, False))
        limit = 1 if prev == 0 else (prev // PERIOD + 1) * PERIOD
        check(not ended and (prev <= n < limit if done and prev else n == limit and not done),
              "Missing or duplicate batch")
        bins, counted, seen = json.loads(m[7]), 0, set()
        check(not bins or 0 < lo <= hi, "Invalid batch timestamp")
        if locate and bins:
            where, timed = locate(lo, hi) if is_page else ("browser", None)
        for i, count, elements in bins:
            check(all(type(v) is int for v in (i, count, elements)) and 0 <= i < 103 and i not in seen
                  and count > 0 and 0 <= elements <= count * (2**32 - 1), "Invalid batch")
            seen.add(i)
            counted += count
            rows[i] += count
            slots[i] += elements
            if locate:
                add(where, i, count, elements)
                if timed:
                    add(timed, i, count, elements)
        check(prev + counted == n, "Unreconciled batch")
        threads[key] = n, done
    check(rows and slots[102] == 0, "Missing or invalid counts")
    missed = sum(PERIOD - 1 for _, done in threads.values() if not done)
    detail = []
    for i in sorted(rows):
        if i >= 98:
            key = dict(dispatch="regular", use=SLOW[i-98], cache="unclassified")
        else:
            tier, use = divmod(i // 2, 7)
            key = dict(dispatch=TIERS[tier], use=USES[use], cache="hit" if i % 2 else "new")
        detail.append(dict(**key, calls=rows[i], elements=slots[i]))
    direct = [row for row in detail if row["dispatch"] in TIERS[:3] and row["use"] == USES[0]]
    moved = [row for row in detail if row["dispatch"] in TIERS[:3] and row["use"] == USES[2]]
    extra = {}
    if locate:
        parts = {k: v for k, v in groups.items() if isinstance(k, str)}
        check(sum(g["arrays"] + g["exceptions"] for g in parts.values()) == sum(rows.values()),
              "Window partition failed")
        extra = dict(partitions=parts, inside_by_suite=[dict(suite=s, phase=p, iterations=i, **v)
                     for (s, p, i), v in sorted((k, v) for k, v in groups.items() if isinstance(k, tuple))])
    return dict(result_arrays=sum(rows.values()) - rows[102], elements=sum(slots.values()),
                exceptions=rows[102], observed_threads=len(threads), missing_calls_at_most=missed,
                direct_overwrite=sum(row["calls"] for row in direct),
                direct_cache_hits=sum(row["calls"] for row in direct if row["cache"] == "hit"),
                move_overwrite=sum(row["calls"] for row in moved), breakdown=detail,
                browser_sha256=sha256(browser).hexdigest(), page_sha256=sha256(page).hexdigest(), **extra)


def env_for(path):
    env = dict(os.environ, SANDERLING_PAGE_ERRORS=str(path))
    for name in ("J8_TRACE_JIT", "J8_ADAPTIVE_JIT", "SANDERLING_SLOW_STEPS", "SANDERLING_PROCESSES"):
        env.pop(name, None)
    return env


def page_run(app, html, expected, child):
    from bench_engine import Page
    with HTTPServer(("127.0.0.1", 0), Page) as server:
        server.pages = {"/suite": html}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run = subprocess.run([str(app), "--measure", f"http://127.0.0.1:{server.server_port}/suite"],
                                 capture_output=True, env=env_for(child), check=True, timeout=45)
        finally:
            server.shutdown()
    result = json.loads(json.loads(run.stdout)["title"])
    check(json.dumps([v for t, v in result]) == json.dumps(expected), "Page answers differ")
    return run.stderr, dict(document_sha256=sha256(html).hexdigest(), answers=expected)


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


def counters(raw):
    check(b"panicked at" not in raw and b"network error:" not in raw, "Browser failed")
    markers = [line for line in raw.splitlines() if line.startswith(b"KEYS39 ")]
    check(len(markers) == raw.count(b"KEYS39 "), "Interleaved log")
    return b"".join(line + b"\n" for line in markers)


def run(label, app):
    import bench_engine
    app = app.resolve()
    out = Path("results") / ("keys39-" + label)
    out.mkdir(parents=True, exist_ok=False)
    html, cases, answers = bench_engine.workload("reports")
    check(cases == ["metrics"] and answers == [[6000, 1000, 2000, 600]], "Unexpected reports fixture")
    summary = dict(label=label, source=BASE[label], executable_sha256=sha256(app.read_bytes()).hexdigest(),
                   diagnostic_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), workloads={},
                   scope="Whole process trees including startup and the harness. No timing claims. "
                         "Counts are successful result arrays and their logical elements. "
                         "Only quick entries distinguish private cache hit from new names. "
                         "Use is the static bytecode continuation, with one optional Mov. "
                         "An immediate overwrite indicates potential reach only. "
                         "A move can leave an alias. JIT native includes forwarded calls. "
                         "Missing-call bounds apply to observed threads with incomplete shutdown logs. "
                         "Speedometer partitions include setup in the process total only. Inside-action estimates "
                         "use content-process batches wholly within one official mark after a 1 ms plus drift margin. "
                         "Boundary and straddling batches are unresolved. Coincident background activity is possible.")
    for name in ("observable", "reports", "speedometer"):
        with tempfile.TemporaryDirectory() as temp:
            child = Path(temp) / "child.log"
            if name == "speedometer":
                stderr, meta = speedometer_run(app, Path(temp) / "sp", child, out)
            else:
                stderr, meta = page_run(app, html if name == "reports" else OBSERVABLE,
                                         answers if name == "reports" else [True], child)
            page = child.read_bytes() if child.exists() else b""
            browser_log, page_log = counters(stderr), counters(page)
            (out / (name + ".browser.log")).write_bytes(browser_log)
            (out / (name + ".page.log")).write_bytes(page_log)
            if name == "speedometer":
                check(page_log, "Missing Speedometer content counters")
            data = review(browser_log, page_log, partition(out) if name == "speedometer" else None)
            if name == "observable":
                check(data["result_arrays"] + data["missing_calls_at_most"] >= 2048, "Missing guard exercise")
            if name == "reports":
                n, missing = data["result_arrays"], data["missing_calls_at_most"]
                check(n + missing >= 12000, "Missing report allocations")
                meta.update(expected_report_arrays=12000, expected_report_elements=101945,
                            exact_report_totals=(n == 12000 and data["elements"] == 101945 and not data["exceptions"]))
            meta.update(browser_batches=stderr.count(b"KEYS39 "), page_batches=page.count(b"KEYS39 "))
            summary["workloads"][name] = dict(**meta, counts=data)
            print(label, name, json.dumps({k:v for k,v in data.items() if k != "inside_by_suite"}), flush=True)
            (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def replay(folder):
    data = json.loads((folder / "summary.json").read_text())
    check(data["source"] == BASE[data["label"]], "Wrong source")
    for name in ("observable", "reports", "speedometer"):
        saved = data["workloads"][name]
        browser, page = [(folder / (name + "." + chan + ".log")).read_bytes() for chan in ("browser", "page")]
        if name == "speedometer":
            check(saved["windows_sha256"] == sha256((folder / "windows.json").read_bytes()).hexdigest(), "Window mismatch")
        check(saved["counts"] == review(browser, page, partition(folder) if name == "speedometer" else None)
              and saved["browser_batches"] == len(browser.splitlines())
              and saved["page_batches"] == len(page.splitlines()), "Mismatched evidence")
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=("instrument", "run", "review"))
    cli.add_argument("target")
    cli.add_argument("app", nargs="?", type=Path)
    args = cli.parse_args()
    if args.command == "review":
        replay(Path(args.target))
    else:
        check(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and sys.platform == "linux"
              and os.uname().machine == "x86_64" and args.target in BASE, "Use disposable hosted Linux x86_64")
        if args.command == "instrument":
            instrument(args.target)
        else:
            check(args.app, "Supply instrumented binary")
            run(args.target, args.app)
