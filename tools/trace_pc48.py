"""Add J8 bytecode locations to a disposable hosted Linux frame-pointer build."""
from pathlib import Path
import re
import subprocess
import sys
import json
import trace_jit_methods as methods

REV = "bc814c5513e34ce88f1eb15756bf1b88374352f0"

RANGES = r"""
    // Only the compiler writes these ranges. The executable can outlive
    // a Machine when another load keeps or adopts its memory.
    pub fn pc48_ranges(base: usize, addr: usize, len: usize, ranges: &[(u32, u32, u32)]) {
        use std::fmt::Write as _;
        use std::sync::atomic::{AtomicUsize, Ordering};
        static LEFT: AtomicUsize = AtomicUsize::new(64 << 20);
        let cost = ranges.len() * 24 + (1 + ranges.len() / 96) * 160;
        if LEFT.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |left| left.checked_sub(cost)).is_err() {
            j8_map_event(std::format!("U {base:x} {addr:x} {len}"));
            return;
        }
        for (i, part) in ranges.chunks(96).enumerate() {
            let mut row = std::format!("B {base:x} {addr:x} {len} {} {i} ", ranges.len());
            for &(lo, hi, loc) in part {
                write!(row, "{lo:08x}{hi:08x}{loc:08x}").expect("hex locations");
            }
            j8_map_event(row);
        }
    }
    pub fn pc48_drop(base: usize) {
        j8_map_event(std::format!("D {base:x}"));
    }
"""

COLLECT = r"""        // The last J8 passes copy and move instructions. Mark the final IR
        // block of each surviving origin. Leave new IR with no source unassigned.
        let func = &mut context.func;
        let mut cold = Vec::new();
        for block in func.layout.blocks() {
            if func.layout.is_cold(block) {
                cold.extend(func.layout.block_insts(block));
            }
        }
        for inst in cold {
            let loc = func.srcloc(inst);
            if !loc.is_default() {
                func.set_srcloc(inst, cranelift_codegen::ir::SourceLoc::new(loc.bits() | (1 << 30)));
            }
        }
        let code = Self::finish(isa, &mut context)?;
        let mut spans = Vec::new();
        if let Some(compiled) = context.compiled_code() {
            for span in compiled.buffer.get_srclocs_sorted() {
                let loc = if span.loc.is_abs() { span.loc.as_abs() }
                    else { span.loc.relocate(cranelift_codegen::ir::SourceLoc::new(0)) };
                if !loc.is_default() && span.start < span.end {
                    spans.push((span.start, span.end, loc.bits()));
                }
            }
        }
        Some((code, entries, spans))"""

TAG = r"""            // opcode 12, bytecode PC 13, kind 2, merged 1, fallback 2, cold 1.
            let op48 = self.source.code.insns[pc].op().map_or(0xfff, |o| u32::from(o.code()));
            let loc48 = if pc < 8192 && op48 < 4096 {
                cranelift_codegen::ir::SourceLoc::new(op48 | (pc as u32) << 12 | (1 << 25)
                    | (u32::from(self.inner.is_some()) << 27))
            } else { cranelift_codegen::ir::SourceLoc::default() };
            self.b.set_srcloc(loc48);"""


