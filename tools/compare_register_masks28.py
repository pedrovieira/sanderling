"""Compare live-register sets on the same Preview 28 bytecode in one observer process."""
from pathlib import Path
import subprocess

from compare_jit_analyses27 import FACTS, SOURCE, once


def main():
    candidate = "86b949de0396088590d641bb81d92c7eda871fb7"
    original = (SOURCE / FACTS).read_text()
    trial = subprocess.check_output(["git", "-C", SOURCE, "show", candidate + ":" + FACTS], text=True)
    signature = "pub fn unused("
    # Inject the real production implementations into separate modules.
    before, stock = original.split(signature)
    trial = signature + trial.split(signature)[1]
    ref = stock[stock.index("    // Whether each is of use"):]
    observer = Path(__file__).with_suffix(".rs").read_text()
    with (SOURCE / FACTS).open("a") as out:
        out.write("\nmod mask_trial {\nuse super::*;\n" + trial +
                  "\npub(super) fn raw(insns: &[Insn], registers: usize, starts: &BTreeSet<usize>, jumps: &BTreeMap<usize, Vec<usize>>) -> BTreeMap<usize, Vec<usize>> {\n"
                  "    if registers <= 64 { unused_words(insns, registers, starts, jumps, [0u64]) } else { unused_words(insns, registers, starts, jumps, vec![0u64; registers.div_ceil(64)]) }\n}\n}\n")
        out.write("\nfn reference_raw(insns: &[Insn], registers: usize, starts: &BTreeSet<usize>, jumps: &BTreeMap<usize, Vec<usize>>) -> BTreeMap<usize, Vec<usize>> {\n"
                  "    const ROUNDS: usize = 8;\n    const OURS: usize = 2;\n" + ref + "\n" + observer + "\n")
    lowering = SOURCE / "js/crates/j8cranelift/src/script.rs"
    target = "crate::facts::unused(source, &starts, &jumps)"
    lowering.write_text(once(lowering.read_text(), target, "crate::facts::compare_masks(source, &starts, &jumps)"))


if __name__ == "__main__":
    main()
