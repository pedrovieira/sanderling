"""Instrument only a disposable targeted layout candidate for coverage.

Run without arguments in a separate candidate checkout before building D.
Use bench_targeted.py --coverage J D on the fixed fixture. For the unscored
browser workload, pass the captured jobs.log[.gz] here for counts instead.
The probe records static branch labels only. Never time this executable.
"""
from collections import Counter
import gzip
import json
from pathlib import Path
import re
import sys


def instrument():
    path = Path("engine/servo-layout/layout_impl.rs")
    source = path.read_text(encoding="utf8")
    if "TARGETED34 " in source:
        raise ValueError("Already instrumented")

    def edit(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"Expected one targeted query site at {old!r}")
        source = source.replace(old, new)

    def after(site, code, indent):
        edit(site, site + "\n" + " " * indent + code)

    after("let mut budget = 512usize;", 'std::eprintln!("TARGETED34 candidate");', 8)
    after("if path.len() + 2 > path.capacity() {", 'std::eprintln!("TARGETED34 deep");', 16)
    edit("budget = budget.checked_sub(1)?;", """if budget == 0 {
                    std::eprintln!("TARGETED34 wide");
                }
                budget = budget.checked_sub(1)?;""")
    after("path.push(line.base.rect());", 'std::eprintln!("TARGETED34 line");', 24)
    edit("Some(border.translate(containing.origin.to_vector()))", """match path.len() {
            0 => std::eprintln!("TARGETED34 root"),
            1 => std::eprintln!("TARGETED34 child"),
            _ => std::eprintln!("TARGETED34 nested"),
        }
        Some(border.translate(containing.origin.to_vector()))""")
    edit("return crate::query::transform_au_rectangle(", """if *offset != LayoutVector2D::zero() {
                    std::eprintln!("TARGETED34 scrolled");
                }
                return crate::query::transform_au_rectangle(""")
    edit("!self.tried_single_border_box.replace(true) &&", """{
                    let first = !self.tried_single_border_box.replace(true);
                    if !first {
                        std::eprintln!("TARGETED34 repeat");
                    }
                    first
                } &&""")
    path.write_text(source, encoding="utf8")
    print("Installed diagnostic border query markers")


def summarize(messages, *, fixture=True):
    counts = Counter(name.decode("ascii") for name in re.findall(rb"TARGETED34 ([a-z]+)", messages))
    counts["hits"] = counts["root"] + counts["child"] + counts["nested"]
    print("TARGETED34", json.dumps(counts, sort_keys=True), flush=True)
    if not counts["hits"] or counts["hits"] > counts["candidate"]:
        raise ValueError("No verified narrow queries or an incomplete trace")
    if fixture:
        missing = [s for s in ("root", "nested", "repeat", "deep", "wide") if not counts[s]]
        if missing:
            raise ValueError(f"Missing geometry coverage {missing}")
    return counts


if __name__ == "__main__":
    if len(sys.argv) == 1:
        instrument()
    else:
        log = Path(sys.argv[1])
        messages = log.read_bytes()
        summarize(gzip.decompress(messages) if log.suffix == ".gz" else messages, fixture=False)
