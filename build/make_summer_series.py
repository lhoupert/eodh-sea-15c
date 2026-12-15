"""Offline: make data/summer_2023_beaches.csv, the 139 daily EOCIS SST CDR v3 `analysed_sst` values (15 May-30 Sep 2023,
the record's latest summer) at the 5 km sea cell nearest each beach of data/beaches.csv (the notebook's rule: the
nearest cell with values in data/onset_product.npz). The notebook's live recompute (section 4.4) re-reads that summer
at your beach through the Icechunk store and compares its 139 values with this file, value for value. From the wide
daily crops the product was built from; each crop is checked against its sha256 in data/crop_manifest_wide.csv first.
0 requests. Values in °C to 0.01 (the stored count / 100); empty = no value.
Usage: make_summer_series.py CROPS_DIR
"""
import csv
import datetime as dt
import hashlib
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YEAR = 2023
P = np.load(os.path.join(ROOT, "data", "onset_product.npz"))
lat, lon = P["lat"], P["lon"]
sea = (P["valid_days"] > 0).any(0)
beaches = list(csv.DictReader(open(os.path.join(ROOT, "data", "beaches.csv"))))
cells = []
for b in beaches:
    la, lo = float(b["lat"]), float(b["lon"])
    d = np.where(sea, np.hypot(lat[:, None] - la, (lon[None, :] - lo) * np.cos(np.radians(la))), np.inf)
    cells.append(np.unravel_index(d.argmin(), d.shape))
sha = {r["day"]: r["crop_sha256"] for r in csv.DictReader(open(os.path.join(ROOT, "data", "crop_manifest_wide.csv")))}
days = [dt.date(YEAR, 5, 15) + dt.timedelta(k) for k in range((dt.date(YEAR, 9, 30) - dt.date(YEAR, 5, 15)).days + 1)]
out = os.path.join(ROOT, "data", f"summer_{YEAR}_beaches.csv")
with open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["date", *[b["beach"] for b in beaches]])
    for day in days:
        a = np.ascontiguousarray(np.load(os.path.join(sys.argv[1], f"{day:%Y%m%d}.npy")), dtype="<i2")
        if hashlib.sha256(a.tobytes()).hexdigest() != sha[f"{day:%Y%m%d}"]:
            sys.exit(f"{day}: crop differs from the manifest; {out} is left incomplete (restore it from the repository)")
        w.writerow([day, *["" if a[j, i] == -32768 else f"{a[j, i] / 100:.2f}" for j, i in cells]])
print(f"wrote {out}: {len(days)} days x {len(beaches)} beaches, {os.path.getsize(out):,} bytes")
