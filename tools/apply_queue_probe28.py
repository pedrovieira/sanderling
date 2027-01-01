"""Add disposable counters to the exact q source. Keep one nonblocking pool-lock operation per gate."""
from pathlib import Path
from shutil import copyfile
from subprocess import check_output
import sys

SOURCE = "8e1277d578c6b3582c175caa596ddd91563a54b8"
root = Path(sys.argv[1]).resolve()
assert check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip() == SOURCE
crates = root / "js/crates"
probe = "j8framework::queue_probe28"

def edit(name,old,new):
    path = crates / name
    text = path.read_text()
    assert text.count(old) == 1, (name,old)
    path.write_text(text.replace(old,new))

copyfile(Path(__file__).with_name("queue_probe28.rs"), crates/"j8framework/src/queue_probe28.rs")
edit("j8framework/src/lib.rs","mod backing;","pub mod queue_probe28;\nmod backing;")
edit("j8cranelift/src/lib.rs",
     "self.waits || WORKERS.try_lock().is_ok_and(|pool| pool.jobs.len() < Workers::limit())",
     """let decision = if self.waits {
            0
        } else {
            match WORKERS.try_lock() {
                Ok(pool) if pool.jobs.len() < Workers::limit() => 1,
                Ok(_) => 2,
                Err(_) => 3,
            }
        };
        j8framework::queue_probe28::hit(decision);
        decision < 2""")
machine = "j8executor/src/machine.rs"
edit(machine,"let batched = heat.batched.replace(0);","let mut passed_early_gate = false;\n        let batched = heat.batched.replace(0);")
anchor = "&& self.wasm_tier.as_ref().is_none_or(|tier| tier.has_room_for_early_script());"
edit(machine,anchor,anchor+"\n            passed_early_gate = observe;")
anchor = "self.ask(loaded, prepared);\n        }\n        self.take_up(loaded, prepared);"
edit(machine,anchor,anchor.replace("self.ask(loaded, prepared);",
     "self.ask(loaded, prepared);\n            if passed_early_gate && matches!(*heat.stage.borrow(), Stage::Asked(_)) { "+probe+"::hit(4); }"))
edit(machine,"Some(t) if t.script(job) => Stage::Asked(made),",
     "Some(t) if t.script(job) => { "+probe+"::hit(5 + usize::from(heat.is_made())); Stage::Asked(made) },")
edit(machine,"heat.enter.set(Some(machine.enter));","heat.enter.set(Some(machine.enter));\n                "+probe+"::hit(7);")
date = "fn date_now<'scope>(a: &mut Scope<'scope, '_>, _: Value<'scope>, _: &[Value<'scope>]) -> Result<Value<'scope>, Error> {\n        Ok(Self::now(a).into())"
edit("j8builtins/src/date.rs",date,date.replace("_: &[Value","args: &[Value").replace("Ok(Self::now",
     """if args.len() == 2 && args[0].as_number() == Some(741428.0)
            && let Some(n) = args[1].as_number() && (0.0..42.0).contains(&n) && n.fract() == 0.0 {
            j8framework::queue_probe28::mark(n as usize);
        }
        Ok(Self::now"""))

