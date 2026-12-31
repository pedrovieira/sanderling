"""Account for script-thread CPU inside unchanged pricing and aggregation work on Linux."""
import argparse
from bisect import bisect_left
from hashlib import file_digest
from http.server import HTTPServer
from itertools import permutations
import gzip
import json
import math
import os
from pathlib import Path
from statistics import mean
import subprocess
import threading
import time

from bench_engine import workload
from bench_jit import Page
from trace_linux import threads


HASHES = {"W":"3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6",
          "Y":"89445ba024e19e334d598265b0f10dfae26e6a68c0885f7120d101c12c0517dd",
          "M":"1e5f66a2672a4d20c78640e2f82dce31c45e7439089ba93a4fcd71f0980c482d"}
OUT = Path("accounting")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n")


def fixture(page):
    html, phases, expected = workload(page)
    if page == "reports":
        old = b"document.title=JSON.stringify([[performance.now()-t,value]]);"
        new = b"const end=performance.now();document.title=JSON.stringify([performance.timeOrigin,[[t,end,value]]]);"
    else:
        old = b"document.title=JSON.stringify([[cold,first],[performance.now()-began,digest]]);"
        new = b"const end=performance.now();document.title=JSON.stringify([performance.timeOrigin,[[start,start+cold,first],[began,end,digest]]]);"
    require(html.count(old) == 1, "The workload changed")
    document = html.replace(b"<script>", b'<script src="/before.js"></script><script>', 1).replace(old, new)
    return document + b'<script src="/after.js"></script>', phases, expected


class HeldPage(Page):
    def do_GET(self):
        if self.path == "/before.js":
            self.server.requested.set()
            if not self.server.release.wait(20):
                return self.send_error(503)
        if self.path in ("/before.js", "/after.js"):
            if self.path == "/after.js":
                time.sleep(.025)
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        super().do_GET()


def script_task(parent):
    for _ in range(100):
        hit = [(pid, tid) for pid, tid, name in threads(parent) if name.startswith("Script#")]
        if hit:
            require(len(hit) == 1, f"Ambiguous script threads {hit}")
            return hit[0]
        time.sleep(.01)
    raise RuntimeError("Could not identify the script thread")


