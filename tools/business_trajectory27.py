"""Measure cold-to-warm business calculations and the original controls in fresh browsers."""
import argparse
from hashlib import file_digest
from http.server import HTTPServer
import json
from math import expm1, log, sqrt
import os
from pathlib import Path
from statistics import mean, stdev
import threading

from bench_engine import run, workload
from bench_jit import Page


OUT=Path("trajectory")
HASHES={"R":"2d64689924ac3515ffa772636fa3f5c1041e682397dc2bf839565459b049cf79",
        "W":"3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6",
        "Y":"89445ba024e19e334d598265b0f10dfae26e6a68c0885f7120d101c12c0517dd",
        "M":"1e5f66a2672a4d20c78640e2f82dce31c45e7439089ba93a4fcd71f0980c482d"}


def fixture(page,mode):
    html,names,answers=workload(page)
    if mode=="original":
        return html,names,answers
    opening=b"const timings=[];for(let probe=0;probe<32;probe++){"
    close=b"}document.title=JSON.stringify(timings);</script>"
    if page=="reports":
        before=b"const t=performance.now();"
        after=b"document.title=JSON.stringify([[performance.now()-t,value]]);</script>"
        assert html.count(before)==html.count(after)==1
        html=html.replace(before,opening+before).replace(after,b"""
const ms=performance.now()-t;
timings.push([ms,+(value.length===4 && value[0]===6000 && value[1]===1000 && value[2]===2000 && value[3]===600)]);
"""+close)
    else:
        before,sep,_=html.partition(b"const start=performance.now();")
        assert sep
        html=before+opening+b"""
const t=performance.now();
const result=pricing();
const ms=performance.now()-t;
timings.push([ms,+(result===1771685)]);
"""+close
    return html,[f"call{i}" for i in range(1,33)],[1]*32


def plan(host):
    labels="RWYM"
    cells=[("reports","original"),("reports","series"),("pricing","original"),("pricing","series")]
    for block in range(8):
        offset=(block+host)%4
        order=[labels[(offset+i)%4] for i in (0,1,3,2)]
        rotation=cells[offset:]+cells[:offset]
        if block>=4:
            rotation=rotation[::-1]
            order=order[::-1]
        for i,(page,mode) in enumerate(rotation):
            for label in (order if i%2==0 else order[::-1]):
                yield block,page,mode,label


def collect(host):
    assert os.environ["RUNNER_ENVIRONMENT"]=="github-hosted" and host in range(4)
    OUT.mkdir()
    apps={}
    for label,sha in HASHES.items():
        p=Path("engines",label,"sanderling").resolve()
        with p.open("rb") as file:
            assert file_digest(file,"sha256").hexdigest()==sha
        apps[label]=p
    with HTTPServer(("127.0.0.1",0),Page) as server, (OUT/"rows.jsonl").open("w") as raw:
        server.pages={}
        fixture_data={}
        for page in ("pricing","reports"):
            for mode in ("original","series"):
                source,names,answers=fixture(page,mode)
                path="/"+page+"-"+mode
                server.pages[path]=source
                fixture_data[page,mode]=names,answers
                (OUT/(path[1:]+".html")).write_bytes(source)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            for block,page,mode,label in plan(host):
                names,answers=fixture_data[page,mode]
                url=f"http://127.0.0.1:{server.server_port}/{page}-{mode}"
                row=run(apps[label],url,{},False,names)
                assert row["results"]==answers and all(ms>0 for ms in row["ms"].values())
                print(json.dumps(dict(block=block,page=page,mode=mode,label=label,**row)),file=raw,flush=True)
        finally:
            server.shutdown()
    (OUT/"inputs.json").write_text(json.dumps(dict(host=host,hashes=HASHES)))


def interval(values):
    mid=mean(values)
    half=3.182446305*stdev(values)/sqrt(4)
    return [100*expm1(x) for x in (mid,mid-half,mid+half)]


def summarize(folders):
    values={}
    seen=set()
    for folder in folders:
        meta=json.loads((folder/"inputs.json").read_bytes())
        host=meta["host"]
        assert host not in seen and host in range(4) and meta["hashes"]==HASHES
        seen.add(host)
        rows=[json.loads(s) for s in (folder/"rows.jsonl").read_text().splitlines()]
        assert [(r["block"],r["page"],r["mode"],r["label"]) for r in rows]==list(plan(host))
        for row in rows:
            p,m,label,block=(row[k] for k in ("page","mode","label","block"))
            html,names,answers=fixture(p,m)
            assert (folder/(p+"-"+m+".html")).read_bytes()==html and row["results"]==answers
            assert set(row["ms"])==set(names) and all(v>0 for v in row["ms"].values())
            if m=="original":
                phases={"first":row["ms"]["metrics" if p=="reports" else "calls"],"load":row["load_ms"]}
                if p=="pricing": phases["14-21"]=row["ms"]["repeated"]/8
            else:
                times=[row["ms"][k] for k in names]
                phases={"first":times[0],"2-4":mean(times[1:4]),"5-8":mean(times[4:8]),
                        "9-16":mean(times[8:16]),"17-32":mean(times[16:]),"14-21":mean(times[13:21])}
            for phase,ms in phases.items():
                values[p,m,phase,host,block,label]=ms
    assert seen==set(range(4))
    result={"means_ms":{},"paired_effects":{},"series_vs_original":{}}
    for p,m,t in sorted({k[:3] for k in values}):
        rows={(h,b,l):v for (page,mode,key,h,b,l),v in values.items() if (page,mode,key)==(p,m,t)}
        for l in HASHES:
            result["means_ms"][f"{p}/{m}/{t}/{l}"]=mean(rows[h,b,l] for h in range(4) for b in range(8))
            if m=="original" and t!="load":
                result["series_vs_original"][f"{p}/{t}/{l}"]=interval([mean(log(values[p,"series",t,h,b,l]/rows[h,b,l]) for b in range(8)) for h in range(4)])
        for lhs,rhs in (("M","Y"),("M","W"),("Y","R"),("Y","W"),("W","R")):
            result["paired_effects"][f"{p}/{m}/{t}/{lhs}/{rhs}"]=interval([mean(log(rows[h,b,lhs]/rows[h,b,rhs]) for b in range(8)) for h in range(4)])
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--host",type=int,choices=range(4))
    group.add_argument("--review",type=Path,nargs=4)
    args=parser.parse_args()
    if args.review: summarize(args.review)
    else: collect(args.host)
