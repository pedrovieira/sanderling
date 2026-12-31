// Appended to mozjs in a disposable hosted build. Only ScriptThread::new registers a clock.
pub mod dom46 {
    use std::cell::{Cell, RefCell};
    use std::io::Write;
    use std::sync::atomic::{AtomicU64, Ordering};

    type Clock = fn() -> u64;
    const NONE: usize = 4;
    static NEXT: AtomicU64 = AtomicU64::new(1);
    std::thread_local! {
        static LOG: RefCell<Log> = RefCell::new(Log::new());
        static LOOKUPS: Cell<u64> = const { Cell::new(0) };
    }

    struct Log {
        clock: Clock, id: u64, seq: u64, seed: u32, start: u64, last_write: u64,
        depth: usize, native: usize, inserting: usize, skip_marker: bool,
        n: usize, bins: [[u64; 12]; 12],
    }
    impl Log {
        fn new() -> Self {
            let id = NEXT.fetch_add(1, Ordering::Relaxed);
            Self { clock: || 0, id, seq: 0, seed: 1741 ^ id as u32, start: 0, last_write: 0,
                   depth: 0, native: NONE, inserting: 0, skip_marker: false,
                   n: 0, bins: [[0; 12]; 12] }
        }
        fn open(&mut self) {
            if self.start == 0 { self.start = (self.clock)(); }
            self.depth += 1;
        }
        fn close(&mut self) {
            self.depth -= 1;
            self.n += 1;
            if self.depth == 0 && self.n >= 256 { self.flush(false); }
        }
        #[cold]
        fn flush(&mut self, final_row: bool) {
            if self.start == 0 && !(final_row && self.seq != 0) { return; }
            let end = (self.clock)();
            self.seq += 1;
            let mut active = Vec::new();
            for (i, row) in self.bins.iter_mut().enumerate() {
                if row[0] > 0 {
                    active.push((i, *row));
                    *row = [0; 12];
                }
            }
            // One compact line. Previous flush cost includes formatting and writing.
            let mut msg = format!("DOM46 {} {} {} {} {} {} {}", std::process::id(), self.id,
                self.seq, final_row as u8, self.start, end, self.last_write);
            for (i, row) in active {
                use std::fmt::Write as _;
                write!(msg, " {} {:?}", i, row).unwrap();
            }
            msg.push('\n');
            std::io::stderr().lock().write_all(msg.as_bytes()).expect("dom46 log");
            self.n = 0;
            self.start = 0;
            self.last_write = (self.clock)() - end;
        }
    }
    impl Drop for Log {
        fn drop(&mut self) { self.flush(true); }
    }
    pub fn setup(clock: Clock) {
        LOG.with(|x| x.borrow_mut().clock = clock);
    }
    pub fn id() -> u64 { LOG.with(|x| x.borrow().id) }
    // Drain the preceding events before creating a UserTiming entry. Exclude only
    // the outer Mark/Measure wrapper. Recursive callbacks remain in their own batch.
    pub fn cut() {
        LOG.with(|x| {
            let mut l = x.borrow_mut();
            if l.depth == 1 && l.native != NONE {
                l.flush(false);
                l.skip_marker = true;
            }
        });
    }
    pub fn jsapi(construct: bool) {
        LOG.with(|x| {
            let mut l = x.borrow_mut();
            let k = l.native;
            if k != NONE && !(l.depth == 1 && l.skip_marker) {
                l.bins[k][4 + construct as usize] += 1;
            }
        });
    }
    pub struct Call { prev: usize, clock: Clock, start: u64 }
    impl Call {
        pub fn enter(kind: usize) -> Self {
            let (prev, clock, sample) = LOG.with(|x| {
                let mut l = x.borrow_mut();
                l.open();
                let prev = l.native;
                l.native = kind;
                l.seed = l.seed.wrapping_mul(1664525).wrapping_add(1013904223);
                (prev, l.clock, prev == NONE && l.seed >> 27 == 0)
            });
            Self { prev, clock, start: if sample { clock() } else { 0 } }
        }
        #[inline]
        pub fn stamp(&self) -> u64 { if self.start == 0 { 0 } else { (self.clock)() } }
        pub fn finish(self, before: u64, after: u64, elsewhere: bool, ok: bool) {
            let end = self.stamp();
            let floor = if end > 0 { (self.clock)() - end } else { 0 };
            LOG.with(|x| {
                let mut l = x.borrow_mut();
                let k = l.native;
                l.native = self.prev;
                if l.depth == 1 && l.skip_marker {
                    l.skip_marker = false;
                    l.depth = 0;
                    if l.start != 0 { l.flush(false); }
                    return;
                }
                let b = &mut l.bins[k];
                b[0] += 1;
                b[1] += (self.prev != NONE) as u64;
                b[2] += elsewhere as u64;
                b[3] += (!ok) as u64;
                if self.start > 0 {
                    b[6] += 1;
                    b[7] += before - self.start;
                    b[8] += after - before;
                    b[9] += end - after;
                    b[10] += floor;
                    b[11] = b[11].max(after - before);
                }
                l.close();
            });
        }
    }

    pub fn lookup() { LOOKUPS.set(LOOKUPS.get() + 1); }
    pub struct Insert {
        clock: Clock, begin: u64, added: u64, scan: u64, lookups: u64,
        pub visits: u64, pub scoped: u64, pub reactions: u64, pub post: u64,
    }
    impl Insert {
        pub fn begin() -> Self {
            let clock = LOG.with(|x| {
                let mut l = x.borrow_mut();
                l.open();
                l.inserting += 1;
                l.clock
            });
            Self { clock, begin: clock(), added: 0, scan: 0, lookups: 0,
                   visits: 0, scoped: 0, reactions: 0, post: 0 }
        }
        pub fn added(&mut self) { self.added = (self.clock)(); }
        pub fn scan(&mut self) {
            self.lookups = LOOKUPS.get();
            self.scan = (self.clock)();
        }
        pub fn finish(self, kind: usize) {
            let end = (self.clock)();
            let floor = (self.clock)() - end;
            let lookups = if kind == 7 { LOOKUPS.get() - self.lookups } else { 0 };
            let work = lookups + self.reactions + self.scoped + self.post != 0;
            LOG.with(|x| {
                let mut l = x.borrow_mut();
                l.inserting -= 1;
                let nested = l.inserting > 0;
                let k = if nested { 11 } else { kind + work as usize };
                let b = &mut l.bins[k];
                b[0] += 1;
                b[1] += self.visits;
                b[2] += self.scoped;
                b[3] += self.reactions;
                b[4] += self.post;
                b[5] += lookups;
                b[6] += self.added - self.begin;
                if self.scan != 0 {
                    b[7] += end - self.scan;
                    b[8] += floor;
                    b[9] = b[9].max(end - self.scan);
                }
                b[10] += floor;
                b[11] = b[11].max(self.visits);
                l.close();
            });
        }
    }
}
