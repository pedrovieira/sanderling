//! Diagnostic snapshot counters for ordinary call frames and execution-tier handoffs.
use std::cell::{Cell, RefCell};
use std::time::Instant;

thread_local! {
    static COUNTS: [Cell<u64>; 11] = const { [const { Cell::new(0) }; 11] };
    static TRACE: RefCell<Option<Trace>> = const { RefCell::new(None) };
}

struct Trace {
    start: Instant,
    samples: Vec<(usize, u128, [u64; 11])>,
    events: Vec<(usize, u128)>,
}

#[inline(always)]
pub fn hit(index: usize) {
    COUNTS.with(|c| c[index].set(c[index].get() + 1));
}

// Only requests and successful installations take timestamps.
pub fn event(index: usize) {
    hit(index);
    TRACE.with_borrow_mut(|state| {
        if let Some(t) = state {
            t.events.push((index, t.start.elapsed().as_micros()));
        }
    });
}

// The page calls Date.now with a diagnostic tag and a boundary number.
// The original return value remains the real date. Serialize after the last calculation.
pub fn mark(index: usize) {
    TRACE.with_borrow_mut(|store| {
        if index == 0 {
            *store = Some(Trace { start: Instant::now(), samples: Vec::with_capacity(64), events: Vec::with_capacity(512) });
        }
        if let Some(t) = store {
            let counts = COUNTS.with(|c| std::array::from_fn(|i| c[i].get()));
            t.samples.push((index,t.start.elapsed().as_micros(),counts));
            if index == 63 {
                eprintln!("frame27-samples {:?}", t.samples);
                eprintln!("frame27-events {:?}", t.events);
                *store = None;
            }
        }
    });
}
