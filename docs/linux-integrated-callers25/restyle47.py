"""Inspect immediate callers, sampled call sites, direct children and disjoint subtree costs."""
from collections import Counter,defaultdict
from pathlib import Path
import csv,re,sys
from zipfile import ZipFile
from trees47 import samples, checked
from review_gap47 import family, require
from hashlib import sha256

DIGEST="b61ee281f98aa9779625798f7b0e62b5d8160793ce01bc8000b22ea81db58329"
RESTYLE="<layout::layout_impl::LayoutThread>::restyle_and_build_trees"
INNER=RESTYLE+"_inner"
WINDOW="<script::dom::window::window::Window>::reflow"
RENDER="<script::dom::document::document::Document>::update_the_rendering"
REFLOW="<layout::layout_impl::LayoutThread as layout_api::Layout>::reflow"
NATIVE="mozjs::engine::function::call_native_method"
GET="<j8executor::Executor>::get_named_slowly"
CALL="<j8executor::Executor>::machine_call"
GETTER="<j8executor::Executor>::machine_getter"
DYNAMIC="<j8executor::Executor as j8framework::runtime::scope::Invoke>::call"
RUN="<j8executor::Executor>::execute_in"
ROOTS={RESTYLE:"restyle",INNER:"inner",WINDOW:"Window",REFLOW:"reflow",
       NATIVE:"WebIDL method",GET:"get_named",CALL:"machine_call",GETTER:"machine_getter"}
BIND=re.compile(r"::(\w+)_Binding::(\w+)::<")


def explore(chain):
    names=[]
    for f in chain:
        name=f[1]
        if name=="[unknown]":
            if f[2].startswith("/tmp/perf-"):
                names.append("[anonymous JIT range]")
            break
        names.append(name)
    for root,k in ROOTS.items():
        if root not in names:
            continue
        pos=names.index(root)
        child=names[pos-1] if pos>0 else "[self]"
        parent=names[pos+1] if pos+1<len(names) else "[unresolved]"
        yield k+" caller",parent
        yield k+" child",child
        if root==RESTYLE:
            yield "restyle caller site",parent+" ("+hex(chain[pos+1][0])+")"
            ancestors=names[pos+1:]
            cause=next((a for a in ancestors if a==RENDER or a.startswith("<script::dom::") and
                        a!=WINDOW and not a.endswith(">::layout_reflow")), "[other]")
            yield "restyle cause",cause
            binding=next((BIND.search(a).groups() for a in ancestors if BIND.search(a)),None)
            yield "restyle outer",(".".join(binding) if binding else ("rendering" if RENDER in ancestors else "other"))
            role="rendering" if RENDER in ancestors else (
                "bounding rect" if any("::getBoundingClientRect::" in a for a in ancestors) else "other")
            if INNER in names:
                q=names.index(INNER)
                first=names[q-1] if q else "[self]"
                second=names[q-2] if q>1 else "[self]"
                yield "inner branches",first+" -> "+second
                yield role+" child",first
                if any("style::traversal::recalc_style_at::" in a for a in names[:q]):
                    yield "style by cause",role
        if root in {CALL,NATIVE,GET,GETTER}:
            below=names[:pos]
            if pos==0:
                record="direct"
            elif REFLOW in below or WINDOW in below:
                record="reflow"
            elif DYNAMIC in below or RUN in below or any("::interp::" in n for n in below):
                record="JS execution entered"
            elif any(n.startswith(("<script::dom::","script::dom::")) for n in below):
                record="DOM work"
            elif any("script_bindings::" in n or "mozjs::" in n for n in below):
                record="other bridge"
            else:
                record="other descendants"
            yield k+" cost",record


def main(path,dest):
    require(sha256(path.read_bytes()).hexdigest()==DIGEST,"Artifact digest")
    table=defaultdict(Counter)
    suites=defaultdict(Counter)
    cells=defaultdict(Counter)
    with ZipFile(path) as z:
        checked(z)
        for (s,i,a,p),inner,st,w,eq in samples(z):
            for view,name in explore(st):
                c=table[view,name]
                c["samples"]+=1
                c["wall_pct"]+=w
                c[p+"_pct"]+=w
                c["interior_pct"]+=w*inner
                c["equal_action_pct"]+=eq
                c["warm_pct"]+=w*(i>=2)
                suites[view,name][s]+=w
                if view=="inner child":
                    if name.startswith(INNER+"::{closure#7}"):
                        cells[s,i,a,p]["root"]+=w
                    if "::try_layout::" in name:
                        cells[s,i,a,p]["attempt"]+=w
                if view=="restyle outer":
                    cells[s,i,a,p][name]+=w
    for key in ("root","attempt","rendering","Element.getBoundingClientRect"):
        partner={"root":"attempt","attempt":"root","rendering":"Element.getBoundingClientRect","Element.getBoundingClientRect":"rendering"}[key]
        seen = [c for c in cells.values() if c[key]>0]
        both = [c for c in seen if c[partner]>0]
        print(key, "windows",len(seen),sum(c[key] for c in seen),"overlap",len(both),sum(c[key] for c in both))
    with (dest/"restyle.csv").open("w",encoding="utf8",newline="") as f:
        w=csv.writer(f)
        columns=["samples","wall_pct","sync_pct","async_pct","interior_pct","equal_action_pct","warm_pct"]
        w.writerow(["view","name",*columns,"suites","suites_ge_1pct","top3_contribution"])
        for k,row in sorted(table.items(),key=lambda r:(r[0][0],-r[1]["wall_pct"])):
            dist=suites[k]
            w.writerow([*k,*(row[col] for col in columns),len(dist),sum(x>=.05 for x in dist.values()),
                        ", ".join(f"{s} {x:.3f}" for s,x in dist.most_common(3))])
    with (dest/"restyle-suites.csv").open("w",encoding="utf8",newline="") as f:
        w=csv.writer(f)
        w.writerow(["view","name","suite","contribution_pct","within_suite_pct"])
        for k,dist in sorted(suites.items()):
            for s,x in dist.most_common():
                w.writerow([*k,s,x,20*x])


if __name__=="__main__":
    main(*map(Path,sys.argv[1:3]))
