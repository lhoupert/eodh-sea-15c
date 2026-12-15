"""Check: the notebook re-points cleanly. Each case runs a copy at MAX_REQUESTS = 0 (no request to CEDA) through
build/run_copy.py, then
- the western beach (Plymouth) writes its outputs to outputs/plymouth/ (kept: the second beach of the build outputs);
- Scarborough (5 of 21 summers not reached), a cell already at 15 °C on 15 May in some summers, an inland point and
  Southwold (east of 0°, not in the beach table; added 11 Dec 2026 when the area grew to 12° W-10° E) run to the end,
  in a scratch folder;
- for each of those: no cell fails, the headline numbers match checks/check_recompute.py, and no markdown output or
  headline value names the default beach (PLACE in the parameter cell of build/notebook_source.txt; Tynemouth since
  9 Dec 2026) unless it is the place. Until then the default was Brighton and this rule named Brighton;
- a point outside the saved area (Biarritz) stops with one plain "Stopped:" line and no traceback.
Usage: python checks/check_repoint.py SCRATCH_DIR
"""
import json
import os
import re
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "checks"))
from check_recompute import recompute  # noqa: E402

scratch = os.path.abspath(sys.argv[1])
DEFAULT = re.search(r'^PLACE = "(.+)"', open(os.path.join(ROOT, "build", "notebook_source.txt"), encoding="utf-8").read(),
                    re.M).group(1)
os.makedirs(scratch, exist_ok=True)
P = np.load(os.path.join(ROOT, "data", "onset_product.npz"))
j, i = np.unravel_index(np.argmax(P["n_left"]), P["n_left"].shape)   # the cell most often already warm on 15 May
CASES = [("Plymouth", (50.364, -4.142), os.path.join(ROOT, "outputs", "plymouth")),
         ("Scarborough", (54.275, -0.375), None),
         ("Already-warm test cell", (round(float(P["lat"][j]), 3), round(float(P["lon"][i]), 3)), None),
         ("Birmingham (inland)", (52.48, -1.90), None),
         ("Southwold (east of 0°)", (52.327, 1.683), None),
         ("Biarritz (outside)", (43.48, -1.56), None)]
fail = []
for place, point, out in CASES:
    tag = place.split()[0].lower()
    out = out or os.path.join(scratch, f"out_{tag}")
    nb_path = os.path.join(scratch, f"{tag}.ipynb")
    code = subprocess.run([sys.executable, os.path.join(ROOT, "build", "run_copy.py"), nb_path, f"PLACE={place!r}",
                           f"POINT={point!r}", "MAX_REQUESTS=0", f"OUT={out!r}"], capture_output=True, text=True).returncode
    nb = json.load(open(nb_path))
    errors = [o for c in nb["cells"] for o in c.get("outputs", []) if o["output_type"] == "error"]
    if "outside" in place:
        ok = code != 0 and len(errors) == 1 and errors[0]["traceback"] == [f"Stopped: {errors[0]['evalue']}"]
        print(f"{place}: {'one plain message' if ok else 'NOT a plain stop'}: {errors[0]['traceback'] if errors else code}")
        fail += [] if ok else [f"{place}: no plain stop"]
        continue
    if code or errors:
        fail.append(f"{place}: run failed ({errors[0]['ename'] if errors else code})")
        continue
    head = json.load(open(os.path.join(out, "headline.json")))
    want = recompute(*point)
    bad = {k: (head.get(k), v) for k, v in want.items() if not k.startswith("cell_") and head.get(k) != v}
    text = json.dumps(head) + "".join("".join(o.get("data", {}).get("text/markdown", "")) for c in nb["cells"]
                                      for o in c.get("outputs", []))
    if bad:
        fail.append(f"{place}: headline differs from the recompute: {bad}")
    if DEFAULT in text and DEFAULT not in place:
        fail.append(f"{place}: its text names {DEFAULT}, the default beach")
    print(f"{place}: dated {head['n_dated']}, already warm {head['n_left']}, not reached {head['n_not']}; typical "
          f"{head['typical']}; recompute {'agrees' if not bad else 'DIFFERS'}; answer: {head['answer']}")
for f in fail:
    print("FAIL", f)
print("check_repoint:", "FAIL" if fail else "PASS")
sys.exit(1 if fail else 0)
