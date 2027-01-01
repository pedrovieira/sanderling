"""Count real opaque-fill entries during the 1,160 official phases. This run is unscored."""
from bisect import bisect_right
from collections import Counter
import csv
import gzip
from hashlib import sha256
import json
import lzma
import os
from pathlib import Path
import re
import sys
import time
import zlib

from bench_speedometer import require
from profile_actions_final27 import run, save
from profile_business27 import LOSS, mappings, package
from review_gap47 import times


SOURCE = "3a82ce950a94cdf9b9bb8db55353c8165662d85f"
NAMES = ("paint_opaque_tile","try_fill","render_impl","composite_simple")


def setup(root):
    binary = Path("engines/g/sanderling")
    symbols = Path("symbols/g")
    meta = json.loads((symbols/"identity.json").read_bytes())
    pins = (sha256(binary.read_bytes()).hexdigest(),meta["text"]["sha256"],
            sha256((symbols/"nm.txt.xz").read_bytes()).hexdigest())
    app = package(root/"g","g", {"g":SOURCE},{"g":pins})
    require(" " not in str(app),"Unexpected executable path")
    elf = json.loads((root/"g/elf.json").read_bytes())
    section = meta["text"]
    found = {}
    with lzma.open(symbols/"nm.txt.xz","rt",errors="replace") as f:
        for line in f:
            parts = line.split()
            if len(parts)!=4 or parts[2] not in ("T","t"):
                continue
            name=parts[3]
            for target in NAMES:
                if "webrender" in name and name.endswith(str(len(target))+target):
                    vma=int(parts[0],16)
                    require(target not in found and section["vma"]<=vma<section["vma"]+section["size"],
                            "Missing or ambiguous symbol for "+target)
                    found[target] = {"symbol":name,"vma":vma,"offset":elf["file_offset"]+vma-section["vma"]}
    require(set(found)==set(NAMES),"Incomplete symbol list "+str(sorted(found)))
    save(root/"probes.json",found)
    return app,found


COLORS = {"white":(255,255,255), "red":(255,0,0), "black":(0,0,0)}


def patch_page(name):
    return (f"<!doctype html><meta charset=utf-8><title>{name}</title>"
            f"<style>html,body{{margin:0;height:100%;overflow:hidden;background:{name}}}</style>").encode()


def known_patches(browser, profile):
    # Opens ordinary full-window color pages only after all official actions end.
    from bench_targeted import rgb_frame
    from preview27_parity import serve
    folder=profile.parent/"patches"
    folder.mkdir()
    spans=[]
    for name,color in COLORS.items():
        content=patch_page(name)
        (folder/(name+".html")).write_bytes(content)
        with serve(content) as url:
            start=time.monotonic_ns()
            browser.call("open",url=url)
            stop=time.monotonic()+10
            while time.monotonic()<stop:
                browser.call("screenshot")
                pixels=rgb_frame(1280,900)
                if pixels==bytes(color)*(1280*900):
                    break
                time.sleep(.1)
            else:
                raise ValueError("Full-window patch never appeared "+name)
            (folder/(name+".rgb.zlib")).write_bytes(zlib.compress(pixels))
            spans.append([name,start,time.monotonic_ns()])
    save(folder/"spans.json",spans)


def record(root):
    require(os.getenv("RUNNER_ENVIRONMENT")=="github-hosted","Hosted only")
    app,sites = setup(root)
    # Attach to the live process that owns WebRender. The executable can have
    # a different ASLR load address in each of the browser's child processes.
    def breakpoints(groups,tree):
        renderers={pid for pid,_,name in tree if name.startswith("WRRenderBackend")}
        require(len(renderers)==1 and renderers <= set(groups),"Renderer process")
        pid=renderers.pop()
        executable=[r for r in mappings(pid) if r[-1]==str(app)]
        addresses={}
        for name in NAMES:
            offset=sites[name]["offset"]
            hit,=[start+offset-base for start,end,base,*_ in executable if base<=offset<base+end-start]
            addresses[name]=hit
        save(root/"breakpoints.json",dict(pid=pid,maps=executable,addresses=addresses))
        events=",".join(f"mem:0x{addresses[n]:x}:x" for n in NAMES)
        return [pid],["-e",events,"-c","1"]
    run(app,breakpoints,after_actions=known_patches)


