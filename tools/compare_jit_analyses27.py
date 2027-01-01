"""Attach differential register analysis to a disposable copy of the pinned shipping compiler."""
from pathlib import Path
import subprocess

SOURCE = Path("source")
FACTS = "js/crates/j8cranelift/src/facts.rs"
STOCK = "9b0a91640b2799a2930e94f52d353e6ca477ba76"
LIVENESS = "d9ed5e6977df00fe94768c5c070dfd92670c1115"
EDGES = "5c691fe8c9092ca022febd0d32b34de994f4f02c"


def read(revision):
    return subprocess.check_output(["git", "-C", SOURCE, "show", f"{revision}:{FACTS}"], text=True)


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected one match for {old!r}")
    return text.replace(old, new)


def main():
    baseline = read(STOCK)
    assert (SOURCE / FACTS).read_text() == baseline
    liveness = read(LIVENESS)
    start = "pub fn unused("
    trial_live = once(liveness[liveness.index(start):], start, "fn unused_candidate(")
    edges = read(EDGES)
    trial_facts = edges[edges.index("    fn branch("):edges.index("/// The registers of no use")]
    trial_facts = once(trial_facts, "fn branch(", "fn branch_candidate(")
    trial_facts = once(trial_facts, "facts.branch(w)", "facts.branch_candidate(w)")
    trial_facts = once(trial_facts, "pub fn at_starts(", "fn at_starts_candidate(")
    # The meet operation belongs to both copies.
    first = trial_facts.index("    fn meet(")
    end = trial_facts.index("    fn at_starts_candidate(", first)
    trial_facts = trial_facts[:first] + trial_facts[end:]
    observer = Path(__file__).with_suffix(".rs").read_text()
    with (SOURCE / FACTS).open("a") as out:
        out.write("\nuse std::borrow::Cow;\nimpl Facts {\n" + trial_facts)
        out.write("\n" + trial_live + "\n" + observer + "\n")
    lowering = SOURCE / "js/crates/j8cranelift/src/script.rs"
    original = """let facts = Facts::at_starts(source, &starts, &jumps, roots);
        let unused = crate::facts::unused(source, &starts, &jumps);"""
    lowering.write_text(once(lowering.read_text(), original,
                             "let (facts, unused) = crate::facts::measure(source, &starts, &jumps, roots);"))


if __name__ == "__main__":
    main()
