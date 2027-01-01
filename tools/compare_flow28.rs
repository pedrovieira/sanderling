//! Differential measurement only. Both compiler pipelines receive the same cloned input IR.
use crate::{Compiler, Context, OwnedTargetIsa, reference_sink, reference_tidy, reference_whole, reference_window, sink, tidy, whole, window};
use cranelift_codegen::ir::Function;
use sha2::{Digest, Sha256};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Instant;

fn stock(func: &mut Function, marks: &sink::Marks) {
    // STOCK PIPELINE
}

fn trial(func: &mut Function, marks: &sink::Marks) -> u8 {
    let mut flags = 0;
    // TRIAL PIPELINE
    flags
}

fn timed<T>(work: impl FnOnce() -> T) -> (T, u128) {
    let start = Instant::now();
    let value = work();
    (value, start.elapsed().as_nanos())
}

pub fn compile(isa: &OwnedTargetIsa, context: &mut Context, marks: &sink::Marks) -> Option<Vec<u8>> {
    static JOBS: AtomicUsize = AtomicUsize::new(0);
    let job = JOBS.fetch_add(1, Ordering::Relaxed);
    if job % 8 != 0 {
        trial(&mut context.func, marks);
        return Compiler::finish(isa, context);
    }
    // Only one clone, before either measured interval. Alternate both order and which pipeline sees the clone.
    let mut copy = Context::new();
    copy.func = context.func.clone();
    let start_blocks = context.func.dfg.num_blocks();
    let alt = job / 8;
    let (base, candidate) = if alt & 2 == 0 { (&mut copy, &mut *context) } else { (&mut *context, &mut copy) };
    let (base_ns, cand_ns, flags);
    if alt & 1 == 0 {
        ((), base_ns) = timed(|| stock(&mut base.func, marks));
        (flags, cand_ns) = timed(|| trial(&mut candidate.func, marks));
    } else {
        (flags, cand_ns) = timed(|| trial(&mut candidate.func, marks));
        ((), base_ns) = timed(|| stock(&mut base.func, marks));
    }
    let parsed = base.func.display().to_string();
    assert!(parsed == candidate.func.display().to_string(), "O28 final IR differed, job {job}");
    let (a,b) = (Compiler::finish(isa, base),Compiler::finish(isa, candidate));
    assert!(a == b, "O28 emitted bytes differed, job {job}");
    let bytes = b.as_deref().unwrap_or_default();
    eprintln!("J8FLOW28,{},{job},{start_blocks},{flags},{base_ns},{cand_ns},{},{:x},{:x}",std::process::id(),
              bytes.len(),Sha256::digest(parsed.as_bytes()),Sha256::digest(bytes));
    b
}
