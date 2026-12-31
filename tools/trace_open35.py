"""Hosted Linux only. Aggregate generic CALL dispositions on the scheduling control.

From the disposable checkout run python3 ../harness/tools/trace_open35.py instrument
Build normally into engines/D/sanderling, then from the workspace root run
xvfb-run -a -s '-screen 0 1440x1000x24' python3 harness/tools/trace_open35.py workload
Recheck counters offline with python3 trace_open35.py review results/open35.log
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading


BASE = "1eb38e59ca34a7b86825eaf6f80773492eac2180"
PERIOD = 32768
ORIGINS = ("auxiliary", "direct_far", "nested", "other_outer", "reusable_after_16",
           "unselected_fresh", "unselected_reload", "selected_fresh", "selected_reload")
OUTCOMES = ("plain_js_open", "bound_js_open", "forwarded_js_open", "fallback")
STABILITY = ("single", "one_function", "changing_function", "no_comparison",
             "same_closure", "different_closure")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


# The first 36 fields partition generic dispositions. Four groups of six
# additional fields classify plain JS opens for the first sixteen sites.
# A site belongs to its caller ExecutionData. Nothing identifying it is logged.
RUST = r"""
#[derive(Clone, Copy, Default)]
struct Open35Site {
    thread: u64,
    first: u64,
    count: u64,
    varied: bool,
    generation: u64,
    word: u64,
}

struct Open35 {
    thread: u64,
    total: u64,
    bins: [u64; 60],
}

std::thread_local! {
    static OPEN35: core::cell::RefCell<Open35> = {
        use core::sync::atomic::{AtomicU64, Ordering};
        static NEXT: AtomicU64 = AtomicU64::new(1);
        core::cell::RefCell::new(Open35 {
            thread: NEXT.fetch_add(1, Ordering::Relaxed), total: 0, bins: [0; 60]
        })
    };
}

impl Open35 {
    #[cold]
    fn write(&self, done: u8) {
        use std::io::Write as _;
        let row = std::format!("OPEN35 {} {} {} {} {:?}\n",
            std::process::id(), self.thread, self.total, done, self.bins);
        std::io::stderr().lock().write_all(row.as_bytes()).expect("write open counters");
    }

    fn note(&mut self, ctx: &MachineCtx, word: u64, func: u64) {
        let tag = ctx.open35_tag;
        let site = (tag & 63) as usize;
        // 0 auxiliary, 1 direct miss, 2 inner, 3 other ordinary, 4 beyond
        // the first 16. 16..32 and 32..48 each encode a 4-bit slot.
        let outcome = if word == 0 { 3 } else if tag & 128 != 0 { 2 } else if tag & 64 != 0 { 1 } else { 0 };
        let origin = if site < 5 {
            site
        } else {
            assert!((16..48).contains(&site));
            // SAFETY: only an outer call can carry a slot. Its own prepared
            // data is passed by the executing code, before it enters the stub.
            // No collection, frame transfer or JS execution intervenes.
            let heat = unsafe { &(*ctx.open35_caller).heat };
            let origin = (if site >= 32 { 7 } else { 5 }) + usize::from(heat.open35_reload.get());
            if outcome == 0 {
                let slots = heat.open35_sites.get_or_init(|| Box::new(Default::default()));
                let slot = &slots[site & 15];
                let mut history = slot.get();
                if history.thread != self.thread {
                    history = Open35Site { thread: self.thread, first: func, ..Default::default() };
                }
                let bins = &mut self.bins[36 + (origin - 5) * 6..];
                // Count all opens of each site with its final classification
                // at this snapshot, including the calls before the first change.
                if history.count != 0 {
                    let old = if history.varied { 2 } else if history.count == 1 { 0 } else { 1 };
                    bins[old] -= history.count;
                }
                history.varied |= history.first != func;
                history.count += 1;
                let new = if history.varied { 2 } else if history.count == 1 { 0 } else { 1 };
                bins[new] += history.count;
                // Direct compares the closure word. Never compare words over
                // a GC boundary, a redirected call or an unknown fallback.
                let comparison = if history.word == 0 || history.generation != ctx.generation {
                    3
                } else if history.word == word { 4 } else { 5 };
                bins[comparison] += 1;
                history.word = word;
                history.generation = ctx.generation;
                slot.set(history);
            } else if let Some(slots) = heat.open35_sites.get() {
                let slot = &slots[site & 15];
                slot.set(Open35Site { word: 0, ..slot.get() });
            }
            origin
        };
        self.bins[4 * origin + outcome] += 1;
        self.total += 1;
        if self.total == 1 || self.total % 32768 == 0 {
            self.write(0);
        }
    }
}

