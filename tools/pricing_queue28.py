"""Replay queue decisions at each of the exact 1+12+8 pricing invocations."""
from ast import literal_eval
import csv
from hashlib import sha256
from http.server import HTTPServer
import json
import os
from pathlib import Path
import re
import shutil
from statistics import mean
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from bench_engine import workload
from bench_jit import Page
from measure_pricing_warmup28 import metrics, PAGES, require
from navigation_controls import RESOURCES

SOURCE = "8e1277d578c6b3582c175caa596ddd91563a54b8"
PACKAGES = {
    "clean": (53090606826, "f3e97f0e202df35ea1e4fdeba9dc9fd40423979b", "linux-compile-queue-final28"),
    "probe": (53091310546, "83202903ba19912753dff10b964edbecb36e0589", "linux-queue-counters28"),
}
OUT = Path("results")
FIELDS = ["sync_allowed","queue_allowed","queue_full","queue_lock_unavailable","early_requested","first_requested","again_requested","installed"]
MODES = [("clean","original"),("probe","marked"),("probe","original"),("clean","marked")]
BLOCKS = 16

def schedule():
    for block in range(BLOCKS):
        for pos in (0, 1, 3, 2):
            yield block, *MODES[(pos+block) % 4]

def fixtures():
    original,names,answers = workload("pricing")
    require((len(original),sha256(original).hexdigest()) == PAGES["original"],"Original fixture")
    require(names == ["calls","repeated"] and answers == [1771685,35433700],"Pricing answers")
    changes = {
        "const first=pricing();": "Date.now(741428,0); const first=pricing(); Date.now(741428,1);",
        "for(let i=0;i<12;i++) digest+=pricing();": "for(let i=0;i<12;i++) { Date.now(741428,2+i*2); digest+=pricing(); Date.now(741428,3+i*2); }",
        "for(let i=0;i<8;i++) digest+=pricing();": "for(let i=0;i<8;i++) { Date.now(741428,26+i*2); digest+=pricing(); Date.now(741428,27+i*2); }",
    }
    marked = original
    for before,after in changes.items():
        require(marked.count(before.encode()) == 1,"Marker placement")
        marked = marked.replace(before.encode(),after.encode())
    return {"original": original,"marked": marked}

def counters(data):
    matches = re.findall(rb"queue28-marks (\[.*\])",data)
    require(len(matches)==1,"Exactly one completed observer")
    samples = literal_eval(matches[0].decode())
    require([i for i,c in samples]==list(range(42)),"Call boundaries")
    require(all(len(c)==len(FIELDS) and all(type(v) is int and v>=0 for v in c) for _,c in samples),"Counter schema")
    require(all(all(a<=b for a,b in zip(x,y,strict=True)) for (_,x),(_,y) in zip(samples,samples[1:])),"Monotonic totals")
    calls = [[b-a for a,b in zip(x,y,strict=True)] for (_,x),(_,y) in zip(samples[::2],samples[1::2],strict=True)]
    require(all(v[4]<=v[0]+v[1] and v[4]<=v[5]+v[6] for v in calls),"Early admission consistency")
    return calls

def download():
    from hashlib import file_digest
    from tempfile import TemporaryFile
    from time import monotonic
    from zipfile import ZipFile
    from wait_release_build import get,wait
    OUT.mkdir()
    proof={}
    for label,(run,head,name) in PACKAGES.items():
        wait({"run":run,"artifact":name},"artifact",monotonic()+4200)
        receipt=get(f"runs/{run}")
        require(receipt["id"]==run and receipt["head_sha"]==head and receipt["head_branch"]=="bench/speedometer-windows",label+" run")
        archives = [a for a in get(f"runs/{run}/artifacts?per_page=100")["artifacts"] if a["name"]==name and not a["expired"]]
        require(len(archives)==1,label+" package")
        archive=archives[0]
        target=Path("engines")/label
        target.mkdir(parents=True)
        manifest="builds.sha256" if label=="clean" else "manifest.sha256"
        with TemporaryFile() as tmp:
            subprocess.run(["gh","api",f"repos/sanderlingbrowser/sanderling/actions/artifacts/{archive['id']}/zip"],stdout=tmp,check=True)
            require(tmp.tell()==archive["size_in_bytes"],"Archive size")
            tmp.seek(0);require("sha256:"+file_digest(tmp,"sha256").hexdigest()==archive["digest"],"Archive digest")
            tmp.seek(0)
            with ZipFile(tmp) as z:
                for member in ["sanderling",manifest,"revision.txt","rust.txt"] + (["overlay.diff","queue_probe28.rs"] if label=="probe" else []):
                    with z.open(member) as source,(target/member).open("wb") as dest:
                        shutil.copyfileobj(source,dest)
        subprocess.run(["sha256sum","-c",manifest],cwd=target,check=True)
        require((target/"revision.txt").read_text().strip()==SOURCE and "09a4ad6b65feb4e363c5625faf96a1e53db026b5" in (target/"rust.txt").read_text(),"Pinned engine")
        if label=="probe":
            require((target/"queue_probe28.rs").read_bytes()==Path("tools/queue_probe28.rs").read_bytes(),"Observer source")
            shutil.copyfile(target/"overlay.diff",OUT/"overlay.diff")
        for rel,want in RESOURCES.items():
            source=Path("stock")/("packaging/extensions.txt" if rel=="extensions/README.txt" else rel)
            require(sha256(source.read_bytes()).hexdigest()==want,"Resource "+rel)
            (target/rel).parent.mkdir(exist_ok=True)
            shutil.copyfile(source,target/rel)
        (target/"sanderling").chmod(0o755)
        binary=sha256((target/"sanderling").read_bytes()).hexdigest()
        proof[label]=dict(run=run,head=head,name=name,id=archive["id"],archive_digest=archive["digest"],manifest=(target/manifest).read_text(),binary=binary)
    require(proof["clean"]["binary"]!=proof["probe"]["binary"],"Different executables")
    (OUT/"packages.json").write_text(json.dumps(proof))
    (OUT/"cpu.txt").write_bytes(subprocess.check_output(["lscpu"]))

