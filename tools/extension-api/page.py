"""Writes the page about compatibility from what `api.py` and the tests of popular extensions found.

    python3 tools/extension-api/page.py api.json results.json list.json "Tested on ..." > page.html

`results.json` has the name, version, verdict and note of each extension, and `list.json` the
permissions that each asks for (`perms`).
"""

import collections
import json
import pathlib
import sys

# Parts that come with a permission of another name, or with none.
NAMES = {"declarativeNetRequestWithHostAccess": "declarativeNetRequest", "menus": "contextMenus"}

api, results, asked = (json.load(open(path)) for path in sys.argv[1:4])
use = collections.Counter()
for extension in asked:
    names = {NAMES.get(name, name).split(".")[0] for name in extension["perms"]}
    use.update(name for name in names if name in api["api"])
data = {
    **api,
    "use": use,
    "tested": sys.argv[4],
    "extensions": [
        {key: it[key] for key in ("name", "version", "verdict", "note")} for it in results
    ],
}
page = (pathlib.Path(__file__).parent / "page.html").read_text()
# So that no text can end the script.
print(page.replace("/*DATA*/", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")))
