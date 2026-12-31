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
    rows=[]
    seen=set()
    binaries={}
    for folder in folders:
        data=json.loads((folder/"visits.json").read_bytes())
        host=data["host"]
        assert host not in seen and host in range(4)
        seen.add(host)
        for label,digest in data["hashes"].items():
            assert binaries.setdefault(label,digest)==digest
        expected={(label,lap,page,mode) for label in "WYMC" for lap in (0,1) for page in ("pricing","reports")
                  for mode in (["ordinary"]+(["batch24","batch96","clock24","clock96"] if page=="reports" else [])
                               +(["chromeCPU"] if label=="C" else []))}
        visits=data["visits"]
        assert len(visits)==len(expected) and {(r["label"],r["lap"],r["page"],r["mode"]) for r in visits}==expected
        for r in visits:
            assert r["host"]==host and r["ms"]>0 and r["count"]=={"pricing":96,"reports":32}[r["page"]]
            if r["mode"]=="chromeCPU":
                profile=json.loads(gzip.decompress((folder/(r["key"]+".json.gz")).read_bytes()))
                r["groups"],r["leaves"]=groups(profile,r["page"])
                assert sum(r["groups"].values())==r["samples"]
            if r["mode"].startswith("clock"):
                assert r["readMs"]>0 and r["addMs"]>0
            rows.append(r)
    assert seen==set(range(4))
    summary={"binaries":binaries,"elapsed_and_stage_effects":{},"chrome_samples":{},"ms_per_repetition":{}}
    for page in ("reports","pricing"):
        values={(r["host"],r["lap"],r["label"],r["mode"]):r for r in rows if r["page"]==page}
        for mode in (["ordinary","batch24","batch96","clock24","clock96"] if page=="reports" else ["ordinary"]):
            for metric in (["ms","readMs","addMs"] if mode.startswith("clock") else ["ms"]):
                for lhs,rhs in (("M","Y"),("M","W"),("Y","W"),("W","C"),("Y","C"),("M","C")):
                    effects=[mean(log(values[h,lap,lhs,mode][metric]/values[h,lap,rhs,mode][metric]) for lap in range(2)) for h in range(4)]
                    mid=mean(effects); half=3.182446305*stdev(effects)/2
                    summary["elapsed_and_stage_effects"][f"{page}/{mode}/{metric}/{lhs}/{rhs}"]=[100*expm1(v) for v in (mid,mid-half,mid+half)]
                for label in "WYMC":
                    selected=[r for r in values.values() if r["label"]==label and r["mode"]==mode]
                    summary["ms_per_repetition"][f"{page}/{mode}/{metric}/{label}"]=mean(r[metric]/r["count"] for r in selected)
        chrome=[r for r in values.values() if r["mode"]=="chromeCPU"]
        sums=Counter()
        leaves=Counter()
        for r in chrome:
            sums.update(r["groups"]); leaves.update(r["leaves"])
        assert len(chrome)==8
        summary["chrome_samples"][page]={"samples":sum(sums.values()),"ancestry":dict(sums),"top_names":leaves.most_common(12)}
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main([Path(v) for v in sys.argv[1:]])
