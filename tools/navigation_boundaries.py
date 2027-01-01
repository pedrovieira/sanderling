"""Locate the blank page delay on the packaged browsers' own monotonic timeline."""
import argparse
from collections import defaultdict
import gzip
from hashlib import sha256
from http.server import HTTPServer
from itertools import permutations
import json
import math
import os
from pathlib import Path
from statistics import mean, median, stdev
import struct
import subprocess
import tempfile
import threading
import time

from navigation_controls import HASHES, PAGES, RESOURCES, require

HOSTS, BLOCKS, LIMIT = 12, 24, 262144
MARGIN = 2.5  # ms; set before observation, below half the blank-page mean E/W gap.
OUT = Path("boundaries")
PAGE = b"<!doctype html><title>control</title>"
KNOWN = {"--measure","--content-process","--network-process","--decoder-process","--drawing-process","--graphics-process"}
PAIR = ("EW", "CW", "EC")


def schedule(host):
    orders = list(permutations(HASHES))
    for block in range(BLOCKS):
        for pos, app in enumerate(orders[(host+block) % len(orders)]):
            modes = ("ordinary","observed") if (host+block+pos)%2 == 0 else ("observed","ordinary")
            for mode in modes:
                yield block, app, mode


def processes(root):
    """Read only descendants; keep the executable role and kernel start tick."""
    todo = [root]
    seen, found = set(), []
    while todo:
        pid = todo.pop()
        if pid in seen:
            continue
        seen.add(pid)
        base = Path("/proc",str(pid))
        try:
            stat = (base/"stat").read_text().rsplit(")",1)[1].split()
            args = (base/"cmdline").read_bytes().split(b"\0",2)
            role = args[1].decode(errors="replace") if len(args)>1 else ""
            found.append(dict(pid=pid,ppid=int(stat[1]),ticks=int(stat[19]),role=role if role in KNOWN else "other"))
            for child in (base/"task").glob("*/children"):
                try:
                    todo.extend(map(int,child.read_bytes().split()))
                except (FileNotFoundError, ProcessLookupError):
                    pass
        except (FileNotFoundError, ProcessLookupError):
            pass
    return found


def time_base():
    # /proc/PID/stat uses CLOCK_BOOTTIME, with CLK_TCK precision.
    trials = []
    for _ in range(8):
        a=time.monotonic_ns()
        b=time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        c=time.monotonic_ns()
        trials.append((a,b,c))
    return min(trials,key=lambda row:row[2]-row[0])


def triple(times, ms):
    ns = [round(ms[k]*1e6) for k in ("startup_ms","load_ms")]
    require(all(abs(ms[k]*1e6-n)<.01 and n>0 for k,n in zip(("startup_ms","load_ms"),ns)), "Clock precision")
    stamps = set(times)
    matches = [(t-ns[0],t,t+ns[1]) for t in stamps if t-ns[0] in stamps and t+ns[1] in stamps]
    require(len(matches)==1, "Expected one unique clock triple, got "+str(len(matches)))
    return matches[0]


