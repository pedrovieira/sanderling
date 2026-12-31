"""Offline evidence from a checks ZIP that stopped at its first cross-version difference."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile
import zlib


def changes(a,b,path=""):
    if a==b:
        return []
    if type(a)==type(b)==list and len(a)==len(b):
        return [v for i,(left,right) in enumerate(zip(a,b)) for v in changes(left,right,f"{path}/{i}")]
    if type(a)==type(b)==dict and set(a)==set(b):
        return [v for k in a for v in changes(a[k],b[k],f"{path}/{k}")]
    return [[path,a,b]]


def pixels(a,b):
    assert len(a)==len(b)==1280*900*3
    colors, spans = Counter(), []
    for y in range(900):
        row = (slice(3840*y,3840*(y+1)))
        left,right=a[row],b[row]
        if left==right:
            continue
        start=None
        for x in range(1280):
            p,q=left[x*3:x*3+3],right[x*3:x*3+3]
            if p!=q:
                colors[p.hex()+"/"+q.hex()]+=1
                if start is None:
                    start=x
            elif start is not None:
                spans.append([y,start,x-1])
                start=None
        if start is not None:
            spans.append([y,start,1279])
    if not spans:
        return dict(count=0)
    bbox=[min(x[1] for x in spans),spans[0][0],max(x[2] for x in spans),spans[-1][0]]
    return dict(count=colors.total(),bounds=bbox,top=colors.most_common(8),y_x0_x1=spans)


def main(path):
    z=ZipFile(path)
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
    builds=json.loads(z.read("builds.json"))
    labels=list(builds["hashes"])
    report=dict(archive=sha256(path.read_bytes()).hexdigest(),builds=builds,comparisons={})
    for before,after in [("R",k) for k in labels if k!="R"]+([("Y","M")] if "M" in labels else []):
        group = {}
        for f in z.namelist():
            if not f.startswith(("targeted/"+before+"/","servo-parity/"+before+"/","mixed/"+before+"/",before+"-")):
                continue
            if not f.endswith((".json",".zlib",".jpg")):
                continue
            g = after+f[1:] if f.startswith(before+"-") else f.replace("/"+before+"/","/"+after+"/")
            if g not in z.namelist():
                continue
            a,b=z.read(f),z.read(g)
            row=dict(same=a==b,sha256=[sha256(x).hexdigest() for x in (a,b)])
            if a!=b:
                if f.endswith(".json"):
                    row["changes"]=changes(json.loads(a),json.loads(b))
                if f.endswith(".rgb.zlib"):
                    row["difference"]=pixels(zlib.decompress(a),zlib.decompress(b))
            group[f]=row
            if not row["same"]:
                print(before,after,f,str(row)[:610])
        report["comparisons"][before+"-"+after]=group
        print(before,after,len(group),"available",sum(r["same"] for r in group.values()),"identical")
    for i in range(3):
        name=f"targeted/R/{i}.json"
        if name in z.namelist():
            data=json.loads(z.read(name))
            print("stage",i,[(r[0],r[1],r[7]) for r in data["rows"] if r[0] in ("scroll","sticky","item")])
    path.with_suffix(".diff.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
