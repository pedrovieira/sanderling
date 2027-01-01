"""Count wildcard collection construction in the ordinary Preview 28 candidate. Unscored."""
from bisect import bisect_right
from collections import Counter
import csv,gzip,json,lzma,os,re,sys,time
from hashlib import sha256
from pathlib import Path

from bench_speedometer import require
from profile_actions_final27 import run,save
from profile_business27 import LOSS,mappings,package
from review_gap47 import times


SOURCE="67ad0e175d1535b8c07a44f2273804f6aa9e5176"
PINS=("4e0d4be7b7b8ef57eab7dd8c609befb89d42ec291da3dddde909cbf15d01b6e7",
      "0988fc36360cb26afa660b437e2eb2eb0b5b1360a717a679c8d516a54fc4f972",
      "f9bf0bf434bffc74f5f6bdf605e524ee2a143a59f4f4f11a46d31eaaca6d3a87")
NAMES=("all_descendants","by_qualified_name")
QUERIES={"tags":'root.getElementsByTagName("*")',"namespaces":'root.getElementsByTagNameNS("*","*")',
         "named":'root.getElementsByTagName("span")'}
EVENT=re.compile(r"\b(\d+)\.(\d{9}):\s+(.+):\s+(?:0x)?([0-9a-fA-F]+)\s+\((.+)\)\s*$")


def sites(folder):
    elf=json.loads((folder/"elf.json").read_bytes())
    identity=elf["identity"]
    symbols=(folder/"nm.txt.xz").read_bytes()
    require(identity["revision"]==SOURCE and (identity["executable_sha256"],identity["text"]["sha256"],sha256(symbols).hexdigest())==PINS,"Binary identity")
    section=identity["text"]
    rows=[line.split(maxsplit=3) for line in lzma.decompress(symbols).decode().splitlines()]
    result={}
    for name in NAMES:
        matches=[(int(row[0],16),row[3]) for row in rows if len(row)==4 and row[2] in ("T","t") and
                 "html14htmlcollection" in row[3] and row[3].endswith(str(len(name))+name)]
        require(len(matches)==1,"Missing or ambiguous routine "+name)
        vma,symbol=matches[0]
        require(section["vma"]<=vma<section["vma"]+section["size"],"Text range")
        result[name]=dict(name=symbol,vma=vma,offset=elf["file_offset"]+vma-section["vma"])
    return elf,result


def controls(browser,profile):
    spans=[]
    for name,operation in QUERIES.items():
        source=('(()=>{const root=document.createElement("section");const child=document.createElement("span");'
                'root.appendChild(child);const result='+operation+';return [result.length,result[0]===child]})()')
        start=time.monotonic_ns()
        answer=browser.evaluate(source)
        spans.append(dict(name=name,source=source,start=start,end=time.monotonic_ns(),answer=answer))
        require(answer==[1,True],"Known collection "+name)
    save(profile.parent/"controls.json",spans)


def addresses(mapping,functions):
    found={}
    for name,r in functions.items():
        off=r["offset"]
        pc,=[lo+off-base for lo,hi,base,*_ in mapping if base<=off<base+hi-lo]
        found[name]=pc
    return found


def record(root):
    require(os.getenv("RUNNER_ENVIRONMENT")=="github-hosted","Hosted only")
    app=package(root/"h","h",{"h":SOURCE},{"h":PINS})
    _,functions=sites(root/"h")
    save(root/"probes.json",functions)
    def attach(groups,tree):
        owners={pid for pid,_,name in tree if name.startswith("Script#")}
        require(len(owners)==1 and owners<=set(groups),"Single measured script process")
        pid=owners.pop()
        mapping=[row for row in mappings(pid) if row[-1]==str(app)]
        pcs=addresses(mapping,functions)
        save(root/"attachment.json",dict(pid=pid,mappings=mapping,addresses=pcs))
        selection=",".join(f"mem:0x{pcs[k]:x}:x" for k in NAMES)
        return [pid],["-e",selection,"-c","1"]
    run(app,attach,after_actions=controls)


def review(root):
    read=lambda path:(root/path).read_bytes()
    elf,functions=sites(root/"h")
    require(functions==json.loads(read("probes.json")),"Symbol identity")
    hook=json.loads(read("attachment.json"))
    require(all(r[-1]==elf["exe"] for r in hook["mappings"]),"Executable mapping")
    pcs=addresses(hook["mappings"],functions)
    require(pcs==hook["addresses"] and len(set(pcs.values()))==2,"Runtime entry addresses")
    rec=json.loads(read("recorder.json"))
    owner=hook["pid"]
    expected=",".join(f"mem:0x{pcs[k]:x}:x" for k in NAMES)
    require({pid for pid,_,n in rec["initial_threads"] if n.startswith("Script#")}=={owner} and
            rec["groups"]==[owner] and rec["args"][3:]==["record","--clockid","mono","-e",expected,"-c","1","-p",str(owner),"-o","-"],"Recorder owner and arguments")
    require(not any(LOSS.search(read(f).decode(errors="replace")) for f in ("record.log","convert.log")),"Lost events")
    windows,_,clock=times(read)
    begin=[w[0] for w in windows]
    spans=json.loads(read("controls.json"))
    require([s["name"] for s in spans]==list(QUERIES) and
            all(s["answer"]==[1,True] and QUERIES[s["name"]] in s["source"] and windows[-1][1]<s["start"]<s["end"] for s in spans) and
            all(a["end"]<=b["start"] for a,b in zip(spans,spans[1:])),"Independent control spans")
    pc_names={v:k for k,v in pcs.items()}
    count=Counter();after=Counter();totals=Counter()
    with gzip.open(root/"entries.gz","rt",errors="strict") as f:
        for line in f:
            if not line.strip() or line.lstrip().startswith("#"):continue
            hit=EVENT.search(line)
            require(hit,"Unparsed sample "+line[:100])
            seconds,nanos,event,address,obj=hit.groups()
            pc=int(address,16)
            require(obj==elf["exe"] and f"{pc:x}" in event.lower(),"Wrong executable or event")
            name=pc_names[pc]
            totals[name]+=1
            stamp=int(seconds)*10**9+int(nanos)
            i=bisect_right(begin,stamp)-1
            if i>=0 and stamp<windows[i][1]:
                _,_,suite,iteration,action,phase=windows[i]
                count[suite,iteration,action,phase,name]+=1
            for span in spans:
                if span["start"]<=stamp<span["end"]:after[span["name"],name]+=1
    require(clock["marks"]==1160 and after["tags","all_descendants"]>=1 and after["namespaces","all_descendants"]>=1 and
            after["named","all_descendants"]==0 and after["named","by_qualified_name"]>=1,"Positive and negative collection controls")
    with (root/"coverage.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f)
        w.writerow(["suite","iteration","action","phase",*NAMES])
        for _,_,suite,it,action,phase in windows:
            w.writerow([suite,it,action,phase,*[count[suite,it,action,phase,k] for k in NAMES]])
    clock.update(total=dict(totals),in_window={n:sum(v for (*_,k),v in count.items() if k==n) for n in NAMES},
                 controls={s:{k:after[s,k] for k in NAMES} for s in QUERIES})
    save(root/"coverage.json",clock);print(clock,flush=True)


if __name__=="__main__":
    if sys.argv[1:]==["record"]:record(Path("results"))
    elif len(sys.argv)==3 and sys.argv[1]=="review":review(Path(sys.argv[2]))
    else:raise SystemExit("record | review DIR")
