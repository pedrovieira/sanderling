#!/usr/bin/env python3
"""Link the same application objects twice, with one ordering flag on the second link."""
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

from check_native_layout import symbols


def arguments(args):
    for arg in args:
        if arg.startswith("@"):
            yield from arguments(shlex.split(Path(arg[1:]).read_text()))
        else:
            yield arg


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def code_hash(image, folder):
    code = folder / "section.bin"
    # Supplying an output ELF keeps the input untouched.
    copy = folder / "elf-copy"
    subprocess.run(["objcopy", "--dump-section", f".text={code}", image, copy], check=True)
    result = digest(code)
    copy.unlink()
    code.unlink()
    return result


def main():
    args = sys.argv[1:]
    options = list(arguments(args))
    output_args = [i for i, opt in enumerate(options) if opt == "-o"]
    if len(output_args) != 1:
        raise ValueError("Could not identify the single output of the final link")
    exe = Path(options[output_args[0] + 1]).resolve()
    root = Path(os.environ["PAIR_ROOT"])
    folder = root / "pair-evidence"
    folder.mkdir()
    command = ["cc", *args]
    subprocess.run(command, check=True)
    base = folder / "ordinary.unstripped"
    shutil.copyfile(exe, base)
    default_hash = code_hash(base, folder)
    subprocess.run(command, check=True)
    if code_hash(exe, folder) != default_hash:
        raise RuntimeError("Repeating the identical native link changed the code section")
    checker = Path(__file__).with_name("check_native_layout.py").resolve()
    for mode in ("prepare", "compare"):
        if mode == "compare":
            subprocess.run([*command, f"-Wl,--symbol-ordering-file={folder / 'link.order'}"], check=True)
        subprocess.run([sys.executable, checker, mode, exe, root / "training", folder], check=True)
    ordered = symbols(exe)
    unordered = symbols(base)
    names = (folder / "link.order").read_text().splitlines()
    both = [k for k in names if k in ordered and k in unordered]
    # Compare adjacent ordering relations, independent of any global address shift.
    pairs = [(a, b) for a, b in zip(both, both[1:]) if unordered[a] != unordered[b] and ordered[a] != ordered[b]]
    flipped = sum((unordered[a] < unordered[b]) != (ordered[a] < ordered[b]) for a, b in pairs)
    new_hash = code_hash(exe, folder)
    if flipped < 50 or default_hash == new_hash:
        raise ValueError(f"Only {flipped} relative placements changed")
    receipt = dict(repeated_link_text_sha256=default_hash, ordered_text_sha256=new_hash,
                   matched_adjacent=len(pairs), reversed_pairs=flipped,
                   command_sha256=sha256(os.fsencode(shlex.join(command))).hexdigest())
    (folder/"pair.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(receipt, flush=True)


if __name__ == "__main__":
    main()
