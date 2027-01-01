"""Resolve four known workflow archives and reconstruct the ordinary runtime resources."""
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

from pricing_frames27 import CLEAN, SOURCES, require
from preview27_cohorts import PREVIEW27_INPUTS
from wait_release_build import get

DIAGNOSTIC = (53077982669,"183a7849bd82f9e795a88da3d995852c7cd44ebc")
PACKAGES = {
    "W": (52978640310,"37c7786b6c85b54fa4012d350abc786e0b02420b","linux-linux-blended-package25"),
    "E": (53030365150,"629e312ecf5cbb7a26f04f2ecf6e9b1258c78afe","linux-j8-shared-final27"),
    "W-probe": (*DIAGNOSTIC,"frame-counter27-W"),
    "E-probe": (*DIAGNOSTIC,"frame-counter27-E"),
}


def prepare(folder):
    require(os.getenv("RUNNER_ENVIRONMENT")=="github-hosted","hosted only")
    folder.mkdir()
    hashes={}
    packages={}
    for name,(run,workflow,artifact) in PACKAGES.items():
        label=name.split("-")[0]
        receipt=get(f"runs/{run}")
        require(receipt["id"]==run and receipt["head_sha"]==workflow and receipt["conclusion"]=="success",name+" build")
        rows=[i for i in get(f"runs/{run}/artifacts?per_page=100")["artifacts"] if i["name"]==artifact and not i["expired"]]
        require(len(rows)==1,name+" artifact count")
        archive=rows[0]
        target=Path("engines")/name
        target.mkdir(parents=True)
        with tempfile.TemporaryFile() as tmp:
            subprocess.run(["gh","api",f"repos/sanderlingbrowser/sanderling/actions/artifacts/{archive['id']}/zip"],stdout=tmp,check=True)
            require(tmp.tell()==archive["size_in_bytes"],"archive size")
            tmp.seek(0)
            require("sha256:"+file_digest(tmp,"sha256").hexdigest()==archive["digest"],"archive digest")
            tmp.seek(0)
            manifest="builds.sha256" if name in CLEAN else "manifest.sha256"
            with ZipFile(tmp) as z:
                for item in ["sanderling","revision.txt","rust.txt",manifest]+([] if name in CLEAN else ["overlay.diff","frame_counters27.rs"]):
                    with z.open(item) as src,(target/item).open("wb") as out:shutil.copyfileobj(src,out)
        subprocess.run(["sha256sum","-c",manifest],cwd=target,check=True)
        require((target/"revision.txt").read_text().strip()==SOURCES[label],name+" source")
        require("09a4ad6b65feb4e363c5625faf96a1e53db026b5" in (target/"rust.txt").read_text(),"compiler")
        hashes[name]=sha256((target/"sanderling").read_bytes()).hexdigest()
        if name in CLEAN:require(hashes[name]==CLEAN[name],name+" clean binary")
        else:require((target/"frame_counters27.rs").read_bytes()==Path("tools/frame_counters27.rs").read_bytes(),"observer source")
        (target/"sanderling").chmod(0o755)
        for child,digest in PREVIEW27_INPUTS["resources"].items():
            src="packaging/extensions.txt" if child=="extensions/README.txt" else child
            dest=target/child
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(Path("stock")/src,dest)
            require(sha256(dest.read_bytes()).hexdigest()==digest,"runtime resource")
        packages[name]={"run":run,"workflow":workflow,"artifact":artifact,"id":archive["id"],"archive_digest":archive["digest"],
                        "revision":SOURCES[label],"binary":hashes[name],"manifest":(target/manifest).read_text()}
    (folder/"packages.json").write_text(json.dumps(packages,sort_keys=True))


if __name__=="__main__":
    prepare(Path("proof"))
