/// Check both analysis maps on the same bytecode. This file is added only to the observer build.
pub fn measure(
    source: &Source,
    starts: &BTreeSet<usize>,
    jumps: &BTreeMap<usize, Vec<usize>>,
    roots: impl Iterator<Item = usize> + Clone,
) -> (BTreeMap<usize, Facts>, BTreeMap<usize, Vec<usize>>) {
    use std::sync::atomic::{AtomicUsize, Ordering};
    use std::time::Instant;

    fn timed<T>(run: impl FnOnce() -> T) -> (T, u128) {
        let at = Instant::now();
        let result = std::hint::black_box(run());
        (result, at.elapsed().as_nanos())
    }

    fn compare<T: PartialEq>(
        stock: impl FnOnce() -> T,
        trial: impl FnOnce() -> T,
        trial_first: bool,
    ) -> (T, u128, u128) {
        let ((base, base_ns), (candidate, trial_ns)) = if trial_first {
            let b = timed(trial);
            (timed(stock), b)
        } else {
            (timed(stock), timed(trial))
        };
        assert!(base == candidate, "different register dataflow results");
        (base, base_ns, trial_ns)
    }

    static NEXT: AtomicUsize = AtomicUsize::new(0);
    let call = NEXT.fetch_add(1, Ordering::Relaxed);
    if call % 8 != 0 {
        return (Facts::at_starts(source, starts, jumps, roots), unused(source, starts, jumps));
    }
    let trial_first = (call / 8) % 2 != 0;
    let (facts, facts_base, facts_trial) = compare(
        || Facts::at_starts(source, starts, jumps, roots.clone()),
        || Facts::at_starts_candidate(source, starts, jumps, roots.clone()),
        trial_first,
    );
    let (dead, live_base, live_trial) = compare(
        || unused(source, starts, jumps),
        || unused_candidate(source, starts, jumps),
        !trial_first,
    );
    eprintln!("J8-PASS27,{},{call},{},{},{},{},{},{},{facts_base},{facts_trial},{live_base},{live_trial}",
        std::process::id(), source.code.insns.len(), source.code.registers, starts.len(),
        jumps.len(), facts.len(), dead.len());
    (facts, dead)
}
