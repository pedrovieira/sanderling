"""Replay all 18 official sessions from the Preview 28, 27 and Chrome peer study."""
import csv
from hashlib import sha256
import json
from math import log
from pathlib import Path
import re
from statistics import geometric_mean, mean, median
from zipfile import ZipFile

from preview28_release import PUBLISHED28, PREVIEW28_INPUTS, verify_metadata
from review_linux_reference import VIEWPORT, REVISION, check, chrome_window, iteration, read_json, require, screen_size


ROOT=Path(__file__).resolve().parent
SRC=ROOT/"receipts"
OUT=ROOT/"report"
RUN=53082844698
HARNESS="391ff0488b186f63a6fbd73a04ae1ae95fb91a15"
ORDERS={"first":[["28","27","Chrome"],["27","Chrome","28"],["Chrome","28","27"]],
        "second":[["Chrome","27","28"],["28","Chrome","27"],["27","28","Chrome"]]}
OLD={"tag":"v0.1.0-preview.27","revision":"60d2606b1d9f82caa37f3301f97b9e381631c309",
     "asset":"sanderling-0.1.0-preview.27-linux-x64.tar.xz","asset_id":979937676,
     "archive_sha256":"f848af188b83b623ba66137fbc5e109a4f416e19c715bda5b4b19c9f55a293c5",
     "sha256":"06110d72f568674b10eead230aaa4b8e2bbd86a08eb3ceed2af0a52246205a3f",
     "checksums_sha256":"6a383d04e7d6c086aac8a2c5d993a62e88742394079aa5c7149597d0f6fac666"}


