"""Independently compare the shipped renderer baselines from their checked raw archive."""
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from review_preview27 import verify


ROOT=Path(__file__).resolve().parent
SRC=ROOT/"receipts"
OUT=ROOT/"report"
RUN=53082844738
HARNESS="391ff0488b186f63a6fbd73a04ae1ae95fb91a15"


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts",nargs="?",type=Path,default=ROOT/"receipts")
    parser.add_argument("output",nargs="?",type=Path,default=ROOT/"report")
    args=parser.parse_args()
    global SRC, OUT
    SRC, OUT=args.receipts,args.output
    OUT.mkdir(parents=True,exist_ok=True)
    [entry]=json.loads((SRC/"artifacts.json").read_bytes())
    [job]=json.loads((SRC/"jobs.json").read_bytes())["jobs"]
    assert job["run_id"]==RUN and job["head_sha"]==HARNESS and job["name"]=="capture" and job["conclusion"]=="success"
    assert entry["name"]=="shipped28-renderer-parity"
    file=SRC/(entry["name"]+".zip")
    assert file.stat().st_size==entry["size_in_bytes"] and "sha256:"+sha256(file.read_bytes()).hexdigest()==entry["digest"]
    with ZipFile(file) as z:
        assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
        data={k:z.read(k) for k in z.namelist() if not k.endswith("/")}
    result=verify(data)
    assert result==json.loads(data["verified.json"])
    pair=json.loads(data["comparison-C-8.json"])
    changes={}
    for key in pair["changed"]:
        d=pair["comparisons"][key]
        changes[key]={k:d[k] for k in ("pixels","bounds","max_channel_delta","sizes") if k in d}
        if key.endswith(".json"):
            before=json.loads(data[key.format("C")])
            after=json.loads(data[key.format("8")])
            if isinstance(before,dict) and isinstance(after,dict):
                changes[key]["different_fields"]=[k for k in sorted(set(before)|set(after)) if before.get(k)!=after.get(k)]
            elif isinstance(before,list) and isinstance(after,list):
                changes[key]["lengths"]=[len(before),len(after)]
                changes[key]["different_rows"]=sum(i!=j for i,j in zip(before,after))+abs(len(before)-len(after))
    summary=dict(run=RUN,behavior_files=result["files_per_build"],changed=changes,cross=result["cross_version"],
                 hashes=json.loads(data["builds.json"])["hashes"],archive_sha256=entry["digest"])
    (OUT/"summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
