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
        (out/(name+".js")).write_text(text)
        (out/(name+".html")).write_text('<!doctype html><meta charset="utf-8"><title>Business profile</title><body><script src="/'+name+'.js"></script>')


if __name__=="__main__":
    main()
