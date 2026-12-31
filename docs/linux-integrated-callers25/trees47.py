"""Reviewer for one signed-off GitHub artifact. Summarize call trees without executing the ZIP's code."""
from bisect import bisect_right
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import csv
import json
import re
import sys
from review_gap47 import frames, family, times, require, PERIOD, JS, DOM, LAYOUT, REV, SP

BRIDGE=re.compile(r"(?:^|::)(call_native\w*|invoke_native|generic_(?:getter|setter|method))(?:::|$)")
QUERY=re.compile(r"::(\w+_query(?:_\w+)?|query_\w+|GetBoundingClientRect|GetClientRects|Offset\w+|Client\w+|Scroll\w+|GetComputedStyle)(?:::|$)")
EXEC=re.compile(r"^(?:j8executor::interp::(?:short|handler)::<|<j8executor::Executor>::(?:machine_(?:call|return)|call_native|open_(?:known|twin|forwarded)|call_from))")
BINDING=re.compile(r"^script_bindings::.*?::(\w+)_Binding::(\w+)::<")
RUNTIME={"J8 runtime","interpreter"}


def checked(z):
    require(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,"Damaged or duplicate members")
    manifest={}
    for line in z.read("trace.sha256").decode().splitlines():
        digest,name=line.split("  ",1)
        name=name.removeprefix("./")
        require(name not in manifest and sha256(z.read(name)).hexdigest()==digest,name)
        manifest[name]=digest
    require(set(manifest)=={f.filename for f in z.infolist() if not f.is_dir()}-{"trace.sha256"},"Incomplete manifest")
    check=lambda n: z.read(n).decode().strip()
    require(check("revision.txt")==REV and check("benchmark.txt")==SP,"Wrong source")
    require(check("harness.txt")=="8f98d70838d245b9ef709d7329e9dc7f4ad86a0f","Wrong harness")
    require(check("inputs.sha256").splitlines()==[
        "3f4032871a251642411c4dbbe04a54a7be7439e48a71830e233b6b695656b13e  Cargo.lock",
        "3dc26160db332153f8a411c10d9668c2c80dbeb7a59b93bbbd2e4069ba0f89e1  packaging/profile/linux.profdata.xz"
    ],"Wrong inputs")
    rec=json.loads(z.read("recorder.json"))
    require(rec["args"][3:]==["record","--clockid","mono","-e","cpu-clock:u","-c",str(PERIOD),
                            "--call-graph","fp","-p",str(rec["pid"]),"-o","-"], "Unexpected profiler flags")
    require(json.loads(z.read("profile/viewport.json"))==[1280,900,1],"Viewport")
    expected=json.loads(z.read("profile/expected.json"))
    for row in json.loads(z.read("profile/raw.json")):
        require(list(row)==["tests"] and {s:list(d["tests"]) for s,d in row["tests"].items()}==expected,
                "Wrong suite actions")
    for n in ("recorder.log","leaves.log","stacks.log"):
        require(not re.search(r"lost [1-9]\d* (?:event|sample|chunk)|PERF_RECORD_LOST",check(n),re.I),"Lost samples")
    return check("harness.txt"),check("executables.txt")


def samples(z):
    spans,wall,meta=times(z.read)
    starts=[s[0] for s in spans]
    guard=1_000_000+meta["drift_ns"]
    events,chains={},{}
    with z.open("leaves.txt.gz") as stream:
        for key,row in frames(stream):
            if key[0].startswith("Script#"):
                require(key not in events and len(row)==1,"Leaf identity")
                events[key]=row[0]
    with z.open("stacks.txt.gz") as stream:
        for key,row in frames(stream):
            if key[0].startswith("Script#"):
                require(key in events and key not in chains and (not row or row[0]==events[key]),"IP mismatch")
                chains[key]=row
    require(chains.keys()==events.keys(),"Lost or extra events")
    chosen=[]
    for key,chain in chains.items():
        t=key[2]
        j=bisect_right(starts,t)-1
        if j<0 or spans[j][1]<=t:
            continue
        lo,hi,*cell=spans[j]
        chosen.append((tuple(cell),min(t-lo,hi-t)>guard,chain or [events[key]]))
    hosted=json.loads(z.read("replay/coverage.json"))
    require(len(chosen)==hosted["timed_samples"] and len(chosen)>1000,"Timed sample count")
    require(len(hosted["script_threads"])==1,"Multiple script threads, check parallelism")
    require(sum(any(f[2].endswith("/sanderling") and f[1]!="[unknown]" for f in st[1:]) for _,_,st in chosen)>len(chosen)/2,
            "Insufficient native callers")
    require(sum(len(st)>=5 for _,_,st in chosen)>len(chosen)*.3,"Insufficient depth")
    total,phase,act=Counter(),Counter(),Counter()
    for (s,i,a,p),ns in wall.items():
        total[s,i]+=ns
        phase[s,i,p]+=ns
        act[s,i,a]+=ns
    n=Counter((s,i,p) for (s,i,a,p),_,_ in chosen)
    m=Counter(c for c,_,_ in chosen)
    for c,inner,st in chosen:
        s,i,a,p=c
        wt=100*min(PERIOD,phase[s,i,p]/n[s,i,p])/(200*total[s,i])
        eq=100*min(PERIOD,wall[c]/m[c])/(580*act[s,i,a])
        yield c,inner,st,wt,eq


