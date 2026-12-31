"""One hosted run on upstream files, with user CPU call chains. Retain no score."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from bench_speedometer import Browser, Page, REVISION, Server, export
from trace_linux import threads, timeline
from review_gap47 import PERIOD, REV, SP, require


def write(path, value):
    path.write_text(json.dumps(value,indent=2))


def record(proc, output):
    for _ in range(100):
        groups = {pid for pid,_,name in threads(proc.pid) if name.startswith("Script#")}
        if groups or proc.poll() is not None:
            break
        time.sleep(.025)
    require(len(groups)==1, "Expected one browser content process")
    perf = Path(os.environ["PERF"]).resolve(strict=True)
    require(perf.name=="perf" and perf.is_relative_to("/usr/lib") and perf.stat().st_uid==0,
            "Expected the system profiler")
    # cpu-clock is in ns, so -c yields a fixed-period rather than adaptive sample stream.
    # fp records the kernel-unwound PCs. No copied userspace stack contents.
    pid = groups.pop()
    args = ["sudo","-n",str(perf),"record","--clockid","mono","-e","cpu-clock:u",
            "-c",str(PERIOD),"--call-graph","fp","-p",str(pid),"-o","-"]
    write(output/"recorder.json",dict(pid=pid,args=args,method="fp",period=PERIOD))
    with open("capture.perf","xb") as raw, (output/"recorder.log").open("wb") as err:
        rec = subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=raw,stderr=err)
    time.sleep(.5)
    require(rec.poll() is None,"Failed to attach profiler")
    return rec


def collect(browser, expected, profile):
    start = time.time_ns()-time.monotonic_ns()
    browser.evaluate('document.querySelector(".start-tests-button").click(); true')
    limit = time.monotonic()+900
    while time.monotonic() < limit:
        time.sleep(12)
        browser.check_focus()
        state,progress = browser.evaluate('[location.hash,document.getElementById("info-progress").textContent]')
        if state=="#summary":
            break
        print(progress,flush=True)
    else:
        raise TimeoutError("No benchmark completion")
    write(profile/"offsets.json",[start,time.time_ns()-time.monotonic_ns()])
    timeline(browser,profile)
    count = browser.evaluate("benchmarkClient._measuredValuesList.length")
    require(count==10,"Expected ten iterations")
    rows=[]
    for i in range(count):
        # Retrieve only the tests and durations.
        tests=json.loads(browser.evaluate(f"JSON.stringify(benchmarkClient._measuredValuesList[{i}].tests)"))
        require(list(tests)==list(expected),"Wrong suite order")
        for s,row in tests.items():
            require(list(row["tests"])==expected[s],"Wrong action list")
        rows.append(dict(tests=tests))
    write(profile/"raw.json",rows)
    write(profile/"expected.json",expected)


def main(app):
    require(sys.platform=="linux" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted","Hosted Linux only")
    out=Path("results")
    require((out/"revision.txt").read_text().strip()==REV and REVISION==SP,"Wrong source")
    profile=out/"profile"
    profile.mkdir()
    with tempfile.TemporaryDirectory() as root:
        expected=export(Path("benchmark"),Path(root))
        def serve(*args):
            return Page(*args,directory=root)
        with Server(("127.0.0.1",0),serve) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            env=dict(os.environ,SANDERLING_PAGE_ERRORS=str((profile/"child.log").resolve()))
            for key in ("J8_TRACE_JIT","J8_ADAPTIVE_JIT","SANDERLING_SLOW_STEPS","SANDERLING_PROCESSES"):
                env.pop(key,None)
            with (profile/"browser.log").open("wb") as err, subprocess.Popen(
                    [str(app),"--mcp","--show"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                    stderr=err,env=env,text=True,encoding="utf8") as proc:
                rec=None
                try:
                    browser=Browser(proc)
                    url=f"http://127.0.0.1:{server.server_port}/"
                    browser.call("open",url=url)
                    rec=record(proc,out)
                    time.sleep(1)
                    title,address,*vp=browser.evaluate("[document.title,location.href,innerWidth,innerHeight,devicePixelRatio]")
                    require(title=="Speedometer 3.1" and address.split("#")[0]==url and vp==[1280,900,1],
                            "Unexpected page or viewport")
                    browser.viewport=vp
                    browser.check_focus()
                    write(profile/"viewport.json",vp)
                    collect(browser,expected,profile)
                finally:
                    proc.stdin.close()
                    try:
                        proc.wait(timeout=45)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        raise
                    if rec:
                        require(rec.wait(timeout=45)==0,"Profiler stopped with error")
                    server.shutdown()
                require(proc.returncode==0,"Browser exited with error")
    for log in profile.glob("*.log"):
        require(b"panicked at" not in log.read_bytes(),"Browser panic")


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
