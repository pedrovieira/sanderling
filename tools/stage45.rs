
// Linux diagnostic only. Appended inside j8executor::machine. No JS values or
// frame pointers escape. Log changes, never generate a timing per instruction.
#[cfg(not(all(tail_calls, target_os = "linux", target_arch = "x86_64")))]
compile_error!("stage45 requires the hosted x86_64 Linux threaded interpreter");

pub(crate) mod stage45 {
    use super::{ExecutionData, Stage};
    use core::cell::{Cell, RefCell};
    use std::io::Write as _;

    const OUT: u8 = 15;
    std::thread_local! {
        static STATE: Cell<u8> = const { Cell::new(OUT) };
        static LOG: RefCell<Tape> = const { RefCell::new(Tape {
            seq: 0, used: 0, words: [0; 96],
        }) };
    }

    // x86_64 Linux uses two signed longs for timespec. Use the same clock
    // as perf record --clockid mono. No privileged operation in the renderer.
    unsafe extern "C" {
        fn clock_gettime(clock: i32, ts: *mut [i64; 2]) -> i32;
        fn gettid() -> i32;
    }
    struct Tape {
        seq: u64,
        used: usize,
        words: [u64; 96],
    }
    impl Tape {
        #[inline(never)]
        fn emit(&mut self) {
            // SAFETY: gettid takes no arguments.
            let tid = unsafe { gettid() };
            let line = std::format!("J8STAGE45 {} {} {} {:?}\n",
                std::process::id(), tid, self.seq, &self.words[..self.used]);
            // Never propagate an I/O failure to the browser. The reviewer
            // rejects missing packets and treats unsealed tails as unknown.
            let _ = std::io::stderr().lock().write_all(line.as_bytes());
            self.seq += 1;
            self.used = 0;
        }
    }

    fn now() -> u64 {
        let mut ts = [0i64; 2];
        // SAFETY: ts has the layout of a writable Linux x86_64 timespec.
        let ok = unsafe { clock_gettime(1, &mut ts) } == 0;
        if ok { ts[0] as u64 * 1_000_000_000 + ts[1] as u64 } else { 0 }
    }

    #[inline(never)]
    fn transition(code: u8) {
        let ns = now();
        LOG.with_borrow_mut(|t| {
            t.words[t.used] = (ns << 4) | u64::from(code);
            t.used += 1;
            if t.used == t.words.len() || code == OUT {
                t.emit();
            }
        });
    }

    #[inline(always)]
    fn set(code: u8) {
        if STATE.get() != code {
            STATE.set(code);
            transition(code);
        }
    }

    // On a nested run returning, restore the caller's dispatch state. The
    // next slow-path continuation observes the live stage again.
    pub(crate) struct Scope(u8);
    impl Scope {
        pub(crate) fn save() -> Self { Self(STATE.get()) }
    }
    impl Drop for Scope {
        fn drop(&mut self) { set(self.0); }
    }

    #[inline(never)]
    pub(crate) fn dispatch(data: &ExecutionData) {
        let heat = &data.heat;
        let code = if heat.is_made() {
            6 // includes waiting for a replacement, never an initial request
        } else {
            match heat.stage.try_borrow() {
                Err(_) => 9,
                Ok(state) => match &*state {
                    Stage::New => 0,
                    Stage::Interpreted if heat.waits.get() == 0 => 1,
                    Stage::Interpreted => 2,
                    Stage::Asked(job) => match job.get() {
                        None => 3,
                        Some(Some(_)) if data.cached45.get() => 5,
                        Some(Some(_)) => 4,
                        Some(None) => 7,
                    },
                    Stage::Made => 6,
                    Stage::Never => 8,
                },
            }
        };
        set(code);
    }

    // Same-frame short instructions do not enqueue or install code. Only
    // the worker can change availability here by filling an existing job.
    #[inline(always)]
    pub(crate) fn poll(data: &ExecutionData) {
        if STATE.get() == 3 {
            dispatch(data);
        }
    }

    // As in trace_jit_methods.py. Keep no source names or JS values.
    // The owner retains executable memory until after this field drops.
    pub(super) struct Lease(u64);
    impl Drop for Lease {
        fn drop(&mut self) { event("end", self.0 as usize, 0); }
    }
    #[inline(never)]
    fn event(kind: &str, start: usize, size: usize) -> u64 {
        static SEQ: std::sync::Mutex<u64> = std::sync::Mutex::new(0);
        let mut seq = SEQ.lock().unwrap_or_else(|e| e.into_inner());
        *seq += 1;
        let line = std::format!("J8MAP45 {} {} {} {kind} {start} {size}\n",
            std::process::id(), *seq, now());
        let _ = std::io::stderr().lock().write_all(line.as_bytes());
        *seq
    }
    pub(super) fn install(start: usize, size: usize) -> Lease {
        Lease(event("method", start, size))
    }
    impl super::Machine {
        // The process-wide launcher lives until exit.
        pub fn stub45(start: usize, size: usize, name: &str) {
            event(name, start, size);
        }
    }
}
