"""Unscored action-window CPU from the ordinary final Preview 27 J8 package."""
from bisect import bisect_right
from collections import Counter
from contextlib import ExitStack
import csv
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time

from bench_speedometer import Browser, Page, REVISION, Server, export, require
from profile_business27 import LOSS, mappings, package, resolve
from review_gap47 import family, times
from trace_gap47 import collect
from trace_linux import threads

ROOT = Path("results")
SOURCE = "9b0a91640b2799a2930e94f52d353e6ca477ba76"
PINS = ("50866a3e95c5afce07d8d216c179d8ebaeb8a0042ecb787b165edb50cbac4377",
        "0d3fba8e15b9d2ca5830e48434a516158ee01971ad7b38a49d3f207193e78aeb",
        "59171072ee0cb21488c36b8f73e9d1b63748cad457e51b8747f1b66326f9f536")
PERIOD = 1000003
LINE = re.compile(r"^\s*(.*?)\s+(\d+)\s*[/ ]\s*(\d+)\s+(\d+)\.(\d{9}):\s+(?:0x)?([a-fA-F0-9]+)\s+(.+) \((.*?)\)\s*$")


def save(path, value):
    path.write_text(json.dumps(value,indent=2)+"\n",encoding="utf8")


def log_attachment(app, root_pid, groups, done):
    # Record executable mappings once per process. The sampled binary never moves
    # after exec. Dynamically generated JIT ranges are classified by perf's DSO.
    known = {}
    while True:
        for group in {pid for pid,_,_ in threads(root_pid)}:
            if group in known:
                continue
            try:
                entries = [row for row in mappings(group) if row[-1]==str(app)]
            except (OSError, ProcessLookupError):
                continue
            if entries:
                known[group] = entries
        if done.wait(.2):
            break
    save(ROOT/"maps.json", known)


def run(app=None, events=None, save_jit_names=False, after_actions=None):
    require(sys.platform=="linux" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted","Hosted only")
    require((ROOT/"benchmark.txt").read_text().strip()==REVISION, "Benchmark revision")
    if app is None:
        app = package(ROOT/"E","E",{"E":SOURCE},{"E":PINS})
    perf = Path(os.environ["PERF"]).resolve(strict=True)
    require(perf.name=="perf" and perf.is_relative_to("/usr/lib") and perf.stat().st_uid==0,"System perf")
    profile = ROOT/"profile"
    profile.mkdir()
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        expected = export(Path("benchmark"),Path(tmp))
        server = stack.enter_context(Server(("127.0.0.1",0),lambda *args: Page(*args,directory=tmp)))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        stack.callback(server.shutdown)
        env = dict(os.environ, SANDERLING_PAGE_ERRORS=str((profile/"child.log").resolve()))
        for key in ("J8_TRACE_JIT","J8_ADAPTIVE_JIT","SANDERLING_SLOW_STEPS","SANDERLING_PROCESSES"):
            env.pop(key,None)
        proc = stack.enter_context(subprocess.Popen([str(app),"--mcp","--show"],stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=stack.enter_context((profile/"browser.log").open("wb")),
            env=env,text=True,encoding="utf8"))
        rec = None
        done = threading.Event()
        tracker = None
        try:
            browser = Browser(proc)
            url = f"http://127.0.0.1:{server.server_port}/"
            browser.call("open",url=url)
            title, loc, *size = browser.evaluate("[document.title,location.href,innerWidth,innerHeight,devicePixelRatio]")
            require(title=="Speedometer 3.1" and loc.split("#")[0]==url and size==[1280,900,1],"Viewport")
            browser.viewport = size
            browser.check_focus()
            save(profile/"viewport.json",size)
            tree = sorted(threads(proc.pid))
            groups = sorted({p for p,_,_ in tree})
            require(proc.pid in groups and any(n.startswith("Script#") for _,_,n in tree),"No script thread")
            if callable(events):
                groups,selection = events(groups,tree)
            elif events is None:
                selection = ["-e","cpu-clock:u","-c",str(PERIOD)]
            else:
                selection = ["-e",",".join(events)]
            args = ["sudo","-n",str(perf),"record","--clockid","mono",*selection,
                    "-p",",".join(map(str,groups)),"-o","-"]
            save(ROOT/"recorder.json",dict(groups=groups,initial_threads=tree,root=proc.pid,args=args))
            tracker = threading.Thread(target=log_attachment,args=(app,proc.pid,groups,done))
            tracker.start()
            with (ROOT/"record.log").open("wb") as err, Path("capture.perf").open("xb") as raw:
                rec = subprocess.Popen(args, stdin=subprocess.DEVNULL,stdout=raw,stderr=err)
            time.sleep(.6)
            require(rec.poll() is None,"Recorder failed")
            collect(browser,expected,profile)
            if after_actions is not None:
                after_actions(browser, profile)
            if save_jit_names:
                # Some drivers publish names for generated machine code only while
                # a process lives. Read existing maps after the measured actions.
                for pid in {pid for pid,_,_ in threads(proc.pid)}:
                    source = Path(f"/tmp/perf-{pid}.map")
                    try:
                        if (not source.is_symlink() and source.is_file() and
                                source.stat().st_uid==os.getuid() and source.stat().st_size < 16*1024*1024):
                            (ROOT/f"perf-{pid}.map").write_bytes(source.read_bytes())
                    except FileNotFoundError:
                        continue
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=40)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
            finally:
                done.set()
                if tracker:
                    tracker.join(timeout=10)
                if rec:
                    require(rec.wait(timeout=30)==0,"perf record")
        require(proc.returncode==0 and all(b"panicked at" not in f.read_bytes() for f in profile.glob("*.log")),
                "Browser exit")


