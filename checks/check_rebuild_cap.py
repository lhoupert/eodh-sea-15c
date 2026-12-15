"""Prove build/rebuild_crops.py's cap without network: drive its `run` loop with a fake read (crops from CROPS_DIR)
and a fake sleep, and check that it stops at exactly the cap, that the count persists across runs, that retries count,
and that 3 failed days in a row stop it; and, for --wide (added 11 Dec 2026, when the wide read became the product's
source), that each read counts 2 GETs against the cap and that a crop whose 47-60 N, 12 W-0 part differs from
data/crop_manifest.csv stops the run before it is saved. Exit 1 on any failure.
Usage: check_rebuild_cap.py CROPS_DIR SCRATCH_DIR [SCRIPT]   (CROPS_DIR: the wide crops, 290 x 440; SCRIPT defaults to
build/rebuild_crops.py)"""
import csv
import importlib.util
import json
import os
import shutil
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
crops, scratch = sys.argv[1], sys.argv[2]
script = sys.argv[3] if len(sys.argv) > 3 else os.path.join(ROOT, "build", "rebuild_crops.py")
spec = importlib.util.spec_from_file_location("rebuild", script)
rb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rb)
slept, failed = [], []


def check(name, got, want):
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} {name}: got {got}, want {want}")
    failed.extend([] if ok else [name])


def fresh(name):
    d = os.path.join(scratch, name)
    shutil.rmtree(d, ignore_errors=True)
    return d


sends = {"n": 0}


def counting(fail_first=0):
    inner = rb.fake_reader(crops, fail_first)

    def read(day):
        sends["n"] += 1                                  # every call is one request the real reader would send
        return inner(day)
    return read


kw = dict(gap=0.5, waits=(15, 30), sleep=slept.append)
d = fresh("cap3")
sends["n"] = 0
done, used, why = rb.run(counting(), d, 3, **kw)
check("cap 3: days, logged, sent, reason", (done, used, sends["n"], why), (3, 3, 3, "cap 3 reached"))
check("cap 3: days on disk", len([f for f in os.listdir(d) if f.endswith(".npy")]), 3)
sends["n"] = 0
check("rerun at cap 3 sends nothing", (rb.run(counting(), d, 3, **kw), sends["n"]), ((0, 3, "cap 3 reached"), 0))
sends["n"] = 0
del slept[:]
done, used, why = rb.run(counting(fail_first=2), d, 5, **kw)
check("cap 5 after 3, first 2 attempts fail: retries count", (done, used, sends["n"], why), (0, 5, 2, "cap 5 reached"))
check("after a failure wait 15 s, then 30 s", [w for w in slept if w >= 1], [15, 30])
d = fresh("fail")
sends["n"] = 0
done, used, why = rb.run(counting(fail_first=10**6), d, 100, **kw)
check("CEDA down: stops after 3 days x 3 tries", (done, used, sends["n"], why.split(" (")[0]), (0, 9, 9, "3 days failed in a row"))
lines = [json.loads(l) for l in open(os.path.join(d, "attempts.jsonl"))]
check("every attempt logged with its number", [r["n"] for r in lines], list(range(1, 10)))
open(os.path.join(d, "PAUSE"), "w").close()
sends["n"] = 0
check("PAUSE stops before any send", (rb.run(counting(), d, 100, **kw)[2], sends["n"]), ("PAUSE file found", 0))

# --wide: 2 GETs per read, the old part checked against the 47-60 N, 12 W-0 manifest
key = [x.replace("-", "") for x in rb.DAYS]
wide = np.load(os.path.join(crops, key[0] + ".npy")).shape == (290, 440)
check("CROPS_DIR holds the wide crops (290 x 440)", wide, True)
if wide:
    sha = {r["day"]: r["crop_sha256"] for r in csv.DictReader(open(os.path.join(ROOT, "data", "crop_manifest.csv")))}
    wkw = dict(kw, sha=sha, per_read=2, part=rb.OLD_PART)
    d = fresh("wide")
    sends["n"] = 0
    check("--wide, cap 5: days, GETs logged, reads sent", (*rb.run(counting(), d, 5, **wkw)[:2], sends["n"]),
          (2, 4, 2))
    check("--wide: 2 GETs logged per read", [json.loads(x)["gets"] for x in open(os.path.join(d, "attempts.jsonl"))], [2, 2])
    bad = dict(sha, **{key[2]: "0" * 64})              # the third day's old part no longer matches
    done, used, why = rb.run(counting(), d, 100, **dict(wkw, sha=bad))
    check("--wide: a crop whose old part differs stops the run, unsaved",
          (done, why.split(": ", 1)[-1], os.path.exists(os.path.join(d, key[2] + ".npy"))),
          (0, "bytes differ from the manifest (file reprocessed?)", False))
print("ALL PASS" if not failed else f"FAILED: {failed}")
sys.exit(1 if failed else 0)
