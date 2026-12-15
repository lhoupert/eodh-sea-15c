"""Measure how the 15 °C onset date at a beach goes with spring air temperature over nearby LAND (ERA5 2 m air
temperature from Earthmover's public Icechunk copy on AWS S3, anonymous; never ERA5 over the sea, where ERA5's air is
tied to the sea temperature ERA5 is given). Writes data/fallback/era5_spring.csv (one row per beach and year) and prints r.
Since 11 Dec 2026 the notebook does not read ERA5 live: one sentence of its Interpretation uses this saved file.

Pre-stated before any number was seen (9 Dec 2026): the primary window is 1 Apr-31 May, the mean of hourly values,
ending on Brighton's earliest onset day (31 May 2017) and before Plymouth's (6 Jun 2004). Also reported, every one computed:
1 Mar-31 May, May alone, and two sea-side measures from data/onset_product.npz (the sea on 15 May).
The land cell: the nearest EOCIS cell without sea values that lies at least 30 km from the sea (else 10 km, else the
beach cell itself), as the sea-ice notebook does; ERA5's 0.25° grid cell nearest to it is read.
Needs pcodec (the ERA5 store's codec) on sys.path: pass the private folder it was installed into.
Usage: era5_link.py LIBS_DIR
"""
import datetime as dt
import os
import sys
import time

sys.path.insert(0, sys.argv[1])
import icechunk as ic  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import xarray as xr  # noqa: E402
from scipy import ndimage, stats  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEACHES = {"Brighton": (50.819, -0.137), "Plymouth": (50.364, -4.142), "Newquay": (50.417, -5.100),
           "Tynemouth": (55.0265, -1.4235)}   # Tynemouth added 9 Dec 2026 evening (the default beach); 12 of 21 dated
P = np.load(os.path.join(ROOT, "data", "onset_product.npz"))
lat, lon, years = P["lat"], P["lon"], P["years"]
sea = (P["valid_days"] > 0).any(0)
spacing = (5.56, 5.56 * np.cos(np.radians(lat.mean())))
km_to_sea = ndimage.distance_transform_edt(~sea, sampling=spacing)


def nearest(mask, la, lo):
    d = np.where(mask, np.hypot(lat[:, None] - la, (lon[None, :] - lo) * np.cos(np.radians(la))), np.inf)
    return np.unravel_index(d.argmin(), d.shape)


t = time.perf_counter()
repo = ic.Repository.open(ic.s3_storage(bucket="earthmover-icechunk-era5", prefix="icechunkV2", region="us-east-1",
                                        anonymous=True))
t2m = xr.open_zarr(repo.readonly_session("main").store, group="single/temporal", consolidated=False, chunks=None).t2m
rows = []
for name, (la, lo) in BEACHES.items():
    j, i = nearest(sea, la, lo)
    onset = P["onset_doy"][:, j, i]
    since = np.where(onset > 0, onset - np.array([dt.date(int(y), 5, 15).timetuple().tm_yday for y in years]), -1)
    for km in (30, 10):
        if not (km_to_sea >= km).any():
            continue
        j2, i2 = nearest(km_to_sea >= km, la, lo)
        point = t2m.sel(latitude=float(lat[j2]), longitude=float(lon[i2]) % 360, method="nearest")
        cell = (float(point.latitude), (float(point.longitude) + 180) % 360 - 180)
        h = point.sel(valid_time=slice("2003-03-01", "2023-05-31T23:00")).to_series().astype("float64") - 273.15
        for y, k in zip(years, range(len(years))):
            s = h.loc[str(y)]
            rows.append(dict(beach=name, inland_km=km, year=int(y), era5_lat=cell[0], era5_lon=cell[1],
                             t2m_apr_may=round(s.loc[f"{y}-04-01":f"{y}-05-31"].mean(), 3),
                             t2m_mar_may=round(s.loc[f"{y}-03-01":f"{y}-05-31"].mean(), 3),
                             t2m_may=round(s.loc[f"{y}-05-01":f"{y}-05-31"].mean(), 3),
                             sst_0515=P["sst_0515"][k, j, i] / 100, onset_doy=int(onset[k]),
                             onset_days_after_may15=int(since[k]) if onset[k] > 0 else None))   # None: not dated
        print(f"{name}: ERA5 cell {cell[0]:.2f} N {cell[1]:.2f} E (EOCIS land cell {lat[j2]:.3f} N {lon[i2]:.3f} E, "
              f">= {km} km from the sea); read in {time.perf_counter() - t:.0f} s so far", flush=True)
R = pd.DataFrame(rows)
os.makedirs(os.path.join(ROOT, "data", "fallback"), exist_ok=True)
R.to_csv(os.path.join(ROOT, "data", "fallback", "era5_spring.csv"), index=False)


def fisher_ci(r, n):
    z, se = np.arctanh(r), 1 / np.sqrt(n - 3)
    return np.tanh(z - 1.96 * se), np.tanh(z + 1.96 * se)


for (name, km), g in R.groupby(["beach", "inland_km"], sort=False):
    g = g.dropna(subset=["onset_days_after_may15"])   # dated summers only
    y = g.onset_days_after_may15.values
    out = []
    for col in ("t2m_apr_may", "t2m_mar_may", "t2m_may", "sst_0515"):
        r, p = stats.pearsonr(g[col], y)
        lo_, hi_ = fisher_ci(r, len(g))
        slope = stats.linregress(g[col], y).slope
        out.append(f"{col} r {r:+.2f} (95% CI {lo_:+.2f}..{hi_:+.2f}, p {p:.3f}, {slope:+.1f} d/°C)")
    rho = stats.spearmanr(g.t2m_apr_may, y)[0]
    print(f"{name}, land cell >= {km} km inland, n={len(g)}: " + "; ".join(out) + f"; Spearman (Apr-May) {rho:+.2f}")
print(f"ERA5 total {time.perf_counter() - t:.0f} s; chunk {t2m.encoding['chunks']} (hours, lat, lon)")
