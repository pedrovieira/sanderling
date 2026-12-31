//! Notes of which places in a program and in a text were tried together, so that a search with very many ways takes none twice.

#[cfg(not(feature = "std"))]
use alloc::{collections::BTreeMap, vec, vec::Vec};
use core::mem::replace;
#[cfg(feature = "std")]
use std::collections::BTreeMap;

const NONE: u32 = u32::MAX;

/// A loop that counts its rounds, around a place.
#[derive(Debug)]
struct Around {
    id: u32,
    /// Counts from here on are all alike.
    most: u64,
    /// The next one around it.
    outer: u32,
    /// How many states this one and those around it can be in; none if too many.
    states: Option<u64>,
}

#[derive(Debug, Clone, Copy)]
struct Place {
    /// The first of its rows, one for each state of the loops around it; none if nothing is noted of it.
    row: Option<u64>,
    around: u32,
    /// What looks ahead or behind and has it in it.
    look: u32,
    /// Whether what the groups hold is asked later.
    asks: bool,
}

/// 32 places of a text in a row.
#[derive(Debug, Clone, Copy, Default)]
struct Note {
    key: u64,
    /// Which of [`Tried::ids`] the groups held.
    held: u32,
    round: u32,
    /// None are noted if this is 0.
    places: u32,
}

#[derive(Debug)]
pub(crate) struct Tried {
    units: usize,
    places: Vec<Place>,
    loops: Vec<Around>,
    /// How often each that looks ahead or behind found something. The first stands for all that is in none.
    looks: Vec<u32>,
    rows: u64,
    /// Those entered: the innermost loop and look, and where they are left.
    open: Vec<(usize, u32, u32)>,
    /// The groups that are matched again somewhere, and what they held when last looked at.
    groups: Vec<(u32, [u32; 2])>,
    held: u32,
    /// All that they held, each with a number from 1 on.
    ids: BTreeMap<Vec<[u32; 2]>, u32>,
    notes: Vec<Note>,
}

impl Tried {
    const FEWEST: usize = 1 << 8;
    /// 24 MB. With more to note, the older ones are forgotten.
    const MOST: usize = 1 << 20;
    const MOST_IDS: usize = 1 << 18;
    /// With 27 bits for the place in the text a key is one word.
    const MOST_ROWS: u64 = 1 << 36;
    /// So many notes in a row can hold a key.
    const NEAR: usize = 8;

    /// `groups`: those that are matched again somewhere.
    pub(crate) fn new(units: usize, groups: impl Iterator<Item = u32>) -> Self {
        let mut groups: Vec<_> = groups.map(|group| (group, [NONE; 2])).collect();
        groups.sort_unstable();
        groups.dedup();
        Self { units, groups, held: 0, ids: BTreeMap::new(), places: Vec::new(), loops: Vec::new(), looks: vec![0], rows: 0, open: Vec::new(), notes: vec![Note::default(); Self::FEWEST] }
    }

    /// Describes the place `at` of the program; to be called for each in turn.
    pub(crate) fn place(&mut self, at: usize, noted: bool, asks: bool) {
        while self.open.last().is_some_and(|&(end, ..)| end <= at) {
            self.open.pop();
        }
        let (around, look) = self.open.last().map_or((NONE, 0), |&(_, around, look)| (around, look));
        let states = self.loops.get(around as usize).map_or(Some(1), |a| a.states);
        let row = states.filter(|n| noted && self.rows + n <= Self::MOST_ROWS).map(|n| {
            self.rows += n;
            self.rows - n
        });
        self.places.push(Place { row, around, look, asks });
    }

    /// The place described last is a loop up to `end`.
    pub(crate) fn enter_loop(&mut self, id: u32, min: u32, max: u32, end: usize) {
        let Some(&Place { around: outer, look, .. }) = self.places.last() else { return };
        // Only the first rounds, up to one more than there must be, may take nothing: a count that the text is too short for is none.
        let enough = u64::from(min) + 1;
        let most = if u64::from(max) > enough + self.units as u64 { enough } else { max.into() };
        let states = self.loops.get(outer as usize).map_or(Some(1), |a| a.states);
        let states = states.and_then(|n| n.checked_mul((most + 1) * 2)).filter(|&n| n <= Self::MOST_ROWS);
        self.open.push((end, self.loops.len() as u32, look));
        self.loops.push(Around { id, most, outer, states });
    }