def record():
    require(os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted","Hosted only")
    bodies=fixtures()
    for name,body in bodies.items():(OUT/(name+".html")).write_bytes(body)
    visits=[]
    class Served(Page):
        def do_GET(self):
            if self.path=="/pricing":visits.append(sha256(self.server.pages[self.path]).hexdigest())
            super().do_GET()
    env=dict(os.environ)
    for k in ("J8_TRACE_JIT","J8_ADAPTIVE_JIT","SANDERLING_PROCESSES","SANDERLING_SLOW_STEPS"):env.pop(k,None)
    with HTTPServer(("127.0.0.1",0),Served) as server,(OUT/"visits.jsonl").open("x") as rows:
        url=f"http://127.0.0.1:{server.server_port}/pricing"
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            for block,label,mode in schedule():
                body=bodies[mode]
                server.pages={"/pricing":body};visits.clear()
                with TemporaryDirectory() as tmp:
                    log=Path(tmp)/"child.log"
                    app=(Path("engines")/label/"sanderling").resolve()
                    proc=subprocess.run([str(app),"--measure",url],env=dict(env,SANDERLING_PAGE_ERRORS=str(log)),capture_output=True,timeout=90)
                    streams=[proc.stderr,log.read_bytes() if log.exists() else b""]
                    require(visits==[sha256(body).hexdigest()],"HTTP request")
                    if proc.returncode or any(b"panicked at" in s for s in streams):
                        (OUT/"failed.log").write_bytes(proc.stdout+b"\n".join(streams))
                        raise ValueError("Browser failure")
                    raw=json.loads(proc.stdout)
                    metrics(raw,url,"original")
                    observed=[s for s in streams if b"queue28-marks" in s]
                    if (label,mode)==("probe","marked"):
                        (OUT/f"observer-{block}.log").write_bytes(observed[0] if observed else b"\n".join(streams))
                        require(observed and all(counters(s)==counters(observed[0]) for s in observed),"Counter stream")
                    else:
                        require(not observed,"Unexpected observer")
                    print(json.dumps(dict(block=block,label=label,mode=mode,raw=raw,http=visits[:])),file=rows,flush=True)
        finally:
            server.shutdown();thread.join()
    (OUT/"meta.json").write_text(json.dumps(dict(url=url,run=os.environ["GITHUB_RUN_ID"],workflow=os.environ["GITHUB_SHA"],
       source=SOURCE,runner=os.environ["RUNNER_NAME"],image=os.environ.get("ImageVersion"),collector=sha256(Path(__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest())))

def review(folder):
    bodies=fixtures()
    for name,data in bodies.items():require((folder/(name+".html")).read_bytes()==data,"Page bytes")
    meta=json.loads((folder/"meta.json").read_bytes())
    require(meta["source"]==SOURCE and meta["collector"]==sha256(Path(__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest(),"Collector/source")
    proof=json.loads((folder/"packages.json").read_bytes())
    for label,spec in PACKAGES.items():
        p=proof[label]
        require((p["run"],p["head"],p["name"])==spec and p["binary"]+"  sanderling" in p["manifest"].splitlines(),"Pinned package")
    rows=[json.loads(l) for l in (folder/"visits.jsonl").read_bytes().splitlines()]
    require([(r["block"],r["label"],r["mode"]) for r in rows]==list(schedule()),"Balanced schedule")
    times={}
    all_calls=[]
    for r in rows:
        b,label,mode=(r[k] for k in ("block","label","mode"))
        require(r["http"]==[sha256(bodies[mode]).hexdigest()],"Receipt response hash")
        times[b,label,mode]=metrics(r["raw"],meta["url"],"original")
        if (label,mode)==("probe","marked"):
            all_calls.extend([b,i,*v] for i,v in enumerate(counters((folder/f"observer-{b}.log").read_bytes()),1))
    with (folder/"calls.csv").open("w",newline="") as out:
        w=csv.writer(out);w.writerow(["block","call",*FIELDS]);w.writerows(all_calls)
    groups={}
    for window,lo,hi in [("first",1,1),("warm12",2,13),("final8",14,21)]:
        subset=[r for r in all_calls if lo<=r[1]<=hi]
        groups[window]={k:sum(r[n+2] for r in subset) for n,k in enumerate(FIELDS)}
    sensitivity={}
    for metric in ["load","first","last8"]:
        for a,ma,b,mb in [("clean","marked","clean","original"),("probe","original","clean","original"),("probe","marked","clean","marked")]:
            sensitivity[f"{a}-{ma} minus {b}-{mb} {metric}"]=mean(times[i,a,ma][metric]-times[i,b,mb][metric] for i in range(BLOCKS))
    result=dict(run=meta["run"],workflow=meta["workflow"],visits=len(rows),observed_calls=len(all_calls),counts=groups,sensitivity_ms=sensitivity)
    (folder/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    if sys.argv[1]=="record":record()
    elif sys.argv[1]=="fetch":download()
    elif sys.argv[1]=="review":review(Path(sys.argv[2]))
    else:raise SystemExit("unknown action")
