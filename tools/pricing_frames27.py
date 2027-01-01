"""Fresh pricing controls and per-invocation counters on disposable W/E observers."""
import argparse
from ast import literal_eval
import csv
from hashlib import sha256
from http.server import HTTPServer
import json
import math
import os
from pathlib import Path
import re
import statistics as stats
import subprocess
import tempfile
import threading

LABELS = ("W", "E")
CLEAN = {"W":"3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6",
         "E":"50866a3e95c5afce07d8d216c179d8ebaeb8a0042ecb787b165edb50cbac4377"}
SOURCES = {"W":"5ad306456edb9e5407ea2d3be5456102018d737c","E":"9b0a91640b2799a2930e94f52d353e6ca477ba76"}
MODES = ("original","series","marked","observer")
COUNTERS = ("short_interpreted","short_machine","inplace_interpreted","inplace_machine",
            "generic_interpreted","generic_machine","interpreter_transfer","machine_chain",
            "first_request","replacement_request","installed")
WINDOWS = {"1":(0,1),"2-4":(1,4),"5-16":(4,16),"17-32":(16,32),"14-21":(13,21)}
N = 8


def require(value, msg):
    if not value:
        raise ValueError(msg)


def plan(host):
    # Each build/mode occurs in every position exactly once per worker.
    keys=[(k,m) for m in MODES for k in LABELS]
    for block in range(N):
        offset=(host+block)%8
        for i in (0,1,7,2,6,3,5,4):
            yield block,*keys[(offset+i)%8]


def pages():
    from business_trajectory27 import fixture
    original,_,answers=fixture("pricing","original")
    body,_,checks=fixture("pricing","series")
    require(sha256(body).hexdigest()=="6a51276ae231d55efe4334050a98bc129ef4f3902d1e2064ce1da04791a0b850" and checks==[1]*32,"source")
    require(answers==[1771685,35433700],"original answers")
    a,b=b"const t=performance.now();", b"const ms=performance.now()-t;"
    require(body.count(a)==body.count(b)==1 and b"Date.now(" not in body,"markers")
    marked=body.replace(a,b"Date.now(741403,probe*2);"+a).replace(b,b+b"Date.now(741403,probe*2+1);")
    return {"original":original,"series":body,"marked":marked,"observer":marked}


def parse_trace(blob):
    samples=re.findall(rb"frame27-samples (\[.*\])",blob)
    events=re.findall(rb"frame27-events (\[.*\])",blob)
    require(len(samples)==len(events)==1,"trace multiplicity")
    ticks=literal_eval(samples[0].decode())
    events=literal_eval(events[0].decode())
    require([i for i,t,c in ticks]==list(range(64)), "boundary order")
    require(all(t>=0 and len(c)==len(COUNTERS) and all(type(v)==int and v>=0 for v in c) for _,t,c in ticks),"snapshot")
    require(all(left[1]<=right[1] and all(x<=y for x,y in zip(left[2],right[2],strict=True)) for left,right in zip(ticks,ticks[1:])),"nonmonotonic snapshot")
    require(all(k in (8,9,10) and ticks[0][1]<=t<=ticks[-1][1] for k,t in events)
            and [t for k,t in events]==sorted(t for k,t in events),"event time")
    for k in (8,9,10):
        times=[t for kind,t in events if kind==k]
        require(len(times)==ticks[-1][2][k]-ticks[0][2][k],"event count")
        for _,tm,c in ticks:
            used=c[k]-ticks[0][2][k]
            require((not used or times[used-1]<=tm) and (used==len(times) or times[used]>=tm),"event alignment")
    calls=[[y-x for x,y in zip(left[2],right[2],strict=True)] for left,right in zip(ticks[::2],ticks[1::2],strict=True)]
    require(sum(c[0]+c[2]+c[4] for c in calls)>0 and sum(c[6] for c in calls)>0,"missing interpreted or machine path")
    return ticks,events,calls


