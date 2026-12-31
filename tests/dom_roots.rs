//! Exercise the same storage and live iterator used by trace_roots without a JS runtime.

#[path = "../engine/servo-script-bindings/root/slots.rs"]
mod slots;

use std::cell::Cell;

use slots::RootSlots;

#[test]
fn duplicate_roots_and_reused_slots_trace_once_per_registration() {
    let a = Box::new(Cell::new(0));
    let b = Box::new(Cell::new(0));
    let mut roots = RootSlots::new();
    let first = roots.insert(a.as_ref());
    let other = roots.insert(b.as_ref());
    let duplicate = roots.insert(a.as_ref());
    assert_ne!(first, duplicate);
    for counter in roots.live() {
        counter.set(counter.get() + 1);
    }
    assert_eq!((a.replace(0), b.replace(0)), (2, 1));
    assert!(std::ptr::eq(roots.remove(first), a.as_ref()));
    let reused = roots.insert(b.as_ref());
    assert_eq!(reused, first);
    assert!(std::ptr::eq(roots.remove(other), b.as_ref()));
    for counter in roots.live() {
        counter.set(counter.get() + 1);
    }
    assert_eq!((a.get(), b.get()), (1, 1));
    roots.remove(duplicate);
    roots.remove(reused);
    assert_eq!(roots.live().count(), 0);
    assert_eq!(roots.insert(a.as_ref()), 0);
}

#[test]
fn handles_survive_moves_and_growth_and_both_teardown_orders() {
    let mut roots = RootSlots::new();
    for reverse in [false, true] {
        let mut handles = Vec::new();
        for value in 0..1024 {
            handles.push((roots.insert(value), value));
        }
        if reverse {
            handles.reverse();
        }
        let mut moved = handles.into_iter();
        for (slot, value) in moved.by_ref().take(512) {
            assert_eq!(roots.remove(slot), value);
        }
        assert_eq!(roots.live().count(), 512);
        for (slot, value) in moved {
            assert_eq!(roots.remove(slot), value);
        }
        assert_eq!(roots.live().count(), 0);
        assert_eq!(roots.insert(42), 0);
        assert_eq!(roots.remove(0), 42);
    }
}
