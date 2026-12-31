/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use std::mem;

// A Vec of nonempty slots cannot reach this index.
const END: usize = usize::MAX;

enum Slot<T> {
    Live(T),
    Vacant(usize),
}

/// The handle is an index, so moving a Root or reallocating the vector
/// cannot invalidate another registration. Vacant slots link to each other
/// inside the vector so dropping a root never needs to allocate.
pub(super) struct RootSlots<T> {
    slots: Vec<Slot<T>>,
    first_free: usize,
    holes: usize,
}

impl<T: Copy> RootSlots<T> {
    pub(super) fn new() -> Self {
        Self {
            slots: Vec::with_capacity(256),
            first_free: END,
            holes: 0,
        }
    }

    #[inline]
    pub(super) fn insert(&mut self, value: T) -> usize {
        let index = self.first_free;
        if index == END {
            let index = self.slots.len();
            self.slots.push(Slot::Live(value));
            return index;
        }
        let slot = &mut self.slots[index];
        let Slot::Vacant(next) = *slot else {
            unreachable!("free list points to a live root");
        };
        self.first_free = next;
        self.holes -= 1;
        *slot = Slot::Live(value);
        index
    }

    #[inline]
    pub(super) fn remove(&mut self, index: usize) -> T {
        let old = if index + 1 == self.slots.len() {
            self.slots.pop().expect("missing stack root")
        } else {
            let old = mem::replace(&mut self.slots[index], Slot::Vacant(self.first_free));
            self.first_free = index;
            self.holes += 1;
            old
        };
        if self.holes != 0 && self.holes == self.slots.len() {
            self.slots.clear();
            self.first_free = END;
            self.holes = 0;
        }
        let Slot::Live(value) = old else {
            panic!("stack root removed twice");
        };
        value
    }

    pub(super) fn live(&self) -> impl Iterator<Item = T> + '_ {
        self.slots.iter().filter_map(|slot| match slot {
            Slot::Live(value) => Some(*value),
            Slot::Vacant(_) => None,
        })
    }
}
