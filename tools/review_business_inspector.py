"""Summarize CDP profiles from each renderer with its own call tree and sampling clock."""
from collections import Counter
import gzip
import json
from math import log, expm1, sqrt
from pathlib import Path
import re
from statistics import mean, stdev
import sys
from urllib.parse import urlsplit


def groups(profile, page):
    nodes = {node["id"]: node for node in profile["nodes"]}
    assert len(nodes) == len(profile["nodes"])
    parent = {}
    for idx, node in nodes.items():
        for child in node.get("children", []):
            assert child in nodes and child not in parent
            parent[child]=idx
    hits = Counter()
    leaves = Counter()
    samples=profile["samples"]
    assert len(samples) == len(profile["timeDeltas"]) > 0
    for idx in samples:
        seen=set()
        group=None
        innermost=nodes[idx]["callFrame"]["functionName"] or "(anonymous)"
        while idx is not None:
            assert idx not in seen
            seen.add(idx)
            frame=nodes[idx]["callFrame"]
            name=frame["functionName"]
            if group is None and urlsplit(frame["url"]).path == "/"+page+".js":
                if page=="reports" and name in ("read","add","emptyDay"):
                    group=name
                elif page=="pricing" and (m:=re.fullmatch(r"(check|adjust|quote|run)\d+",name)):
                    group=m[1]
                elif name in ("reportsWork","pricingWork","runProbe"):
                    group="outer workload"
            idx=parent.get(idx)
        hits[group or "other"]+=1
        leaves[innermost]+=1
    assert sum(hits.values())==len(samples)
    return hits,leaves


def main(folders):
    all_rows=[]
    columns={}
    seen=set()
    for folder in folders:
        data=json.loads((folder/"visits.json").read_bytes())
        host=data["host"]
        assert host not in seen and host in (0,1,2)
        seen.add(host)
        for label,digest in data["hashes"].items():
            assert columns.setdefault(label,digest)==digest
        rows=data["visits"]
        assert {(r["label"],r["page"],r["sampled"],r["lap"]) for r in rows} == {
            (k,p,s,b) for k in "YMC" for p in ("pricing","reports") for s in (False,True) for b in (0,1)}
        assert len(rows)==24
        for row in rows:
            assert row["host"]==host and row["ms"]>0 and row["count"]=={"pricing":96,"reports":32}[row["page"]]
            if row["sampled"]:
                profile=json.loads(gzip.decompress((folder/(row["key"]+".json.gz")).read_bytes()))
                groups_,leaves=groups(profile,row["page"])
                assert sum(groups_.values())==row["samples"]
                row["groups"]=groups_
                row["leaves"]=leaves
            else:
                assert row["samples"]==0
            all_rows.append(row)
    assert seen=={0,1,2}
    summary={"browser_sha256":columns,"elapsed_effects":{},"reported_samples":{}}
    for page in ("reports","pricing"):
        lookup={(r["host"],r["lap"],r["label"],r["sampled"]):r["ms"] for r in all_rows if r["page"]==page}
        for lhs,rhs in (("M","Y"),("Y","C"),("M","C")):
            for sampled in (True,False):
                effects=[mean(log(lookup[h,lap,lhs,sampled]/lookup[h,lap,rhs,sampled]) for lap in (0,1)) for h in range(3)]
                mid=mean(effects)
                half=4.30265273*stdev(effects)/sqrt(3)
                summary["elapsed_effects"][f"{page}/{lhs}/{rhs}/sampled={sampled}"]=[100*expm1(v) for v in (mid,mid-half,mid+half)]
        for label in "YMC":
            records=[r for r in all_rows if r["page"]==page and r["label"]==label and r["sampled"]]
            assert len(records)==6
            group=Counter()
            leaves=Counter()
            for r in records:
                group.update(r["groups"])
                leaves.update(r["leaves"])
            summary["reported_samples"][page+"/"+label]={"total":sum(group.values()),"ancestry":dict(group),
                "top_leaf_names":leaves.most_common(15),"profile_counts":[r["samples"] for r in records]}
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main([Path(v) for v in sys.argv[1:]])