def review(root, record, source=SOURCE, pins=PINS, per_suite_symbols=False):
    read = lambda f:(root/f).read_bytes()
    require(json.loads(read("profile/viewport.json"))==[1280,900,1],"Viewport identity")
    require((root/"benchmark.txt").read_text().strip()==REVISION,"Benchmark source")
    elf = json.loads(read("E/elf.json"))
    require((elf["identity"]["executable_sha256"],elf["identity"]["text"]["sha256"],
             sha256(read("E/nm.txt.xz")).hexdigest())==pins and elf["identity"]["revision"]==source,"Browser identity")
    rec = json.loads(read("recorder.json"))
    require(rec["args"][3:]==["record","--clockid","mono","-e","cpu-clock:u","-c",str(PERIOD),"-p",
             ",".join(map(str,rec["groups"])),"-o","-"],"Recorder arguments")
    require(not any(LOSS.search(read(f).decode(errors="replace")) for f in ("record.log","convert.log")),"Recorder loss")
    intervals, wall, meta = times(read)
    starts = [r[0] for r in intervals]
    maps = json.loads(read("maps.json"))
    sec = elf["identity"]["text"]
    hits, native = [], set()
    with gzip.open(root/"leaves.gz","rt",errors="replace") as f:
        for line in f:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            m = LINE.fullmatch(line)
            require(m,"Unparsed sample "+line[:150])
            comm,pid,tid,seconds,nanos,raw_pc,sym,dso = m.groups()
            ns = int(seconds)*10**9+int(nanos)
            i = bisect_right(starts,ns)-1
            if i<0 or not (intervals[i][0]<=ns<intervals[i][1]):
                continue
            lo,hi,suite,iteration,action,phase = intervals[i]
            pc = int(raw_pc,16)
            vma = None
            if dso==elf["exe"]:
                for start,end,base,*_ in maps.get(pid,[]):
                    if start<=pc<end:
                        delta=pc-start+base-elf["file_offset"]
                        if 0<=delta<sec["size"]:
                            vma=sec["vma"]+delta
                            native.add(vma)
                        break
            hits.append((suite,iteration,action,phase,comm,pid,tid,vma,sym,dso))
    require(len(hits)>1000 and len(native)>150 and any(r[4].startswith("Script#") for r in hits),"Thin CPU trace")
    lookup=resolve(root/"E",native,record)
    group, functions, applications=Counter(),Counter(),Counter()
    suite_functions = Counter()
    denom = Counter()
    for (suite,iteration,action,phase),value in wall.items():
        denom[suite,iteration]+=value
    for suite,iteration,action,phase,comm,pid,tid,vma,sym,dso in hits:
        if vma is not None:
            kind,name,*_=lookup[vma]
            label = name if kind=="native" else kind
            # GNU rust demangling appends a fingerprint to crate names.
            family_name = family((vma,re.sub(r"\[[0-9a-f]{12,16}\]","",label),dso)) if kind=="native" else kind
        elif dso==elf["exe"]:
            label=family_name="unmapped executable"
        elif dso.startswith("/tmp/perf-"):
            label=family_name="anonymous JIT range"
        else:
            label=Path(dso).name+" / "+sym
            family_name="external "+Path(dso).name
        lane = "script" if comm.startswith("Script#") else re.sub(r"\d+$","",comm)
        weight = 100*PERIOD/(len(denom)*denom[suite,iteration])
        group[lane,family_name,phase]+=weight
        functions[lane,label,phase]+=weight
        suite_weight = PERIOD/(10*denom[suite,iteration])*100
        applications[suite,lane,family_name,phase] += suite_weight
        if per_suite_symbols:
            suite_functions[suite,lane,label,phase] += suite_weight
    require(len({k[0] for k in applications})==20,"Incomplete suite CPU profile")
    tables = [("groups",group,["thread","family","phase"]),("functions",functions,["thread","symbol","phase"]),
              ("suites",applications,["suite","thread","family","phase"])]
    if per_suite_symbols:
        tables.append(("suite-functions",suite_functions,["suite","thread","symbol","phase"]))
    for name,counter,head in tables:
        with (root/(name+".csv")).open("w",encoding="utf8",newline="") as f:
            writer=csv.writer(f);writer.writerow([*head,"cpu_ms_per_100_ms_action_wall"])
            writer.writerows([*key,f"{value:.8f}"] for key,value in counter.most_common())
    meta.update(in_window_hits=len(hits),thread_names=sorted({r[4] for r in hits}),processes=sorted({r[5] for r in hits}),
                native_addresses=len(native),suite_weighted_cpu_per_100ms=sum(group.values()))
    save(root/"quality.json",meta)
    print(meta,flush=True)


if __name__=="__main__":
    if sys.argv[1:]==["record"]:
        run()
    elif len(sys.argv)==3 and sys.argv[1] in ("summarize","replay"):
        review(Path(sys.argv[2]),sys.argv[1]=="summarize")
    else:
        raise SystemExit("record | summarize DIR | replay DIR")
