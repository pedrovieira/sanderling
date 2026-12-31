"""Compare the published Q and W build artifacts as data. No executable is run."""
from collections import Counter
import csv
from hashlib import sha256
import json
import mmap
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tomllib


REPO = "sanderlingbrowser/sanderling"
WORKFLOW = ".github/workflows/speedometer-linux-build.yml"
PINS = {
    "Q": (52950072616, "linux-keyorder25", "3dd5b9ad376253ff7388a1f49179a49eeb7b9b41",
          "c5959a8627162732a10d40adb28c2d262196180b", "ec9928ced47f14ba062fb731c9ad7e96d687079a8803f594258b793a3f9ce075"),
    "W": (52958987957, "linux-prconfirmed25", "67f95570e1a89c15f286cd454dc18437bd037431",
          "45c4b10be6f8ce4ddcad5684e91c78c9f7a8ad81", "a7205d81debfd2a96c7b0b5b8265705b32691c3393979b09f82a7f417dc0348c"),
}
INPUTS = {"Cargo.lock": "3f4032871a251642411c4dbbe04a54a7be7439e48a71830e233b6b695656b13e",
          "packaging/profile/often.profdata.xz": "5d1f39039891eed60e5808f94e8c748a3fa11eb7ae25f6c620c2d86178a6da63"}
RUST = "09a4ad6b65feb4e363c5625faf96a1e53db026b5"
OUT = Path("elf43")


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def run(*args):
    return subprocess.check_output(args, text=True, encoding="utf8")


def table(name, rows):
    with (OUT / (name + ".csv")).open("x", newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=rows[0].keys())
            w.writeheader()
            w.writerows(rows)


def artifacts(label):
    run_id, artifact, ci, rev, digest = PINS[label]
    meta = json.loads(run("gh", "api", f"repos/{REPO}/actions/runs/{run_id}"))
    require(meta["id"] == run_id and meta["head_sha"] == ci and meta["path"] == WORKFLOW
            and meta["repository"]["full_name"] == REPO, f"Wrong {label} run")
    dst = Path(os.environ["RUNNER_TEMP"]) / ("elf43-" + label)
    dst.mkdir()
    subprocess.run(["gh", "run", "download", str(run_id), "-R", REPO, "-n", artifact, "-D", dst], check=True)
    for file in ("revision.txt", "builds.sha256", "rust.txt", "inputs.sha256"):
        (OUT / f"{label}-{file}").write_bytes((dst / file).read_bytes())
    require((dst / "revision.txt").read_text().strip() == rev, "Revision mismatch")
    inputs = dict(line.split()[::-1] for line in (dst / "inputs.sha256").read_text().splitlines())
    rust = (dst / "rust.txt").read_text()
    require(inputs == INPUTS and f"commit-hash: {RUST}" in rust, "Different compiler or inputs")
    builds = dict(line.split()[::-1] for line in (dst / "builds.sha256").read_text().splitlines())
    require(builds["sanderling"] == digest, "Wrong build receipt")
    app = dst / "sanderling"
    with app.open("rb") as f:
        binary = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    require(sha256(binary).hexdigest() == digest, f"Unexpected {label} image")
    info = dict(run=run_id, artifact=artifact, attempt=meta["run_attempt"], status=meta["status"],
                conclusion=meta["conclusion"], workflow_commit=ci, source=rev, bytes=len(binary),
                sha256=digest, debug_file_present=(dst / "sanderling.debug").is_file(),
                debug_receipt=builds.get("sanderling.debug"))
    return app, binary, info


def sources():
    q, w = [p[3] for p in PINS.values()]
    subprocess.run(["git", "fetch", "--no-tags", "--filter=blob:none", "--depth=1", "origin", q, w], check=True)
    changed = run("git", "diff", "--name-only", "--no-renames", q, w, "--")
    (OUT / "source-differences.txt").write_text(changed)
    by_folder = Counter(p.split("/")[0] for p in changed.splitlines())
    repo = {}
    for label, (_, _, _, rev, _) in PINS.items():
        root = run("git", "ls-tree", rev)
        (OUT / (label + "-tree.txt")).write_text(root)
        package = tomllib.loads(run("git", "show", rev + ":Cargo.toml"))["package"]
        repo[label] = dict(package=package["name"], version=package["version"])
        lines = []
        for name in ("build.rs", "src/identity.rs", "src/updates.rs", "src/agent/mcp.rs",
                     "packaging/profile/wrapper.rs"):
            text = run("git", "show", rev + ":" + name)
            for n, line in enumerate(text.splitlines(), 1):
                if re.search(r"CARGO_PKG_VERSION|SANDERLING_RELEASE|--icf=all|metadata=", line):
                    lines.append(f"{name}:{n}   {line.strip()}")
        (OUT / f"{label}-version-source.txt").write_text("\n".join(lines) + "\n")
    return dict(changed_paths=by_folder, packages=repo)


