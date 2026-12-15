"""Offline: make data/onset_product.npz, the date each summer the sea passes 15 °C, for every 0.05° cell of the area
and every summer 2003-2023, from decoded daily EOCIS SST CDR v3 `analysed_sst` crops.

Input: a folder of daily crops YYYYMMDD.npy (int16 counts as stored: °C = count / 100, i.e. K = count * 0.01 + 273.15;
-32768 = no value; lat = 47.025 + 0.05 * row, lon = -11.975 + 0.05 * col), one per day 15 May-30 Sep 2003-2023, and the
manifest CSV giving each day's sha256 of the decoded crop. Every crop is checked against it; one mismatch or one missing
day stops the build. Two areas, told apart by the crops' shape:
  wide  (290, 440): 47-61.5° N, 12° W-10° E, read through the Icechunk store data/sst_icechunk.zip by
        build/rebuild_crops.py --wide on 11 Dec 2026 (2 GETs a day); manifest data/crop_manifest_wide.csv. The committed
        product (since 11 Dec 2026).
  old   (260, 240): 47-60° N, 12° W-0°, the Moon notebook's crops, decoded from one HTTP range read per day of the
        chunk the store points at; manifest data/crop_manifest.csv. The product until 11 Dec 2026; its arrays equal the
        wide product's rows 0-259 and columns 0-239 (build/check_wide_product.py).

The rule (pinned: changing it moves every number in the notebook):
  onset    first day, counting from 15 May, that starts 3 consecutive days >= 15.00 °C (count >= 1500, compared as
           integers so no float rounding can move a cell sitting exactly on 15.00 °C)
  states   a day of year (1 Jan = 1), or
           LEFT        -1  already warm on 15 May: the 15 May value is >= 15.00 °C, so the onset may lie before the window
           NOT_REACHED -2  no such 3-day run by 30 Sep
           INCOMPLETE  -3  the cell has a value on some but not all 139 days of that summer
           NO_VALUE    -9  no value on any day (land)
  onset_1day   the same with a single day >= 15.00 °C (sensitivity of the rule only)
  days_15_jun_sep   days >= 15.00 °C from 1 Jun to 30 Sep (122 days at most): cut off at 30 Sep, where the sea is often
           still warm, so it is a lower bound on the season, not its length
  days_below_after  for a dated summer, days below 15.00 °C from the onset day to 30 Sep: the sea can fall back below the
           line after its first crossing (0 for summers without a date)
  smax     the summer's warmest day: the highest daily value, 15 May-30 Sep, in counts (°C = count / 100); codes
           INCOMPLETE -3 and NO_VALUE -9 as above (a real maximum that low cannot occur in these seas in summer)
Usage: make_product.py CROPS_DIR MANIFEST_CSV [OUT_NPZ]   (OUT_NPZ defaults to data/onset_product.npz)
"""
import csv
import datetime as dt
import hashlib
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YEARS = list(range(2003, 2024))
THRESHOLD = 1500                                     # counts: 15.00 °C
FILL = -32768
LEFT, NOT_REACHED, INCOMPLETE, NO_VALUE = -1, -2, -3, -9
AREAS = {   # crop shape: what the product's `source` says about how the crops were read
    (290, 440): ("daily crops of 47-61.5 N, 12 W-10 E read through data/sst_icechunk.zip (snapshot ETY0B7Q388PQJWWCDBXG), "
                 "chunks 3.1 and 3.2 of each day, by build/rebuild_crops.py --wide"),
    (260, 240): ("daily UK crops decoded from HTTP range reads of chunk 0.3.1, the chunk data/sst_icechunk.zip (snapshot "
                 "ETY0B7Q388PQJWWCDBXG) points at")}


def window(year):
    """The 139 days 15 May-30 Sep of one summer."""
    return [dt.date(year, 5, 15) + dt.timedelta(days=k) for k in range((dt.date(year, 9, 30) - dt.date(year, 5, 15)).days + 1)]


def crop_sha(a):
    return hashlib.sha256(np.ascontiguousarray(a, dtype="<i2").tobytes()).hexdigest()


def first_run(warm, run):
    """Index of the first day starting `run` consecutive warm days (axis 0), or -1."""
    ok = warm[: len(warm) - run + 1].copy()
    for k in range(1, run):
        ok &= warm[k: len(warm) - run + 1 + k]
    return np.where(ok.any(0), ok.argmax(0), -1)


def onset_codes(first, warm0, valid_days, start_doy, n_days):
    out = np.where(first >= 0, start_doy + first, NOT_REACHED).astype("int16")
    out[warm0] = LEFT
    out[(valid_days > 0) & (valid_days < n_days)] = INCOMPLETE
    out[valid_days == 0] = NO_VALUE
    return out


def summer(crops_dir, year, sha, shape):
    days = window(year)
    stack = np.empty((len(days), *shape), "int16")
    for k, d in enumerate(days):
        key = d.strftime("%Y%m%d")
        a = np.load(os.path.join(crops_dir, key + ".npy"))
        if a.shape != shape or a.dtype != np.int16:
            sys.exit(f"{key}: crop is {a.shape} {a.dtype}, expected {shape} int16")
        if crop_sha(a) != sha[key]:
            sys.exit(f"{key}: crop differs from the manifest's sha256; nothing written")
        stack[k] = a
    return days, stack


