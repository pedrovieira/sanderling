"""Record and replay the ordinary E28 action-window CPU profile on hosted Linux."""
from pathlib import Path
import sys

from profile_actions_final27 import ROOT, review, run
from profile_business27 import package

SOURCE = "20414e41bef50aa37f29c55dc0534ff372273e28"
PINS = ("7b357831d83c37ea858d904068025df745ce3e26e93e7996887e7bb3c04a4151",
        "87f705b083e4f9362adea56d91800dba0a04662270b303a7a1cb3a86d7a54783",
        "b5e5a09c6dd9411aea8f3e9cc07425b5731ed2f937465534bb71b4b05e5e1a24")

if __name__ == "__main__":
    if sys.argv[1:] == ["record"]:
        app = package(ROOT/"E","E",{"E":SOURCE},{"E":PINS})
        run(app,save_jit_names=True)
    elif len(sys.argv)==3 and sys.argv[1] in ("summarize","replay"):
        review(Path(sys.argv[2]),sys.argv[1]=="summarize",SOURCE,PINS,per_suite_symbols=True)
    else:
        raise SystemExit("record | summarize DIR | replay DIR")