def data_record(blob, offset, size):
    require(offset + size <= len(blob), "ELF file range mismatch")
    return dict(offset=offset, size=size, sha256=sha256(memoryview(blob)[offset:offset+size]).hexdigest())


def elf(label, path, blob, package):
    # The only supported format here is the two pinned ELF64 little-endian x86-64 files.
    h = struct.unpack_from("<16sHHIQQQIHHHHHH", blob)
    require(h[0][:6] == b"\x7fELF\x02\x01" and h[2] == 62 and h[9] == 56 and h[11] == 64
            and 0 < h[13] < h[12], "Unexpected ELF type or tables")
    report = run("readelf", "-W", "-h", "-l", "-S", "-n", path)
    (OUT / f"{label}-readelf.txt").write_text(report)
    ident = re.findall(r"Build ID: ([a-f0-9]+)", report)
    segments, sections = {}, {}
    for i in range(h[10]):
        typ, flags, off, va, pa, filesz, memsz, align = struct.unpack_from("<IIQQQQQQ", blob, h[5]+56*i)
        if typ != 1:
            continue
        require(memsz >= filesz, "Invalid PT_LOAD size")
        mode = "".join(letter if flags & bit else "-" for bit, letter in ((4, "R"), (2, "W"), (1, "X")))
        segments[len(segments)] = dict(**data_record(blob, off, filesz), header=i, flags=mode,
                                      vaddr=va, paddr=pa, memsz=memsz, zero_fill=memsz-filesz, align=align)
    sh = [struct.unpack_from("<IIQQQQIIQQ", blob, h[6]+64*i) for i in range(h[12])]
    name_off, name_len = sh[h[13]][4:6]
    names = blob[name_off:name_off+name_len]
    for n, entry in enumerate(sh[1:], 1):
        name, typ, flags, va, off, size, _, _, align, _ = entry
        key = names[name:names.index(b"\0", name)].decode()
        if not key or key in sections:
            key += "@" + str(n)
        payload = data_record(blob, off, size) if typ != 8 else dict(offset=off, size=size, sha256="")
        sections[key] = dict(**payload, index=n, vaddr=va, flags=flags, type=typ, align=align)
    require(segments and ".text" in sections and ".rodata" in sections, "Missing image data")
    details = dict(entry=h[4], build_ids=ident, static_symbol_table=".symtab" in sections)
    if ".comment" in sections:
        sec = sections[".comment"]
        details["comment"] = blob[sec["offset"]:sec["offset"]+sec["size"]].rstrip(b"\0").decode("utf8", "replace").split("\0")
    marker = f"Sanderling/{package['version']} Firefox/"
    details["rodata_markers"] = {}
    sec = sections[".rodata"]
    for needle in [marker, *(spec[3] for spec in PINS.values())]:
        offset = blob.find(needle.encode(), sec["offset"], sec["offset"]+sec["size"])
        details["rodata_markers"][needle] = offset if offset >= 0 else None
    note = sections.get(".note.gnu.build-id")
    for seg in segments.values():
        start = seg["offset"]
        end = start + seg["size"]
        seg["sha256_without_id_note"] = seg["sha256"]
        if note and start <= note["offset"] and note["offset"]+note["size"] <= end:
            h = sha256(memoryview(blob)[start:note["offset"]])
            h.update(bytes(note["size"]))
            h.update(memoryview(blob)[note["offset"]+note["size"]:end])
            seg["sha256_without_id_note"] = h.hexdigest()
    return segments, sections, details


def compare(q, w, images):
    rows = []
    for name in dict.fromkeys([*q, *w]):
        left, right = q.get(name), w.get(name)
        row = dict(name=name)
        for k in (left or right):
            row["Q_"+k], row["W_"+k] = (left or {}).get(k), (right or {}).get(k)
        row.update(metadata_equal=False, file_equal=None, first_diff=None, unequal_bytes=None)
        if left and right:
            row["metadata_equal"] = all(left[k] == right[k] for k in left if not k.startswith("sha256"))
            if left["sha256"] and right["sha256"]:
                row["file_equal"] = left["sha256"] == right["sha256"]
                n, m = left["size"], right["size"]
                if row["file_equal"]:
                    row["unequal_bytes"] = 0
                else:
                    # Compare at matching relative offsets, including any longer tail.
                    count = abs(m-n)
                    a, b = left["offset"], right["offset"]
                    for pos in range(0, min(n, m), 1 << 20):
                        end = min(n, m, pos + (1 << 20))
                        x, y = images["Q"][a+pos:a+end], images["W"][b+pos:b+end]
                        if x == y:
                            continue
                        if row["first_diff"] is None:
                            row["first_diff"] = pos + next(i for i, (u, v) in enumerate(zip(x, y)) if u != v)
                        count += sum(u != v for u, v in zip(x, y))
                    if row["first_diff"] is None:
                        row["first_diff"] = min(n, m)
                    row["unequal_bytes"] = count
        rows.append(row)
    return rows


