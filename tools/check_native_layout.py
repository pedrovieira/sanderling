"""Measure which native function entries moved after linking with the training order."""
import argparse
import gzip
import json
import subprocess
from pathlib import Path


def symbols(image):
    rows = subprocess.check_output(
        ["nm", "-n", "-S", "--defined-only", "--no-demangle", image], text=True)
    entries = {}
    duplicates = set()
    for row in rows.splitlines():
        fields = row.split(maxsplit=3)
        if len(fields) != 4 or fields[2] not in ("T", "t", "W", "w"):
            continue
        address, size = (int(value, 16) for value in fields[:2])
        if not size:
            continue
        name = fields[3]
        if name in entries and entries[name] != address:
            duplicates.add(name)
        entries[name] = address
    return {name: addr for name, addr in entries.items() if name not in duplicates}


def order(path):
    return list(dict.fromkeys(name for name in path.read_text().splitlines() if name and not name.startswith("#")))


def matched(names, table):
    return [name for name in names if name in table]


def map_symbols(image, output):
    table = symbols(image)
    with gzip.open(output, "wt") as out:
        json.dump(table, out)


def report(before, after, list_path):
    names = order(list_path)
    aligned = [name for name in names if name in before and name in after]
    if len(aligned) < 100:
        raise ValueError(f"Only {len(aligned)} comparable native function names in {list_path}")
    old = [before[name] for name in aligned]
    new = [after[name] for name in aligned]
    moved = sum(a != b for a, b in zip(old, new))
    summary = {"order_entries": len(names), "matched": len(aligned), "moved": moved, "prefixes": {}}
    for limit in (256, 1024, 4096, len(aligned)):
        if limit <= len(aligned):
            summary["prefixes"][limit] = {
                "old_entry_pages": len({address // 4096 for address in old[:limit]}),
                "new_entry_pages": len({address // 4096 for address in new[:limit]}),
            }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["prepare", "compare"])
    parser.add_argument("image", type=Path)
    parser.add_argument("training", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    old_map = args.work / "unordered-symbols.json.gz"
    training = args.training / "engineering.order"
    if args.mode == "prepare":
        map_symbols(args.image, old_map)
        with gzip.open(old_map, "rt") as src:
            names = matched(order(training), json.load(src))
        if len(names) < 100:
            raise ValueError(f"Only {len(names)} native names matched the training order")
        (args.work / "link.order").write_text("\n".join(names) + "\n")
        return
    with gzip.open(old_map, "rt") as src:
        old = json.load(src)
    new = symbols(args.image)
    data = {key: report(old, new, args.training / filename)
            for key, filename in [("four_training_pages", "engineering.order"), ("held_out_journal", "journal.order")]}
    if data["four_training_pages"]["moved"] < 100:
        raise ValueError("Fewer than 100 selected native function entry addresses changed")
    receipt = json.dumps(data, indent=2)
    (args.work / "ordering.json").write_text(receipt + "\n")
    print(receipt)


if __name__ == "__main__":
    main()
