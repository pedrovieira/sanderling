"""Describe verified counter CSVs, retaining four independent host estimates."""
import csv
from collections import defaultdict
import json
import math
from pathlib import Path
import statistics as s
import sys

src,dest=map(Path,sys.argv[1:])
dest.mkdir(parents=True,exist_ok=True)
hosts=range(4)
labels=("W","E")
phases={"1":(1,1),"2-4":(2,4),"5-16":(5,16),"17-32":(17,32),"14-21":(14,21)}
fields=("frames","short_interpreted","inplace_interpreted","generic_interpreted","frame_with_machine_handler","interpreter_transfer","machine_chain","first_request","replacement_request","installed","ms")
rows=[]
for r in csv.DictReader((src/"calls.csv").open()):
    r.update({k:int(v) for k,v in r.items() if k not in ("label","ms")})
    r["ms"]=float(r["ms"])
    r["frames"]=sum(r[k+"_interpreted"] for k in ("short","inplace","generic"))
    r["frame_with_machine_handler"]=sum(r[k+"_machine"] for k in ("short","inplace","generic"))
    rows.append(r)
def out(name,header,rows):
    with (dest/name).open("w",newline="") as f:
        w=csv.writer(f);w.writerow(header);w.writerows(rows)
summary=[]
byhost=[]
for window,(lo,hi) in phases.items():
    for metric in fields:
        means={(h,l):s.mean(r[metric] for r in rows if r["host"]==h and r["label"]==l and lo<=r["call"]<=hi) for h in hosts for l in labels}
        delta=[means[h,"E"]-means[h,"W"] for h in hosts]
        mean=s.mean(delta);half=3.182446305*s.stdev(delta)/2
        summary.append((window,metric,*[s.mean(means[h,l] for h in hosts) for l in labels],mean,mean-half,mean+half))
        byhost.extend((window,metric,h,means[h,"W"],means[h,"E"]) for h in hosts)
out("counts.csv",["window","metric","W_mean_per_call","E_mean_per_call","E_minus_W","low","high"],summary)
out("host-counts.csv",["window","metric","host","W_mean_per_call","E_mean_per_call"],byhost)
events=list(csv.DictReader((src/"events.csv").open()))
evt=[]
for l in labels:
    for kind in ("8","9","10"):
        visit=defaultdict(list)
        for e in events:
            if e["label"]==l and e["kind"]==kind:visit[int(e["host"]),int(e["block"])].append(int(e["microseconds"]))
        for rank in (1,16,32,64,128):
            t=[v[rank-1]/1000 for v in visit.values() if len(v)>=rank]
            if t:evt.append((l,kind,rank,len(t),s.median(t),min(t),max(t)))
out("event-milestones.csv",["label","kind","rank","visits_reaching_rank","median_ms_since_marker_zero","min","max"],evt)
timings={}
for h in hosts:
    for line in (src/f"host-{h}"/"visits.jsonl").read_bytes().splitlines():
        visit=json.loads(line)
        if visit["mode"]!="original":
            timings[h,visit["block"],visit["label"],visit["mode"]]=[ms for ms,_ in json.loads(visit["measurement"]["title"])]
singles=[]
for i in range(32):
    for mode in ("series","marked","observer"):
        means=[s.mean(math.log(timings[h,b,"E",mode][i]/timings[h,b,"W",mode][i]) for b in range(8)) for h in hosts]
        mid=s.mean(means)
        half=3.182446305*s.stdev(means)/2
        singles.append((i+1,mode,*[s.mean(timings[h,b,l,mode][i] for h in hosts for b in range(8)) for l in labels],
                        *[100*math.expm1(n) for n in (mid,mid-half,mid+half)]))
out("individual-calls.csv",["call","mode","W_mean_ms","E_mean_ms","paired_pct","low","high"],singles)