    /// The place described last looks ahead or behind with what is up to `end`.
    pub(crate) fn enter_look(&mut self, end: usize) {
        self.open.push((end, NONE, self.looks.len() as u32));
        self.looks.push(0);
    }

    /// What looks ahead or behind with the place `at` in it found something: so not all that was tried there was in vain.
    pub(crate) fn forget(&mut self, at: usize) {
        let round = &mut self.looks[self.places[at].look as usize];
        *round = round.wrapping_add(1);
        if *round == 0 {
            self.notes.fill(Note::default());
        }
    }

    /// Whether the place `at` was tried with the unit `pos` before, in the same state of the loops around it. `loops`: the count of each and where its
    /// round began. `groups`: where what each holds begins and ends.
    pub(crate) fn again(&mut self, at: usize, pos: usize, loops: &[[u32; 2]], groups: &[[u32; 2]]) -> bool {
        let Place { row: Some(mut row), around, look, asks } = self.places[at] else { return false };
        let (mut around, mut times) = (around, 1);
        while let Some(a) = self.loops.get(around as usize) {
            let [rounds, from] = loops[a.id as usize];
            row += times * (u64::from(rounds).min(a.most) * 2 + u64::from(from as usize == pos));
            times *= (a.most + 1) * 2;
            around = a.outer;
        }
        let held = if asks { self.held(groups) } else { 0 };
        let (key, round, bit) = (row << 27 | (pos >> 5) as u64, self.looks[look as usize], 1 << (pos & 31));
        loop {
            let hash = Self::hash(key, held);
            let mask = self.notes.len() - 1;
            for i in 0..Self::NEAR {
                let note = &mut self.notes[(hash as usize + i) & mask];
                if note.places == 0 {
                    *note = Note { key, held, round, places: bit };
                    return false;
                }
                if note.key == key && note.held == held {
                    if note.round != round {
                        *note = Note { key, held, round, places: 0 };
                    }
                    let known = note.places & bit != 0;
                    note.places |= bit;
                    return known;
                }
            }
            if self.notes.len() >= Self::MOST {
                self.notes[(hash as usize + (hash >> 60) as usize % Self::NEAR) & mask] = Note { key, held, round, places: bit };
                return false;
            }
            self.grow();
        }
    }

    /// The number of what the groups hold now.
    fn held(&mut self, groups: &[[u32; 2]]) -> u32 {
        let same = self.groups.iter_mut().fold(self.held != 0, |same, (group, held)| {
            let now = groups[*group as usize];
            same & (replace(held, now) == now)
        });
        if !same {
            if self.ids.len() >= Self::MOST_IDS {
                self.ids.clear();
                self.notes.fill(Note::default());
            }
            let next = self.ids.len() as u32 + 1;
            self.held = *self.ids.entry(self.groups.iter().map(|&(_, held)| held).collect()).or_insert(next);
        }
        self.held
    }

    fn hash(key: u64, held: u32) -> u64 {
        let key = key ^ u64::from(held).wrapping_mul(0xD6E8_FEB8_6659_FD93);
        let h = (key ^ key >> 32).wrapping_mul(0x9E37_79B9_7F4A_7C15);
        h ^ h >> 29
    }

    /// Those that find no place are forgotten.
    fn grow(&mut self) {
        let more = vec![Note::default(); self.notes.len() * 4];
        let mask = more.len() - 1;
        for note in replace(&mut self.notes, more) {
            let hash = Self::hash(note.key, note.held) as usize;
            let free = (0..Self::NEAR).map(|i| (hash + i) & mask).find(|&i| self.notes[i].places == 0);
            if let (Some(free), true) = (free, note.places != 0) {
                self.notes[free] = note;
            }
        }
    }
}
