"""Compile the E28 and O28 J8 passes into one disposable differential observer."""
from pathlib import Path
import subprocess
import sys

E="20414e41bef50aa37f29c55dc0534ff372273e28"
O="77222558c03f1af5c152067eb68b6b647d8337bc"
ROOT=Path(sys.argv[1])
RUST=Path("js/crates/j8cranelift/src")
base=ROOT/RUST
def once(s,k,v):
    if s.count(k)!=1:raise ValueError(k)
    return s.replace(k,v)
def git(*args):return subprocess.check_output(["git","-C",str(ROOT),*args],text=True)
def source(rev,name):return git("show",f"{rev}:{(RUST/name).as_posix()}")
def body(s,reference):
    begin=s.index("        tidy::shorten(&mut context.func);")
    end=s.index("        Some((Self::finish(isa, &mut context)?, entries))",begin)
    result=s[begin:end]
    result=result.replace("&mut context.func","func").replace("&context.func","func").replace("context.func.","func.")
    if reference:
        for mod in ("window","sink","whole","tidy"):result=result.replace(mod+"::","reference_"+mod+"::")
    else:
        result=once(result,"if removed || split {","flags |= u8::from(removed) | (u8::from(split) << 1);\n            if removed || split {")
        result=once(result,"if sink::sink(func, &flow, &marks) {","if sink::sink(func, &flow, &marks) {\n                flags |= 4;")
        result=once(result,"whole::whole(func, &mut flow, counts);","let before = func.dfg.num_blocks();\n            whole::whole(func, &mut flow, counts);\n            flags |= u8::from(before != func.dfg.num_blocks()) << 3;")
    return begin,end,result

assert git("rev-parse","HEAD").strip()==O and git("rev-parse","HEAD~2").strip()==E
new=source(O,"lib.rs")
assert (base/"lib.rs").read_text()==new
old=source(E,"lib.rs")
for name in ("window","sink","whole","tidy"):
    file=name+".rs"
    old_module=source(E,file)
    if name=="sink":
        a=old_module.index("/// What the code says of itself.")
        b=old_module.index("/// What a register has.",a)
        old_module=old_module[:a]+"use crate::sink::Marks;\n\n"+old_module[b:]
        old_module=old_module.replace("use std::rc::Rc;\n","")
    old_module=old_module.replace("use crate::window::","use crate::reference_window::")
    (base/("reference_"+file)).write_text(old_module)
at,end,trial=body(new,False)
_,_,reference=body(old,True)
helpers=Path(__file__).with_suffix(".rs").read_text()
helpers=once(helpers,"// STOCK PIPELINE",reference)
helpers=once(helpers,"// TRIAL PIPELINE",trial)
(base/"compare_flow28.rs").write_text(helpers)
prepared=new[:at]+"        Some((compare_flow28::compile(isa, &mut context, &marks)?, entries))"+new[end+len("        Some((Self::finish(isa, &mut context)?, entries))"):]
mods="mod compare_flow28;\n"+"".join("mod reference_"+m+";\n" for m in ("window","sink","whole","tidy"))
(base/"lib.rs").write_text(once(prepared,"mod blocks;",mods+"mod blocks;"))