def review(root):
    inputs = lambda name:(root/name).read_bytes()
    elf=json.loads(inputs("g/elf.json"))
    sites=json.loads(inputs("probes.json"))
    require(set(sites)==set(NAMES) and elf["identity"]["revision"]==SOURCE and
            sha256(inputs("g/nm.txt.xz")).hexdigest()==elf["nm_sha256"],"Source and symbols")
    entries = {}
    with lzma.open(root/"g/nm.txt.xz","rt",errors="replace") as f:
        for line in f:
            parts=line.split()
            if len(parts)==4 and parts[2] in ("t","T") and any(parts[3]==s["symbol"] for s in sites.values()):
                entries[parts[3]]=int(parts[0],16)
    for site in sites.values():
        require(entries[site["symbol"]]==site["vma"] and
                site["offset"]==elf["file_offset"]+site["vma"]-elf["identity"]["text"]["vma"],"ELF mapping")
    rec=json.loads(inputs("recorder.json"))
    installed=json.loads(inputs("breakpoints.json"))
    names_by_address={}
    for name in NAMES:
        offset=sites[name]["offset"]
        pc,=[start+offset-base for start,end,base,_,_,path in installed["maps"]
             if path==elf["exe"] and base<=offset<base+end-start]
        require(pc==installed["addresses"][name],"Process address")
        names_by_address[pc]=name
    events=",".join(f"mem:0x{installed['addresses'][n]:x}:x" for n in NAMES)
    require(rec["groups"]==[installed["pid"]] and rec["args"][3:]==["record","--clockid","mono","-e",events,
            "-c","1","-p",str(installed["pid"]),"-o","-"],"Recorder scope")
    require(not any(LOSS.search(inputs(f).decode(errors="replace")) for f in ("record.log","convert.log")),"Dropped probes")
    windows,_,meta=times(inputs)
    spans = json.loads(inputs("patches/spans.json"))
    require([r[0] for r in spans]==list(COLORS) and
            all(windows[-1][1]<lo<hi for _,lo,hi in spans) and
            all(a[2]<=b[1] for a,b in zip(spans,spans[1:])), "Separate diagnostic patch times")
    for name,color in COLORS.items():
        require(inputs("patches/"+name+".html")==patch_page(name) and
                zlib.decompress(inputs("patches/"+name+".rgb.zlib"))==bytes(color)*(1280*900), "Patch pixels "+name)
    patch_counts = Counter()
    begin=[w[0] for w in windows]
    observed, total, phase_hits = Counter(), Counter(), set()
    pattern=re.compile(r"\b(\d+)\.(\d{9}):\s+(.+):\s+(?:0x)?([0-9a-fA-F]+)\s+\((.+)\)\s*$")
    with gzip.open(root/"entries.gz","rt",errors="replace") as f:
        for line in f:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            match=pattern.search(line)
            require(match,"Invalid event "+line[:120])
            seconds,nanos,event,raw_address,object_name = match.groups()
            pc=int(raw_address,16)
            require(object_name==elf["exe"] and f"{pc:x}" in event.lower(),"Breakpoint sample identity")
            name=names_by_address[pc]
            total[name]+=1
            stamp=int(seconds)*10**9+int(nanos)
            for patch,lo,hi in spans:
                if lo<=stamp<hi:
                    patch_counts[patch,name]+=1
            i=bisect_right(begin,stamp)-1
            if i<0 or stamp>=windows[i][1]:
                continue
            _,_,suite,iteration,action,phase=windows[i]
            observed[suite,phase,name]+=1
            if name=="paint_opaque_tile":
                phase_hits.add((suite,iteration,action,phase))
    require(total["render_impl"]>0 and total["composite_simple"]>0 and meta["marks"]==1160,"Positive controls or official marks")
    with (root/"coverage.csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.writer(f);writer.writerow(["suite","phase",*NAMES])
        for suite in sorted({w[2] for w in windows}):
            for phase in ("sync","async"):
                writer.writerow([suite,phase,*[observed[suite,phase,k] for k in NAMES]])
    meta.update(totals={k:total[k] for k in NAMES}, in_window={k:sum(c for (_,_,n),c in observed.items() if n==k) for k in NAMES},
                phases_with_solid_fills=len(phase_hits),suites_with_solid_fills=len({r[0] for r in phase_hits}))
    meta["patch_counts"]={p:{n:patch_counts[p,n] for n in NAMES} for p in COLORS}
    save(root/"coverage.json",meta)
    print(meta,flush=True)


if __name__=="__main__":
    if sys.argv[1:]==["record"]:
        record(Path("results"))
    elif len(sys.argv)==3 and sys.argv[1]=="review":
        review(Path(sys.argv[2]))
    else:
        raise SystemExit("record | review DIR")
