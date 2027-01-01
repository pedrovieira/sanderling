"""Attribute driver GL_TIME_ELAPSED queries by CPU submission time. No score is recorded."""
from bisect import bisect_right
from collections import Counter
from contextlib import ExitStack
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading

from bench_speedometer import Browser, Page, REVISION, Server, export, require
from preview28_release import PREVIEW28_INPUTS
from review_gap47 import times
from trace_gap47 import collect

SOURCE = "99afdbace9357b4a6a0c6421873caefa40a10015"
BASE = "20414e41bef50aa37f29c55dc0534ff372273e28"


def record(root):
    require(sys.platform=="linux" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted","Hosted only")
    profile=root/"profile"
    profile.mkdir()
    app=Path("output/sanderling").resolve(strict=True)
    require(sha256(app.read_bytes()).hexdigest()==(root/"binary.sha256").read_text().split()[0],"Observer identity")
    resources={}
    for name,expected in PREVIEW28_INPUTS["resources"].items():
        src=Path("source")/("packaging/extensions.txt" if name=="extensions/README.txt" else name)
        destination=app.parent/name
        destination.parent.mkdir(exist_ok=True)
        shutil.copyfile(src,destination)
        resources[name]=sha256(destination.read_bytes()).hexdigest()
        require(resources[name]==expected,"Ordinary resource "+name)
    (root/"resources.json").write_text(json.dumps(resources))
    with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
        expected=export(Path("benchmark"),Path(temp))
        server=stack.enter_context(Server(("127.0.0.1",0),lambda *args:Page(*args,directory=temp)))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        stack.callback(server.shutdown)
        env=dict(os.environ,SANDERLING_OBSERVE_GL_PASSES="1",SANDERLING_PAGE_ERRORS=str((profile/"child.log").resolve()))
        for k in ("J8_TRACE_JIT","J8_ADAPTIVE_JIT","SANDERLING_SLOW_STEPS","SANDERLING_PROCESSES"):
            env.pop(k,None)
        proc=stack.enter_context(subprocess.Popen([str(app),"--mcp","--show"],stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,stderr=stack.enter_context((profile/"browser.log").open("wb")),
            text=True,encoding="utf8",env=env))
        try:
            browser=Browser(proc)
            url=f"http://127.0.0.1:{server.server_port}/"
            browser.call("open",url=url)
            title,where,*size=browser.evaluate("[document.title,location.href,innerWidth,innerHeight,devicePixelRatio]")
            require(title=="Speedometer 3.1" and where.split("#")[0]==url and size==[1280,900,1],"Viewport")
            browser.viewport=size
            browser.check_focus()
            (profile/"viewport.json").write_text(json.dumps(size))
            collect(browser,expected,profile)
        finally:
            proc.stdin.close()
            proc.wait(timeout=40)
        require(proc.returncode==0 and all(b"panicked at" not in p.read_bytes() for p in profile.glob("*.log")),"Observer exit")


def review(root):
    read=lambda p:(root/p).read_bytes()
    require(read("revision.txt").decode().strip()==SOURCE and read("parent.txt").decode().strip()==BASE
            and read("benchmark.txt").decode().strip()==REVISION,"Pinned source")
    require(json.loads(read("resources.json"))==PREVIEW28_INPUTS["resources"] and
            read("inputs.sha256").decode().split()==[PREVIEW28_INPUTS["lock"],"Cargo.lock",PREVIEW28_INPUTS["profile"],"packaging/profile/often.profdata.xz"]
            and json.loads(read("profile/viewport.json"))==[1280,900,1],"Inputs")
    intervals,wall,quality=times(read)
    starts=[r[0] for r in intervals]
    offset=sum(json.loads(read("profile/offsets.json")))//2
    devices={}
    frames=set()
    used=Counter()
    elapsed=Counter()
    windows=set()
    total_queries=total_requests=capped=in_queries=in_frames=0
    for path in sorted((root/"profile").glob("*.log")):
        for line in path.read_text(errors="replace").splitlines():
            if line.startswith("WR_PASS_DEVICE\t"):
                _,pid,supported,renderer,version=line.split("\t")
                require(supported=="true","Driver query support")
                devices[pid]=dict(renderer=renderer,version=version)
            if not line.startswith("WR_PASS\t"):
                continue
            _,pid,frame,total,*queries=line.split("\t")
            total=int(total)
            require(pid in devices and re.fullmatch(r"GpuFrameId\(\d+\)",frame) and (pid,frame) not in frames
                    and len(queries)==min(total,256),"Frame queries")
            frames.add((pid,frame))
            capped+=total>len(queries)
            total_queries+=len(queries)
            total_requests+=total
            matched=False
            last_submission=0
            for query in queries:
                when,duration,tag=query.split("|")
                when,duration=int(when)-offset,int(duration)
                require(tag and when>=last_submission and 0<=duration,"Driver query record")
                last_submission=when
                k=bisect_right(starts,when)-1
                if k<0 or when>=intervals[k][1]:
                    continue
                _,_,suite,iteration,action,phase=intervals[k]
                used[suite,phase,tag]+=1
                elapsed[suite,phase,tag]+=duration
                windows.add((suite,iteration,action,phase))
                in_queries+=1
                matched=True
            in_frames+=matched
    require(devices and total_queries>100 and in_queries>100 and in_frames>50 and sum(elapsed.values())>0
            and len({s for s,p,t in used})>=15,"Insufficient driver time observations")
    actions=Counter()
    for (s,i,a,p),n in wall.items():
        actions[s]+=n
    tags=sorted({t for s,p,t in used})
    with (root/"gpu-passes.csv").open("w",newline="") as f:
        w=csv.writer(f)
        w.writerow(["scope","phase","pass","queries","driver_ns","driver_ms_per_100_action_ms"])
        for suite in ["equal-suite",*sorted(actions)]:
            suites=actions if suite=="equal-suite" else [suite]
            for phase in ("sync","async"):
                for tag in tags:
                    values=[elapsed[s,phase,tag] for s in suites]
                    if any(values):
                        w.writerow([suite,phase,tag,sum(used[s,phase,tag] for s in suites),sum(values),
                                    round(sum(100*elapsed[s,phase,tag]/actions[s] for s in suites)/len(suites),8)])
    results=dict(**quality,devices=devices,frames_received=len(frames),frames_capped=capped,
                 driver_queries=total_queries,requested_queries=total_requests,
                 in_window_queries=in_queries,frames_with_in_window_queries=in_frames,phases_with_submissions=len(windows))
    (root/"gpu-quality.json").write_text(json.dumps(results,indent=2)+"\n")
    print(results,flush=True)


if __name__=="__main__":
    mode,folder=sys.argv[1:]
    if mode=="record":
        record(Path(folder))
    elif mode=="review":
        review(Path(folder))
    else:
        raise ValueError(mode)
