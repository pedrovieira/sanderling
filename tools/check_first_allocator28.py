"""Symbolically check both register assignments on the same lowered x86-64 J8 inputs."""
import argparse
from collections import Counter
from hashlib import sha256
from http.server import HTTPServer
import json
import os
from pathlib import Path
import subprocess
from threading import Thread


REVISION="9d3661168f4a624491c423ccf55fcbd08013d512"
OUT=Path("output")
SCENES=("pricing","reports","speedometer")


def instrument():
    assert os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
    assert subprocess.check_output(["git","-C","source","rev-parse","HEAD"],text=True).strip()==REVISION
    p=Path("source/js/vendor/regalloc2/src/lib.rs")
    data=p.read_text()
    before="""        if fastalloc::supports(func, env) {
            if let Ok(output) = fastalloc::run(func, env, options.verbose_log, options.validate_ssa) {
                ctx.output = output;
                return Ok(&ctx.output);
            }
        }"""
    after="""        {
            use self::audit_std::io::Write;
            let row = |which: &str| {
                let path = self::audit_std::env::var_os("SANDERLING_REGALLOC_AUDIT").expect("diagnostic path");
                let mut file = self::audit_std::fs::OpenOptions::new().append(true).create(true).open(path).unwrap();
                let line = alloc::format!("{which} {} {} {} {}\\n", self::audit_std::process::id(), func.num_blocks(), func.num_insts(), func.num_vregs());
                file.write_all(line.as_bytes()).unwrap();
            };
            if fastalloc::supports(func, env) {
                if let Ok(output) = fastalloc::run(func, env, options.verbose_log, options.validate_ssa) {
                    let mut fast = checker::Checker::new(func, env);
                    fast.prepare(&output);
                    if let Err(err) = fast.run() { row("fast-check-failure"); panic!("single-pass dataflow: {:?}", err); }
                    let mut reference = Ctx::default();
                    ion::run(func, env, &mut reference, options.verbose_log, options.validate_ssa).expect("reference allocation");
                    let mut ion = checker::Checker::new(func, env);
                    ion.prepare(&reference.output);
                    if let Err(err) = ion.run() { row("ion-check-failure"); panic!("Ion dataflow: {:?}", err); }
                    row("both-checked");
                    ctx.output = output;
                    return Ok(&ctx.output);
                }
                row("allocation-fallback");
            } else {
                row("operand-fallback");
            }
        }"""
    assert data.count(before)==1 and data.count("extern crate alloc;")==1
    data=data.replace(before,after).replace("extern crate alloc;","extern crate alloc;\nextern crate std as audit_std;")
    p.write_text(data)
    OUT.mkdir(exist_ok=True)
    (OUT/"audit.patch").write_bytes(subprocess.check_output(["git","-C","source","diff","--","js/vendor/regalloc2/src/lib.rs"]))


def record():
    from bench_engine import workload
    from bench_jit import Page
    from bench_speedometer import run
    from navigation_controls import RESOURCES
    assert os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
    exe=Path("source/target/preview/sanderling").resolve(strict=True)
    for name,expected in RESOURCES.items():assert sha256((exe.parent/name).read_bytes()).hexdigest()==expected
    info={"source":REVISION,"executable":sha256(exe.read_bytes()).hexdigest(),"run":os.environ["GITHUB_RUN_ID"],
          "harness":os.environ["GITHUB_SHA"],"fixtures":{}}
    (OUT/"identity.json").write_text(json.dumps(info,indent=2))
    for name in SCENES:
        os.environ["SANDERLING_REGALLOC_AUDIT"]=str((OUT/(name+".events")).resolve())
        os.environ["SANDERLING_PAGE_ERRORS"]=str((OUT/(name+".content.log")).resolve())
        if name=="speedometer":
            run(exe,Path("benchmark").resolve(),OUT/"session")
            continue
        html,names,answers=workload(name)
        with HTTPServer(("127.0.0.1",0),Page) as server:
            server.pages={"/"+name:html}
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                url=f"http://127.0.0.1:{server.server_port}/{name}"
                result=subprocess.run([exe,"--measure",url],capture_output=True,check=True,timeout=120)
                (OUT/(name+".log")).write_bytes(result.stderr)
                (OUT/(name+".json")).write_bytes(result.stdout)
                row=json.loads(result.stdout)
                assert row["url"]==url and [v[1] for v in json.loads(row["title"])]==answers
                info["fixtures"][name]=[sha256(html).hexdigest(),names,answers]
            finally:
                server.shutdown();thread.join()
    (OUT/"identity.json").write_text(json.dumps(info,indent=2))


def review():
    from bench_speedometer import REVISION as SPEED, verify
    from review_combined_calls import ACTION_LIST
    meta=json.loads((OUT/"identity.json").read_bytes())
    assert meta["source"]==REVISION
    for name,expected in (("pricing",[1771685,35433700]),("reports",[[6000,1000,2000,600]])):
        assert meta["fixtures"][name][2]==expected
        assert [v[1] for v in json.loads(json.loads((OUT/(name+".json")).read_bytes())["title"])]==expected
    score=json.loads((OUT/"session/score.json").read_bytes())
    assert score["revision"]==SPEED and score["sha256"]==meta["executable"]
    raw=json.loads((OUT/"session/raw.json").read_bytes())
    labels=[(suite,list(info["tests"])) for suite,info in raw[0]["tests"].items()]
    assert sha256(json.dumps(labels).encode()).hexdigest()==ACTION_LIST
    expected=dict(labels)
    assert len(raw)==10 and abs(verify(raw,expected)-score["score"])<1e-7
    counts={}
    for name in SCENES:
        events=Counter()
        for row in (OUT/(name+".events")).read_text().splitlines():
            which,pid,blocks,insts,vregs=row.split()
            assert which in ("both-checked","operand-fallback","allocation-fallback")
            assert int(pid)>0 and int(blocks)>0 and int(insts)>=int(blocks) and int(vregs)>=0
            events[which]+=1
        assert events["both-checked"]>0, name
        counts[name]=dict(events)
    for f in OUT.rglob("*.log"):
        assert b"panicked at" not in f.read_bytes() and b"dataflow:" not in f.read_bytes()
    (OUT/"summary.json").write_text(json.dumps({"verified_actions":580,"inputs":counts},indent=2))
    print(counts)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("instrument","record","review"))
    args=parser.parse_args()
    {"instrument":instrument,"record":record,"review":review}[args.mode]()
