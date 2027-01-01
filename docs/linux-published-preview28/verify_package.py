"""Verify the published Linux archive and its contents without launching the application."""
import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
from tarfile import open as open_tar


ROOT=Path(__file__).resolve().parent


def main(file):
    metadata=json.loads((ROOT/"release.json").read_bytes())
    manifest=json.loads((ROOT/"package.json").read_bytes())
    assert metadata["tag_name"]=="v0.1.0-preview.28" and metadata["target_commitish"]=="0938709b15af6ded620d8adba2b96e307d28bf78"
    asset,=[x for x in metadata["assets"] if x["name"]==manifest["archive"]]
    checksums=(ROOT/"SHA256SUMS.txt").read_bytes()
    assert sha256(checksums).hexdigest()=="6bf8e84d99c4b04efa328748db82141fac95dd73ed6a1f674ac505ab6609c70a"
    assert asset["id"]==981502112 and asset["size"]==file.stat().st_size==49629912
    with file.open("rb") as f:
        digest=file_digest(f,"sha256").hexdigest()
    assert digest=="8bcd70f89a4ac963960200cd66ff1edcb6b63e7798f06bc1ef825914ccd19a67" and asset["digest"]=="sha256:"+digest
    assert [digest,asset["name"]] in [line.split() for line in checksums.decode().splitlines()]
    hashes={}
    with open_tar(file,"r:xz") as t:
        for m in t:
            if m.isfile():
                assert m.name not in hashes
                hashes[m.name]=file_digest(t.extractfile(m),"sha256").hexdigest()
    assert hashes==manifest["hashes"]
    prefix=manifest["archive"].removesuffix(".tar.xz")+"/"
    assert hashes[prefix+"sanderling"]=="920a8ac6790b9c375264f71034b5a39055fabf53998620b1186f89468f1c308e"
    print(len(hashes),"archived files verified")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    main(parser.parse_args().archive)
