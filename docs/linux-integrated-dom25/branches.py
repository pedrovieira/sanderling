"""Read the V frame-pointer trace. Place beside docs/linux-integrated-callers25/trees47.py."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import csv
import sys

import trees47 as t


def analyze(path, output):
    t.require(sha256(path.read_bytes()).hexdigest() ==
              "b61ee281f98aa9779625798f7b0e62b5d8160793ce01bc8000b22ea81db58329", "Unexpected gap47 recording")
    node = "<script::dom::node::node::Node>::"
    targets = [node+k for k in ("insert_nodes", "add_child", "complete_remove_subtree", "replace_all")]
    targets.extend(["<script::dom::servoparser::ServoParser>::append_simple_html",
                    "<script::dom::element::element::Element>::parse_fragment",
                    "<script::dom::element::element::Element>::style"])
    targets.extend(["mozjs::engine::function::call_native_"+k for k in ("getter","setter","method")])
    data, hits = Counter(), Counter()
    with ZipFile(path) as z:
        t.checked(z)
        for _, _, stack, weight, _ in t.samples(z):
            trace = []
            for frame in stack:
                if t.family(frame) in ("unresolved", "JIT range"):
                    break
                trace.append(frame[1])
            for target in targets:
                if target in trace:
                    i = len(trace)-1-trace[::-1].index(target)
                    child = trace[i-1] if i else "[self]"
                    hits[target,child] += 1
                    data[target,child] += weight
    with output.open("x",newline="",encoding="utf8") as f:
        writer = csv.writer(f,lineterminator="\n")
        writer.writerow(["root","immediate_child","hits","weighted_action_pct"])
        for key, pct in sorted(data.items(), key=lambda x:(x[0][0], -x[1])):
            writer.writerow([*key, hits[key], pct])


if __name__=="__main__":
    analyze(Path(sys.argv[1]), Path(sys.argv[2]))
