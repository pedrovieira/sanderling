use std::sync::atomic::{AtomicUsize, Ordering};

use j8builtins::Builtins;
use j8executor::{Action, Debugger, Executor, Paused, Reason};
use j8framework::{CreateParams, Isolate, Quota, ScriptKind, Source};
use j8platform::DefaultPlatform;

#[test]
fn short_runs_charge_their_steps_before_a_back_edge() {
    let platform = DefaultPlatform::default();
    let executor = Executor::default();
    let mut isolate = Isolate::new(&platform, CreateParams::default());
    let context = isolate.create_context(&Builtins);
    let text = r"
        function total(limit) {
            let sum = 0;
            for (let i = 0; i < limit; ++i) {
                const term = i & 1 ? i * 2 : i;
                sum += term;
            }
            return sum;
        }
        var result = total(96);
    ";
    let mut job = executor.start(&Source { text, file: "quota.js" }, ScriptKind::Classic).unwrap();
    let mut pauses = 0;
    loop {
        let mut quota = Quota::from(17_usize);
        if executor.resume(&mut isolate, &context, &mut job, &mut quota).unwrap().is_some() {
            break;
        }
        assert!(quota.exhausted());
        pauses += 1;
        assert!(pauses < 1024, "a suspended loop must make progress");
        if pauses == 2 {
            isolate.collect();
        }
    }
    assert!(pauses >= 2);
    isolate.enter(&context, &executor, |a| {
        let global = a.context.global;
        let value = a.get_named(global.into(), "result").unwrap();
        // All numbers from 0 to 95, plus the 48 odd ones a second time.
        assert_eq!(value.as_number(), Some(6864.0));
    });
}

#[derive(Default)]
struct Stops {
    statements: AtomicUsize,
    steps: AtomicUsize,
}

impl Debugger for Stops {
    fn paused(&self, pause: &mut Paused<'_, '_, '_, '_>) -> Action {
        match pause.reason() {
            Reason::Statement => {
                self.statements.fetch_add(1, Ordering::Relaxed);
                Action::StepInto
            }
            Reason::Step => {
                self.steps.fetch_add(1, Ordering::Relaxed);
                Action::Continue
            }
            _ => panic!("unexpected pause"),
        }
    }
}

#[test]
fn stepping_stops_after_the_selected_branch() {
    let platform = DefaultPlatform::default();
    let stops = Stops::default();
    let executor = Executor::default().with_debugger(&stops);
    let mut isolate = Isolate::new(&platform, CreateParams::default());
    let context = isolate.create_context(&Builtins);
    let text = r"
        function choose(flag) {
            let n = flag ? 6 : 8;
            debugger;
            n += 3;
            return n;
        }
        if (choose(true) !== 9 || choose(false) !== 11) throw 1;
    ";
    executor.eval(&mut isolate, &context, &Source { text, file: "step.js" }).unwrap();
    assert_eq!(stops.statements.load(Ordering::Relaxed), 2);
    assert_eq!(stops.steps.load(Ordering::Relaxed), 2);
}
