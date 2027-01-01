"""Time indexed reads of identical live DOM collections in four ordinary browser packages."""
import argparse
from hashlib import sha256
from http.server import HTTPServer
import json
from math import expm1, isfinite, log, sqrt
import os
from pathlib import Path
from statistics import mean, stdev
import subprocess
from threading import Thread


OUT=Path("collection-costs")
MODES=("tags","namespaces","svg","named")
SIZES=dict(zip(MODES,(576,576,288,96),strict=True))
PAGES=dict(zip(MODES,(
    "fbba2a8197715f349bf64b10be0aeb69c841ceda6c85b7128d61bb94416f7049",
    "5e76efcd24ed7126c17d153c0c784bac1d151bb2d93405fcf3d245c603b1b1e9",
    "04bfd845d06a64add7285571559634a91509361bfdc0334216ba5e14896f5c1a",
    "fc3d7747a8e44e816334c88ab7c9b64031129d081fb6d0c753344b724ba63dc4"),strict=True))
ORDERS=("W8he","8eWh","eh8W","hWe8")
PHASES=("length","forward","reverse","jumps","load")
BLOCKS=4
HOSTS=6


def require(value,message):
    if not value: raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def schedule(host):
    for block in range(BLOCKS):
        for n in range(len(MODES)):
            mode=(n+block+host)%len(MODES)
            for label in ORDERS[(host+block+mode)%4]:
                yield block, MODES[mode], label


def costs(raw,url,mode):
    require(raw["url"]==url,"Page URL")
    body=json.loads(raw["title"])
    count=SIZES[mode]
    expected={"length":24*(2*count+1),"forward":12*count,"reverse":12*count,"jumps":3*count}
    require(body["mode"]==mode and body["size"]==count and set(body["values"])==set(expected),"Collection identity")
    times={"load":raw["load_ms"]}
    for phase,correct in expected.items():
        answer,elapsed=body["values"][phase]
        require(answer==correct,phase+" traversal")
        times[phase]=elapsed
    require(all(type(v) in (int,float) and isfinite(v) and v>0 for v in times.values()),"Resolution")
    return times


def record(host):
    from bench_jit import Page
    from navigation_controls import RESOURCES
    require(os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted only")
    base=Path(__file__).resolve().parents[1]
    fixture=(base/"tests/pages/wildcard-collection-costs.html").read_bytes()
    require(fixture.count(b"__MODE__")==1,"Collection template")
    pages={k:fixture.replace(b"__MODE__",k.encode()) for k in MODES}
    require({k:digest(v) for k,v in pages.items()}==PAGES,"Collection fixture hashes")
    pins=json.loads((base/"tools/wildcard-cost-inputs28.json").read_bytes())
    apps={k:Path("engines",k,"sanderling").resolve(strict=True) for k in pins["hashes"]}
    require(set(apps)==set("W8eh"),"Browser cohort")
    for k,exe in apps.items():
        require(digest(exe.read_bytes())==pins["hashes"][k],"Browser "+k)
        for f,h in RESOURCES.items():require(digest((exe.parent/f).read_bytes())==h,"Runtime file "+f)
    OUT.mkdir(exist_ok=True)
    for key,data in pages.items():(OUT/(key+".html")).write_bytes(data)
    requested=[]
    class Served(Page):
        def do_GET(self):
            if self.path=="/catalog":requested.append(digest(self.server.pages[self.path]))
            super().do_GET()
    env=os.environ.copy()
    for key in ("J8_TRACE_JIT","J8_ADAPTIVE_JIT","SANDERLING_SLOW_STEPS","SANDERLING_PROCESSES"):
        env.pop(key,None)
    with HTTPServer(("127.0.0.1",0),Served) as server,(OUT/"rows.jsonl").open("x") as records:
        url=f"http://127.0.0.1:{server.server_port}/catalog"
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            for block,mode,label in schedule(host):
                requested.clear()
                server.pages={"/catalog":pages[mode]}
                visit=subprocess.run([apps[label],"--measure",url],env=env,capture_output=True,check=True,timeout=90)
                require(b"panicked at" not in visit.stderr and requested==[PAGES[mode]],"Request or browser failure")
                raw=json.loads(visit.stdout)
                costs(raw,url,mode)
                print(json.dumps(dict(block=block,mode=mode,label=label,raw=raw,http=requested[:])),file=records,flush=True)
        finally:
            server.shutdown()
            thread.join()
    info=dict(host=host,url=url,run=os.environ["GITHUB_RUN_ID"],harness=os.environ["GITHUB_SHA"],
              image=os.environ["ImageVersion"],pins=pins,source=digest(Path(__file__).read_bytes()))
    (OUT/"meta.json").write_text(json.dumps(info))


def review(folders,pins):
    workers={}
    cohorts=set()
    for folder in folders:
        meta=json.loads((folder/"meta.json").read_bytes())
        host=meta["host"]
        require(host in range(HOSTS) and host not in workers and meta["pins"]==pins,"Worker identity")
        cohorts.add((meta["run"],meta["harness"],meta["source"]))
        require(meta["source"]==digest(Path(__file__).read_bytes()),"Recorder identity")
        require({k:digest((folder/(k+".html")).read_bytes()) for k in MODES}==PAGES,"Fixture identity")
        rows=[json.loads(line) for line in (folder/"rows.jsonl").read_bytes().splitlines()]
        require([(r["block"],r["mode"],r["label"]) for r in rows]==list(schedule(host)),"Missing/reordered visits")
        samples={}
        for r in rows:
            require(r["http"]==[PAGES[r["mode"]]],"Wrong page body")
            samples[r["block"],r["mode"],r["label"]]=costs(r["raw"],meta["url"],r["mode"])
        pairs={}
        for ref in "e8W":
            for mode in MODES:
                for metric in PHASES:
                    a=[samples[i,mode,"h"][metric] for i in range(BLOCKS)]
                    b=[samples[i,mode,ref][metric] for i in range(BLOCKS)]
                    pairs[ref,mode,metric]=(mean(log(x/y) for x,y in zip(a,b)),mean(x-y for x,y in zip(a,b)))
        workers[host]=pairs
    require(set(workers)==set(range(HOSTS)) and len(cohorts)==1,"Incomplete cohort")
    report={}
    for key in workers[0]:
        ratios,diffs=zip(*(workers[h][key] for h in range(HOSTS)))
        low,high=mean(ratios)-2.570581836*stdev(ratios)/sqrt(HOSTS),mean(ratios)+2.570581836*stdev(ratios)/sqrt(HOSTS)
        report["/".join(key)]=dict(pct=100*expm1(mean(ratios)),low=100*expm1(low),high=100*expm1(high),
                                   difference_ms=mean(diffs),workers_faster=sum(r<0 for r in ratios))
    return dict(run=next(iter(cohorts))[0],hosts=HOSTS,visits=HOSTS*BLOCKS*len(MODES)*len(ORDERS),effects=report)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--host",type=int,choices=range(HOSTS))
    modes.add_argument("--review",type=Path,nargs=HOSTS)
    params=parser.parse_args()
    if params.review:
        pins=json.loads((Path(__file__).resolve().with_name("wildcard-cost-inputs28.json")).read_bytes())
        print(json.dumps(review(params.review,pins),indent=2))
    else:record(params.host)
