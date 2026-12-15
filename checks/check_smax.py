"""Check: the product's smax (the summer's warmest day, 15 May-30 Sep) agrees with a recompute straight from the daily
crops, written apart from build/make_product.py (a running maximum over the days, every sea cell, every summer).
Planted faults it must catch: a product built over 1 Jun-30 Sep, or over 15 May-31 Jul.
Usage: python checks/check_smax.py CROPS_DIR [PRODUCT_NPZ]   (CROPS_DIR: daily crops YYYYMMDD.npy of the product's
area, as for make_product: the wide crops, 47-61.5° N, 12° W-10° E, for data/onset_product.npz since 11 Dec 2026)
"""
import datetime as dt
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
crops = sys.argv[1]
P = np.load(sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "data", "onset_product.npz"))
years = [int(y) for y in P["years"]]
diff = 0
for k, y in enumerate(years):
    top, n_valid = None, None
    day = dt.date(y, 5, 15)
    while day <= dt.date(y, 9, 30):
        a = np.load(os.path.join(crops, f"{day:%Y%m%d}.npy")).astype(np.int32)
        ok = a != -32768
        top = np.where(ok, a, -10**6) if top is None else np.maximum(top, np.where(ok, a, -10**6))
        n_valid = ok.astype(int) if n_valid is None else n_valid + ok
        day += dt.timedelta(days=1)
    want = np.where(n_valid == 139, top, np.where(n_valid > 0, -3, -9))
    bad = int((want != P["smax"][k]).sum())
    diff += bad
    print(f"{y}: {bad} cells differ", flush=True)
print(f"{len(years)} summers x {P['smax'].shape[1] * P['smax'].shape[2]:,} cells recomputed; rule in the product: {P['smax_rule']}")
print("check_smax:", f"FAIL ({diff:,} cell-summers differ)" if diff else "PASS (0 differences)")
sys.exit(1 if diff else 0)
