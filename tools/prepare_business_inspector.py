"""Prepare standalone diagnostic pages from the existing business workloads."""
import json
from pathlib import Path
from bench_engine import CASES, REPORT_TOTALS


def main():
    out=Path("probe")
    out.mkdir(exist_ok=True)
    for name,key,answer in (("pricing","calls",1771685),("reports","metrics",REPORT_TOTALS)):
        text = f"function {name}Work() {{\n" + CASES[key] + "\n}\n"
        text += "const expected="+json.dumps(answer)+";\n"
        text += f"""window.runProbe = function runProbe(count) {{
    const start = performance.now();
    for (let i = 0; i < count; i++) {{
        const result = {name}Work();
        if (Array.isArray(expected) ? !Array.isArray(result) || result.length !== expected.length ||
            !expected.every((v,j) => result[j] === v) : result !== expected) throw Error("Incorrect {name} result");
    }}
    return JSON.stringify([count,performance.now()-start]);
}};"""
        if name=="reports":
            marker="for(let i=0;i<6000;i++){"
            assert CASES[key].count(marker)==1
            setup,work=CASES[key].split(marker)
            assert "const report=read(inputs[i%120]);" in work and "if(report!==null) add(totals,report);" in work
            text += "\nfunction batchReports(width, timed) {\n" + setup + """
    const pending=new Array(width);
    let reading=0, adding=0;
    for(let first=0;first<6000;first+=width) {
        const size=Math.min(width,6000-first);
        const before=timed ? performance.now() : 0;
        for(let j=0;j<size;j++) pending[j]=read(inputs[(first+j)%120]);
        const between=timed ? performance.now() : 0;
        for(let j=0;j<size;j++) if(pending[j]!==null) add(totals,pending[j]);
        if(timed) { reading+=between-before; adding+=performance.now()-between; }
    }
    const totalsList=[totals.daily,totals.monthly,totals.platforms.linux,totals.versions["0.1.0-preview.7"]];
    if(!expected.every((value,i)=>totalsList[i]===value)) throw Error("Incorrect batched totals");
    return [reading,adding];
}
window.runBatches = function(count,width,timed) {
    const start=performance.now();
    let reading=0, adding=0;
    for(let i=0;i<count;i++){
        const measured=batchReports(width,timed);
        reading+=measured[0]; adding+=measured[1];
    }
    return JSON.stringify([count,performance.now()-start,reading,adding]);
};
"""
        (out/(name+".js")).write_text(text)
        (out/(name+".html")).write_text('<!doctype html><meta charset="utf-8"><title>Business profile</title><body><script src="/'+name+'.js"></script>')


if __name__=="__main__":
    main()
