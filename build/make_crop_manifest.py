"""Offline: write data/crop_manifest.csv, the slice of the Moon notebook's SST manifest (data/manifests/sst_manifest.csv,
sha256 0aeca8cb223dfc85e1d3e2ff33d6646af336e18a6d3cc8c12ca07678fbadb344) that this notebook needs: every 15 May-30 Sep
day of 2003-2023, with the byte offset and length of its one chunk (0.3.1) in the EOCIS file and the sha256 of the
decoded crop (47-60° N, 12° W-0°, int16 little-endian). The file URL is in the Icechunk store.
Usage: make_crop_manifest.py MOON_MANIFEST_CSV [OUT_CSV]"""
import csv
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "data", "crop_manifest.csv")
assert hashlib.sha256(open(src, "rb").read()).hexdigest() == "0aeca8cb223dfc85e1d3e2ff33d6646af336e18a6d3cc8c12ca07678fbadb344"
rows = [r for r in csv.DictReader(open(src)) if "0515" <= r["day"][4:] <= "0930"]
with open(out, "w", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["day", "offset", "length", "crop_sha256"])
    w.writerows([r["day"], r["offset"], r["length"], r["crop_sha256"]] for r in rows)
print(f"{out}: {len(rows)} days, {os.path.getsize(out):,} bytes")
