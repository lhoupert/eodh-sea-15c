"""Execute a copy of the notebook with some parameters changed; the repository notebook is not touched.
Each NAME=VALUE replaces the line starting 'NAME = ' in the parameter cell (VALUE is Python source). The copy runs in
the repository folder through build/execute.py, so give OUT a separate folder to keep outputs/headline.json intact.
Usage: run_copy.py COPY_IPYNB NAME=VALUE ...
  e.g. run_copy.py "$TMPDIR/plymouth.ipynb" 'PLACE="Plymouth"' 'POINT=(50.364, -4.142)' 'OUT="outputs/plymouth"'
Exits with build/execute.py's status (non-zero when a cell stops the run).
"""
import os
import re
import subprocess
import sys

import nbformat

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
from make_notebook import build, headline_values  # noqa: E402

copy, sets = sys.argv[1], dict(a.split("=", 1) for a in sys.argv[2:])
nb = build(os.path.join(ROOT, "build", "notebook_source.txt"), headline_values())
cell = next(c for c in nb.cells if "parameters" in c.metadata.get("tags", []))
for name, value in sets.items():
    cell.source, n = re.subn(rf"^{name} = .*$", f"{name} = {value}", cell.source, flags=re.M)
    if n != 1:
        sys.exit(f"parameter {name} not found once in the parameter cell")
nbformat.write(nb, copy)
sys.exit(subprocess.run([sys.executable, os.path.join(ROOT, "build", "execute.py"), copy]).returncode)