impl Drop for Open35 {
    fn drop(&mut self) {
        if self.total != 0 {
            self.write(1);
        }
    }
}

native! {
    fn open35[](ctx: *mut MachineCtx, word: u64, func: u64) -> u64 {
        // SAFETY: the active machine context passed by the launcher.
        OPEN35.with(|state| state.borrow_mut().note(unsafe { &*ctx }, word, func));
        0
    }
}
"""


# Emit a normal helper through the existing PreserveAll thunk, after the last
# guard in open. MachineCtx::CAME is scratch for the thunk's return value.
COUNT = """
    if count_open35 {
        let helpers = b.ins().load(I64, trusted, ctx, offset(MachineCtx::HELPERS));
        let probe = b.ins().load(I64, trusted, helpers, offset(Helpers::OPEN35));
        let through = b.ins().load(I64, trusted, ctx, offset(MachineCtx::CAREFUL));
        let func = b.ins().uload32(trusted, entry, offset(CallLayout::CALLEE_FUNC));
        let mut signature = Signature::new(CallConv::PreserveAll);
        signature.params.extend(CAREFUL.map(AbiParam::new));
        let signature = b.import_signature(signature);
        b.ins().call_indirect(signature, through, &[probe, ctx, word, func]);
    }"""


def instrument():
    check(subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip() == BASE, "Wrong control")
    root = Path("js/crates")
    machine = root / "j8executor/src/machine.rs"
    script = root / "j8cranelift/src/script.rs"
    changed = {p: p.read_text() for p in (machine, script)}

    def replace(p, key, value):
        check(changed[p].count(key) == 1, f"Expected one {key!r} in {p}")
        changed[p] = changed[p].replace(key, value)

    def add(p, key, extra):
        replace(p, key, key + extra)

    # Preserve the actual compiler's source feedback. The marker is an
    # immediate in emitted code, so a later local tier cannot relabel old code.
    add(machine, "    natives: Box<[(u32, ic::Likely)]>,",
        "\n    pub open35_sites: Option<Box<[(usize, bool)]>>,")
    add(machine, "            natives: prepared.calls.get().into_iter().flatten().filter_map(|(pc, seen)| Some((*pc, seen.likely()?))).collect(),", """
            open35_sites: (!trusts && !prepared.heat.is_made()
                && exe.shelf_of(loaded).is_some_and(|s| !s.lasts())).then(|| {
                loaded.bytecode().insns.iter().enumerate()
                    .filter(|(_, w)| matches!(w.op(), Some(Op::Call | Op::CallNamed)))
                    .take(16)
                    .map(|(pc, _)| (pc, prepared.call_ic(pc).is_some_and(|seen|
                        matches!(seen.seen(), ic::CallSeen::Function(_)))))
                    .collect()
            }),""")
    add(machine, "    samples: Cell<u32>,", """
    open35_sites: core::cell::OnceCell<Box<[Cell<Open35Site>; 16]>>,
    open35_reload: Cell<bool>,""")
    add(machine, "Self { batched: Cell::new(0),", " open35_sites: Default::default(), open35_reload: Cell::new(false),")
    add(machine, "            let found = machine.is_some();", "\n            heat.open35_reload.set(found);")
    add(machine, "    left: Option<Result<Flow<'static>, Error>>,", """
    open35_tag: u32,
    open35_caller: *const ExecutionData,""")
    add(machine, "            tick: &raw mut budget.tick,", """
            open35_tag: 0, open35_caller: core::ptr::null(),""")
    add(machine, "    pub const TICK: usize = core::mem::offset_of!(Self, tick);", """
    pub const OPEN35_TAG: usize = core::mem::offset_of!(Self, open35_tag);
    pub const OPEN35_CALLER: usize = core::mem::offset_of!(Self, open35_caller);""")
    add(machine, "    direct: Find,", "\n    open35: Answer,")
    add(machine, "    pub const FIND: usize = core::mem::offset_of!(Self, find);",
        "\n    pub const OPEN35: usize = core::mem::offset_of!(Self, open35);")
    replace(machine, "static HELPERS: Helpers = Helpers { same_text,", RUST + "\nstatic HELPERS: Helpers = Helpers { open35, same_text,")
    add(machine, "        fn machine_call[](ctx: *mut MachineCtx, pc: u32, win: u32, argc: u32, ret: u32) -> usize {",
        "\n            open35(ctx, 0, 0);")

    # Only the fallback of call_function is a candidate. Other ordinary-looking
    # instructions may be intrinsic slow paths or calls in merged functions.
    add(script, "    calls: &'a (usize, Vec<(u32, u32)>),", "\n    open35_origin: Option<i64>,")
    add(script, "            calls: &job.calls,", "\n            open35_origin: None,")
    replace(script, "            None => self.call_window(MachineCtx::CALL, w.b(), w.a(), ret),", """
            None => {
                self.open35_origin = Some(if self.inner.is_some() {
                    2
                } else if !matches!(w.op(), Some(Op::Call | Op::CallNamed)) {
                    0
                } else if let Some(sites) = &self.source.open35_sites {
                    match sites.binary_search_by_key(&self.pc, |&(pc, _)| pc) {
                        Ok(index) => (if sites[index].1 { 32 } else { 16 }) + index as i64,
                        Err(_) => 4,
                    }
                } else {
                    3
                });
                self.call_window(MachineCtx::CALL, w.b(), w.a(), ret);
            }""")
    add(script, "        let to = self.of_context(I64, which);", """
        if which == MachineCtx::CALL {
            let tag = self.open35_origin.take().unwrap_or(0);
            let marker = self.b.ins().iconst(I32, tag);
            self.b.ins().store(MemFlagsData::trusted(), marker, self.ctx, offset(MachineCtx::OPEN35_TAG));
            if tag >= 16 {
                self.b.ins().store(MemFlagsData::trusted(), self.prepared, self.ctx, offset(MachineCtx::OPEN35_CALLER));
            }
        }""")
    # direct_far and forwarded can tail-call the shared stub. The getter uses
    # the open generator too, so exclude its ordinary fast path explicitly.
    add(script, "    let calls = b.ins().load(I64, trusted, ctx, offset(MachineCtx::CALL));", """
    let marker = b.ins().iconst(I32, 1);
    b.ins().store(trusted, marker, ctx, offset(MachineCtx::OPEN35_TAG));""")
    replace(script, "        open(b, &[ctx, pc, registers, none, ret], window, other);", """
        b.ins().store(MemFlagsData::trusted(), none, ctx, offset(MachineCtx::OPEN35_TAG));
        open(b, &[ctx, pc, registers, none, ret], window, other, false);""")
    replace(script, "    calls(func, frontend, convention, target, Helpers::CALL, open);",
            "    calls(func, frontend, convention, target, Helpers::CALL, |b, p, w, o| open(b, p, w, o, true));")
    replace(script, "fn open(b: &mut FunctionBuilder<'_>, params: &[Value], window: Value, other: Block) {",
            "fn open(b: &mut FunctionBuilder<'_>, params: &[Value], window: Value, other: Block, count_open35: bool) {")
    for marker, bit in (("    let [target, this] = Layout::FAST_BOUND.map(|at| b.ins().load(I64, trusted, call, offset(at)));", 64),
                        ("    let to = b.ins().load(I64, trusted, ctx, offset(MachineCtx::CALL));", 128)):
        add(script, marker, f"""
    let marker = b.ins().load(I32, trusted, ctx, offset(MachineCtx::OPEN35_TAG));
    let marker = b.ins().bor_imm_s(marker, {bit});
    b.ins().store(trusted, marker, ctx, offset(MachineCtx::OPEN35_TAG));""")
    add(script, "    let next = has_room(b, ctx, top, other);", COUNT)
    for p, text in changed.items():
        p.write_text(text)


def review(raw):
    last, rows = {}, 0
    for line in raw.splitlines():
        if b"OPEN35 " not in line:
            continue
        match = re.fullmatch(rb"OPEN35 (\d+) (\d+) (\d+) ([01]) (\[.*\])", line)
        check(match, "Truncated or interleaved counters")
        pid, tid, n, done = map(int, match.groups()[:4])
        counts = json.loads(match[5])
        check(len(counts) == 60 and all(type(v) is int and v >= 0 for v in counts), "Bad bins")
        check(sum(counts[:36]) == n, "Disposition total mismatch")
        for k in range(4):
            stable = counts[36+k*6:42+k*6]
            check(sum(stable[:3]) == sum(stable[3:]) == counts[(5+k)*4], "Mismatched site counts")
        key = f"{pid}/{tid}"
        prev, ended, old = last.get(key, (0, False, [0]*60))
        expected = 1 if prev == 0 else (prev//PERIOD + 1)*PERIOD
        check(not ended and (prev <= n < expected if done else n == expected), "Missing counter interval")
        check(all(a <= b for a, b in zip(old[:36], counts[:36])), "Decreasing disposition count")
        last[key] = n, bool(done), counts
        rows += 1
    check(rows and raw.count(b"OPEN35 ") == rows, "Missing counters")
    totals = Counter()
    for _, _, record in last.values():
        totals.update(dict(enumerate(record)))
    detail = {}
    for j, name in enumerate(ORIGINS):
        detail[name] = {k: totals[4*j+i] for i, k in enumerate(OUTCOMES)}
        if j >= 5:
            detail[name].update({k: totals[36+6*(j-5)+i] for i, k in enumerate(STABILITY)})
    by_result = {field: sum(row[field] for row in detail.values()) for field in OUTCOMES}
    n = sum(by_result.values())
    fast = n - by_result["fallback"]
    check(fast > 0, "No successful JS opens")
    selected = {k: sum(detail[name][k] for name in ORIGINS[-2:]) for k in (*OUTCOMES, *STABILITY)}
    slack = sum(PERIOD-1 for _, done, _ in last.values() if not done)
    return dict(observed_dispositions=n, unflushed_upper_bound=slack,
                scope="Process lifetime including startup, harness, all iterations and shutdown. "
                      "One outcome per generic CALL, folding forwarding tail retries into the original call. "
                      "Fallback outcomes are unknown. No interpreter or successful Direct calls are counted.",
                interpretation="First 16 Call/CallNamed positions in the outer reusable function, restricted to "
                    "ordinary call_function emission. Selected requires Function feedback at compilation. "
                    "Reload means the caller was installed via Shelf.find. Single, one_function and changing_function "
                    "partition successful plain opens by site and thread, excluding bound, forwarded and fallback. "
                    "Closure comparisons use consecutive such calls in the same GC generation without intervening "
                    "fallback or redirection. They do not guarantee Direct hits. Stability is final only for the "
                    "observed prefix and can change retroactively. The upper bound applies to missing calls only.",
                by_origin=detail, dispositions=by_result, fast_js_opens=fast, selected=selected,
                selected_share_of_fast_opens_pct=100*selected["plain_js_open"]/fast,
                selected_repeat_word_share_of_fast_opens_pct=100*selected["same_closure"]/fast,
                threads={k: dict(observed=n, flushed=done) for k, (n, done, _) in last.items()})


def workload():
    from bench_speedometer import Browser, Page, REVISION, Server, export, require, verify
    out = Path("results")
    app = Path("engines/D/sanderling").resolve()
    with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as scratch:
        expected = export(Path("benchmark"), Path(root))
        page_errors = Path(scratch) / "page-errors"
        env = dict(os.environ, SANDERLING_PAGE_ERRORS=str(page_errors))

        def serve(*args):
            return Page(*args, directory=root)

        with Server(("127.0.0.1", 0), serve) as server, tempfile.TemporaryFile() as stderr:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with subprocess.Popen([str(app), "--mcp", "--show"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=stderr, text=True, encoding="utf8") as proc:
                    try:
                        rows, info = Browser(proc).measure(f"http://127.0.0.1:{server.server_port}/", Path(scratch))
                    finally:
                        proc.stdin.close()
                        try:
                            proc.wait(timeout=45)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            raise
            finally:
                server.shutdown()
            stderr.seek(0)
            raw = stderr.read() + b"\n" + page_errors.read_bytes()
    require(proc.returncode == 0 and b"panicked at" not in raw and b"network error:" not in raw, "Browser failure")
    require(info["viewport"] == [1280, 900, 1] and abs(float(info["display"]) - verify(rows, expected)) < .055,
            "Invalid benchmark run")
    require(len(rows) == 10 and sum(len(s["tests"]) for r in rows for s in r["tests"].values()) == 580,
            "Incomplete actions")
    evidence = review(raw)
    log = b"".join(line + b"\n" for line in raw.splitlines() if line.startswith(b"OPEN35 "))
    check(review(log) == evidence, "Lost evidence")
    (out / "open35.log").write_bytes(log)
    evidence.update(benchmark=REVISION, source=BASE, actions=580, iterations=10, viewport=info["viewport"],
                    executable_sha256=hashlib.sha256(app.read_bytes()).hexdigest(),
                    counters_sha256=hashlib.sha256(log).hexdigest())
    (out / "open35.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("instrument", "workload", "review"))
    parser.add_argument("log", type=Path, nargs="?")
    args = parser.parse_args()
    if args.command == "review":
        check(args.log, "Supply open35.log")
        print(json.dumps(review(args.log.read_bytes()), indent=2))
    else:
        check(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and sys.platform == "linux"
              and os.uname().machine == "x86_64", "Use a disposable hosted Linux VM")
        {"instrument": instrument, "workload": workload}[args.command]()