def exported(path, image, text):
    candidates = {}
    for line in run("readelf", "-W", "--dyn-syms", path).splitlines():
        fields = line.split()
        if len(fields) < 8 or fields[3] not in {"FUNC", "IFUNC"} or fields[4] not in {"GLOBAL", "WEAK"}:
            continue
        if fields[6] != str(text["index"]) or fields[5] not in {"DEFAULT", "PROTECTED"}:
            continue
        address, name = int(fields[1], 16), fields[7]
        size = int(fields[2], 16 if fields[2].startswith("0x") else 10)
        start = address - text["vaddr"]
        if start >= 0 and size > 0 and start + size <= text["size"]:
            rec = data_record(image, text["offset"]+start, size)
            candidates[name] = dict(**rec, vaddr=address) if name not in candidates else None
    return {k: v for k, v in candidates.items() if v}


def main():
    require(sys.platform == "linux" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.getenv("GITHUB_REPOSITORY") == REPO, "Requires a hosted Linux runner in the project")
    OUT.mkdir()
    record = dict(harness=os.environ["GITHUB_SHA"], binutils=run("readelf", "--version").splitlines()[0],
                  inputs=sources(), builds={})
    images, segments, sections, funcs = {}, {}, {}, {}
    for label in PINS:
        path, images[label], receipt = artifacts(label)
        segments[label], sections[label], info = elf(label, path, images[label], record["inputs"]["packages"][label])
        funcs[label] = exported(path, images[label], sections[label][".text"])
        record["builds"][label] = dict(**receipt, **info, sized_exports=len(funcs[label]))
    require((OUT / "Q-rust.txt").read_bytes() == (OUT / "W-rust.txt").read_bytes(), "Rust manifests differ")
    loads = compare(segments["Q"], segments["W"], images)
    parts = compare(sections["Q"], sections["W"], images)
    table("segments", loads)
    table("sections", parts)
    both = sorted(funcs["Q"].keys() & funcs["W"].keys(), key=lambda k: (funcs["Q"][k]["offset"], k))
    exported_q, exported_w = ({k: funcs[label][k] for k in both} for label in PINS)
    exports = compare(exported_q, exported_w, images)
    changed = [row for row in exports if not row["file_equal"]]
    if changed:
        table("first-export-differences", changed[:20])
    record["matched_exports"] = len(both)
    record["different_exports"] = len(changed)
    record["load_layout_equal"] = all(row["metadata_equal"] for row in loads)
    record["load_bytes_equal"] = all(row["file_equal"] for row in loads)
    record["load_bytes_equal_masking_build_id_note"] = all(
        r["Q_sha256_without_id_note"] == r["W_sha256_without_id_note"] for r in loads)
    (OUT / "summary.json").write_text(json.dumps(record, indent=2)+"\n")
    print(json.dumps(record, indent=2))
    lines = ["# Stripped Linux browser comparison", ""]
    for label, obj in record["builds"].items():
        lines.append(f"- [{label} build {obj['run']}](https://github.com/{REPO}/actions/runs/{obj['run']}) "
                     f"from [{obj['source'][:10]}](https://github.com/{REPO}/tree/{obj['source']}) "
                     f"has SHA-256 {obj['sha256']} and GNU build ID {', '.join(obj['build_ids']) or 'unavailable'}.")
    lines.extend(["", "| Range | Q bytes | W bytes | Unequal bytes | First differing byte |",
                  "|---|---:|---:|---:|---:|"])
    for r in loads + [p for p in parts if p["name"] in (".text", ".rodata", ".data.rel.ro", ".note.gnu.build-id")]:
        title = f"LOAD {r['name']} {r['Q_flags']}" if "Q_memsz" in r else r["name"]
        first = hex(r["first_diff"]) if r["first_diff"] is not None else "—"
        lines.append(f"| {title} | {r['Q_size']} | {r['W_size']} | {r['unequal_bytes']} | {first} |")
    lines.extend(["", f"Load layout matches = {record['load_layout_equal']}. "
                  f"Load bytes match after zeroing only the GNU build-ID note = {record['load_bytes_equal_masking_build_id_note']}.",
                  f"Compared {len(both)} uniquely named dynamic exports with exact extents in both text sections. "
                  f"{len(changed)} differ. " + ("The CSV lists up to 20 by Q address." if changed else
                                             "No differing function could be identified by these names."),
                  "", "The CSV files give relative offsets and SHA-256 for file-backed ranges. "
                  "A size difference counts unmatched tail bytes. Shifted code can cause many byte differences. "
                  "NOBITS sections have no file digest. Segment zero-fill sizes are separate. "
                  "The build receipts describe debug files, which are never substituted for the stripped artifacts. "
                  "These comparisons alone cannot identify the cause of a rebuild difference or establish equal performance."])
    body = "\n".join(lines)+"\n"
    (OUT / "comparison.md").write_text(body)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as log:
        log.write(body)


if __name__ == "__main__":
    main()