def transform(files):
    def edit(file, anchor, replacement):
        methods.require(files[file].count(anchor) == 1, (file, anchor, files[file].count(anchor)))
        files[file] = files[file].replace(anchor, replacement)
    lib = "j8cranelift/src/lib.rs"
    exe = "j8cranelift/src/executable.rs"
    script = "j8cranelift/src/script.rs"
    edit("j8executor/src/machine.rs", "    pub fn map_stub(", RANGES + "\n    pub fn map_stub(")
    edit(exe, "impl Drop for Executable {\n    fn drop(&mut self) {",
         "impl Drop for Executable {\n    fn drop(&mut self) {\n        j8executor::Machine::pc48_drop(self.base);")
    edit(lib, "Some((code, entries)) => {", "Some((code, entries, spans48)) => {")
    edit(lib, "                batch.add([code, Vec::new()], move |at, memory| {",
         "                batch.add([code, Vec::new()], move |at, memory| {\n"
         "                    Machine::pc48_ranges(memory.base(), at[0], size, &spans48);")
    edit(lib, "job: &MachineJob) -> Option<(Vec<u8>, Box<[u32]>)>",
         "job: &MachineJob) -> Option<(Vec<u8>, Box<[u32]>, Vec<(u32, u32, u32)>)>")
    edit(lib, "        let entries = script::Script::new(",
         "        context.func.params.ensure_base_srcloc(cranelift_codegen::ir::SourceLoc::new(0));\n"
         "        let entries = script::Script::new(")
    edit(lib, "        Some((Self::finish(isa, &mut context)?, entries))", COLLECT)
    edit(script, "    pub fn run(mut self) -> Option<(Box<[u32]>, Marks)> {",
         "    pub fn run(mut self) -> Option<(Box<[u32]>, Marks)> {\n"
         "        self.b.set_srcloc(cranelift_codegen::ir::SourceLoc::new(2 << 25));")
    edit(script, "        self.body()?;\n        self.leaving();",
         "        self.body()?;\n        self.b.set_srcloc(cranelift_codegen::ir::SourceLoc::new(3 << 25));\n"
         "        self.leaving();")
    edit(script, "    fn body(&mut self) -> Option<()> {",
         "    fn body(&mut self) -> Option<()> {\n        let outer48 = self.b.srcloc();")
    edit(script, "            self.pc = pc;\n            if let Some(&block) = self.at.get(&pc) {",
         "            self.pc = pc;\n" + TAG + "\n            if let Some(&block) = self.at.get(&pc) {")
    edit(script, "        (!open).then_some(())", "        self.b.set_srcloc(outer48);\n        (!open).then_some(())")
    edit(script, "            if open && self.source.is_unrun(pc) {",
         "            if open && self.source.is_unrun(pc) {\n"
         "                self.b.set_srcloc(cranelift_codegen::ir::SourceLoc::new(loc48.bits() | (3 << 28)));")
    for flag, start, end in [
            (1, "fn call_here(&mut self, op: Op) -> Value {", "let status = self.native(self.step, step, pc, None);"),
            (2, "fn apart(&mut self, inner: Inner) -> Value {", "self.b.ins().jump(inner.apart, &[BlockArg::Value(pc)]);")]:
        edit(script, start, start + "\n        let prev48 = self.b.srcloc();\n"
             f"        self.b.set_srcloc(cranelift_codegen::ir::SourceLoc::new(prev48.bits() | ({flag} << 28)));")
        line = "\n        " + end
        edit(script, line, line + "\n        self.b.set_srcloc(prev48);")


def main():
    methods.REV = REV
    methods.instrument()  # Existing host, architecture and source checks, timed method leases and launchers.
    root = Path("js/crates")
    paths = ["j8executor/src/machine.rs", "j8cranelift/src/lib.rs", "j8cranelift/src/script.rs",
             "j8cranelift/src/executable.rs"]
    files = {p: (root/p).read_text() for p in paths}
    transform(files)
    for p, text in files.items():
        (root/p).write_text(text)
    source = (root / "j8bytecode/src/isa.rs").read_text()
    pairs = re.findall(r"#\[op\(code = (0x[0-9a-fA-F]+)[^\n]*\)\]\s+(\w+),", source)
    names = {int(num, 16): name for num, name in pairs}
    methods.require(len(pairs) == len(names) and names.get(107) == "Call" and names.get(522) == "GetNamed",
                    "Unexpected instruction labels")
    Path(sys.argv[1]).write_text(json.dumps(names, indent=2, sort_keys=True))
    subprocess.run(["git", "diff", "--check"], check=True)


if __name__ == "__main__":
    main()
