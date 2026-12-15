"""Check: the headline numbers the notebook wrote agree with an independent recompute from data/onset_product.npz.

Written apart from the notebook's code (nothing imported from it): the nearest cell with values to the headline's
POINT, the count of each state, the average date (days after each year's own 15 May, averaged, then put on the
calendar), the earliest and latest dates on each year's own calendar, the June-September
count and the summers that fell back below 15 °C after the crossing (from the product's days_below_after, which
checks/check_fall_back.py checks against the daily crops), and the typical warmest day (median of the product's smax over
complete summers, its range and count; checks/check_smax.py checks smax against the crops). An average date is compared
when every summer is dated, or when at least half are and none was already warm on 15 May (then it is the average of
the dated summers); otherwise only the counts are compared.
The single-day-rule shift (rule_shift, rule_max) was dropped on 11 Dec 2026, when the notebook stopped computing it
(it was printed nowhere).
fell_mean_fell (the mean over the summers that did fall back, the number 5.1 prints since the final reviews of
11 Dec 2026: an added assertion, nothing relaxed) is recomputed too.
Usage: python checks/check_recompute.py [HEADLINE_JSON]   (default outputs/headline.json)
"""
import datetime as dt
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def recompute(la, lo):
    P = np.load(os.path.join(ROOT, "data", "onset_product.npz"))
    lat, lon, years = P["lat"], P["lon"], [int(y) for y in P["years"]]
    has_value = P["valid_days"].max(0) > 0
    d = np.full(has_value.shape, np.inf)
    jj, ii = np.nonzero(has_value)
    d[jj, ii] = np.hypot(lat[jj] - la, (lon[ii] - lo) * np.cos(np.radians(la)))
    j, i = np.unravel_index(np.argmin(d), d.shape)
    o = P["onset_doy"][:, j, i].astype(int)
    day = lambda y, doy: dt.date(y, 1, 1) + dt.timedelta(days=int(doy) - 1)   # noqa: E731
    out = dict(n_dated=int((o > 0).sum()), n_left=int((o == -1).sum()), n_not=int((o == -2).sum()),
               days15=round(float(P["days_15_jun_sep"][:, j, i].mean())), cell_lat=float(lat[j]), cell_lon=float(lon[i]))
    dated = [(y, day(y, v)) for y, v in zip(years, o) if v > 0]
    below = [int(b) for b, v in zip(P["days_below_after"][:, j, i], o) if v > 0]
    if below:
        out.update(n_fell=sum(b > 0 for b in below), fell_mean=round(float(np.mean(below)), 1),
                   fell_mean_fell=round(float(np.mean([b for b in below if b > 0])), 1) if any(below) else None)
    if dated:
        calendar = lambda t: (t[1].month, t[1].day)   # noqa: E731  (not day of year: leap years shift it by one)
        early, late = min(dated, key=calendar), max(dated, key=calendar)
        out.update(earliest=f"{early[1]:%-d %b} ({early[0]})", latest=f"{late[1]:%-d %b} ({late[0]})")
    if out["n_dated"] == len(years) or (out["n_left"] == 0 and 2 * out["n_dated"] >= len(years)):
        mean_days = np.mean([(d_ - dt.date(y, 5, 15)).days for y, d_ in dated])
        out["typical"] = f"{dt.date(2001, 5, 15) + dt.timedelta(days=round(float(mean_days))):%-d %b}"
    w = sorted(int(v) for v in P["smax"][:, j, i] if v > 0)    # warmest day of each complete summer, counts
    if w:
        mid = np.median(w)
        out.update(warm_typ=round(mid / 100, 1), warm_lo=round(w[0] / 100, 1), warm_hi=round(w[-1] / 100, 1), warm_n=len(w))
    return out


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "outputs", "headline.json")
    head = json.load(open(path))
    want = recompute(*head["point"])
    fail = [f"{k}: notebook {head.get(k)!r}, recompute {v!r}" for k, v in want.items()
            if not k.startswith("cell_") and head.get(k) != v]
    cell = f"{want['cell_lat']:.2f}° N, {abs(want['cell_lon']):.2f}° {'E' if want['cell_lon'] >= 0 else 'W'}"
    if head.get("cell") != cell:
        fail.append(f"cell: notebook {head.get('cell')!r}, recompute {cell!r}")
    print(f"{head['place']}: {len(want)} numbers recomputed: " + ", ".join(f"{k}={v}" for k, v in want.items()))
    for f in fail:
        print("FAIL", f)
    print("check_recompute:", "FAIL" if fail else "PASS")
    sys.exit(1 if fail else 0)
