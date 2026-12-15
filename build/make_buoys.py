"""Offline: daily sea temperature at moored buoys for the notebook's trust check, from cached hourly records (no
network). Writes data/buoys_daily.csv (buoy, date, temp_c, hours) for 15 May-30 Sep of every year with data, and
data/buoys.json (position, source file sha256, licence and credit per buoy).

Cleaning, the same for every buoy: keep 2 < T < 25 °C (and QC_Flag != 9 where the record has one), average to hourly
values, drop hours more than 2 °C from a 5-day running median (spikes), then a daily mean (UTC day) where at least 20
hourly values exist; otherwise the day is missing.
Usage: make_buoys.py IRISH_BUOY_DIR MOON_EXTRACTS_DIR
  IRISH_BUOY_DIR holds M2.csv ... M5.csv, Marine Institute ERDDAP IWBNetwork downloads (station_id, longitude,
  latitude, time, SeaTemperature, QC_Flag; 2003-2023); MOON_EXTRACTS_DIR holds the Moon notebook's hourly extracts of
  Cefas Liverpool Bay SmartBuoy and WaveNet (2003-2014) and the ASTAN buoy off Roscoff (2015-2019)."""
import hashlib
import json
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
irish, moon = sys.argv[1], sys.argv[2]
IMI = ("Irish Weather Buoy Network, Marine Institute, Ireland (ERDDAP dataset IWBNetwork)", "CC BY 4.0",
       "Irish Weather Buoy Network data courtesy of the Marine Institute, Ireland, CC BY 4.0")
CEFAS = ("Cefas Data Hub", "Open Government Licence v3.0", "includes Crown copyright, Cefas 2026")
ASTAN = ("Bozec, Loisel & Bureau (2025), ASTAN cardinal buoy, SEANOE, doi:10.17882/106537", "CC BY 4.0",
         "ASTAN cardinal buoy data, Bozec et al. (2025), SEANOE, CC BY 4.0")
EXTRACTS = {"Cefas Liverpool Bay SmartBuoy": ("cefas_liverpool_bay_smartbuoy_hourly_2003_2014.csv", 53.5344, -3.3623, CEFAS),
            "Cefas Liverpool Bay WaveNet": ("cefas_liverpool_bay_wavenet_hourly_2003_2014.csv", 53.5335, -3.3532, CEFAS),
            "ASTAN Roscoff": ("astan_roscoff_hourly_2015_2019.csv", 48.74861, -3.961111, ASTAN)}


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def daily(hourly):
    s = hourly[(hourly > 2) & (hourly < 25)]
    s = s[~s.index.duplicated()].resample("1h").mean()
    med = s.rolling(121, center=True, min_periods=24).median()
    s = s.where((s - med).abs() <= 2)
    d = s.resample("1D").mean().where(s.resample("1D").count() >= 20)
    return d[(d.index.strftime("%m%d") >= "0515") & (d.index.strftime("%m%d") <= "0930")]


rows, meta = [], {}
for b in ("M2", "M3", "M4", "M5"):
    f = os.path.join(irish, f"{b}.csv")
    df = pd.read_csv(f, skiprows=[1])
    df = df[(df.QC_Flag != 9) & (df.SeaTemperature != -999)]
    t = pd.to_datetime(df.time).dt.tz_localize(None)
    d = daily(pd.Series(df.SeaTemperature.values, index=t))
    name = f"Marine Institute {b}"
    meta[name] = dict(lat=float(df.latitude.iloc[0]), lon=float(df.longitude.iloc[0]), file=f"{b}.csv", sha256=sha(f),
                      source=IMI[0], licence=IMI[1], credit=IMI[2])
    rows.append(pd.DataFrame(dict(buoy=name, date=d.index.date, temp_c=d.values)))
for name, (fname, la, lo, (src, lic, credit)) in EXTRACTS.items():
    f = os.path.join(moon, fname)
    df = pd.read_csv(f, parse_dates=["time_utc"])
    d = daily(pd.Series(df.temp_degC.values, index=df.time_utc))
    meta[name] = dict(lat=la, lon=lo, file=fname, sha256=sha(f), source=src, licence=lic, credit=credit)
    rows.append(pd.DataFrame(dict(buoy=name, date=d.index.date, temp_c=d.values)))
out = pd.concat(rows).dropna()
out["temp_c"] = out.temp_c.round(3)
path = os.path.join(ROOT, "data", "buoys_daily.csv")
out.to_csv(path, index=False)
json.dump(dict(cleaning=__doc__.split("\n\n")[1].replace("\n", " "), buoys=meta), open(os.path.join(ROOT, "data", "buoys.json"), "w"), indent=1)
print(f"{path}: {os.path.getsize(path):,} bytes, {len(out)} buoy-days")
print(out.groupby("buoy").date.agg(["count", "min", "max"]).to_string())
