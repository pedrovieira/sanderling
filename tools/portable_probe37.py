"""Optional disposable hosted build for portable_gate37.py --probe.

Run python3 ../harness/tools/portable_probe37.py instrument at revision 66b876e
in a fresh hosted checkout, then build a separate diagnostic binary. No patch
from this file belongs in a benchmark build. No source or object address is logged.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


REV = "66b876e86339bd0698edd9c191e66dc3234b14f6"
# Three workflow/report commits follow the engine baseline 79597cf8.
PARENT = "3b465c0e630acd74512277128e127fba8b856b7e"
MODES = ("normal", "budget", "null", "mismatch")
NAMES = ("plain37", "named37", "sparse37", "zero37")
MASKS = (1, 1, 0x8005, 0)
EVENTS = ("unused", "hit", "far", "metadata_fallback", "forgot", "relearned",
          "changed_target", "generation", "retired", "settled", "empty_mask",
          "null_table", "different_mask")
FAULT = {"budget": 10, "null": 11, "mismatch": 12}


def require(ok, message):
    if not ok:
        raise ValueError(message)


# The callback uses exactly the existing Answer signature via PreserveAll.
# It only counts, with a logarithmic sampling interval for the log. One byte
# holds the call's bit index and the fresh or cache-loaded fixture function.
RUST = r"""
fn count37(event: u64, tag: u64) {
    use core::sync::atomic::{AtomicU64, Ordering};
    let (origin, slot) = (tag & 15, tag >> 4);
    if origin == 0 { return; }
    static HITS: [AtomicU64; 3328] = [const { AtomicU64::new(0) }; 3328];
    let index = (event * 256 + tag) as usize;
    let n = HITS[index].fetch_add(1, Ordering::Relaxed) + 1;
    if n.is_power_of_two() {
        std::eprintln!("PORTABLE37 event {} {} {} {} {}", std::process::id(), origin, event, slot, n);
    }
}

native! {
    fn probe37[](_ctx: *mut MachineCtx, event: u64, origin: u64) -> u64 {
        if event >= 10 { count37(3, origin); }
        count37(event, origin);
        0
    }
}
"""

BEFORE = r"""
                let previous = prepared.portable_mask.get();
                // Each synthetic page uses one fixed suffix across all its visits.
                let (fixture37, mode37) = loaded.info.name.as_str().rsplit_once('_').unwrap_or(("", ""));
                let origin = if matches!(mode37, "normal" | "budget" | "null" | "mismatch")
                        && !heat.is_made() && self.shelf_of(loaded).is_some_and(|s| !s.lasts()) {
                    let key: u8 = match fixture37 {
                        "plain37" => 1,
                        "named37" => 3,
                        "sparse37" => 5,
                        "zero37" => 7,
                        _ => 0,
                    };
                    if key == 0 { 0 } else { key + u8::from(heat.reload37.get()) }
                } else { 0 };
                if origin != 0 {
                    prepared.probe37.set(origin);
                }
                let records_before = self.callees.directs.get();"""

AFTER = r"""
                if previous != 0 {
                    assert_eq!(prepared.portable_mask.get(), 0);
                    assert_eq!(prepared.portable_calls.get(), 0);
                    count37(8, u64::from(prepared.probe37.get()));
                }
                if origin != 0 {
                    let adopted = prepared.portable_mask.get();
                    let records = self.callees.directs.get() - records_before;
                    let present = prepared.portable_calls.get() != 0;
                    if adopted != 0 {
                        match mode37 {
                            "null" => prepared.portable_calls.set(0),
                            "mismatch" => prepared.portable_mask.set(adopted ^ 0x4000),
                            _ => (),
                        }
                    }
                    std::eprintln!("PORTABLE37 install {} {} {} {} {} {} {} {} {}",
                        std::process::id(), origin, machine.portable_mask, adopted, records, u8::from(present),
                        prepared.portable_mask.get(), u8::from(prepared.portable_calls.get() != 0), mode37);
                }"""

STUB = r"""
fn probe37(b: &mut FunctionBuilder<'_>, ctx: Value, origin: Value, event: i64) {
    let event = b.ins().iconst(I64, event);
    probe_value37(b, ctx, origin, event);
}

