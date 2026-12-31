
// Diagnostic on W only. Cells hold thread and slot numbers, never GC references.
mod leaf44 {
    use super::{Budget, ExecutionData, Executor, Op};
    use std::cell::{Cell, RefCell};
    use std::sync::atomic::{AtomicU64, Ordering};
    use std::time::{Instant, SystemTime, UNIX_EPOCH};

    fn now() -> u128 { SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos() }

    struct Body {
        n: usize, kind: &'static str, pattern: String,
        routes: [u64; 3], bins: [u64; 9], dirty: bool,
    }
    impl Body {
        fn new(p: &ExecutionData) -> Self {
            let n = p.code.insns.len();
            let mut out = Self { n, kind: "length", pattern: String::new(), routes: [0; 3], bins: [0; 9], dirty: false };
            if !(1..=64).contains(&n) { return out; }
            if p.keeps_args || p.asks_target || p.forwards || p.generator.is_some() || !p.code.handlers.is_empty() {
                out.kind = "special"; return out;
            }
            let mut seen = [0_u16; 64];
            let (mut alias, mut context, mut read) = (false, false, false);
            for (i, w) in p.code.insns.iter().enumerate() {
                let Some(op) = w.op() else { out.kind = "unknown"; return out };
                if (i + 1 == n) != (op == Op::Return) { out.kind = "control"; return out; }
                let c = match op {
                    Op::Mov => 'm', Op::LoadInt => 'i', Op::LoadConst => 'k',
                    Op::LoadUndefined => 'u', Op::LoadNull => 'n', Op::LoadTrue => 't', Op::LoadFalse => 'f',
                    Op::ContextOf if i == 0 && w.a() == 0 => 'c',
                    Op::LoadContext => { context = true; 'l' }
                    Op::ContextUp => { context = true; 'p' }
                    Op::CheckHole => 'h',
                    Op::GetNamed => { read = true; 'g' }
                    Op::Return => 'r',
                    Op::SetNamed | Op::SetNamedSloppy | Op::SetKeyed | Op::SetKeyedSloppy |
                    Op::DefineNamed | Op::DefineKeyed | Op::StoreContext | Op::StoreGlobal |
                    Op::StoreGlobalSloppy | Op::StoreModule | Op::DeleteStrict | Op::DeleteSloppy => {
                        out.kind = "mutation"; return out;
                    }
                    Op::Call | Op::CallNamed | Op::CallGlobal | Op::Construct => { out.kind = "call"; return out; }
                    _ => { out.kind = "other"; return out; }
                };
                assert!(Executor::is_short(op));
                if !matches!(op, Op::Return | Op::CheckHole) {
                    let d = w.d();
                    alias |= usize::from(d) < 2 + usize::from(p.params) || seen[..i].contains(&d)
                        || (matches!(c, 'm'|'c'|'l'|'p'|'g') && d == w.a());
                    seen[i] = d;
                }
                out.pattern.push(c);
            }
            out.kind = if alias { "alias" } else if read { "own" } else if context { "closure" } else { "plain" };
            out
        }
    }

    struct Trial {
        id: usize, ordinal: u64, route: usize, stage: u8, folded: usize,
        mark: Option<(u128, Instant)>,
    }
    struct State {
        id: u64, seq: u64, calls: u64, samples: u64, seed: u64, bodies: Vec<Body>, changed: Vec<usize>,
        trial: Option<Trial>,
    }
    std::thread_local! {
        static ACTIVE: Cell<bool> = const { Cell::new(false) };
        static STATE: RefCell<State> = {
            static NEXT: AtomicU64 = AtomicU64::new(1);
            let id = NEXT.fetch_add(1, Ordering::Relaxed);
            RefCell::new(State { id, seq: 0, calls: 0, samples: 0,
                seed: (now() as u64 ^ id.rotate_left(21) ^ u64::from(std::process::id())) | 1,
                bodies: Vec::new(), changed: Vec::new(), trial: None })
        };
    }
    #[inline]
    pub fn active() -> bool { ACTIVE.with(Cell::get) }