def collect(folder,host):
    from bench_jit import Page
    require(os.getenv("RUNNER_ENVIRONMENT")=="github-hosted","hosted only")
    html=pages()
    folder.mkdir()
    for name,body in html.items():(folder/(name+".html")).write_bytes(body)
    ident={k:sha256((Path("engines")/k/"sanderling").read_bytes()).hexdigest() for k in ("W","E","W-probe","E-probe")}
    require(all(ident[k]==v for k,v in CLEAN.items()) and len(set(ident.values()))==4,"executable identities")
    meta={"host":host,"hashes":ident,"workflow":os.environ["GITHUB_SHA"],"builds":SOURCES,"run":int(os.environ["GITHUB_RUN_ID"])}
    (folder/"inputs.json").write_text(json.dumps(meta))
    (folder/"cpu.txt").write_bytes(subprocess.check_output(["lscpu"]))
    with HTTPServer(("127.0.0.1",0),Page) as server, (folder/"visits.jsonl").open("w") as rows:
        server.pages={"/pricing":b""}
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            for block,label,mode in plan(host):
                server.pages["/pricing"]=html[mode]
                name=label+("-probe" if mode=="observer" else "")
                with tempfile.TemporaryDirectory() as td:
                    child=Path(td)/"page.log"
                    env=dict(os.environ,SANDERLING_PAGE_ERRORS=str(child))
                    for var in ("J8_TRACE_JIT","J8_ADAPTIVE_JIT","SANDERLING_PROCESSES","SANDERLING_SLOW_STEPS"):env.pop(var,None)
                    run=subprocess.run([str((Path("engines")/name/"sanderling").resolve()),"--measure",
                        f"http://127.0.0.1:{server.server_port}/pricing"],env=env,capture_output=True,timeout=45)
                    parts=[run.stderr,child.read_bytes() if child.exists() else b""]
                    if run.returncode or any(b"panicked at" in x for x in parts):
                        (folder/"failed.log").write_bytes(run.stdout+b"\n"+b"\n".join(parts))
                        raise ValueError(f"browser failure: {block} {label} {mode}, exit={run.returncode}")
                    info=json.loads(run.stdout)
                    if mode=="observer":
                        streams=[v for v in parts if b"frame27-samples" in v]
                        (folder/f"{block}-{label}.log").write_bytes(streams[0] if streams else b"\n".join(parts))
                        require(streams,"missing observer")
                        first=parse_trace(streams[0])
                        require(all(parse_trace(stream)==first for stream in streams[1:]),"duplicate distinct observers")
                    else:
                        require(all(b"frame27-" not in p for p in parts),"observer in clean package")
                    result=dict(block=block,label=label,mode=mode,measurement=info)
                    check_times(result)
                    print(json.dumps(result),file=rows,flush=True)
        finally:server.shutdown()


def check_times(row):
    values=json.loads(row["measurement"]["title"])
    expected=[1771685,35433700] if row["mode"]=="original" else [1]*32
    require([ok for t,ok in values]==expected and all(t>0 and math.isfinite(t) for t,ok in values),"timed answers")
    return [t for t,ok in values]


def interval(means):
    value=stats.mean(means)
    width=3.182446305*stats.stdev(means)/2
    return [100*math.expm1(n) for n in (value,value-width,value+width)]


