"""Check 2 of 4: execute the notebook from a clean kernel in the repository folder and save the executed copy in place.
The lonboard widget state is not stored (store_widget_state=False): the interactive map needs a running kernel, and the
static figure beside it is always drawn. Without that state a saved widget output shows only a Python repr, so each
widget output, and the map shown as a web page after a fresh install, is replaced by a one-line note. The wall time is appended to build/logs/execute.jsonl.
Usage: execute.py [NOTEBOOK]
"""
import datetime as dt
import json
import os
import sys
import time

import nbformat
from nbclient import NotebookClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# A writable Matplotlib folder for the kernel, so the saved notebook carries no cache warnings with local paths.
os.environ.setdefault("MPLCONFIGDIR", os.path.join(os.environ.get("TMPDIR", "/tmp"), "mpl"))
os.makedirs(os.environ["MPLCONFIGDIR"], exist_ok=True)
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "When_does_my_sea_pass_15C.ipynb")
NOTE = "*Interactive map: run the notebook to see it.*"
t = time.time()
nb = nbformat.read(path, as_version=4)
try:
    NotebookClient(nb, timeout=3600, kernel_name="python3", store_widget_state=False,
                   resources={"metadata": {"path": ROOT}}).execute()
finally:
    for cell in nb.cells:
        for out in cell.get("outputs", []):
            data = out.get("data", {})
            if ("application/vnd.jupyter.widget-view+json" in data
                    or "data-lonboard-page" in "".join(data.get("text/html", ""))):   # the map as a 5 MB web page
                out["data"] = {"text/markdown": NOTE, "text/plain": NOTE}
    nbformat.write(nb, path)                         # also on failure, so the error can be read in the notebook
wall = round(time.time() - t)
os.makedirs(os.path.join(ROOT, "build", "logs"), exist_ok=True)   # build/logs/ is not tracked: a fresh clone has none
with open(os.path.join(ROOT, "build", "logs", "execute.jsonl"), "a") as f:
    f.write(json.dumps(dict(at=dt.datetime.now().isoformat(timespec="seconds"), notebook=os.path.basename(path),
                            seconds=wall, python=sys.executable)) + "\n")
print(f"executed {len(nb.cells)} cells in {wall} s -> {path}")
