"""Check 3 of 4: a second run gives identical headline numbers.

Keeps outputs/headline.json from the last run (check 2, build/execute.py), executes a copy of the notebook again
(outputs go to the same outputs/ folder), and compares the two files key by key.
Usage: python checks/check_run_twice.py [NOTEBOOK]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTEBOOK = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "When_does_my_sea_pass_15C.ipynb")
HEADLINE = os.path.join(ROOT, "outputs", "headline.json")

first = json.load(open(HEADLINE))
copy = os.path.join(tempfile.mkdtemp(), "second_run.ipynb")
shutil.copy(NOTEBOOK, copy)
subprocess.run([sys.executable, os.path.join(ROOT, "build", "execute.py"), copy], check=True)
second = json.load(open(HEADLINE))
diff = {k: (first.get(k), second.get(k)) for k in sorted(set(first) | set(second)) if first.get(k) != second.get(k)}
for k, (a, b) in diff.items():
    print(f"FAIL {k}: first run {a!r}, second run {b!r}")
print(f"{len(first)} headline numbers compared")
print("check_run_twice:", "FAIL" if diff else "PASS")
sys.exit(1 if diff else 0)
