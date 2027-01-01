"""Bracket the twelve preparation calls in the unchanged Preview 28 pricing workload."""
import argparse
from hashlib import sha256
from http.server import HTTPServer
import json
from math import isfinite, sqrt
import os
from pathlib import Path
from statistics import mean, stdev
import subprocess
from threading import Thread


OUT=Path("warmup-costs")
HOSTS=12
BLOCKS=24
TREATMENTS=("8-original","m-probe","e-original","8-probe","m-original","e-probe")
ROTATION=(0,1,5,2,4,3)
HASHES={"8":"920a8ac6790b9c375264f71034b5a39055fabf53998620b1186f89468f1c308e",
        "m":"b815b5c7ac4605d6787fe3e59c1ace08c7064b70440fa5e4156d24fdaa5a98a7",
        "e":"7b357831d83c37ea858d904068025df745ce3e26e93e7996887e7bb3c04a4151"}
PAGES={"original":(45825,"10fc2b7c6aa5a4ff9ec836329adee49843a5e95c4159e98ab8542c9fce320b90"),
       "probe":(45913,"b3787758b9d8feb97874e281523d8ebca6548ec199829436e19d99d8eb86f60e")}
T95=2.200985160
T90=1.795884819
MARGIN_MS=2.50


def require(condition,message):
    if not condition:raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def pages(original):
    loop=b"for(let i=0;i<12;i++) digest+=pricing();"
    title=b"[performance.now()-began,digest]]"
    require(original.count(loop)==1 and original.count(title)==1,"Pricing loop or title changed")
    probe=original.replace(loop,b"const beginWarmup=performance.now();\n"+loop+b"\nconst warmup=performance.now()-beginWarmup;")
    probe=probe.replace(title,b"[performance.now()-began,digest],warmup]")
    variants={"original":original,"probe":probe}
    require({k:(len(x),digest(x)) for k,x in variants.items()}==PAGES,"Fixture identity")
    return variants


def schedule(host):
    for block in range(BLOCKS):
        for index in ROTATION:
            label,mode=TREATMENTS[(host+block+index)%6].split("-")
            yield block,label,mode


def metrics(raw,url,mode):
    require(raw["url"]==url,"Incorrect navigation")
    values=json.loads(raw["title"])
    require(len(values)==(3 if mode=="probe" else 2) and values[0][1]==1771685 and values[1][1]==35433700,"Pricing answers")
    first,last=values[0][0],values[1][0]
    times=dict(load=raw["load_ms"],first=first,last8=last,reported=first+last,outside_reported=raw["load_ms"]-first-last)
    if mode=="probe":
        warm=values[2]
        times.update(warm12=warm,measured_calls=first+warm+last,outside_all=raw["load_ms"]-first-warm-last)
    require(all(type(t) in (int,float) and isfinite(t) and t>=0 for t in times.values()),"Nonfinite or inconsistent clocks")
    return times


