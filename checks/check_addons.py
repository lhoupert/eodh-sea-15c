"""Check: the add-on numbers the notebook wrote (outputs/headline.json, outputs/beaches.csv) agree with a recompute
written apart from the notebook's code (nothing imported from it):
- the beach table: summers reached, average date and range of each beach ("-" below half the
  summers) and typical warmest day (median and range of the product's smax) from data/onset_product.npz, the rank of the
  headline's beach, and the CHUK columns against data/chuk_beaches.csv
  (Oban's count of summers past 15 °C and typical warmest day were checked here until 14 Dec 2026, when Loïc removed
  the Oban section from the notebook);
- since the final reviews (11 Dec 2026): the Conclusions' line on the other beaches (beaches_text);
- the April-May air correlation (r, its 95% range and count) from data/fallback/era5_spring.csv and the product's
  dates, for the four beaches with a saved series (added 11 Dec 2026, when the live ERA5 read was cut).
Usage: python checks/check_addons.py [OUT_DIR]   (default outputs/)
"""
import csv
import datetime as dt
import json
import os
import statistics
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "outputs")
head = json.load(open(os.path.join(out, "headline.json")))
fail = []


def same(name, got, want):
    if got != want:
        fail.append(f"{name}: notebook {got!r}, recompute {want!r}")


def mmdd(days):                                      # days after 15 May -> '14 Jun'
    return f"{dt.date(2023, 5, 15) + dt.timedelta(days=round(days)):%-d %b}"


# product per beach
P = np.load(os.path.join(ROOT, "data", "onset_product.npz"))
lat, lon, years = P["lat"], P["lon"], [int(y) for y in P["years"]]
has = P["valid_days"].max(0) > 0


def cell(la, lo):
    best = None
    for j, i in zip(*np.nonzero(has)):
        d = (lat[j] - la) ** 2 + ((lon[i] - lo) * np.cos(np.radians(la))) ** 2
        if best is None or d < best[0]:
            best = (d, j, i)
    return best[1], best[2]


def eocis(la, lo):
    o = P["onset_doy"][:, cell(la, lo)[0], cell(la, lo)[1]]
    return {y: int(v) - dt.date(y, 5, 15).timetuple().tm_yday for y, v in zip(years, o) if v > 0}


def warmest(la, lo):                                 # median and range of the complete summers' warmest days, °C
    w = sorted(int(v) for v in P["smax"][:, cell(la, lo)[0], cell(la, lo)[1]] if v > 0)
    return statistics.median(w) / 100, w[0] / 100, w[-1] / 100


beaches = list(csv.DictReader(open(os.path.join(ROOT, "data", "beaches.csv"))))
listed = [b for b in beaches if (float(b["lat"]), float(b["lon"])) == tuple(head["point"])]
rows = [(b["beach"], eocis(float(b["lat"]), float(b["lon"]))) for b in beaches]
if not listed:
    rows.append((head["place"], eocis(*head["point"])))
table = {r["beach"]: r for r in csv.DictReader(open(os.path.join(out, "beaches.csv")))}
for name, on in rows:                                # no date shown when fewer than half the summers passed 15 °C
    enough = 2 * len(on) >= len(years)
    same(f"{name} summers", table[name]["summers that passed 15 °C"], f"{len(on)} of {len(years)}")
    same(f"{name} average", table[name]["average date (those summers)"], mmdd(sum(on.values()) / len(on)) if enough else "-")
    same(f"{name} range", table[name]["earliest - latest"],
         f"{mmdd(min(on.values()))} - {mmdd(max(on.values()))}" if enough else "-")
    b = next((r for r in beaches if r["beach"] == name), None)
    med, lo_, hi_ = warmest(*((float(b["lat"]), float(b["lon"])) if b else head["point"]))
    same(f"{name} warmest day", table[name]["typical warmest day, °C (range)"], f"{med:.1f} ({lo_:.1f}-{hi_:.1f})")
order = sorted(rows, key=lambda r: (-len(r[1]), sum(r[1].values()) / len(r[1]) if r[1] else 1e9))
few = [r for r in order if 2 * len(r[1]) < len(years)]   # the Conclusions' "Other beaches" line (final reviews, 11 Dec)
same("beaches_text", head.get("beaches_text"), "; ".join(
    [f"{sum(len(r[1]) == len(years) for r in order)} of {len(order)} beaches passed 15 °C every summer"]
    + ([f"{', '.join(r[0] for r in few)} in {max(len(r[1]) for r in few)} or fewer"] if few else [])))
me = listed[0]["beach"] if listed else head["place"]
rank = [r[0] for r in order].index(me) + 1
# rank_text names the order: "<beach> comes 9th of 11 beaches, sorted by summers past 15 °C, then by average date"
if f" {rank}{'st' if rank == 1 else 'nd' if rank == 2 else 'rd' if rank == 3 else 'th'} of {len(rows)} beaches, sorted by summers past 15 °C, then by average date" not in head["rank_text"]:
    fail.append(f"rank: notebook {head['rank_text']!r}, recompute {rank}")
chuk = {r["beach"]: r for r in csv.DictReader(open(os.path.join(ROOT, "data", "chuk_beaches.csv")))}
for b in beaches:
    same(f"{b['beach']} beach type", table[b["beach"]]["beach type (CHUK)"], chuk[b["beach"]]["beach_type"])
    u = float(chuk[b["beach"]]["urban_share_of_land"])  # shown to the nearest 10% ("under 5%" below 0.05)
    same(f"{b['beach']} urban share", table[b["beach"]]["urban share of land (CHUK)"],
         "under 5%" if u < 0.05 else f"about {int(u * 10 + 0.5) * 10}%")

# April-May air (11 Dec 2026: one sentence in the Interpretation, from the saved ERA5 series of four beaches)
air = [r for r in csv.DictReader(open(os.path.join(ROOT, "data", "fallback", "era5_spring.csv")))
       if r["beach"] == head["place"] and r["inland_km"] == "30"]
if air and listed:
    on = eocis(*head["point"])
    t = {int(r["year"]): float(r["t2m_apr_may"]) for r in air}
    ys = [y for y in years if y in on and y in t]
    rr = float(np.corrcoef([t[y] for y in ys], [on[y] for y in ys])[0, 1])
    lo_, hi_ = np.tanh(np.arctanh(rr) + np.array([-1.96, 1.96]) / np.sqrt(len(ys) - 3))
    same("r", head.get("r"), round(rr, 2))
    same("r_lo, r_hi, r_n", (head.get("r_lo"), head.get("r_hi"), head.get("r_n")), (round(float(lo_), 2), round(float(hi_), 2), len(ys)))

print(f"{head['place']}: {len(rows)} table rows")
for f in fail:
    print("FAIL", f)
print("check_addons:", "FAIL" if fail else "PASS")
sys.exit(1 if fail else 0)