def write(name,rows):
    with (OUT/name).open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts",nargs="?",type=Path,default=ROOT/"receipts")
    parser.add_argument("output",nargs="?",type=Path,default=ROOT/"report")
    args=parser.parse_args()
    global SRC, OUT
    SRC, OUT=args.receipts,args.output
    OUT.mkdir(parents=True,exist_ok=True)
    artifacts=json.loads((SRC/"artifacts.json").read_bytes())
    jobs={j["name"]:j for j in json.loads((SRC/"jobs.json").read_bytes())["jobs"]}
    require(len(artifacts)==len(jobs)==len({j["runner_id"] for j in jobs.values()})==2,"Two independent GitHub workers")
    scores, actions, sessions, seen, hashes = {}, {}, [], set(), set()
    for block,order in ORDERS.items():
        metadata,=[a for a in artifacts if a["name"]=="shipped28-chrome-"+block]
        path=SRC/(metadata["name"]+".zip")
        require(path.stat().st_size==metadata["size_in_bytes"] and "sha256:"+sha256(path.read_bytes()).hexdigest()==metadata["digest"],"GitHub ZIP digest")
        measured=jobs["compare ("+block+")"]
        require(measured["run_id"]==RUN and measured["head_sha"]==HARNESS and measured["conclusion"]=="success","Measurement job")
        with ZipFile(path) as z:
            require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),"Archive integrity")
            j=read_json(z,"job.json")
            require(j["orders"]==order and j["block"]==block and j["run"]==str(RUN) and j["harness"]==HARNESS and
                    j["speedometer"]==REVISION and j["releases"]=={"27":OLD,"28":PUBLISHED28},"Study identity")
            verify_metadata(read_json(z,"8-github-release.json"))
            for label,code,pin in (("27","C",OLD),("28","8",PUBLISHED28)):
                manifest=z.read(code+"-SHA256SUMS.txt")
                require(sha256(manifest).hexdigest()==pin["checksums_sha256"] and
                        [pin["archive_sha256"],pin["asset"]] in [r.split() for r in manifest.decode().splitlines()] and
                        read_json(z,code+"-release.json")==dict(source=pin,resources=PREVIEW28_INPUTS["resources"]) and
                        j["hashes"][label]==pin["sha256"],"Published runtime "+label)
            versions={s:re.search(r"\b\d+(?:\.\d+){3}\b",j["versions"][s])[0] for s in ("Chrome","driver")}
            require(versions["Chrome"].split(".")[0]==versions["driver"].split(".")[0] and
                    all(re.fullmatch("[0-9a-f]{64}",v) for v in j["hashes"].values()),"Version identity")
            hashes.add(tuple(sorted(j["hashes"].items())))
            cpu=re.search(r"^Model name:\s*(.+)$",z.read("cpu.txt").decode(),re.M)[1].strip()
            planned=[f"round-{n}-{label}" for n,labs in enumerate(order,1) for label in labs]
            require([v["folder"] for v in j["sessions"]]==planned and {k.split("/")[0] for k in z.namelist() if k.startswith("round-")}==set(planned),"Missing or extra session")
            for n,labs in enumerate(order,1):
                for label in labs:
                    folder=f"round-{n}-{label}/"
                    info=read_json(z,folder+"score.json")
                    raw=read_json(z,folder+"raw.json")
                    chrome=label=="Chrome"
                    require(info["viewport"]==VIEWPORT and info["revision"]==REVISION and len(raw)==10,"Official input")
                    if chrome:
                        require(info["version"]==versions["Chrome"] and info["app_window"] is False and info["reference"]=="chrome","Chrome")
                        chrome_window(z,folder)
                    else:
                        require(info["sha256"]==j["hashes"][label] and info["executable"]=="sanderling" and
                                b"panicked at" not in z.read(folder+"browser.log") and b"network error:" not in z.read(folder+"browser.log"),"Browser")
                    require(screen_size(z.read(folder+("screen.png" if chrome else "screen.jpg")),chrome)==(1280,900),"Screen")
                    iterations,times=zip(*(iteration(r,seen) for r in raw))
                    score=mean(iterations)
                    check(info["score"],score,"Official score")
                    require(abs(float(info["display"])-score)<.055,"Display")
                    scores[block,n,label]=score
                    actions[block,n,label]={k:tuple(mean(t[k][i] for t in times) for i in range(3)) for k in times[0]}
                    sessions.append(dict(worker=measured["runner_id"],block=block,triple=n,order="/".join(labs),
                                         browser=label,score=score,cpu=cpu,chrome=versions["Chrome"],image=j["image"]))
    require(len(seen)==180 and len(scores)==18 and len(hashes)==1,"Completeness or executable drift")
    all_keys=next(iter(actions.values()))
    pairs=[(b,n) for b in ORDERS for n in (1,2,3)]
    rows=[]
    for name,action in all_keys:
        key=(name,action)
        row=dict(suite=name,action=action or "")
        for index,phase in enumerate(("sync","async","total")):
            series={label:[actions[b,n,label][key][index] for b,n in pairs] for label in ("28","27","Chrome")}
            for label in series:row[label+"_"+phase+"_ms"]=median(series[label])
            for base in ("27","Chrome"):
                row["28_minus_"+base+"_"+phase+"_ms"]=median(x-y for x,y in zip(series["28"],series[base]))
                if phase=="total":
                    row["28_over_"+base+"_ratio"]=geometric_mean(x/y for x,y in zip(series["28"],series[base]))
        rows.append(row)
    write("sessions.csv",sessions)
    write("suites.csv",sorted((r for r in rows if not r["action"]),key=lambda r:r["28_minus_Chrome_total_ms"],reverse=True))
    write("actions.csv",sorted((r for r in rows if r["action"]),key=lambda r:r["28_minus_Chrome_total_ms"],reverse=True))
    medians={l:median(scores[b,n,l] for b,n in pairs) for l in ("28","27","Chrome")}
    result=dict(run=RUN,sessions=len(scores),actions=580*len(scores),medians=medians,effects={})
    for base in ("27","Chrome"):
        by_worker={b:geometric_mean(scores[b,n,"28"]/scores[b,n,base] for n in (1,2,3)) for b in ORDERS}
        result["effects"]["28/"+base]=dict(pct=100*(geometric_mean(by_worker.values())-1),
                                          workers={b:100*(v-1) for b,v in by_worker.items()})
    (OUT/"summary.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(result)


if __name__=="__main__":
    main()