def record(host):
    from bench_engine import workload
    from bench_jit import Page
    from navigation_controls import RESOURCES
    require(os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted only")
    original,names,answers=workload("pricing")
    require(names==["calls","repeated"] and answers==[1771685,35433700],"Semantic answers")
    fixtures=pages(original)
    apps={k:Path("engines",k,"sanderling").resolve(strict=True) for k in HASHES}
    for k,exe in apps.items():
        require(digest(exe.read_bytes())==HASHES[k],"Browser "+k)
        for name,want in RESOURCES.items():require(digest((exe.parent/name).read_bytes())==want,"Resource "+name)
    OUT.mkdir(exist_ok=True)
    for mode,data in fixtures.items():(OUT/(mode+".html")).write_bytes(data)
    requested=[]
    class Served(Page):
        def do_GET(self):
            if self.path=="/pricing":requested.append(digest(self.server.pages[self.path]))
            super().do_GET()
    env=os.environ.copy()
    for name in ("J8_TRACE_JIT","J8_ADAPTIVE_JIT","SANDERLING_SLOW_STEPS","SANDERLING_PROCESSES"):
        env.pop(name,None)
    with HTTPServer(("127.0.0.1",0),Served) as server,(OUT/"rows.jsonl").open("x") as out:
        url=f"http://127.0.0.1:{server.server_port}/pricing"
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            for block,label,mode in schedule(host):
                requested.clear();server.pages={"/pricing":fixtures[mode]}
                proc=subprocess.run([apps[label],"--measure",url],env=env,capture_output=True,check=True,timeout=90)
                require(b"panicked at" not in proc.stderr and requested==[PAGES[mode][1]],"Request or browser failure")
                raw=json.loads(proc.stdout);metrics(raw,url,mode)
                print(json.dumps(dict(block=block,label=label,mode=mode,http=requested[:],raw=raw)),file=out,flush=True)
        finally:
            server.shutdown();thread.join()
    meta=dict(host=host,url=url,run=os.environ["GITHUB_RUN_ID"],revision=os.environ["GITHUB_SHA"],
              image=os.environ["ImageVersion"],binaries=HASHES,source=digest(Path(__file__).read_bytes()))
    (OUT/"meta.json").write_text(json.dumps(meta))


def interval(values,critical):
    center=mean(values);half=critical*stdev(values)/sqrt(len(values))
    return dict(ms=center,low_ms=center-half,high_ms=center+half,workers=values)


def review(folders):
    all_samples={}
    ids=set()
    for folder in folders:
        j=json.loads((folder/"meta.json").read_bytes());host=j["host"]
        require(host in range(HOSTS) and host not in all_samples and j["binaries"]==HASHES,"Worker identity")
        ids.add((j["run"],j["revision"],j["source"]))
        require(j["source"]==digest(Path(__file__).read_bytes()),"Recorder revision")
        pinned=pages((folder/"original.html").read_bytes())
        require((folder/"probe.html").read_bytes()==pinned["probe"],"Only two warm-up clock reads")
        rows=[json.loads(x) for x in (folder/"rows.jsonl").read_bytes().splitlines()]
        require([(r["block"],r["label"],r["mode"]) for r in rows]==list(schedule(host)),"Missing or reordered visit")
        samples={}
        for row in rows:
            mode=row["mode"]
            require(row["http"]==[PAGES[mode][1]],"Different response")
            samples[row["block"],row["label"],mode]=metrics(row["raw"],j["url"],mode)
        all_samples[host]=samples
    require(len(ids)==1 and set(all_samples)==set(range(HOSTS)),"Incomplete study")
    def host_means(fn):
        return [mean(fn(all_samples[h],i) for i in range(BLOCKS)) for h in range(HOSTS)]
    results={};gates={}
    for k in ("8","m","e"):
        for metric in ("load","first","last8"):
            change=host_means(lambda x,i:x[i,k,"probe"][metric]-x[i,k,"original"][metric])
            gates[k+"/"+metric]=interval(change,T90)
    for ref in ("8","m"):
        for mode in ("original","probe"):
            for metric in all_samples[0][0,"e",mode]:
                values=host_means(lambda x,i:x[i,"e",mode][metric]-x[i,ref,mode][metric])
                results["e-"+ref+"/"+mode+"/"+metric]=interval(values,T95)
        for metric in ("load","first","last8"):
            changes=host_means(lambda x,i:(x[i,"e","probe"][metric]-x[i,ref,"probe"][metric])-
                                           (x[i,"e","original"][metric]-x[i,ref,"original"][metric]))
            gates["e-"+ref+"/"+metric]=interval(changes,T90)
    for gate in gates.values():
        gate["inside_margin"]=gate["low_ms"]>-MARGIN_MS and gate["high_ms"]<MARGIN_MS
    return dict(run=next(iter(ids))[0],hosts=HOSTS,visits=HOSTS*BLOCKS*len(TREATMENTS),margin_ms=MARGIN_MS,
                equivalence=all(g["inside_margin"] for g in gates.values()),gates=gates,effects=results)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--host",type=int,choices=range(HOSTS))
    action.add_argument("--review",type=Path,nargs=HOSTS)
    args=parser.parse_args()
    if args.review:print(json.dumps(review(args.review),indent=2))
    else:record(args.host)
