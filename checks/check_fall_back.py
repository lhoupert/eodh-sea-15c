"""Check: the product's days_below_after (days below 15.00 °C after the first crossing, to 30 Sep) agrees with a
recompute straight from the daily crops, written apart from build/make_product.py (a plain loop per cell and summer).
Cells: the nearest sea cells to Brighton, Plymouth, Newquay and Scarborough, and (since the area grew to 47-61.5° N,
12° W-10° E on 11 Dec 2026) to Shetland (St Ninian's), Margate, Cromer and Skegness, plus 300 sea cells drawn with a
fixed seed from the whole grid.
Usage: python checks/check_fall_back.py CROPS_DIR [PRODUCT_NPZ]   (CROPS_DIR: daily crops YYYYMMDD.npy of the product's
area, as for make_product: the wide crops for data/onset_product.npz)
"""
import datetime as dt
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
crops = sys.argv[1]
P = np.load(sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "data", "onset_product.npz"))
lat, lon, years = P["lat"], P["lon"], [int(y) for y in P["years"]]
sea = (P["valid_days"] > 0).any(0)
cells = []
for la, lo in ((50.819, -0.137), (50.364, -4.142), (50.417, -5.100), (54.275, -0.375),
               (59.9709, -1.3310), (51.3893, 1.3815), (52.9335, 1.2990), (53.1440, 0.3500)):
    d = np.where(sea, np.hypot(lat[:, None] - la, (lon[None, :] - lo) * np.cos(np.radians(la))), np.inf)
    cells.append(np.unravel_index(d.argmin(), d.shape))
jj, ii = np.nonzero(sea)
pick = np.random.default_rng(15).choice(len(jj), 300, replace=False)
cells += list(zip(jj[pick], ii[pick]))
rows, cols = np.array([c[0] for c in cells]), np.array([c[1] for c in cells])

fail, n_dated, n_fell = [], 0, 0
for k, y in enumerate(years):
    days = [dt.date(y, 5, 15) + dt.timedelta(n) for n in range((dt.date(y, 9, 30) - dt.date(y, 5, 15)).days + 1)]
    series = np.array([np.load(os.path.join(crops, f"{d:%Y%m%d}.npy"), mmap_mode="r")[rows, cols] for d in days])
    for n, (j, i) in enumerate(cells):
        v = [int(x) for x in series[:, n]]
        if -32768 in v or v[0] >= 1500:
            want = 0                                  # land, incomplete or already warm on 15 May: no date
        else:
            start = next((s for s in range(len(v) - 2) if min(v[s:s + 3]) >= 1500), None)
            want = 0 if start is None else sum(x < 1500 for x in v[start:])
            n_dated += start is not None
            n_fell += want > 0
        have = int(P["days_below_after"][k, j, i])
        if have != want:
            fail.append(f"{y} cell ({lat[j]:.3f}, {lon[i]:.3f}): product {have}, recompute {want}")
print(f"{len(cells)} cells x {len(years)} summers: {n_dated} dated, {n_fell} fell back below 15 °C after the crossing")
for f in fail[:10]:
    print("FAIL", f)
print("check_fall_back:", "FAIL" if fail else "PASS", f"({len(fail)} differences)")
sys.exit(1 if fail else 0)
