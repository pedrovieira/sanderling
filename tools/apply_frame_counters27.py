"""Overlay the same disposable counter hooks on one of two exact source trees."""
from pathlib import Path
from subprocess import check_output
import sys

SOURCES = {"W": "5ad306456edb9e5407ea2d3be5456102018d737c", "E": "9b0a91640b2799a2930e94f52d353e6ca477ba76"}
root = Path(sys.argv[1]).resolve()
assert check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip() == SOURCES[sys.argv[2]]


def edit(name, old, replacement):
    path = root/"js/crates"/name
    source = path.read_text(encoding="utf8")
    assert source.count(old) == 1, (name,old)
    path.write_text(source.replace(old,replacement),encoding="utf8")


module = root/"js/crates/j8framework/src/frame_counters27.rs"
assert not module.exists()
module.write_bytes(Path(__file__).with_name(module.name).read_bytes())
edit("j8framework/src/lib.rs","mod backing;","pub mod frame_counters27;\nmod backing;")
lib = "j8executor/src/lib.rs"
machine = "j8executor/src/machine.rs"
marker = "j8framework::frame_counters27"
def opening(source, prepared, pc, index, ordinary=True):
    test = "matches!(how, Opening::Call)" if ordinary else "true"
    code = (f"if {test} {{\n"
            f"            let machine = {prepared}.handlers.get({pc}).is_some_and(|h| h.get() == interp::HandlerIndex::MACHINE);\n"
            f"            {marker}::hit({index} + usize::from(machine));\n        }}\n        ")
    edit(lib,source,code+source)
opening("Frame { func: closure.func, loaded: LoadedRef::from(loaded), pc: 0, insn: 0, base, registers: top - base, ret: st.result(ret)", "loaded.prepared()", "0", 4)
opening("st.frames.push(Frame { func, loaded: LoadedRef::from(loaded), pc: 0, insn: 0, base, registers: top - base", "prepared", "0", 2)
# Count only after the successful no-allocation push. pc may have skipped ContextOf.
anchor="put(&mut st.frames, Frame { func: closure.func, loaded: LoadedRef::from(loaded), pc, insn: 0, base, registers, ret, side, argc, note: Frame::SLOW, construct: false });\n        }\n        true"
edit(lib,anchor,anchor[:-len("true")]+f"let machine = own.handlers.get(pc).is_some_and(|h| h.get() == interp::HandlerIndex::MACHINE);\n        {marker}::hit(usize::from(machine));\n        true")
edit(machine,"ctx.next = next;\n        // SAFETY: `ctx`", "ctx.next = next;\n        let mut chained = false;\n        // SAFETY: `ctx`")
edit(machine,"ctx.launch(self, a, launcher, next);",f"{marker}::hit(6 + usize::from(chained));\n                chained = true;\n                ctx.launch(self, a, launcher, next);")
edit(machine,"Some(t) if t.script(job) => Stage::Asked(made),",f"Some(t) if t.script(job) => {{ {marker}::event(8 + usize::from(heat.is_made())); Stage::Asked(made) }},")
edit(machine,"heat.enter.set(Some(machine.enter));",f"heat.enter.set(Some(machine.enter));\n                {marker}::event(10);")
old="fn date_now<'scope>(a: &mut Scope<'scope, '_>, _: Value<'scope>, _: &[Value<'scope>]) -> Result<Value<'scope>, Error> {\n        Ok(Self::now(a).into())"
new=old.replace("_: &[Value", "args: &[Value").replace("Ok(Self::now", f'''if args.len() == 2 && args[0].as_number() == Some(741403.0) {{
            if let Some(n) = args[1].as_number() {{
                if (0.0..64.0).contains(&n) && n.fract() == 0.0 {{
                    {marker}::mark(n as usize);
                }}
            }}
        }}
        Ok(Self::now''')
edit("j8builtins/src/date.rs",old,new)
