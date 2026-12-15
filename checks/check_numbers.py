"""Check 4 of 4: every result number in the text comes from the code.

Result numbers enter the markdown only as {{name}} placeholders (build/notebook_source.txt), filled from
outputs/headline.json, which the notebook writes. This check
- fails on any bold number typed by hand in the markdown source (outside the licence block and footer), and
- re-fills the source with the headline.json of the last executed run and requires the executed notebook's
  markdown to be identical, so the text quotes exactly what the last run computed.
Usage: python checks/check_numbers.py [NOTEBOOK]
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
from make_notebook import build, headline_values  # noqa: E402

NOTEBOOK = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "When_does_my_sea_pass_15C.ipynb")
SOURCE = os.path.join(ROOT, "build", "notebook_source.txt")
fail = []

text = open(SOURCE, encoding="utf-8").read().split("## Copyright and licensing")[0]
markdown = "\n".join(re.split(r"^#%% code.*$", block, flags=re.M)[0] for block in text.split("#%% md")[1:])
typed = [b for b in re.findall(r"\*\*(.+?)\*\*", markdown) if re.search(r"\d", b) and "{{" not in b]
fail += [f"bold number typed by hand: **{b}**" for b in typed]

values = headline_values()
used = set(re.findall(r"\{\{(\w+)\}\}", markdown))
fail += [f"placeholder {{{{{k}}}}} has no value in outputs/headline.json" for k in sorted(used - set(values) - {"run_minutes"})]
want = [c.source for c in build(SOURCE, values).cells if c.cell_type == "markdown"]
have = [c["source"] if isinstance(c["source"], str) else "".join(c["source"])
        for c in json.load(open(NOTEBOOK))["cells"] if c["cell_type"] == "markdown"]
fail += [f"markdown cell {n} quotes numbers that differ from the last run" for n, (a, b) in enumerate(zip(want, have)) if a != b]
if len(want) != len(have):
    fail.append("the notebook's markdown cells do not match the source (rebuild with build/make_notebook.py)")
print(f"{len(used)} quoted numbers checked against outputs/headline.json")
for f in fail:
    print("FAIL", f)
print("check_numbers:", "FAIL" if fail else "PASS")
sys.exit(1 if fail else 0)