def boundaries(trace):
    # Trim at unknown native frames. Preserve an anonymous JIT frame as one visible JS marker.
    tags=[]
    for frame in trace:
        f=family(frame)
        if f=="unresolved":
            break
        tags.append((f,frame[1] if f!="JIT range" else "[anonymous JIT range]"))
        if f=="JIT range":
            break
    if not tags:
        yield "exclusive","unknown sampled IP",True
        return
    def idx(kinds,j=0):
        return next((i for i,(t,_) in enumerate(tags) if i>=j and t in kinds),None)
    def find(pattern,types,start=0):
        return next((i for i,(t,v) in enumerate(tags) if i>=start and t in types and pattern.search(v)),None)
    lay=idx(LAYOUT)
    bridge=idx(DOM)
    call=find(BRIDGE,DOM|JS)
    dispatch=find(EXEC,JS)
    first_js=idx(JS)
    first_gc=idx({"GC"})
    active=tuple(dict.fromkeys(name for group,name in tags if group in JS|DOM|LAYOUT|{"allocator","parser","GC","paragc"}))
    if first_gc is not None:
        group="GC or trace"
    elif lay is not None:
        query=find(QUERY,DOM,lay+1)
        owner=idx(DOM,lay+1)
        if query is not None:
            group="layout with visible DOM query"
            yield "layout query",tags[query][1],query==0
        elif owner is not None and idx(JS,owner+1) is not None:
            group="other layout via DOM with JS caller"
        else:
            group="layout without identified JS query"
        if owner is not None:
            yield "layout owner",tags[owner][1],owner==0
    elif bridge is not None and first_js is not None and first_js<bridge:
        group="script callback from native"
    elif bridge is not None:
        group="DOM or bridge with JS caller" if idx(JS,bridge+1) is not None else "DOM or bridge without JS caller"
    elif first_js is not None:
        group="JS without visible DOM"
    else:
        group="remaining native"
    yield "exclusive",group,False
    if dispatch is not None:
        yield "innermost dispatch",tags[dispatch][1],dispatch==0
    if call is not None:
        yield "native entry",tags[call][1],call==0
    # Attribute each bridge to the most specific available native DOM binding, with the same denominator.
    binding=find(BINDING,DOM)
    if binding is not None:
        cls,fn=BINDING.search(tags[binding][1]).groups()
        yield "WebIDL binding",cls+"."+fn,binding==0
    if tags[0][0]=="allocator":
        owner=idx(JS|DOM|LAYOUT|{"parser","GC","paragc"},1)
        yield "allocation",tags[owner][1] if owner is not None else "[owner missing]",False
    for name in active:
        yield "inclusive",name,name==tags[0][1]
    path=[]
    for t,name in reversed(tags):
        if t in JS|DOM|LAYOUT|{"allocator","parser","GC","paragc"}:
            if not path or path[-1][0]!=t:
                path.append((t,name))
    for (outer,x),(inner,y) in set(zip(path,path[1:])):
        if outer!=inner:
            yield "transition",x+" -> "+y,y==tags[0][1]


def main(source,dest,digest):
    require(sha256(source.read_bytes()).hexdigest()==digest.removeprefix("sha256:"),"Wrong artifact")
    stats=defaultdict(Counter)
    suites=defaultdict(Counter)
    actions=defaultdict(Counter)
    branches=defaultdict(Counter)
    with ZipFile(source) as z:
        print("harness, binary",checked(z))
        for (suite,i,a,p),inner,st,w,eq in samples(z):
            leaf=family(st[0])
            for k,name,self_time in boundaries(st):
                s=stats[k,name]
                s["hits"]+=1
                s["suite_pct"]+=w
                s["self_pct"]+=w*self_time
                s["sync_pct" if p=="sync" else "async_pct"]+=w
                s["warm_pct"]+=w*(i>=2)
                s["interior_pct"]+=w*inner
                s["action_pct"]+=eq
                suites[k,name][suite]+=w
                actions[k,name][a if suite.startswith("TodoMVC-") else "Other workloads"]+=w
                branches[k,name][leaf]+=w
    rows=sorted(stats,key=lambda x:(x[0],-stats[x]["suite_pct"],x[1]))
    dest.mkdir(exist_ok=True)
    fields="hits suite_pct self_pct sync_pct async_pct warm_pct interior_pct action_pct".split()
    counts=Counter()
    with (dest/"trees.csv").open("w",newline="",encoding="utf-8") as fp:
        writer=csv.writer(fp)
        groups=["Adding100Items","CompletingAllItems","DeletingAllItems","Other workloads"]
        writer.writerow(["view","node",*fields,"suites_ge_1pct","largest_suite","largest_suite_contribution",*groups,"top_leaf_groups"])
        for k,name in rows:
            r=stats[k,name]
            top,=suites[k,name].most_common(1)
            dense=sum(x>=.05 for x in suites[k,name].values())
            leafs=" / ".join(f"{s} {x:.3f}" for s,x in branches[k,name].most_common(4))
            writer.writerow([k,name,*(r[f] for f in fields),dense,*top,*(actions[k,name][x] for x in groups),leafs])
            counts[k]+=1
            if counts[k]<=5 or k=="exclusive":
                print(k,f"{r['suite_pct']:.2f}",name[:105],"self",f"{r['self_pct']:.2f}","broad",dense)
    with (dest/"trees-by-suite.csv").open("w",newline="",encoding="utf-8") as fp:
        writer=csv.writer(fp)
        writer.writerow(["view","node","suite","contribution_pct","within_suite_pct"])
        for k,name in rows:
            for suite,x in suites[k,name].most_common():
                writer.writerow([k,name,suite,x,20*x])


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
