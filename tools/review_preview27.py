"""Verify exact release groups and cross-version differences from a checks ZIP."""
from hashlib import sha256
from pathlib import Path
import sys
import zlib

from review_combined_calls import check, parse, read_zip
from preview27_cohorts import REVISIONS, cases_digest, exact_references


def verify(checked):
    builds = parse(checked["builds.json"])
    hashes = builds["hashes"]
    labels = "".join(hashes)
    pairs = exact_references(labels)
    check(builds["spec"]["preview27_parity"] is True and
          all(builds["spec"]["builds"][k]["revision"] == REVISIONS[k] for k in labels[1:]), "Wrong release cohorts")
    refs = parse(checked["references27.json"])
    check(refs["release"]=={"25":"R","27":"Y"} and refs["exact_pairs"]==pairs and
          refs["executables"]=={k:hashes[k] for k in "RY"} and len(set(hashes.values()))==len(labels),
          "Reference identity")
    check(sha256(checked["cases.json"]).hexdigest()==cases_digest(labels)
          and sha256(checked["targeted/fixture.html"]).hexdigest()=="d6e6b541463ac6a110a79b311ad137b58e4e24df91ee8f90012cba91a72135f3"
          and parse(checked["targeted/builds.json"])==hashes, "Fixture identity")
    names = ["servo-parity/{}/state.json", "servo-parity/{}/frame.rgb.zlib", "{}-answers.json",
             "{}-geometry.json", "{}-fragment.json", "{}-fragment.jpg", "{}-stacking-mutations.json"]
    names += [f"targeted/{{}}/{i}.{ext}" for i in range(3) for ext in ("json","jpg","rgb.zlib")]
    names += [f"mixed/{{}}/{i}.{ext}" for i in range(3) for ext in ("json","jpg")]
    records, digests = {}, {}
    for k in labels:
        rows = records[k] = {name:checked[name.format(k)] for name in names}
        check(all(rows.values()), "Empty record "+k)
        digests[k] = {name:sha256(data).hexdigest() for name,data in rows.items()}
        outcomes = parse(rows["{}-answers.json"])
        check(outcomes["answers"]==parse(checked["cases.json"]) and outcomes["loads"]==[
            "line_clamp lines ready", "root_container container ready", *[f"tiers ok {i}" for i in range(6)]],
            "JS results "+k)
        check(len(parse(rows["{}-geometry.json"])["rows"])==59 and
              len(parse(rows["{}-stacking-mutations.json"])["rows"])==18, "Geometry cases "+k)
        for i, count in enumerate((104,160,244)):
            stage = parse(rows[f"targeted/{{}}/{i}.json"])
            check(stage["stage"]==i and stage["open"]==(i==1) and len(stage["singles"])==16 and
                  len(parse(rows[f"mixed/{{}}/{i}.json"]))==count, "Incomplete stage "+k)
        for name, data in rows.items():
            if name.endswith(".jpg"):
                check(data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"), "Incomplete JPEG")
            if name.endswith(".rgb.zlib"):
                check(len(zlib.decompress(data))==1280*900*3, "Incomplete frame")
    report = parse(checked["parity27.json"])
    check(report["reference_files"]==refs["frozen"]=={k:digests[k] for k in "RY"}
          and not report["failures"], "Unfrozen reference or failed gate")
    for trial, base in [("Y","R"), *pairs.items()]:
        pair = base+"-"+trial
        row = report["pairs"][pair]
        changed = [k for k in names if records[base][k]!=records[trial][k]]
        check(row==parse(checked[f"comparison-{pair}.json"]) and row["reference"]==base and row["trial"]==trial
              and row["hashes"]==digests[trial] and row["required"]==(trial!="Y")
              and row["changed"]==changed and (trial=="Y" or not changed), "Wrong pair "+pair)
        for name in names:
            info = row["comparisons"][name]
            check(info["exact"]==(name not in changed), "Wrong comparison "+name)
            if name.endswith(".json"):
                continue
            if name not in changed:
                check(info["pixels"]==0 and info["bounds"] is None, "Unequal picture "+name)
                continue
            spans = parse(zlib.decompress(checked[info["inclusive_y_x0_x1"]]))
            check(sum(x1-x0+1 for y,x0,x1 in spans)==info["pixels"] and spans==sorted(spans), "Bad map")
            if name.endswith(".rgb.zlib"):
                a, b = (zlib.decompress(records[k][name]) for k in (base,trial))
                check(all(0<=y<900 and 0<=x0<=x1<1280 for y,x0,x1 in spans), "Outside frame")
                changed_pixels = {i for i in range(1280*900) if a[3*i:3*i+3]!=b[3*i:3*i+3]}
                check(changed_pixels=={y*1280+x for y,x0,x1 in spans for x in range(x0,x1+1)}, "RGB map")
    return dict(exact_pairs=pairs, files_per_build=len(names), descriptive_Y_vs_R=report["pairs"]["R-Y"]["changed"])


if __name__ == "__main__":
    print(verify(read_zip(Path(sys.argv[1]))))