def review(root):
    from prepare_pricing_frames27 import PACKAGES
    html=pages()
    byhost=[]
    totals=[]
    event_rows=[]
    hashes=set()
    archives=set()
    jobs=json.loads((root/"jobs.json").read_bytes())["jobs"]
    workers=[j for j in jobs if re.fullmatch(r"record \([0-3]\)",j["name"]) and j["conclusion"]=="success"]
    require(len(workers)==len({j["id"] for j in workers})==len({j["runner_name"] for j in workers})==4,"independent hosted workers")
    for host in range(4):
        folder=root/f"host-{host}"
        meta=json.loads((folder/"inputs.json").read_bytes())
        require(any(j["name"]==f"record ({host})" and j["run_id"]==meta["run"] and j["head_sha"]==meta["workflow"] for j in workers),"host receipt")
        proof=json.loads((folder/"packages.json").read_bytes())
        require(set(proof)==set(PACKAGES)==set(meta["hashes"]),"package roster")
        for k,(run,workflow,name) in PACKAGES.items():
            pkg=proof[k]
            require((pkg["run"],pkg["workflow"],pkg["artifact"],pkg["revision"],pkg["binary"])==
                    (run,workflow,name,SOURCES[k.split("-")[0]],meta["hashes"][k]),"build receipt")
            require(pkg["binary"]+"  sanderling" in pkg["manifest"].splitlines() and pkg["id"]>0 and
                    re.fullmatch(r"sha256:[0-9a-f]{64}",pkg["archive_digest"]),"binary manifest")
        archives.add(json.dumps(proof,sort_keys=True))
        require(meta["host"]==host and meta["builds"]==SOURCES and all(meta["hashes"][k]==v for k,v in CLEAN.items()),"inputs")
        hashes.add((meta["run"],meta["workflow"],tuple(sorted(meta["hashes"].items()))))
        require(all((folder/(mode+".html")).read_bytes()==body for mode,body in html.items()),"page bytes")
        rows=[json.loads(line) for line in (folder/"visits.jsonl").read_bytes().splitlines()]
        require([(r['block'],r['label'],r['mode']) for r in rows]==list(plan(host)),"unbalanced schedule")
        timings={}
        for row in rows:
            block,label,mode=(row[k] for k in ("block","label","mode"))
            ts=check_times(row)
            if mode=="original":
                timings[block,label,mode]={"1":ts[0],"14-21":ts[1]/8,"load":row["measurement"]["load_ms"]}
            else:
                timings[block,label,mode]={w:stats.mean(ts[i:j]) for w,(i,j) in WINDOWS.items()}
                timings[block,label,mode]["load"]=row["measurement"]["load_ms"]
            if mode=="observer":
                ticks,events,calls=parse_trace((folder/f"{block}-{label}.log").read_bytes())
                for i,c in enumerate(calls):
                    totals.append([host,block,label,i+1,ts[i],*c])
                seen={k:ticks[0][2][k] for k in (8,9,10)}
                for kind,t in events:
                    seen[kind]+=1
                    seq=next((i+1 for i,(a,b) in enumerate(zip(ticks[::2],ticks[1::2],strict=True))
                              if a[2][kind]<seen[kind]<=b[2][kind]),0)
                    event_rows.append([host,block,label,kind,t,seq])
        means={}
        for w in [*WINDOWS,"load"]:
            for m in MODES:
                if m=="original" and w not in ("1","14-21","load"):continue
                means[m+" E/W",w]=[math.log(timings[b,"E",m][w]/timings[b,"W",m][w]) for b in range(N)]
            for l in LABELS:
                for m,control in (("marked","series"),("observer","marked")):
                    means[l+" "+m+"/"+control,w]=[math.log(timings[b,l,m][w]/timings[b,l,control][w]) for b in range(N)]
            means["E/W observer relative to marked",w]=[u-v for u,v in zip(means["observer E/W",w],means["marked E/W",w],strict=True)]
        byhost.append({k:stats.mean(v) for k,v in means.items()})
    require(len(hashes)==len(archives)==1,"mixed packages")
    for file,header,rows in (("calls.csv",["host","block","label","call","ms",*COUNTERS],totals),
                             ("events.csv",["host","block","label","kind","microseconds","call_or_gap"],event_rows)):
        with (root/file).open("w",newline="") as out:
            writer=csv.writer(out);writer.writerow(header);writer.writerows(rows)
    with (root/"effects.csv").open("w",newline="") as out:
        writer=csv.writer(out);writer.writerow(("comparison","window","pct","low","high"))
        for k in byhost[0]:
            writer.writerow([*k,*interval([host[k] for host in byhost])])
    print("verified",4*N*8,"fresh processes,",len(totals),"instrumented invocations,",len(event_rows),"compiler events")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["collect","review"])
    parser.add_argument("path",type=Path)
    parser.add_argument("--host",type=int)
    args=parser.parse_args()
    if args.action=="collect":collect(args.path,args.host)
    else:review(args.path)
