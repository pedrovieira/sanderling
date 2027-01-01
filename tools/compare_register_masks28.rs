/// Exercise the first register on either side of a word boundary for every bytecode transfer.
fn mask_boundaries() {
    let starts = BTreeSet::from([0, 1, 2, 3]);
    let jumps = BTreeMap::from([(0, vec![2]), (2, vec![1, 3])]);
    let mut cases = 0;
    for op in (0..4096).filter_map(Op::from_code) {
        for registers in [0, 1, 2, 31, 63, 64, 65, 127, 128, 129] {
            for [d, x, y] in [[0, 1, 2], [63, 64, 65], [64, 64, 64], [65, 62, 63], [127, 128, 126], [128, 127, u16::MAX]] {
                let code = [Insn::dab(Op::Mov, y, x, 0), Insn::dab(op, d, x, y),
                            Insn::dab(Op::Add, x, y, d), Insn::dab(Op::Return, 0, d, 0)];
                let expected = reference_raw(&code, registers, &starts, &jumps);
                assert_eq!(expected, mask_trial::raw(&code, registers, &starts, &jumps), "{op:?} {registers} {d} {x} {y}");
                cases += 1;
            }
        }
    }
    eprintln!("J8-MASK-CASES,{},{cases}", std::process::id());
}

pub fn compare_masks(source: &Source, starts: &BTreeSet<usize>, jumps: &BTreeMap<usize, Vec<usize>>) -> BTreeMap<usize, Vec<usize>> {
    use std::sync::{Once, atomic::{AtomicUsize, Ordering}};
    use std::time::Instant;

    static CHECK: Once = Once::new();
    static NEXT: AtomicUsize = AtomicUsize::new(0);
    CHECK.call_once(mask_boundaries);
    let i = NEXT.fetch_add(1, Ordering::Relaxed);
    if i % 8 != 0 {
        return unused(source, starts, jumps);
    }

    fn timed<T>(run: impl FnOnce() -> T) -> (T, u128) {
        let start = Instant::now();
        let result = std::hint::black_box(run());
        (result, start.elapsed().as_nanos())
    }
    let stock = || timed(|| unused(source, starts, jumps));
    let trial = || timed(|| mask_trial::unused(source, starts, jumps));
    let ((old, old_ns), (new, new_ns)) = if i % 16 == 0 {
        (stock(), trial())
    } else {
        let candidate = trial();
        (stock(), candidate)
    };
    assert!(old == new, "different live register maps on a compiler input");
    eprintln!("J8-MASK-TIME,{},{i},{},{},{},{old_ns},{new_ns}", std::process::id(), source.code.insns.len(), source.code.registers, old.len());
    old
}