fn probe_value37(b: &mut FunctionBuilder<'_>, ctx: Value, origin: Value, event: Value) {
    let trusted = MemFlagsData::trusted();
    let helpers = b.ins().load(I64, trusted, ctx, offset(MachineCtx::HELPERS));
    let to = b.ins().load(I64, trusted, helpers, offset(Helpers::PROBE37));
    let through = b.ins().load(I64, trusted, ctx, offset(MachineCtx::CAREFUL));
    let mut signature = Signature::new(CallConv::PreserveAll);
    signature.params.extend(CAREFUL.map(AbiParam::new));
    let signature = b.import_signature(signature);
    b.ins().call_indirect(signature, through, &[to, ctx, event, origin]);
}

"""


def instrument():
    require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted", "Use a disposable hosted checkout")
    require(sys.platform == "linux" and os.uname().machine == "x86_64", "Use Linux x86-64")
    require(subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip() == REV, "Wrong source")
    # A shallow hosted checkout still carries the full commit header.
    header = subprocess.check_output(["git", "cat-file", "commit", "HEAD"]).split(b"\n\n", 1)[0]
    parents = [line[7:].decode() for line in header.splitlines() if line.startswith(b"parent ")]
    require(parents == [PARENT], "Wrong parent")
    root = Path("js/crates")
    machine = root / "j8executor/src/machine.rs"
    executor = root / "j8executor/src/lib.rs"
    script = root / "j8cranelift/src/script.rs"
    kept = root / "j8cranelift/src/kept.rs"
    backend = root / "j8cranelift/src/lib.rs"
    changed = {p: p.read_text(encoding="utf8") for p in (machine, executor, script, kept, backend)}
    for p, src in changed.items():
        original = subprocess.check_output(["git", "show", "HEAD:" + p.as_posix()]).decode()
        require(src == original, f"Source already modified in {p}")

    def replace(p, old, new):
        require(changed[p].count(old) == 1, f"Need exactly one {old!r} in {p}")
        changed[p] = changed[p].replace(old, new)

    def add(p, old, extra):
        replace(p, old, old + extra)

    replace(backend, '("enable_verifier", if cfg!(debug_assertions) { "true" } else { "false" })',
            '("enable_verifier", "true")')
    add(executor, "    records: Cell<bool>,", "\n    probe37: Cell<u8>,")
    add(executor, "            records: Cell::new(false),", "\n            probe37: Cell::new(0),")
    add(machine, "    pub const PORTABLE_MASK: usize = core::mem::offset_of!(ExecutionData, portable_mask);",
        "\n    pub const PROBE37: usize = core::mem::offset_of!(ExecutionData, probe37);")
    add(machine, "    samples: Cell<u32>,", "\n    reload37: Cell<bool>,")
    add(machine, "Self { batched: Cell::new(0),", " reload37: Cell::new(false),")
    add(machine, "            let found = machine.is_some();", "\n            heat.reload37.set(found);")
    add(machine, "    wraps_this: Cell<bool>,", "\n    probe37: u8,\n    forgot37: Cell<u8>,")
    add(machine, "    pub const OTHERS: usize = core::mem::offset_of!(Self, others);",
        "\n    pub const PROBE37: usize = core::mem::offset_of!(Self, probe37);")
    add(machine, "        Self { word: Cell::new(Callee::NONE),", " probe37: 0, forgot37: Cell::new(0),")
    add(machine, "                        let call = &*core::ptr::with_exposed_provenance::<Direct>(note as usize);",
        "\n                        count37(9, u64::from(call.probe37));")
    replace(machine, "            .map(|(_, (pc, w))| Direct::new(pc, w))", """
            .map(|(bit, (pc, w))| {
                let mut call = Direct::new(pc, w);
                let origin = prepared.probe37.get();
                if origin != 0 { call.probe37 = origin | ((bit as u8) << 4); }
                call
            })""")
    replace(machine, "fn install_portable_calls(&self, prepared: &ExecutionData, mask: u16)",
            "fn install_portable_calls(&self, prepared: &ExecutionData, mask: u16, deny37: bool)")
    replace(machine, "        if !Direct::PORTABLE || count == 0 || total > (1 << 20) / Direct::SIZE {", """
        let cap = if deny37 { 0 } else { (1 << 20) / Direct::SIZE };
        if !Direct::PORTABLE || count == 0 || total > cap {""")
    old = """                if machine.portable_mask != 0 || prepared.portable_mask.get() != 0 {
                    self.install_portable_calls(prepared, machine.portable_mask);
                }"""
    injected = old.replace("machine.portable_mask);", 'machine.portable_mask, origin != 0 && mode37 == "budget");')
    replace(machine, old, BEFORE + "\n" + injected + AFTER)
    replace(machine, "        self.word.set(Callee::NONE);", """
        if self.probe37 != 0 && self.word.get() != Callee::NONE {
            self.forgot37.set(self.forgot37.get().max(1));
            count37(4, u64::from(self.probe37));
        }
        self.word.set(Callee::NONE);""")
    replace(machine, "        self.word.set(callee.bits());", """
        if self.forgot37.replace(0) == 2 {
            count37(5, u64::from(self.probe37));
        } else if self.word.get() != Callee::NONE && self.word.get() != callee.bits() {
            count37(6, u64::from(self.probe37));
        }
        self.word.set(callee.bits());""")
    add(machine, "        if self.generation.replace(generation) != generation {", """
            for d in self.calls.borrow().iter().flat_map(|calls| &**calls) {
                if d.probe37 != 0 && (d.word.get() != Callee::NONE || d.forgot37.get() != 0) {
                    d.forgot37.set(2);
                    count37(7, u64::from(d.probe37));
                }
            }""")
    add(machine, "    direct: Find,", "\n    probe37: Answer,")
    add(machine, "    pub const FIND: usize = core::mem::offset_of!(Self, find);",
        "\n    pub const PROBE37: usize = core::mem::offset_of!(Self, probe37);")
    replace(machine, "static HELPERS: Helpers = Helpers { same_text,", RUST + "\nstatic HELPERS: Helpers = Helpers { probe37, same_text,")
    replace(kept, 'all.update(b"portable-call-mask-v3");', 'all.update(b"portable-call-mask-v3-probe-names");')

    add(script, "const CAREFUL: [Type; 4] = [I64; 4];", "\n" + STUB)
    add(script, "    let next = has_room(&mut b, ctx, top, other);", """
    let origin = b.ins().uload8(I64, trusted, call, offset(Direct::PROBE37));
    probe37(&mut b, ctx, origin, 1);""")
    add(script, "    let others = b.ins().load(I16, trusted, call, offset(Direct::OTHERS));", """
    let origin = b.ins().uload8(I64, trusted, call, offset(Direct::PROBE37));
    probe37(&mut b, ctx, origin, 2);""")
    key = """                self.b.switch_to_block(other);
                self.call_window(MachineCtx::CALL, w.b(), w.a(), ret);"""
    replace(script, key, """                self.b.switch_to_block(other);
                let origin = self.b.ins().uload8(I64, MemFlagsData::trusted(), self.prepared, offset(CallLayout::PROBE37));
                let origin = self.b.ins().bor_imm_s(origin, i64::from(bit.trailing_zeros()) << 4);
                // Classify the actual operands taken to the fallback, independently of the fixture name.
                let empty = self.b.ins().iconst(I64, 10);
                let missing = self.b.ins().iconst(I64, 11);
                let different = self.b.ins().iconst(I64, 12);
                let no_table = self.b.ins().select(mask, missing, empty);
                let reason = self.b.ins().select(table, different, no_table);
                probe_value37(&mut self.b, self.ctx, origin, reason);
                self.call_window(MachineCtx::CALL, w.b(), w.a(), ret);""")
    for path, src in changed.items():
        path.write_text(src, encoding="utf8")


def review(data, mode):
    require(mode in MODES, "Unknown mode")
    installs = []
    counts = {}
    for line in data.splitlines():
        if b"PORTABLE37 " not in line:
            continue
        row = line.decode("ascii").split()
        require(row[0] == "PORTABLE37", f"Interleaved diagnostic {line[:200]}")
        if len(row) == 7 and row[1] == "event":
            pid, origin, event, bit, n = map(int, row[2:])
            require(1 <= origin <= 8 and 1 <= event < len(EVENTS) and n > 0 and n & (n-1) == 0,
                    f"Invalid event {row}")
            require(0 <= bit < 16 and MASKS[(origin - 1) // 2] & (1 << bit), f"Unknown call bit {row}")
            key = (pid, origin, event, bit)
            require(n == max(1, 2 * counts.get(key, 0)), f"Lost or duplicate event {row}")
            counts[key] = n
            continue
        require(len(row) == 11 and row[1] == "install" and row[-1] == mode, f"Bad install row {row}")
        pid, origin, emitted, adopted, records, pointer, published, visible = map(int, row[2:-1])
        require(1 <= origin <= 8 and 0 <= emitted <= 65535, f"Bad metadata {row}")
        site = (origin - 1) // 2
        require(emitted & ~MASKS[site] == 0, f"Selected a native or absent site {row}")
        expected = 0 if mode == "budget" else emitted
        require(adopted == expected and records == bin(expected).count("1") and pointer == int(bool(expected)),
                f"Wrong record allocation {row}")
        actual_mask = expected ^ 0x4000 if expected and mode == "mismatch" else expected
        require(published == actual_mask and visible == int(bool(expected) and mode != "null"), f"Bad fault injection {row}")
        installs.append(dict(pid=pid, origin=origin, emitted=emitted, adopted=adopted, records=records,
                             pointer=pointer, published=published, visible=visible))
    require(installs, "No fixture functions installed. Use the instrumented executable with --probe")
    totals, slots = {}, {}
    for origin in range(1, 9):
        site = (origin - 1) // 2
        label = NAMES[site] + (" fresh" if origin % 2 else " reload")
        seen = [r for r in installs if r["origin"] == origin]
        require(any(row["emitted"] == MASKS[site] for row in seen), f"No full mask for {label} in {mode}. Seen {seen}")
        lower = {name: sum(n for (_, o, k, _), n in counts.items() if o == origin and event == k)
                 for event, name in enumerate(EVENTS) if event}
        totals[label] = lower
        slots[label] = {}
        for bit in range(16):
            if not MASKS[site] & (1 << bit):
                continue
            by_bit = {name: sum(n for (_, o, k, b), n in counts.items()
                                if o == origin and event == k and b == bit)
                      for event, name in enumerate(EVENTS) if event}
            slots[label][bit] = by_bit
            required = ("hit", "far") if mode == "normal" else (EVENTS[FAULT[mode]],)
            require(all(by_bit[name] for name in required), f"Unobserved path at {label} bit {bit} in {mode}: {by_bit}")
        if site == 3:
            require(not any(lower.values()), f"Zero-mask function used a record {label}")
        elif mode == "normal":
            require(lower["hit"] > 0 and lower["far"] > 0, f"Missing direct or miss path for {label} {lower}")
        else:
            require(lower["metadata_fallback"] > 0 and lower["hit"] == lower["far"] == 0,
                    f"Expected only metadata fallback for {label} in {mode} {lower}")
    result = dict(source=REV, mode=mode, installs=installs, minimum_events=totals, minimum_by_slot=slots,
                  note="Logged powers of two per process and origin give lower bounds. Relearning requires a successful lookup on the same previously populated record after a change of GC generation.")
    print(json.dumps(result, sort_keys=True), flush=True)
    if mode == "normal":
        require(any(r["forgot"] and r["relearned"] and r["generation"] for r in totals.values()),
                "No live records observed through collection and relearning")
        require(any(totals[k]["changed_target"] or totals[k]["retired"] for k in ("named37 fresh", "named37 reload")),
                "No changed target or retired portable version for named37")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=("instrument", "review"))
    cli.add_argument("--mode", choices=MODES, default="normal")
    cli.add_argument("log", nargs="?", type=Path)
    args = cli.parse_args()
    if args.command == "instrument":
        instrument()
    else:
        require(args.log, "A diagnostic log is required")
        review(args.log.read_bytes(), args.mode)
