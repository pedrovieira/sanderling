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


STUDIES = {
    "g": ("3a82ce950a94cdf9b9bb8db55353c8165662d85f",
          ("paint_opaque_tile","try_fill","render_impl","composite_simple")),
    "v": ("f4cd6dc0838d5d260c91eb99b5bff4ff0251e701",
          ("use_spanning_backdrop","post_update","render_impl","composite_simple")),
    "u": ("cf89c8355a967bb72090486e4d94cb6f8a4d8fcb",
          ("clear_alpha_tile","draw_alpha_batch_container","render_impl","composite_simple")),
}


def setup(root, label):
    source,names=STUDIES[label]
    binary = Path("engines",label,"sanderling")
    symbols = Path("symbols",label)
    meta = json.loads((symbols/"identity.json").read_bytes())
    pins = (sha256(binary.read_bytes()).hexdigest(),meta["text"]["sha256"],
            sha256((symbols/"nm.txt.xz").read_bytes()).hexdigest())
    app = package(root/label,label, {label:source},{label:pins})
    require(" " not in str(app),"Unexpected executable path")
    elf = json.loads((root/label/"elf.json").read_bytes())
    section = meta["text"]
    found = {}
    with lzma.open(symbols/"nm.txt.xz","rt",errors="replace") as f:
        for line in f:
            parts = line.split()
            if len(parts)!=4 or parts[2] not in ("T","t"):
                continue
            name=parts[3]
            for target in names:
                if target=="post_update" and "TileCacheInstance" not in name:
                    continue
                if "webrender" in name and name.endswith(str(len(target))+target):
                    vma=int(parts[0],16)
                    require(target not in found and section["vma"]<=vma<section["vma"]+section["size"],
                            "Missing or ambiguous symbol for "+target)
                    found[target] = {"symbol":name,"vma":vma,"offset":elf["file_offset"]+vma-section["vma"]}
    require(set(found)==set(names),"Incomplete symbol list "+str(sorted(found)))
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


def record(root, label="g"):
    source,names = STUDIES[label]
    require(os.getenv("RUNNER_ENVIRONMENT")=="github-hosted","Hosted only")
    app,sites = setup(root,label)
    # Attach to the live process that owns WebRender. The executable can have
    # a different ASLR load address in each of the browser's child processes.
    def breakpoints(groups,tree):
        renderers={pid for pid,_,name in tree if name.startswith("WRRenderBackend")}
        require(len(renderers)==1 and renderers <= set(groups),"Renderer process")
        pid=renderers.pop()
        executable=[r for r in mappings(pid) if r[-1]==str(app)]
        addresses={}
        for name in names:
            offset=sites[name]["offset"]
            hit,=[start+offset-base for start,end,base,*_ in executable if base<=offset<base+end-start]
            addresses[name]=hit
        save(root/"breakpoints.json",dict(pid=pid,maps=executable,addresses=addresses))
        events=",".join(f"mem:0x{addresses[n]:x}:x" for n in names)
        return [pid],["-e",events,"-c","1"]
    def extra_pages(browser,profile):
        known_patches(browser,profile)
        if label=="v":
            from review_retained_backdrop28 import capture_page
            capture_page(browser,root,label)
        if label=="u":
            from review_tile_depth28 import capture_page
            capture_page(browser,root,label)
    run(app,breakpoints,after_actions=extra_pages)


def review(root, label="g"):
    source,names = STUDIES[label]
    inputs = lambda name:(root/name).read_bytes()
    elf=json.loads(inputs(label+"/elf.json"))
    sites=json.loads(inputs("probes.json"))
    require(set(sites)==set(names) and elf["identity"]["revision"]==source and
            sha256(inputs(label+"/nm.txt.xz")).hexdigest()==elf["nm_sha256"],"Source and symbols")
    entries = {}
    with lzma.open(root/label/"nm.txt.xz","rt",errors="replace") as f:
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
    for name in names:
        offset=sites[name]["offset"]
        pc,=[start+offset-base for start,end,base,_,_,path in installed["maps"]
             if path==elf["exe"] and base<=offset<base+end-start]
        require(pc==installed["addresses"][name],"Process address")
        names_by_address[pc]=name
    events=",".join(f"mem:0x{installed['addresses'][n]:x}:x" for n in names)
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
    retained = []
    if label in ("u","v"):
        if label=="v":
            from review_retained_backdrop28 import MARKERS, verify
            prefix="retained"
        else:
            from review_tile_depth28 import MARKERS, verify
            prefix="depth"
        files={p.relative_to(root).as_posix():p.read_bytes() for p in (root/prefix).rglob("*") if p.is_file()}
        meta[prefix+"_frames"]=verify(files,[label])
        retained=json.loads(files[f"{prefix}/{label}/spans.json"])
        require([row[0] for row in retained]==list(range(len(MARKERS))) and
                all(spans[-1][2]<lo<hi for _,lo,hi in retained) and
                all(a[2]<=b[1] for a,b in zip(retained,retained[1:])),"Post-benchmark scene span order")
    retained_counts=Counter()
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
            for stage,lo,hi in retained:
                if lo<=stamp<hi:
                    retained_counts[stage,name]+=1
            i=bisect_right(begin,stamp)-1
            if i<0 or stamp>=windows[i][1]:
                continue
            _,_,suite,iteration,action,phase=windows[i]
            observed[suite,phase,name]+=1
            if name==names[0]:
                phase_hits.add((suite,iteration,action,phase))
    require(total["render_impl"]>0 and total["composite_simple"]>0 and meta["marks"]==1160,"Positive controls or official marks")
    if label=="v":
        require(total["post_update"]>0,"Tile-cache backend positive control")
    if label=="u":
        require(total["draw_alpha_batch_container"]>0,"Alpha batch positive control")
    with (root/"coverage.csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.writer(f);writer.writerow(["suite","phase",*names])
        for suite in sorted({w[2] for w in windows}):
            for phase in ("sync","async"):
                writer.writerow([suite,phase,*[observed[suite,phase,k] for k in names]])
    meta.update(totals={k:total[k] for k in names}, in_window={k:sum(c for (_,_,n),c in observed.items() if n==k) for k in names},
                phases_with_solid_fills=len(phase_hits),suites_with_solid_fills=len({r[0] for r in phase_hits}))
    meta["patch_counts"]={p:{n:patch_counts[p,n] for n in names} for p in COLORS}
    if retained:
        meta[prefix+"_entries"]={stage:{n:retained_counts[stage,n] for n in names} for stage,_,_ in retained}
    if label=="u":
        meta["phases_with_unused_depth_omitted"]=meta.pop("phases_with_solid_fills")
        meta["suites_with_unused_depth_omitted"]=meta.pop("suites_with_solid_fills")
    save(root/"coverage.json",meta)
    print(meta,flush=True)


if __name__=="__main__":
    if sys.argv[1:2]==["record"] and len(sys.argv) in (2,3):
        record(Path("results"),sys.argv[2] if len(sys.argv)==3 else "g")
    elif sys.argv[1:2]==["review"] and len(sys.argv) in (3,4):
        review(Path(sys.argv[2]),sys.argv[3] if len(sys.argv)==4 else "g")
    else:
        raise SystemExit("record [study] | review DIR [study]")