def observe(handle, stop, rows):
    while not stop.is_set():
        before = time.time_ns()
        try:
            raw = os.pread(handle.fileno(), 128, 0)
        except ProcessLookupError:
            break
        after = time.time_ns()
        if not raw:
            break
        rows.append([(before+after)//2, *map(int, raw.split()), after-before])
        stop.wait(.001)


def boundary(rows, stamps, target):
    i = bisect_left(stamps, target)
    require(0 < i < len(rows), f"Unbracketed phase at {target}")
    a, b = rows[i-1], rows[i]
    weight = (target-a[0])/(b[0]-a[0])
    point = [lo+(hi-lo)*weight for lo,hi in zip(a[1:3], b[1:3])]
    return a, b, point


def account(rows, start, end):
    times = [r[0] for r in rows]
    a,b,first = boundary(rows,times,start)
    c,d,last = boundary(rows,times,end)
    return dict(cpu_ms=(last[0]-first[0])/1e6, runqueue_ms=(last[1]-first[1])/1e6,
                cpu_lower_ms=max(0,c[1]-b[1])/1e6, cpu_upper_ms=(d[1]-a[1])/1e6,
                bracket_ms=max(b[0]-a[0],d[0]-c[0])/1e6)


def visit(server, exe, page, sample):
    data, phases, answers = fixture(page)
    server.pages = {"/suite": data}
    server.requested = threading.Event()
    server.release = threading.Event()
    url = f"http://127.0.0.1:{server.server_port}/suite"
    ticks = []
    stop = threading.Event()
    before = time.time_ns()-time.monotonic_ns()
    with subprocess.Popen([exe, "--measure", url], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            require(server.requested.wait(20), "No request for the document")
            pid, tid = script_task(proc.pid)
            path = Path(f"/proc/{pid}/task/{tid}/schedstat")
            with path.open("rb", buffering=0) as handle:
                thread = None
                if sample:
                    thread = threading.Thread(target=observe, args=(handle,stop,ticks))
                    thread.start()
                try:
                    time.sleep(.035)
                    server.release.set()
                    out, err = proc.communicate(timeout=45)
                finally:
                    stop.set()
                    if thread:
                        thread.join()
        finally:
            server.release.set()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    require(proc.returncode == 0 and b"panicked at" not in err, f"Browser failed: {err[-700:]!r}")
    delta = time.time_ns()-time.monotonic_ns()-before
    require(abs(delta)<2_000_000, "Monotonic clock moved during capture")
    raw = json.loads(out)
    origin, windows = json.loads(raw["title"])
    require([r[2] for r in windows] == answers, f"Incorrect {page} answer")
    results = {}
    for key,(lo,hi,_) in zip(phases,windows,strict=True):
        require(hi>lo>=0,"Invalid phase")
        row = {"elapsed_ms":hi-lo}
        if sample:
            row.update(account(ticks, round((origin+lo)*1e6), round((origin+hi)*1e6)))
        results[key] = row
    return dict(clock_drift_ns=delta, pid=pid, tid=tid, title=raw["title"], data=results, ticks=ticks)


def plan(host):
    orders = list(permutations("WYM"))
    for block in range(6):
        for page in (["reports","pricing"] if (host+block)%2 else ["pricing","reports"]):
            for sample in ([True,False] if (host+block)%2 else [False,True]):
                order = orders[(block+host)%6]
                for label in order if sample else order[::-1]:
                    yield block,page,sample,label


def run(host):
    require(os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted", "Requires a hosted Linux VM")
    OUT.mkdir()
    apps = {k:Path("engines",k,"sanderling").resolve() for k in HASHES}
    for k,path in apps.items():
        with path.open("rb") as f:
            require(file_digest(f,"sha256").hexdigest()==HASHES[k],"Wrong binary for "+k)
    for name in ("J8_TRACE_JIT","J8_ADAPTIVE_JIT","SANDERLING_PROCESSES","SANDERLING_SLOW_STEPS"):
        require(name not in os.environ,"Unexpected diagnostic setting "+name)
    for p in ["pricing","reports"]:
        (OUT/(p+".html")).write_bytes(fixture(p)[0])
    with HTTPServer(("127.0.0.1",0),HeldPage) as server, gzip.open(OUT/"visits.jsonl.gz","wt") as log:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            for block,page,sample,label in plan(host):
                record=visit(server,apps[label],page,sample)
                log.write(json.dumps(dict(block=block,page=page,sampled=sample,label=label,**record),separators=(",",":"))+"\n")
                log.flush()
        finally:
            server.shutdown()
    save(OUT/"receipt.json",dict(host=host,binaries=HASHES))


def interval(effects):
    avg=mean(effects)
    half=4.302653*math.sqrt(sum((v-avg)**2 for v in effects)/6)
    return [100*math.expm1(v) for v in (avg,avg-half,avg+half)]


def review(paths):
    rows=[]
    for folder in paths:
        receipt=json.loads((folder/"receipt.json").read_bytes())
        host=receipt["host"]
        require(receipt["binaries"]==HASHES,"Wrong receipt")
        for p in ["pricing","reports"]:
            require((folder/(p+".html")).read_bytes()==fixture(p)[0],"Fixture mismatch")
        with gzip.open(folder/"visits.jsonl.gz","rt") as log:
            records=[json.loads(s) for s in log]
        require([(r["block"],r["page"],r["sampled"],r["label"]) for r in records]==list(plan(host)), "Missing or reordered visit")
        for r in records:
            _,phases,answers=fixture(r["page"])
            origin,marks=json.loads(r["title"])
            require([m[2] for m in marks]==answers,"Wrong answer")
            for phase,(lo,hi,_) in zip(phases,marks,strict=True):
                result={"elapsed_ms":hi-lo}
                if r["sampled"]:
                    result.update(account(r["ticks"],round((origin+lo)*1e6),round((origin+hi)*1e6)))
                require(result==r["data"][phase],"Timing reconstruction failed")
                rows.append(dict(host=host,block=r["block"],label=r["label"],phase=phase,sampled=r["sampled"],**result))
    require({x["host"] for x in rows}=={0,1,2},"Wrong host set")
    summary={"queue_observed":any(x.get("runqueue_ms",0)>0 for x in rows)}
    for phase in ["calls","repeated","metrics"]:
        subset=[x for x in rows if x["phase"]==phase]
        for key in HASHES:
            items=[x for x in subset if x["label"]==key and x["sampled"]]
            summary[f"{key}/{phase}/mean_ms"]={metric:mean(x[metric] for x in items)
                        for metric in ("elapsed_ms","cpu_ms","runqueue_ms","cpu_lower_ms","cpu_upper_ms","bracket_ms")}
            summary[f"{key}/{phase}/largest_bracket_ms"]=max(x["bracket_ms"] for x in items)
            lookup={(x["host"],x["block"],x["sampled"]):x["elapsed_ms"] for x in subset if x["label"]==key}
            effects=[mean(math.log(lookup[h,b,True]/lookup[h,b,False]) for b in range(6)) for h in range(3)]
            summary[f"{key}/{phase}/sampler_elapsed_effect_pct"]=interval(effects)
        for sample in (False,True):
            for lhs,rhs in [("M","Y"),("M","W"),("Y","W")]:
                for metric in (["elapsed_ms","cpu_ms"] if sample else ["elapsed_ms"]):
                    lookup={(x["host"],x["block"],x["label"]):x[metric] for x in subset if x["sampled"]==sample}
                    effects=[mean(math.log(lookup[h,b,lhs]/lookup[h,b,rhs]) for b in range(6)) for h in range(3)]
                    summary[f"{lhs}/{rhs}/{phase}/{metric}/sampled={sample}"]=interval(effects)
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--host",type=int,choices=range(3))
    mode.add_argument("--review",type=Path,nargs=3)
    args=parser.parse_args()
    if args.review: review(args.review)
    else: run(args.host)
