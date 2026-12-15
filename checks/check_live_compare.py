"""Offline proof of the live recompute's plumbing (section 4.4; no network, CEDA is not contacted).

Scope changed on 11 Dec 2026: the notebook's 10-day live check (10 saved daily maps, data/saved_days.npz) was replaced
by a live recompute of the latest summer at the beach's cell (139 requests), so this check now tests that instead:
1. the store: snapshot ETY0B7Q388PQJWWCDBXG, 4,478 days, and (when a manifest is given) every virtual chunk points at a
   file it lists;
2. for every beach of data/beaches.csv: the store row and column the notebook reads equal the product cell's latitude
   and longitude, the cell sits in exactly one stored piece (so one request a day, east or west of 0°), and the summer
   has 139 days in the store: 139 requests;
3. the recompute (beach_helpers.summer_numbers) on the saved series data/summer_2023_beaches.csv gives the product's 2023
   crossing date, warm days, days back below 15 °C, warmest day and valid days at that cell: "identical: yes" for every
   beach;
4. planted faults give "no": one day of Tynemouth's series lifted to 15.00 °C three days before its crossing, one day
   set to no value, and one value changed by 0.01 °C (caught by the value-for-value comparison);
5. a known answer: two days at 15.00 °C, then three at 14.99 °C, then three at or above 15.00 °C give the third run.
The read itself is replaced by the saved series; the real read is READ below. Exit 1 on any failure.
Usage: check_live_compare.py SCRATCH_DIR [MANIFEST_CSV] [--helpers PATH]   (PATH: another beach_helpers.py, to show
that a planted fault in the rule fails this check)
"""
import argparse
import csv
import importlib.util
import os
import zipfile

import icechunk as ic
import numpy as np
import pandas as pd
import xarray as xr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT, YEAR = "ETY0B7Q388PQJWWCDBXG", 2023
ap = argparse.ArgumentParser()
ap.add_argument("scratch")
ap.add_argument("manifest", nargs="?")
ap.add_argument("--helpers", default=os.path.join(ROOT, "beach_helpers.py"))
a = ap.parse_args()
spec = importlib.util.spec_from_file_location("beach_helpers", a.helpers)
bh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bh)
fail = []

zipfile.ZipFile(os.path.join(ROOT, "data", "sst_icechunk.zip")).extractall(a.scratch)
ic.set_logs_filter("error")
cfg = ic.RepositoryConfig.default()
cfg.set_virtual_chunk_container(ic.VirtualChunkContainer("https://dap.ceda.ac.uk/", ic.http_store()))
repo = ic.Repository.open(ic.local_filesystem_storage(os.path.join(a.scratch, "sst_icechunk")), config=cfg)
session = repo.readonly_session("main")
sst = xr.open_zarr(session.store, consolidated=False, chunks=None, mask_and_scale=False).analysed_sst
piece = sst.encoding["chunks"]
if session.snapshot_id != SNAPSHOT or sst.sizes["time"] != 4478 or str(sst.time.values[-1])[:10] != "2023-09-30":
    fail.append(f"store: {session.snapshot_id}, {sst.sizes['time']} days")
if a.manifest:
    urls = {r["nc_url"] for r in csv.DictReader(open(a.manifest))}
    if set(session.all_virtual_chunk_locations()) != urls:
        fail.append("virtual chunks do not point at the manifest's files")
day_index = {str(t)[:10]: k for k, t in enumerate(sst.time.values)}
days = [f"{d:%Y-%m-%d}" for d in pd.date_range(f"{YEAR}-05-15", f"{YEAR}-09-30")]

P = np.load(os.path.join(ROOT, "data", "onset_product.npz"))
lat, lon = P["lat"], P["lon"]
sea = (P["valid_days"] > 0).any(0)
series = pd.read_csv(os.path.join(ROOT, "data", f"summer_{YEAR}_beaches.csv"), index_col="date")
KEYS = ("onset_doy", "days_15_jun_sep", "days_below_after", "smax", "valid_days")


