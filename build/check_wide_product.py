"""One-off check (11 Dec 2026): the wide product (47-61.5° N, 12° W-10° E, 290 x 440 cells) agrees with the old one
(47-60° N, 12° W-0°, 260 x 240) on the old area. Every gridded array's rows 0-259 and columns 0-239 must equal the old
array; lat[:260] and lon[:240] must equal the old lat and lon; every other key must be equal, except those that name the
build (built, manifest_sha256, source, units, read). Exit 1 on any difference.
Usage: check_wide_product.py OLD_NPZ [NEW_NPZ]   (NEW_NPZ defaults to data/onset_product.npz)
"""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
old = np.load(sys.argv[1])
new = np.load(sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "data", "onset_product.npz"))
BUILD_KEYS = {"built", "manifest_sha256", "source", "units", "read"}
H, W = old["lat"].size, old["lon"].size
fail, checked = [], []
for k in old.files:
    a, b = old[k], new[k]
    if k == "lat":
        same = np.array_equal(b[:H], a)
    elif k == "lon":
        same = np.array_equal(b[:W], a)
    elif a.ndim >= 2:                                # (summer,) lat, lon grids
        same = b.shape[:-2] == a.shape[:-2] and b.dtype == a.dtype and np.array_equal(b[..., :H, :W], a)
    elif k in BUILD_KEYS:
        continue
    else:
        same = a.dtype == b.dtype and np.array_equal(a, b)
    checked.append(k)
    if not same:
        fail.append(k)
extra = sorted(set(new.files) - set(old.files) - BUILD_KEYS)
if extra:
    fail.append(f"keys only in the new product: {extra}")
print(f"old {H} x {W}, new {new['lat'].size} x {new['lon'].size}; {len(checked)} keys compared on the old area "
      f"({', '.join(checked)}); build keys not compared: {sorted(BUILD_KEYS & set(old.files))}")
print("check_wide_product:", f"FAIL ({fail})" if fail else "PASS (every array equal on 47-60 N, 12 W-0)")
sys.exit(1 if fail else 0)
