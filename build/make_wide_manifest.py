"""Offline: write data/crop_manifest_wide.csv, the manifest of the wide daily crops (47-61.5° N, 12° W-10° E, 290 x 440
int16, lat = 47.025 + 0.05 * row, lon = -11.975 + 0.05 * col) that build/rebuild_crops.py --wide read through the
Icechunk store on 11 Dec 2026 (2 GETs a day: chunks 3.1 and 3.2 of the store's 900 x 1800 grid).

Columns: day; crop_sha256 (the whole wide crop, int16 little-endian, as make_product.py checks it); old_part_sha256 (its
47-60° N, 12° W-0° part, rows 0-259 and columns 0-239, which must equal data/crop_manifest.csv's crop_sha256: checked
here for every day); attempts, gets and read_s (from the read's attempts.jsonl: tries for that day, GETs logged, seconds
of the successful try); saved_at (the crop file's modification time, local clock, when the read wrote it).
Usage: make_wide_manifest.py WIDE_CROPS_DIR [OUT_CSV]   (WIDE_CROPS_DIR holds YYYYMMDD.npy and attempts.jsonl)
"""
import csv
import datetime as dt
import hashlib
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "data", "crop_manifest_wide.csv")
old = {r["day"]: r["crop_sha256"] for r in csv.DictReader(open(os.path.join(ROOT, "data", "crop_manifest.csv")))}
log = {}
for line in open(os.path.join(src, "attempts.jsonl")):
    r = json.loads(line)
    log.setdefault(r["day"].replace("-", ""), []).append(r)
rows = []
for day in old:                                      # the 2,919 days 15 May-30 Sep 2003-2023, in order
    path = os.path.join(src, day + ".npy")
    a = np.ascontiguousarray(np.load(path), dtype="<i2")
    assert a.shape == (290, 440), (day, a.shape)
    part = hashlib.sha256(np.ascontiguousarray(a[:260, :240]).tobytes()).hexdigest()
    assert part == old[day], f"{day}: the 47-60 N, 12 W-0 part differs from data/crop_manifest.csv"
    tries = log[day]
    ok = [r for r in tries if r["ok"]]
    assert len(ok) == 1, (day, tries)
    rows.append([day, hashlib.sha256(a.tobytes()).hexdigest(), part, len(tries), sum(r["gets"] for r in tries), ok[0]["s"],
                 dt.datetime.fromtimestamp(os.path.getmtime(path)).isoformat(timespec="milliseconds")])
with open(out, "w", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["day", "crop_sha256", "old_part_sha256", "attempts", "gets", "read_s", "saved_at"])
    w.writerows(rows)
print(f"{out}: {len(rows)} days, {os.path.getsize(out):,} bytes; old part identical to data/crop_manifest.csv on every day; "
      f"{sum(r[4] for r in rows):,} GETs, {sum(r[3] - 1 for r in rows)} failed tries; saved {rows[0][6]} to {rows[-1][6]}")