def main(crops_dir, manifest, out):
    rows = list(csv.DictReader(open(manifest)))
    sha = {r["day"]: r["crop_sha256"] for r in rows}
    need = [d.strftime("%Y%m%d") for y in YEARS for d in window(y)]
    missing = [d for d in need if not os.path.exists(os.path.join(crops_dir, d + ".npy")) or d not in sha]
    if missing:
        sys.exit(f"{len(missing)} of {len(need)} days missing (first {missing[:3]}); nothing written")
    area = np.load(os.path.join(crops_dir, need[0] + ".npy"), mmap_mode="r").shape
    if area not in AREAS:
        sys.exit(f"crops are {area}, expected one of {list(AREAS)}")
    lat, lon = np.round(47.025 + 0.05 * np.arange(area[0]), 3), np.round(-11.975 + 0.05 * np.arange(area[1]), 3)
    # the read itself, when the manifest records it (data/crop_manifest_wide.csv): GETs, failed tries, when
    read = (f"{sum(int(r['gets']) for r in rows):,} GETs, {sum(int(r['attempts']) - 1 for r in rows)} "
            f"failed; crops saved {rows[0]['saved_at'][:19].replace('T', ' ')} to {rows[-1]['saved_at'][11:19]} (local time)"
            if "gets" in rows[0] else "")
    shape = (len(YEARS), *area)
    onset, onset_1day = np.empty(shape, "int16"), np.empty(shape, "int16")
    days_15, valid_days, below_after = np.empty(shape, "uint8"), np.empty(shape, "uint8"), np.empty(shape, "uint8")
    sst_0515, smax = np.empty(shape, "int16"), np.empty(shape, "int16")
    for k, y in enumerate(YEARS):
        days, a = summer(crops_dir, y, sha, area)
        valid = a != FILL
        warm = a >= THRESHOLD                        # FILL (-32768) is never warm
        valid_days[k] = valid.sum(0)
        start = days[0].timetuple().tm_yday
        onset[k] = onset_codes(first_run(warm, 3), warm[0], valid_days[k], start, len(days))
        onset_1day[k] = onset_codes(first_run(warm, 1), warm[0], valid_days[k], start, len(days))
        since = np.arange(len(days))[:, None, None] >= (onset[k] - start)[None]   # on or after the onset day
        below_after[k] = np.where(onset[k] > 0, (since & valid & ~warm).sum(0), 0)
        june1 = days.index(dt.date(y, 6, 1))
        days_15[k] = warm[june1:].sum(0)
        sst_0515[k] = a[0]
        smax[k] = np.where(valid_days[k] == len(days), a.max(0), np.where(valid_days[k] > 0, INCOMPLETE, NO_VALUE))
        print(f"{y}: {len(days)} days checked", flush=True)
    counts = {name: (onset == code).sum(0).astype("uint8")
              for name, code in (("n_left", LEFT), ("n_not_reached", NOT_REACHED), ("n_incomplete", INCOMPLETE))}
    counts["n_dated"] = (onset > 0).sum(0).astype("uint8")
    np.savez_compressed(
        out, onset_doy=onset, onset_doy_1day=onset_1day, days_15_jun_sep=days_15, days_below_after=below_after, valid_days=valid_days,
        sst_0515=sst_0515, smax=smax, **counts, lat=lat, lon=lon, years=np.array(YEARS, "int16"),
        codes=np.array(["-1 already warm on 15 May", "-2 not reached by 30 Sep",
                        "-3 incomplete (a day without value)", "-9 no value (land)"]),
        rule=("onset = first day from 15 May starting 3 consecutive days with analysed_sst >= 15.00 C "
              "(count >= 1500); window 15 May-30 Sep; left-censored if 15 May >= 15.00 C"),
        rule_1day="the same with 1 day >= 15.00 C (sensitivity only)",
        days_15_window="1 Jun-30 Sep (122 days), cut off at 30 Sep",
        days_below_after_rule="dated summers: days below 15.00 C from the onset day to 30 Sep; 0 otherwise",
        smax_rule=("smax = highest daily analysed_sst of the summer, 15 May-30 Sep (139 days), count (C = count / 100); "
                   "-3 incomplete (a day without value), -9 no value (land)"),
        threshold_count=THRESHOLD, units="onset_doy: day of year (1 Jan = 1); sst_0515, smax: count, C = count / 100",
        source=("ESA SST CCI / EOCIS SST CDR v3.0 analysed_sst (CC BY 4.0), via the EO DataHub catalogue "
                f"(eocis-sst-cdrv3); {AREAS[area]}; each crop checked against {os.path.relpath(manifest, ROOT)} sha256"),
        **({"read": read} if read else {}),
        manifest_sha256=hashlib.sha256(open(manifest, "rb").read()).hexdigest(),
        crops_checked=len(need), built=dt.date.today().isoformat(), script="build/make_product.py")
    sea = counts["n_dated"] + counts["n_left"] + counts["n_not_reached"] + counts["n_incomplete"] > 0
    print(f"{out}: {os.path.getsize(out):,} bytes; {len(need)} crops checked against the manifest; sea cells {int(sea.sum())}; "
          f"cell-years: dated {int((onset > 0).sum())}, left {int((onset == LEFT).sum())}, "
          f"not reached {int((onset == NOT_REACHED).sum())}, incomplete {int((onset == INCOMPLETE).sum())}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else os.path.join(ROOT, "data", "onset_product.npz"))
