"""Unscored Linux script CPU profiles. Offline replay: python3 profile_business27.py review DATA"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from contextlib import ExitStack
import csv
import gzip
import hashlib
from http.server import HTTPServer
import json
import lzma
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import time

SOURCES = {"Z": "106361c387ee038aa06339f42010da6879d7ff9a",
           "A": "dd8edb8c20e4f30c2d035167d7db294645b5600c"}
BUILDS = {"Z": (53029597810,"dc9b9b3f31938d8fa9765c9c1ee71103492db505","linux-upstream-final27"),
          "A": (53029885504,"575c40e6238f3f632e5b4747198429c8a36507ea","linux-pr9-final27")}
# Independent identities from the original symbol receipts (executable, .text, nm.txt.xz).
PINS = {
    "Z": ("74cb9cd45d327d1bc4073bbc2060239e2449a7147beacb209df47590015401e8",
          "02da08a3325b6d21fe2dd74bcdce2c842edad87e9ad36b25cd3c6c4f348a4d59",
          "8bc3621f86f341a83e994b597caa2bcb652d42b2ed39a9588d97f291ed7b534f"),
    "A": ("26eb84a2d1b7eb1ea7d12e3d3d76176778c673cb75336847de6bdcd370b960a7",
          "bcf228d52a6b450837225ca641281ed2ca317d2ea325cbb3cf60190e69b3989d",
          "e88185b547ff8bd7709ef0fe3ba78a5528604fd82e7e1e4092dfba2bc62fb5a7"),
}
RESOURCES = {
    "lists/easylist.txt": "5e7ce5b85bbead7c716f55c8ee1f56df58ad1c09c936efbd9ebc399dfa216552",
    "lists/easyprivacy.txt": "32dcf24e22c96b641ce7a18702334dd826151389bdc9f473cadc6e123985db58",
    "lists/README.txt": "49212ab986a2b4add8e0d14086d079a2dced69ca5b49f25efd24fc312fb9c6bb",
    "extensions/README.txt": "0a41613dbe48be6743218abd7189464657b809bcdf85568eaa8bc79a8393cfc2",
}
SERIES = {"reports": "aa173397248e92873534a3171c6acaed74a5e9d2f67c68320e432f339c2916b6",
          "pricing": "6a51276ae231d55efe4334050a98bc129ef4f3902d1e2064ce1da04791a0b850"}
PERIOD = 200003
LINE = re.compile(r"^\s*(Script#\S+)\s+(\d+)\s+(\d+)\.(\d{9}):\s+(?:0x)?([a-fA-F0-9]+)\s+(.+) \((.*)\)$")
LOSS = re.compile(r"lost [1-9]\d* (event|sample|chunk)|PERF_RECORD_LOST|THROTTLE|perf_event_open.*failed",re.I)
WINDOWS = {"1-4": (1,4), "5-16": (5,16), "17-32": (17,32), "1": (1,1), "2-4": (2,4)}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def save(path, data):
    path.write_text(json.dumps(data, indent=2))


def load(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def schedule():
    for pair in range(24):
        page = "pricing" if pair % 3 == 1 else "reports"
        for key in ("ZA" if pair % 2 == 0 else "AZ"):
            yield f"{pair:02d}-{page}-{key}", page, key


def probe(original):
    # Same computation, loop and result check. Record each boundary, then convert
    # to integer microseconds only after all 32 calls and their checks finish.
    edits = [
        (b"const ms=performance.now()-t;", b"const end=performance.now();"),
        (b"timings.push([ms,", b"timings.push([t,end,"),
        (b"JSON.stringify(timings)", b"JSON.stringify([performance.timeOrigin,Date.now(),performance.now(),"
         b"timings.map(v=>[Math.round(v[0]*1000),Math.round(v[1]*1000),v[2]])])")]
    for src,dst in edits:
        require(original.count(src)==1, src)
        original = original.replace(src,dst)
    return original


def provenance(root):
    require((root/"resource-revision.txt").read_text().strip()==SOURCES["Z"],"resource source")
    for key,(run,sha,base) in BUILDS.items():
        data=load(root/(key+"-build.json"))
        require(data["id"]==run and data["head_sha"]==sha and data["conclusion"]=="success", "build workflow")
        receipts=load(root/(key+"-artifacts.json"))["artifacts"]
        for name in (base,base+"-symbols"):
            rec,=(a for a in receipts if a["name"]==name)
            require(rec["workflow_run"]["head_sha"]==sha and rec["workflow_run"]["id"]==run, "build receipt")
            require(re.fullmatch("sha256:[a-f0-9]{64}",rec["digest"]), "artifact digest")


def resources(base):
    hashes={name:digest((base/name).read_bytes()) for name in RESOURCES}
    require(hashes==RESOURCES,"ordinary package resources")
    return "".join(f"{h}  {name}\n" for name,h in hashes.items())


def package(folder, key, sources=SOURCES, pins=PINS):
    app = Path("engines",key,"sanderling").resolve(strict=True)
    symbols = Path("symbols",key)
    meta = load(symbols/"identity.json")
    binary = digest(app.read_bytes())
    require((binary,meta["text"]["sha256"],digest((symbols/"nm.txt.xz").read_bytes()))==pins[key],
            key+" package identity")
    require(meta["revision"]==sources[key]==(app.parent/"revision.txt").read_text().strip(), "source")
    require(binary==meta["executable_sha256"] and
            (app.parent/"builds.sha256").read_text().split()==[binary,"sanderling"], "binary")
    output = subprocess.check_output(["objdump","-h",app],text=True)
    section, = (r for r in map(str.split,output.splitlines()) if len(r)>6 and r[1]==".text")
    size,vma,offset = (int(section[i],16) for i in (2,3,5))
    with app.open("rb") as f:
        f.seek(offset)
        text = f.read(size)
    require(len(text)==size and meta["text"]==dict(size=size,vma=vma,sha256=digest(text)), ".text")
    folder.mkdir()
    for name in RESOURCES:
        src = "packaging/extensions.txt" if name=="extensions/README.txt" else name
        dest = app.parent/name
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(Path("stock")/src,dest)
        if key=="Z":
            copy=folder.parent/"resources"/name
            copy.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(dest,copy)
    (folder/"resources.sha256").write_text(resources(app.parent))
    for name in ("inputs.sha256","revision.txt","builds.sha256","rust.txt"):
        shutil.copyfile(app.parent/name,folder/name)
    for name in ("identity.json","nm.txt.xz"):
        shutil.copyfile(symbols/name,folder/name)
    save(folder/"elf.json",dict(file_offset=offset,exe=str(app),identity=meta,
                                nm_sha256=digest((folder/"nm.txt.xz").read_bytes())))
    return app


def clock():
    def one():
        before=time.monotonic_ns()
        return before,time.time_ns(),time.monotonic_ns()
    return min((one() for _ in range(20)),key=lambda v:v[2]-v[0])


def mappings(pid):
    entries=[]
    for line in Path(f"/proc/{pid}/maps").read_text().splitlines():
        region,perm,offset,dev,inode,*path=line.split(maxsplit=5)
        if "x" in perm:
            lo,hi=region.split("-")
            entries.append([int(lo,16),int(hi,16),int(offset,16),dev,int(inode),path[0] if path else ""])
    return entries


def launch(app, folder, page, html, perf):
    from bench_jit import Page
    from trace_linux import threads
    folder.mkdir()
    request,release=threading.Event(),threading.Event()
    issued=[]
    class Held(Page):
        def do_GET(self):
            if self.path=="/"+page+"-series":
                request.set()
                if not release.wait(25):
                    return self.send_error(503)
                issued.append(time.monotonic_ns())
            super().do_GET()

    with HTTPServer(("127.0.0.1",0),Held) as server, tempfile.TemporaryDirectory() as data:
        tmp=Path(data)
        server.pages={"/"+page+"-series":html}
        threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True).start()
        url=f"http://127.0.0.1:{server.server_port}/{page}-series"
        env=dict(os.environ,SANDERLING_PAGE_ERRORS=str(tmp/"child.log"))
        for name in ("J8_TRACE_JIT","J8_ADAPTIVE_JIT","SANDERLING_SLOW_STEPS","SANDERLING_PROCESSES"):
            env.pop(name,None)
        rec=None
        with ExitStack() as pipes, (tmp/"browser.log").open("wb") as log, subprocess.Popen(
                [app,"--measure",url],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=log) as proc:
            try:
                require(request.wait(30),"Missing request")
                for _ in range(150):
                    ids={p for p,_,n in threads(proc.pid) if n.startswith("Script#")}
                    if ids: break
                    time.sleep(.02)
                pid,=ids
                require(Path(f"/proc/{pid}/exe").samefile(app),"Unexpected content process")
                ctl, ack = tmp/"enable.ctl", tmp/"enabled.ack"
                os.mkfifo(ctl, 0o600)
                os.mkfifo(ack, 0o600)
                args=["sudo","-n",str(perf),"record","--clockid","mono","-e","cpu-clock:u",
                      "-c",str(PERIOD),"-p",str(pid),"-o","-", "--delay=-1", f"--control=fifo:{ctl},{ack}"]
                control = pipes.enter_context(ctl.open("r+b", buffering=0))
                response = pipes.enter_context(ack.open("r+b", buffering=0))
                with (tmp/"data").open("wb") as raw, (folder/"record.log").open("wb") as err:
                    rec=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=raw,stderr=err)
                control.write(b"enable\n")
                require(select.select([response], [], [], 15)[0], "No perf acknowledgement")
                require(response.read(64).rstrip(b"\n\0") == b"ack", "Unexpected perf acknowledgement")
                enabled = time.monotonic_ns()
                require(rec.poll() is None,"perf attach")
                before=mappings(pid)
                a=clock()
                release.set()
                # --measure has a two-second settle interval. The browser stays
                # alive after completing these short calculations.
                time.sleep(1.25)
                b=clock()
                after=mappings(pid)
                out,_=proc.communicate(timeout=45)
                require(proc.returncode==0 and len(issued)==1,"Browser or HTTP failure")
                save(folder/"visit.json",dict(pid=pid,args=args,enabled=enabled,clocks=[a,b],sent=issued[0],
                     done=time.monotonic_ns(),before=before,after=after,measurement=json.loads(out)))
            finally:
                release.set()
                if proc.poll() is None: proc.kill()
                proc.wait(timeout=10)
                server.shutdown()
                if rec: require(rec.wait(timeout=30)==0,"perf record")
        for err in tmp.glob("*.log"):
            require(b"panicked at" not in err.read_bytes(),"Browser panic")
        command=[perf,"script","--ns","--no-inline","-i","-","-F","comm,tid,time,ip,sym,dso"]
        with (tmp/"data").open("rb") as raw, (folder/"convert.log").open("wb") as err:
            result=subprocess.run(command,stdin=raw,stdout=subprocess.PIPE,stderr=err,check=True)
        with gzip.open(folder/"leaves.gz","wb") as out:
            for line in result.stdout.splitlines(keepends=True):
                if line.lstrip().startswith(b"Script#"):
                    out.write(line)


def bounds(data):
    before,after=data["clocks"]
    offsets=[t-(a+b)//2 for a,t,b in (before,after)]
    drift=abs(offsets[1]-offsets[0])
    require(drift<500_000 and all(0<=b-a<20_000 for a,_,b in (before,after)), "clock skew")
    origin,wall,elapsed,records=json.loads(data["measurement"]["title"])
    # Servo bases timeOrigin on a real/monotonic pair, and rounds performance
    # timestamps down to 10 us. Date.now checks the epoch independently.
    require(-1 <= origin+elapsed-wall <= 3 and len(records)==32,"page clock or title")
    epoch=round(origin*1_000_000)-sum(offsets)//2
    windows=[]
    for start,end,ok in records:
        require(type(ok)==int and ok==1 and 0<=start<end<=elapsed*1000+1,"answer or time")
        a,b=epoch+start*1000,epoch+end*1000
        require((windows[-1][1] if windows else data["sent"])<=a and b<data["done"],"interval")
        windows.append((a,b))
    require(data["enabled"] <= before[0] <= before[2] <= data["sent"] < after[0] < data["done"],"server times")
    return windows, drift


def leaves(folder,elf):
    for name in ("record.log","convert.log"):
        require(not LOSS.search((folder/name).read_text()),f"Profiler loss in {folder}")
    meta=load(folder/"visit.json")
    require(meta["args"][3:-1]==["record","--clockid","mono","-e","cpu-clock:u","-c",str(PERIOD),
            "-p",str(meta["pid"]),"-o","-","--delay=-1"] and
            re.fullmatch(r"--control=fifo:(/tmp/[^/ ,]+)/enable\.ctl,\1/enabled\.ack",meta["args"][-1]),
            "recorder arguments")
    intervals,drift=bounds(meta)
    mapping=[row for row in meta["before"] if row in meta["after"]]
    require(any(row[-1]==elf["exe"] for row in mapping),"No stable executable mapping")
    starts=[row[0] for row in mapping]
    sec=elf["identity"]["text"]
    result=[]
    with gzip.open(folder/"leaves.gz","rt") as f:
        for line in f:
            m=LINE.fullmatch(line.rstrip())
            require(m,line[:100])
            comm,tid,seconds,nanos,ip,_,dso=m.groups()
            timestamp=int(seconds)*10**9+int(nanos)
            addr=int(ip,16)
            j=bisect_right(starts,addr)-1
            offset=vma=None
            if j<0 or addr>=mapping[j][1]:
                category="unmapped or transient"
            else:
                lo,hi,base,dev,inode,path=mapping[j]
                if inode and path.startswith("/"):
                    offset=base+addr-lo
                    category="other DSO "+Path(path).name
                    if path==elf["exe"]:
                        category="app outside .text"
                        delta=offset-elf["file_offset"]
                        if 0<=delta<sec["size"]:
                            vma=sec["vma"]+delta
                            category="native"
                else:
                    category="anonymous or special"
            i=bisect_right(intervals,(timestamp,10**30))-1
            edge=min(timestamp-intervals[i][0],intervals[i][1]-timestamp) if i>=0 else -1
            number=i+1 if edge>=0 else 0
            result.append((number,edge,timestamp,int(tid),comm,ip,dso,offset,vma,category))
    require(any(x[0] for x in result),"No samples inside computations")
    return intervals,drift,result


def resolve(folder, addresses, record):
    # Only credit addresses inside sized text symbols. Keep gaps and overlapping
    # aliases explicit instead of guessing from the preceding nm row.
    starts=sorted(addresses)
    matched=defaultdict(set)
    with lzma.open(folder/"nm.txt.xz","rt",errors="replace") as f:
        for line in f:
            parts=line.split(maxsplit=3)
            if len(parts)!=4 or parts[2] not in ("t","T","w","W"): continue
            a,size=int(parts[0],16),int(parts[1],16)
            idx=bisect_left(starts,a)
            while idx<len(starts) and starts[idx]<a+size:
                matched[starts[idx]].add((a,size,parts[3].strip()))
                idx+=1
    symbols=sorted({name for hits in matched.values() for _,_,name in hits})
    require(symbols,"No .text functions resolved")
    if record:
        output=subprocess.check_output(["c++filt","-s","rust"],input="".join(x+"\n" for x in symbols),text=True)
        save(folder/"demangled.json",dict(zip(symbols,output.splitlines(),strict=True)))
    names=load(folder/"demangled.json")
    require(set(names)==set(symbols),"Symbol mismatch")
    result={}
    for v in starts:
        hits=matched[v]
        if len(hits)==1:
            a,size,name=next(iter(hits))
            result[v]=("native",names[name],a,size,name)
        else:
            result[v]=("native aliases" if hits else "native gap","",None,None,"")
    return result


def table(path, columns, rows):
    with path.open("w",newline="",encoding="utf8") as stream:
        out=csv.writer(stream)
        out.writerow(columns.split())
        out.writerows(rows)


def review(root, record=False):
    provenance(root)
    expected=resources(root/"resources")
    for page,sha in SERIES.items():
        body=(root/(page+"-series.html")).read_bytes()
        require(digest(body)==sha and probe(body)==(root/(page+"-profile.html")).read_bytes(),"fixture")
    observations=[]
    counts=defaultdict(Counter)
    exposures=Counter()
    launches=Counter()
    for label,revision in SOURCES.items():
        folder=root/label
        require((folder/"resources.sha256").read_text()==expected, label+" resources")
        elf=load(folder/"elf.json")
        identity=load(folder/"identity.json")
        require((identity["executable_sha256"],identity["text"]["sha256"],elf["nm_sha256"])==PINS[label],
                label+" pinned identity")
        require(identity==elf["identity"] and identity["revision"]==revision
                and [identity["executable_sha256"],"sanderling"]==(folder/"builds.sha256").read_text().split()
                and re.fullmatch(r"[a-f0-9]{64}",identity["executable_sha256"])
                and digest((folder/"nm.txt.xz").read_bytes())==elf["nm_sha256"],"sidecar")
        visits={}
        pcs=set()
        for key,page,browser in schedule():
            if browser!=label:continue
            intervals,drift,rows=leaves(root/key,elf)
            visits[key]=(page,intervals,drift,rows)
            pcs.update(r[8] for r in rows if r[8] is not None)
        symbols=resolve(folder,pcs,record)
        table(folder/"symbols.csv","elf_vma resolution function start size raw",
              ((pc,*fields) for pc,fields in sorted(symbols.items())))
        with gzip.open(folder/"script.csv.gz","wt",newline="") as f:
            out=csv.writer(f)
            out.writerow("launch call edge_ns mono_ns tid comm ip dso file_offset elf_vma resolution".split())
            for key,(page,intervals,drift,rows) in visits.items():
                resolved=[]
                for number,edge,ts,tid,comm,ip,dso,off,vma,group in rows:
                    function=""
                    if vma is not None:
                        group,function,*_=symbols[vma]
                    out.writerow([key,number,edge,ts,tid,comm,ip,dso,off,vma,group])
                    resolved.append((number,edge,group,function))
                for phase,(start,end) in WINDOWS.items():
                    relevant=[r for r in resolved if start<=r[0]<=end]
                    for trim in (0,100,500):
                        window=(page,label,phase,trim)
                        margin=trim*1000+(drift if trim else 0)
                        span=sum(max(0,b-a-2*margin) for a,b in intervals[start-1:end])
                        selected=Counter((g,fn) for _,edge,g,fn in relevant if edge>=margin)
                        counts[window].update(selected)
                        exposures[window]+=span
                        launches[window]+=1
                        observations.append([key,*window,drift,span,len(relevant),selected.total()])
    table(root/"windows.csv","launch page browser calls edge_us clock_drift_ns wall_ns raw kept",observations)
    ranking=[]
    for window,groups in sorted(counts.items()):
        total=groups.total()
        require(total>0,window)
        for (group,name),n in groups.most_common():
            ranking.append([*window,launches[window],total,group,name,n,100*n/total,n*PERIOD/1e6/launches[window],
                            100*n*PERIOD/exposures[window]])
        if window[-1]==100 and window[2] in ("1-4","17-32"):
            print(window,total,"samples",round(100*sum(n for (g,_),n in groups.items() if g=="native")/total,1),"% resolved")
            for (group,name),n in groups.most_common(8):
                print(f"{100*n/total:5.1f}% {name[:160] or group}")
    table(root/"ranking.csv","page browser calls edge_us launches samples resolution function hits pct_script est_cpu_ms_per_launch est_pct_wall",ranking)


def main(root):
    from business_trajectory27 import fixture
    require(os.getenv("RUNNER_ENVIRONMENT")=="github-hosted" and sys.platform=="linux","Hosted only")
    perf=Path(os.environ["PERF"]).resolve(strict=True)
    require(perf.name=="perf" and perf.is_relative_to("/usr/lib") and perf.stat().st_uid==0,"System perf")
    provenance(root)
    apps={key:package(root/key,key) for key in SOURCES}
    pages={}
    for page,sha in SERIES.items():
        content,_,checks=fixture(page,"series")
        require(digest(content)==sha and checks==[1]*32,"Fixture version")
        pages[page]=probe(content)
        (root/(page+"-series.html")).write_bytes(content)
        (root/(page+"-profile.html")).write_bytes(pages[page])
    for key,page,label in schedule():
        print(key,flush=True)
        launch(apps[label],root/key,page,pages[page],perf)
        bounds(load(root/key/"visit.json"))
    for app in apps.values():
        resources(app.parent)
    review(root,True)


if __name__=="__main__":
    action,path=sys.argv[1:]
    {"record":main,"review":review}[action](Path(path))
