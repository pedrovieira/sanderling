"""Replay differential JIT pipeline results on instrumented full Speedometer visits."""
from collections import Counter
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import statistics as stats
import sys

from review_combined_calls import session

LINE=re.compile(rb"J8FLOW28,([0-9]+),([0-9]+),([0-9]+),([0-9]+),([0-9]+),([0-9]+),([0-9]+),([0-9a-f]{64}),([0-9a-f]{64})(?![0-9a-z,])")
def review(folder):
    proof=json.loads((folder/"inputs.json").read_bytes())
    root=folder/"session"
    raw={"round-0-O/"+p.name:p.read_bytes() for p in root.iterdir() if p.is_file()}
    assert proof["source"]=="77222558c03f1af5c152067eb68b6b647d8337bc"
    session(raw,0,0,0,"O",json.loads(raw["round-0-O/score.json"]),proof["binary"],{})
    seen={}
    for path in folder.rglob("*.log"):
        b=path.read_bytes()
        if b"panicked at" in b or b"O28 emitted bytes differed" in b: raise ValueError(path)
        for match in LINE.findall(b):
            pid,job,blocks,flags,base,cand,sz=map(int,match[:7])
            row=(blocks,flags,base,cand,sz,match[7].decode(),match[8].decode())
            if seen.setdefault((pid,job),row)!=row or job%8 or not 0<=flags<16 or min(blocks,base,cand)<1:raise ValueError(match)
    if len(seen)<48 or len({r[5] for r in seen.values()})<12:raise ValueError("Few compiler inputs")
    if any(r[4]==0 for r in seen.values()):raise ValueError("Missing machine output on a sampled job")
    byflags=Counter([r[1] for r in seen.values()])
    outcomes={k:sum(n for v,n in byflags.items() if v & k) for k in (1,2,4,8)}
    rows=[[pid,job,*row] for (pid,job),row in sorted(seen.items())]
    with (folder/"passes.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(("pid","job","input_blocks","changed","original_ns","candidate_ns","size","ir_sha256","code_sha256"));w.writerows(rows)
    result={"host":proof["host"],"run":proof["run"],"source":proof["source"],"binary":proof["binary"],"samples":len(rows),"inputs":len({r[5] for r in seen.values()}),"invalidations":outcomes}
    for mode in ("all","original-first","candidate-first","original-clone","candidate-clone"):
        eligible=[r for (pid,job),r in seen.items() if mode=="all" or
                  mode==("candidate-first" if (job//8)&1 else "original-first") or
                  mode==("candidate-clone" if (job//8)&2 else "original-clone")]
        b=sum(r[2] for r in eligible);c=sum(r[3] for r in eligible)
        result[mode]=[len(eligible),b,c,100*(c/b-1),stats.median(r[3]/r[2] for r in eligible)]
    (folder/"stats.json").write_text(json.dumps(result,indent=2)+"\n")
    print(result)
    return result
def aggregate(root):
    results=[review(root/f"host-{i}") for i in range(3)]
    proofs=[json.loads((root/f"host-{i}"/"inputs.json").read_bytes()) for i in range(3)]
    jobs=json.loads((root/"jobs.json").read_bytes())["jobs"]
    live={j["name"]:j for j in jobs if j["name"].startswith("record (") and j["conclusion"]=="success"}
    assert len(live)==3 and len({j["runner_id"] for j in live.values()})==3
    for i,m in enumerate(proofs):
        j=live[f"record ({i})"];assert m["host"]==i and j["run_id"]==m["run"] and j["head_sha"]==m["workflow"]
    assert len({(x["source"],x["binary"],x["run"]) for x in results})==1
    invalidations={k:sum(x["invalidations"][k] for x in results) for k in (1,2,4,8)}
    effects={}
    for mode in ("all","original-first","candidate-first","original-clone","candidate-clone"):
        v=[math.log(x[mode][2]/x[mode][1]) for x in results]
        mean=stats.mean(v);spread=4.30265273*stats.stdev(v)/math.sqrt(3)
        effects[mode]=[100*math.expm1(t) for t in (mean,mean-spread,mean+spread)]
    summary={"jobs":sum(x["samples"] for x in results),"per_host":results,"invalidations":invalidations,"effects":effects}
    (root/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(effects)
if __name__=="__main__":
    (review if sys.argv[1]=="review" else aggregate)(Path(sys.argv[2]))