def compare(values, j, i, saved=None):
    """The notebook's comparison: the recomputed numbers against the product, and the values against the saved series."""
    got = bh.summer_numbers(values, YEAR)
    same = all(got[k] == int(P[k][-1, j, i]) for k in KEYS)
    if saved is not None:
        same &= np.array_equal(values, np.round(saved.fillna(-327.68).values * 100).astype(int))
    return "yes" if same else "no", got


for b in pd.read_csv(os.path.join(ROOT, "data", "beaches.csv")).itertuples():
    j, i, _ = bh.nearest(lat, lon, sea, b.lat, b.lon)
    r, c = int(np.abs(sst.lat.values - lat[j]).argmin()), int(np.abs(sst.lon.values - lon[i]).argmin())

    def READ(day):                                   # the notebook's read: one cell of one day, by index
        return int(sst.isel(time=day_index[day], lat=r, lon=c).values)
    grid_ok = abs(float(sst.lat.values[r]) - lat[j]) < 1e-3 and abs(float(sst.lon.values[c]) - lon[i]) < 1e-3
    n_pieces = len({r // piece[1]}) * len({c // piece[2]})            # pieces a one-cell read touches
    gets = n_pieces * sum(d in day_index for d in days)
    values = list(np.round(series[b.beach].fillna(-327.68).values * 100).astype(int))   # fake READ: the saved series
    verdict, got = compare(values, j, i, series[b.beach])
    print(f"{b.beach}: store row {r} col {c} (piece {r // piece[1]}.{c // piece[2]}), {gets} requests, crossing "
          f"{bh.doy_text(YEAR, got['onset_doy'])}, identical: {verdict}")
    if not grid_ok or gets != 139 or verdict != "yes":
        fail.append(f"{b.beach}: grid {grid_ok}, {gets} requests, identical: {verdict}")

# planted faults at Tynemouth
b = pd.read_csv(os.path.join(ROOT, "data", "beaches.csv")).set_index("beach").loc["Tynemouth"]
j, i, _ = bh.nearest(lat, lon, sea, b.lat, b.lon)
base = list(np.round(series["Tynemouth"].values * 100).astype(int))
k = int(P["onset_doy"][-1, j, i]) - bh.may15(YEAR)   # index of the crossing day
early = base.copy()
early[k - 3:k] = [1500] * 3                          # three days at 15.00 °C just before: an earlier date
gap = base.copy()
gap[50] = -32768                                     # a day without value: incomplete
tiny = base.copy()
tiny[100] += 1                                       # 0.01 °C on one day: same numbers, different values
for name, v, saved in (("3 days lifted to 15.00 °C", early, None), ("one day without value", gap, None),
                       ("one value +0.01 °C", tiny, series["Tynemouth"])):
    verdict = compare(v, j, i, saved)[0]
    print(f"planted, {name}: identical: {verdict}")
    if verdict != "no":
        fail.append(f"planted fault not caught: {name}")
# known answers, for rule changes the 2023 series cannot show (there the first 2 warm days start the first 3)
v = [1400] * 139
v[10:12] = [1500, 1500]                              # two days at 15.00 °C (before 1 Jun): not a crossing
v[20:23] = [1499, 1499, 1499]                        # three at 14.99 °C: not one either
v[30:33] = [1500, 1600, 1500]                        # the crossing: day 30
v[40] = 1450                                         # back below 15 °C after it (with every day from 33 on)
got = bh.summer_numbers(v, YEAR)
want = dict(onset_doy=bh.may15(YEAR) + 30, days_15_jun_sep=3, days_below_after=139 - 33, smax=1600, valid_days=139,
            sst_0515=1400)
print(f"known answer, two warm days then 14.99 °C then three at 15.00 °C: {got == want}")
if got != want:
    fail.append(f"known answer: {got}, want {want}")
for f in fail:
    print("FAIL", f)
print("check_live_compare:", "FAIL" if fail else "PASS")
raise SystemExit(1 if fail else 0)
