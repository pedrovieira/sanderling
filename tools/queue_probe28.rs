//! Disposable script-thread counters. Only the final boundary writes a log.
use std::cell::{Cell, RefCell};

thread_local! {
    static TOTALS: [Cell<u64>; 8] = const { [const { Cell::new(0) }; 8] };
    static MARKS: RefCell<Vec<(usize, [u64;8])>> = const { RefCell::new(Vec::new()) };
}

#[inline]
pub fn hit(index: usize) {
    TOTALS.with(|counts| counts[index].set(counts[index].get() + 1));
}

pub fn mark(index: usize) {
    MARKS.with_borrow_mut(|marks| {
        if index == 0 {
            marks.clear();
            marks.reserve(42);
        }
        let current = TOTALS.with(|counts| std::array::from_fn(|i| counts[i].get()));
        marks.push((index, current));
        if index == 41 {
            eprintln!("queue28-marks {:?}", marks);
            marks.clear();
        }
    });
}

