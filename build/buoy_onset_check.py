"""Offline trust check: the 15 °C onset date (first day from 15 May starting 3 consecutive days >= 15.00 °C) at each
buoy (data/buoys_daily.csv) against the nearest EOCIS cell with values in data/onset_product.npz. Compares dates,
not counts. A buoy summer is used only when every day from 15 May up to the third day of its onset run has a value
(a gap before the onset could hide an earlier one); "not reached" needs all 139 days; "already warm" needs 15 May.
Writes data/buoy_onsets.csv and prints the summary.
Usage: buoy_onset_check.py"""
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = np.load(os.path.join(ROOT, "data", "onset_product.npz"))
B = pd.read_csv(os.path.join(ROOT, "data", "buoys_daily.csv"), parse_dates=["date"])
meta = json.load(open(os.path.join(ROOT, "data", "buoys.json")))["buoys"]
lat, lon, years = P["lat"], P["lon"], list(P["years"])
sea = (P["valid_days"] > 0).any(0)


def buoy_onset(s, y, fill=0):
    """Day of year, 'left', 'not reached' or None (gap) for one summer of daily means (Series indexed by date).
    fill > 0: gaps of up to `fill` days are first filled by straight lines (sensitivity only)."""
    days = pd.date_range(f"{y}-05-15", f"{y}-09-30")
    x = s.reindex(days)
    if fill:
        x = x.interpolate(limit=fill, limit_area="inside")
    x = x.values
    if np.isnan(x[0]):
        return None
    if x[0] >= 15:
        return "left"
    for k in range(len(days) - 2):
        if np.isnan(x[: k + 3]).any():
            return None                              # a missing day before the run ends: onset not determinable
        if (x[k: k + 3] >= 15).all():
            return int(days[k].dayofyear)
    return "not reached"


rows = []
for name, m in meta.items():
    d = np.where(sea, np.hypot(lat[:, None] - m["lat"], (lon[None, :] - m["lon"]) * np.cos(np.radians(m["lat"]))), np.inf)
    j, i = np.unravel_index(d.argmin(), d.shape)
    km = 111.2 * d[j, i]
    s = B[B.buoy == name].set_index("date").temp_c
    for k, y in enumerate(years):
        if not ((s.index.year == y).any()):
            continue
        b = buoy_onset(s, y)
        b2 = buoy_onset(s, y, fill=2)
        e = int(P["onset_doy"][k, j, i])
        e = {-1: "left", -2: "not reached"}.get(e, e)
        rows.append(dict(buoy=name, year=y, cell_lat=lat[j], cell_lon=lon[i], km=round(km, 1),
                         buoy_onset=b if b is not None else "gap", eocis_onset=e,
                         buoy_onset_gaps_filled=b2 if b2 is not None else "gap"))
R = pd.DataFrame(rows)
R.to_csv(os.path.join(ROOT, "data", "buoy_onsets.csv"), index=False)
both = R[R.buoy_onset.map(lambda v: isinstance(v, int)) & R.eocis_onset.map(lambda v: isinstance(v, int))].copy()
both["diff"] = both.eocis_onset.astype(int) - both.buoy_onset.astype(int)
print("per buoy (EOCIS minus buoy, days; + = EOCIS later):")
for name, g in R.groupby("buoy", sort=False):
    h = both[both.buoy == name]
    other = g[(g.buoy_onset != "gap") & ~g.index.isin(h.index)]
    agree = (other.buoy_onset == other.eocis_onset).sum()
    print(f"  {name}: cell {g.cell_lat.iloc[0]:.3f} N {g.cell_lon.iloc[0]:.3f} E, {g.km.iloc[0]} km; summers with buoy data {len(g)}, "
          f"usable {(g.buoy_onset != 'gap').sum()}; both dated {len(h)}"
          + (f": mean {h['diff'].mean():+.1f}, median {h['diff'].median():+.0f}, mean abs {h['diff'].abs().mean():.1f}, "
             f"within 7 d {(h['diff'].abs() <= 7).sum()}/{len(h)}, r {np.corrcoef(h.buoy_onset.astype(int), h.eocis_onset.astype(int))[0, 1]:.2f}"
             if len(h) > 2 else "")
          + f"; same censored state {agree}/{len(other)}" + (f" (disagree: {other[other.buoy_onset != other.eocis_onset][['year', 'buoy_onset', 'eocis_onset']].values.tolist()})" if agree < len(other) else ""))
d = both["diff"]
print(f"ALL: both dated n={len(d)}, mean {d.mean():+.1f} d, median {d.median():+.0f}, mean abs {d.abs().mean():.1f}, "
      f"within 3 d {(d.abs() <= 3).sum()}, within 7 d {(d.abs() <= 7).sum()}, worst {d.min():+d}/{d.max():+d}; "
      f"r {np.corrcoef(both.buoy_onset.astype(int), both.eocis_onset.astype(int))[0, 1]:.2f}")
print("largest differences:", both.loc[d.abs().sort_values().index[-4:], ["buoy", "year", "buoy_onset", "eocis_onset", "diff"]].values.tolist())
f = R[R.buoy_onset_gaps_filled.map(lambda v: isinstance(v, int)) & R.eocis_onset.map(lambda v: isinstance(v, int))]
d2 = f.eocis_onset.astype(int) - f.buoy_onset_gaps_filled.astype(int)
print(f"sensitivity, buoy gaps of <= 2 days filled by straight lines: n={len(d2)}, mean {d2.mean():+.1f} d, median {d2.median():+.0f}, "
      f"mean abs {d2.abs().mean():.1f}, within 7 d {(d2.abs() <= 7).sum()}, "
      f"r {np.corrcoef(f.buoy_onset_gaps_filled.astype(int), f.eocis_onset.astype(int))[0, 1]:.2f}")