def capture(server, port, apps, folder, block, app, mode):
    server.handled.clear()
    server.pack.clear()
    url=f"http://127.0.0.1:{port}/page"
    env=dict(os.environ)
    require(not env.get("LD_PRELOAD"), "Ambient preload")
    for key in ("J8_ADAPTIVE_JIT","J8_TRACE_JIT","SANDERLING_SLOW_STEPS","SANDERLING_PROCESSES"):
        env.pop(key,None)
    with tempfile.TemporaryFile() as memory:
        descriptors = ()
        if mode=="observed":
            memory.truncate((LIMIT+2)*8)
            descriptors = (memory.fileno(),)
            env["LD_PRELOAD"]=str(Path("navigation_clock.so").resolve(strict=True))
            env["SANDERLING_NAV_FD"]=str(memory.fileno())
        before=time_base()
        with subprocess.Popen([apps[app],"--measure",url],env=env,pass_fds=descriptors,
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
            try:
                require(server.handled.wait(30), "No response")
                time.sleep(.45)
                sample=time.monotonic_ns()
                roles=processes(proc.pid)
                output,err=proc.communicate(timeout=45)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
            require(proc.returncode==0 and b"panicked at" not in err, "Browser exit")
        after=time_base()
        require(len(server.pack)==1, "Repeat HTTP request")
        received,finished=server.pack[0]
        raw=json.loads(output)
        require(raw["url"]==url and raw["title"]=="control", "Page answer")
        row=dict(block=block,app=app,mode=mode,main_pid=proc.pid,raw=raw,http=[received,finished],
                 bases=[before,after],processes=roles,sampled_at=sample,hz=os.sysconf("SC_CLK_TCK"))
        if mode=="observed":
            memory.seek(0)
            count,lost=struct.unpack("<QQ",memory.read(16))
            leaf=folder/f"{block:02d}-{app}.ns.gz"
            require(0 <= count <= LIMIT,"Clock count")
            clock_data=memory.read(count*8)
            with gzip.open(leaf,"wb") as f:
                f.write(clock_data)
            row.update(count=count,lost=lost,times=leaf.name)
        return row


def phase(row,folder):
    observed=row["mode"]=="observed"
    raw=row["raw"]
    require(raw["title"]=="control" and all(math.isfinite(raw[k]) and raw[k]>0 for k in ("load_ms","startup_ms")), "Answer")
    recv,finish=row["http"]
    require(recv<=finish<row["sampled_at"], "HTTP boundaries")
    roles=[p for p in row["processes"] if p["pid"]==row["main_pid"]]
    require(len(roles)==1 and roles[0]["role"]=="--measure", "Root process")
    values={k:raw[k] for k in ("load_ms","startup_ms")}
    values["http_ms"]=(finish-recv)/1e6
    if observed:
        require(row["lost"]==0 and row["count"]>0,"Lost clock events")
        with gzip.open(folder/row["times"],"rb") as f:
            times=[v for v, in struct.iter_unpack("<Q",f.read())]
        require(len(times)==row["count"] and times==sorted(times),"Clock ordering")
        start,req,loaded=triple(times,raw)
        require(start<req<=recv<=finish<=loaded,"Unordered browser and HTTP events")
        values.update(before_http_ms=(recv-req)/1e6,after_http_ms=(loaded-finish)/1e6)
        require(abs(sum(values[k] for k in ("before_http_ms","http_ms","after_http_ms"))-raw["load_ms"])<1e-7,"Sum")
    return values


def collect(host):
    from bench_jit import Page
    require(os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and host in range(HOSTS),"Hosted only")
    require(sha256(PAGE).hexdigest()==PAGES["blank"][1],"Fixture")
    apps={l:Path("engines",l,"sanderling").resolve(strict=True) for l in HASHES}
    for l,app in apps.items():
        require(sha256(app.read_bytes()).hexdigest()==HASHES[l],"Executable")
        for name,digest in RESOURCES.items():
            require(sha256((app.parent/name).read_bytes()).hexdigest()==digest,"Resources")
    OUT.mkdir(exist_ok=True)
    class Handler(Page):
        def do_GET(self):
            if self.path != "/page":
                return super().do_GET()
            received=time.monotonic_ns()
            super().do_GET()
            self.server.pack.append([received,time.monotonic_ns()])
            self.server.handled.set()
    with HTTPServer(("127.0.0.1",0),Handler) as server,(OUT/"rows.jsonl").open("w") as log:
        server.handled=threading.Event()
        server.pack=[]
        server.pages={"/page":PAGE}
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            for block,app,mode in schedule(host):
                row=capture(server,server.server_port,apps,OUT,block,app,mode)
                print(json.dumps(row),file=log,flush=True)
                phase(row,OUT)
        finally:
            server.shutdown()
    (OUT/"meta.json").write_text(json.dumps(dict(host=host,revision=os.environ["GITHUB_SHA"],run=os.environ["GITHUB_RUN_ID"],
        executables=HASHES,clock_resolution=time.clock_getres(time.CLOCK_MONOTONIC),href=sha256(PAGE).hexdigest())))


def estimate(means, critical):
    m=mean(means)
    half=critical*stdev(means)/math.sqrt(len(means))
    return dict(ms=m,low=m-half,high=m+half,workers=means)


def review(folders):
    workers, references = {}, set()
    roles=[]
    for folder in folders:
        info=json.loads((folder/"meta.json").read_bytes())
        host=info["host"]
        require(host in range(HOSTS) and host not in workers and info["executables"]==HASHES and info["href"]==PAGES["blank"][1],"Worker")
        references.add((info["revision"],info["run"]))
        rows=[json.loads(line) for line in (folder/"rows.jsonl").read_bytes().splitlines()]
        require([(r["block"],r["app"],r["mode"]) for r in rows]==list(schedule(host)),"Coverage")
        store=workers[host]={}
        for r in rows:
            costs=phase(r,folder)
            store[r["block"],r["app"],r["mode"]]=costs
            recv=r["http"][0]
            bases=r["bases"]
            offsets=[boot-(a+c)//2 for a,boot,c in bases]
            slack=max(c-a for a,_,c in bases)+abs(offsets[0]-offsets[1])
            require(slack<500000,"BOOTTIME uncertainty")
            hz=r["hz"]
            for p in r["processes"]:
                if p["role"] not in ("--network-process","--content-process","--measure"):
                    continue
                start=p["ticks"]*1e9/hz-mean(offsets)
                lower=(start-recv-slack)/1e6
                upper=(start+1e9/hz-recv+slack)/1e6
                origin=costs.get("before_http_ms")
                roles.append([host,r["block"],r["app"],r["mode"],p["role"],lower,upper,
                              None if origin is None else lower+origin,None if origin is None else upper+origin])
    require(len(references)==1 and set(workers)==set(range(HOSTS)),"Workers")
    effects, perturbation = {}, {}
    t95,t90=2.200985160,1.795884819
    for metric in ("startup_ms","load_ms"):
        for label in [*HASHES,*PAIR]:
            per_host=[]
            for h in range(HOSTS):
                obs=workers[h]
                def shift(b,app): return obs[b,app,"observed"][metric]-obs[b,app,"ordinary"][metric]
                differences=[shift(b,label[0])-(shift(b,label[1]) if len(label)==2 else 0) for b in range(BLOCKS)]
                per_host.append(median(differences))
            perturbation[label+"/"+metric]=estimate(per_host,t90)
    for a,b in PAIR:
        for metric in ("load_ms","before_http_ms","http_ms","after_http_ms"):
            for mode in ("ordinary","observed") if metric in ("http_ms","load_ms") else ("observed",):
                per_host=[median([workers[h][i,a,mode][metric]-workers[h][i,b,mode][metric] for i in range(BLOCKS)]) for h in range(HOSTS)]
                effects[a+b+"/"+mode+"/"+metric]=estimate(per_host,t95)
    sufficient=all(r["low"]>=-MARGIN and r["high"]<=MARGIN for r in perturbation.values())
    return dict(run=next(iter(references))[1],visits=len(workers)*BLOCKS*6,comparable=sufficient,margin_ms=MARGIN,
                perturbation=perturbation,effects=effects,process_start_bounds_ms=roles)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--host",type=int,choices=range(HOSTS))
    group.add_argument("--review",type=Path,nargs=HOSTS)
    args=parser.parse_args()
    if args.review: print(json.dumps(review(args.review)))
    else: collect(args.host)
