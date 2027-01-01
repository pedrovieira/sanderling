"""Verify the complete function and counter partition before using one ThinLTO profile."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

# Match the defining crate at the first v0 crate disambiguator.
EXECUTOR = r"^_R([^C]|C[^s])*Cs[A-Za-z0-9]+_10j8executor"


def records(path):
    lines = path.read_bytes().splitlines()
    starts = [i-1 for i, line in enumerate(lines) if line == b"# Func Hash:"]
    assert starts and starts[0] >= 0
    data = {}
    for start, end in zip(starts, [*starts[1:], len(lines)], strict=True):
        chunk = [line for line in lines[start:end] if line]
        assert len(chunk) >= 7 and chunk[1] == b"# Func Hash:" and chunk[3] == b"# Num Counters:"
        key = (chunk[0], int(chunk[2]))
        # Value-profile target order is allowed to differ when LLVM serializes a profile.
        # Compare all edge counters and preserve the original exported records for inspection.
        n = int(chunk[4])
        assert n >= 1 and chunk[5] == b"# Counter Values:" and key not in data
        counters = tuple(int(value) for value in chunk[6:6+n])
        assert len(counters) == n
        data[key] = counters
    return data


def verify(directory):
    native = records(directory / "native.txt")
    shared = records(directory / "shared.txt")
    combined = records(directory / "combined.txt")
    pattern = re.compile(EXECUTOR.encode())
    inside = {k: v for k, v in native.items() if pattern.match(k[0])}
    outside = {k: v for k, v in shared.items() if not pattern.match(k[0])}
    assert len(inside) > 10 and len(outside) > 1000
    expected = outside | inside
    assert combined == expected, (len(combined), len(expected))
    differences = sum(shared.get(k) != v for k,v in inside.items())
    assert differences > 0
    report = dict(executor_functions=len(inside), shared_functions=len(outside),
                  differing_executor_records=differences, counters=sum(map(len, expected.values())))
    (directory / "partition.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