    impl State {
        fn row(&mut self, text: std::fmt::Arguments<'_>) {
            use std::io::Write as _;
            self.seq += 1;
            let line = format!("LEAF44 {} {} {} {}\n", std::process::id(), self.id, self.seq, text);
            assert!(line.len() < 512);
            std::io::stderr().lock().write_all(line.as_bytes()).expect("leaf44 stderr");
        }
        #[cold]
        fn flush(&mut self, done: u8) {
            assert!(self.trial.is_none());
            while let Some(i) = self.changed.pop() {
                let b = &mut self.bodies[i];
                b.dirty = false;
                let shape = if matches!(b.kind, "alias" | "plain" | "closure" | "own") { &*b.pattern } else { "-" };
                let row = format!("B {} {} {} {} {:?} {:?}", i, b.n, b.kind, shape, b.routes, b.bins);
                self.row(format_args!("{}", row));
            }
            let (n, calls, samples) = (self.bodies.len(), self.calls, self.samples);
            self.row(format_args!("C {} {} {} {}", done, n, calls, samples));
        }
        fn complete(&mut self, t: Trial, status: usize) {
            self.bodies[t.id].bins[status] += 1;
            if let Some((ns, start)) = t.mark {
                let duration = if status == 0 { start.elapsed().as_nanos() } else { 0 };
                self.samples += 1;
                self.row(format_args!("T {} {} {} {} {} {} {} {}", t.id, t.ordinal, t.route, t.stage, status, t.folded, ns, duration));
            }
            if self.calls == 1 || (self.calls <= 1024 && self.calls % 32 == 0) || self.calls % 4096 == 0 {
                self.flush(0);
            }
        }
        fn enter(&mut self, p: &ExecutionData, route: usize, folded: usize, budget: Option<&Budget<'_>>) {
            assert!(self.trial.is_none());
            let (owner, mut id) = p.leaf44.get();
            if owner == 0 {
                id = self.bodies.len();
                self.bodies.push(Body::new(p));
                p.leaf44.set((self.id, id));
            } else {
                assert_eq!(owner, self.id);
            }
            self.calls += 1;
            let b = &mut self.bodies[id];
            if !b.dirty { b.dirty = true; self.changed.push(id); }
            b.routes[route] += 1;
            let ordinal = b.routes.iter().sum::<u64>();
            self.seed ^= self.seed << 13;
            self.seed ^= self.seed >> 7;
            self.seed ^= self.seed << 17;
            let pick = self.seed >> 58 == 0;
            let eligible = matches!(b.kind, "plain" | "closure" | "own");
            let stage = if pick || eligible { p.heat.leaf44_stage() } else { 0 };
            let status = if !eligible { 1 }
                else if route != 0 { 2 }
                else if !matches!(stage, 1 | 2) { 3 }
                else if budget.is_none_or(|v| v.tick <= (b.n - folded) as isize || v.terminated || v.interrupted || v.stop.is_set()) { 4 }
                else if p.records.get() || p.armed.get().is_some() { 5 }
                else { 0 };
            let trial = Trial { id, ordinal, route, stage, folded, mark: pick.then(|| (now(), Instant::now())) };
            if status == 0 {
                self.trial = Some(trial);
                ACTIVE.with(|v| v.set(true));
            } else { self.complete(trial, status); }
        }
    }
    impl Drop for State { fn drop(&mut self) { self.flush(1); } }

    #[inline]
    pub fn enter(p: &ExecutionData, route: usize, folded: usize, budget: Option<&Budget<'_>>) {
        if !p.heat.is_made() {
            STATE.with(|s| s.borrow_mut().enter(p, route, folded, budget));
        }
    }
    #[inline]
    pub fn end(p: &ExecutionData, status: usize) {
        if !active() { return; }
        ACTIVE.with(|v| v.set(false));
        STATE.with(|s| {
            let mut s = s.borrow_mut();
            let t = s.trial.take().unwrap();
            assert_eq!(p.leaf44.get(), (s.id, t.id));
            s.complete(t, status);
        });
    }
}
