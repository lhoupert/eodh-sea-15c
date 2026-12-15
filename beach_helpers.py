"""Plumbing for When_does_my_sea_pass_15C.ipynb, kept out of the notebook so its cells show the science.

Keep this file in the same folder as the notebook. What is here:
- setup(): pinned installs into a private folder, printed;
- the request gate: every request to CEDA (ceda_get) and EODH's TiTiler (capped_get) is counted before it is sent
  and refused past its cap; the counters end up in outputs/run_paths.json;
- HEAD (the numbers the text quotes, saved to outputs/headline.json) and PATHS (what each step read live or from saved
  files);
- the date rule applied to one series (summer_numbers), formatting, and the figures.
Nothing here sends a request on import. Code: MIT (see the notebook's licence section).
"""
import datetime as dt
import importlib.metadata as md
import io
import json
import os
import subprocess
import sys
import textwrap
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from IPython.display import Markdown, display
from matplotlib.colors import ListedColormap, to_rgb
from matplotlib.figure import Figure
from matplotlib.patheffects import withStroke

HEAD = {}                                            # the headline numbers, saved to outputs/headline.json
PATHS = {}                                           # for each step: what was read live, what came from saved files

SST_CREDIT = ("Sea temperature: EOCIS SST CDR v3 analysed_sst (ESA CCI, C3S, NERC EOCIS; Embury et al. 2024; CC BY 4.0) "
              "via EO DataHub and CEDA")
BUOY_CREDIT = ("Buoys (outside EODH): Marine Institute, Ireland (CC BY 4.0); includes Crown copyright, Cefas 2026 (OGL v3); "
               "ASTAN, Bozec et al. 2025, SEANOE (CC BY 4.0)")
CHUK_CREDIT = ("Land cover and built area: EOCIS CHUK geospatial information v1.1 (Lloyd-Hughes et al. 2025; CC BY 4.0) "
               "via EO DataHub")

STATE = {-1: "already warm on 15 May", -2: "not reached by 30 Sep", -3: "incomplete"}
FILL, THRESHOLD = -32768, 1500                       # EOCIS counts: °C = count / 100; 15.00 °C = 1500


# ---------------------------------------------------------------------------------------------------------- setup
PINS = {"icechunk": "2.3.1", "zarr": "3.4.2", "xarray": "2026.9.0", "google-crc32c": "1.9.0", "msgspec": "0.22.0"}
MAP_PINS = ["lonboard==0.17.0", "anywidget==0.11.0", "arro3-core==0.9.1", "arro3-compute==0.9.1", "arro3-io==0.9.1",
            "geoarrow-rust-core==0.6.3", "psygnal==0.16.1"]


def version(name, path=None):
    found = [d.version for d in md.distributions(name=name, path=path or sys.path)]
    return found[0] if found else None


def pip_install(pins, target=None):
    """Install pins quietly; pip's exit code (0: done). Its own messages are not shown: they can carry local paths."""
    cmd = [sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--only-binary", ":all:", *pins]
    return subprocess.run(cmd + (["--target", target, "--upgrade"] if target else []), capture_output=True, text=True).returncode


def setup():
    """icechunk is not in the EODH image, and the image's xarray and zarr are too old to read an Icechunk store. The pins
    go into a folder of their own (cache/icechunk-pyXY), which only this notebook puts first on its search path, so no
    package of the Python environment is replaced. lonboard and 6 helpers are added to the environment itself if missing
    (its map needs Jupyter's own folders). It must run before anything imports xarray or zarr (pyeodh does): an older
    copy already imported would stay in use. Prints what it did, or stops the run with one plain message; returns
    whether the interactive map can be drawn."""
    early = [n for n in ("xarray", "zarr") if n in sys.modules and sys.modules[n].__version__ != PINS[n]]
    if early:
        raise Stop(f"{' and '.join(early)} {sys.modules[early[0]].__version__} was imported before this setup cell. "
                   "Restart the kernel and run the cells from the top.")
    libs = os.path.abspath(f"cache/icechunk-py{sys.version_info.major}{sys.version_info.minor}")
    missing = [f"{n}=={v}" for n, v in PINS.items() if v not in (version(n), version(n, [libs]))]
    did = []
    if missing:
        code = pip_install(missing, target=libs)
        if code:
            raise Stop(f"could not install {', '.join(missing)} (pip exit code {code}), which this notebook needs to "
                       "read the sea-temperature store. It needs the internet and Python 3.12 or newer; check both, then run this cell again.")
        did.append(f"installed {', '.join(missing)} into cache/")
    sys.path.insert(0, libs)
    if version("lonboard") is None:
        did.append("added lonboard 0.17.0 and 6 helpers" if not pip_install(MAP_PINS) else
                   "lonboard could not be added (the static maps are shown instead)")
    print("Setup:", "; ".join(did) if did else "every pinned package already in place, nothing installed", end=". ")
    print("Using:", ", ".join(f"{n} {version(n)}" for n in [*PINS, "lonboard"]) + ".")
    return version("lonboard") is not None


def with_timeout(call, seconds=60):
    """Run a catalogue call in a thread and stop waiting after `seconds` (pyeodh has no timeout of its own)."""
    pool = ThreadPoolExecutor(1)
    try:
        return pool.submit(call).result(timeout=seconds)
    finally:
        pool.shutdown(wait=False)


# --------------------------------------------------------------------------------------------- the request gate
class Stop(Exception):
    """Stops the run with one plain message instead of a traceback."""

    def _render_traceback_(self):
        return [f"Stopped: {self}"]


class Skipped(Exception):
    """A read that the notebook's own rules did not send."""


LIVE = dict(gets=0, retries=0, seconds=0.0, up=True, last=0.0, cap=0)   # every request this run sends to CEDA, and
                                                     # how many of them were retries
OTHER = {}                                           # the same for EODH's TiTiler


def set_caps(ceda, eodh):
    """Start this run afresh: a second Run All in the same kernel keeps nothing of the first."""
    LIVE.update(gets=0, retries=0, seconds=0.0, up=True, last=0.0, cap=ceda)
    HEAD.clear()
    PATHS.clear()
    OTHER.update({host: dict(gets=0, cap=cap, up=True, last=0.0, bytes=0)
                  for host, cap in (("eodatahub.org.uk", eodh),)})


def capped_get(host, url, params=None):
    """One HTTP GET to EODH's TiTiler: counted before it is sent and refused past that host's cap; at
    least 0.2 s apart; the first failure stops further reads from that host."""
    h = OTHER[host]
    if not h["up"]:
        raise Skipped(f"{host} did not answer earlier in this run")
    if h["gets"] >= h["cap"]:
        raise Skipped(f"{host}: cap of {h['cap']} requests reached")
    time.sleep(max(0.0, 0.2 - (time.perf_counter() - h["last"])))
    h["last"] = time.perf_counter()
    h["gets"] += 1
    try:
        r = requests.get(url, params=params, timeout=(5, 15))   # connect, then between bytes: a hung host costs ~15 s
        r.raise_for_status()
        h["bytes"] += len(r.content)
        return r
    except Exception:
        h["up"] = False
        raise


def ceda_get(fetch, n_gets=1):
    """Run one read from CEDA (`fetch`, which sends `n_gets` requests) under this notebook's rules: never more than the
    CEDA cap in all, counted before they are sent; starts at least 0.5 s apart; after a failure wait 15 s, then 30 s, and
    try again; after a third failure, no further CEDA read is tried in this run."""
    if not LIVE["up"]:
        raise Skipped("CEDA did not answer earlier in this run")
    for attempt, wait in enumerate((15, 30, None)):
        if LIVE["gets"] + n_gets > LIVE["cap"]:
            raise Skipped(f"MAX_REQUESTS = {LIVE['cap']} reached ({LIVE['gets']} sent)")
        time.sleep(max(0.0, 0.5 - (time.perf_counter() - LIVE["last"])))
        LIVE["last"] = start = time.perf_counter()
        LIVE["gets"] += n_gets
        LIVE["retries"] += n_gets if attempt else 0
        try:
            values = fetch()
            LIVE["seconds"] += time.perf_counter() - start
            return values
        except Exception as e:
            LIVE["seconds"] += time.perf_counter() - start
            error = e
        if wait is not None:
            time.sleep(wait)
    LIVE["up"] = False
    raise error


def ceda_sent(since=(0, 0)):
    """'139 requests', or '139 requests + 1 retry': CEDA requests sent since `since` (a (gets, retries) pair taken
    earlier from LIVE), the retries apart."""
    n, r = LIVE["gets"] - since[0], LIVE["retries"] - since[1]
    return f"{n - r} request{'s' * (n - r != 1)}" + (f" + {r} retr{'ies' if r > 1 else 'y'}" if r else "")


def request_summary():
    """The request counters, for outputs/run_paths.json and the last printed line."""
    PATHS["CEDA requests"] = f"{ceda_sent()} sent, {LIVE['seconds']:.0f} s"
    for host, h in OTHER.items():
        PATHS[f"{host} requests"] = f"{h['gets']} sent (cap {h['cap']}), {h['bytes'] / 1e6:.2f} MB"
    return f"CEDA {ceda_sent()}, " + ", ".join(f"{host} {h['gets']}" for host, h in OTHER.items())


# ----------------------------------------------------------------------------------------------------- formatting
def why(e):
    """A short reason for a failed read: the error type and the start of its first line (for a connection error from
    requests, only the host it could not reach)."""
    first = str(e).splitlines()[0] if str(e) else ""
    if "ConnectionPool(host='" in first:
        return f"{type(e).__name__}: no connection to {first.split(chr(39))[1]}"
    return f"{type(e).__name__}: {textwrap.shorten(first, 70) if first else 'no answer'}"


def fmt_ll(la, lo):
    return f"{la:.2f}° N, {abs(lo):.2f}° {'E' if lo >= 0 else 'W'}"


def lon_txt(x):
    """'12° W', '0°', '10° E' (to 0.1°)."""
    return "0°" if round(x, 1) == 0 else f"{abs(round(x, 1)):g}° {'E' if x > 0 else 'W'}"


def may15(year):
    """Day of year of 15 May (135, or 136 in a leap year)."""
    return dt.date(int(year), 5, 15).timetuple().tm_yday


def date_of(days_after_may15):
    """'14 Jun' for a number of days after 15 May (the same calendar date in every year)."""
    return f"{dt.date(2023, 5, 15) + dt.timedelta(days=round(float(days_after_may15))):%-d %b}"


def doy_text(year, doy):
    """'13 Jun' for a day of year, or the state of a summer without a date."""
    return f"{dt.date(int(year), 1, 1) + dt.timedelta(int(doy) - 1):%-d %b}" if doy > 0 else STATE.get(int(doy), "no value")


def summers_list(ys):
    """'2007, 2010' for up to six summers, else '19 summers'."""
    return ", ".join(map(str, ys)) if len(ys) <= 6 else f"{len(ys)} summers"


def ordinal(n):
    return f"{n}{'st' if n == 1 else 'nd' if n == 2 else 'rd' if n == 3 else 'th'}"


def km_from(la, lo, la2, lo2):
    """Distance (km) from (la, lo) to (la2, lo2), on the notebook's flat grid (longitude scaled at la)."""
    return 111.2 * float(np.hypot(la2 - la, (lo2 - lo) * np.cos(np.radians(la))))


def nearest(lat, lon, mask, la, lo):
    """Row, column and distance (km) of the cell of `mask` nearest (la, lo)."""
    d = np.where(mask, np.hypot(lat[:, None] - la, (lon[None, :] - lo) * np.cos(np.radians(la))), np.inf)
    j, i = np.unravel_index(d.argmin(), d.shape)
    return j, i, 111.2 * float(d[j, i])


# ------------------------------------------------------------------------------------------------------- the rule
def buoy_onset(s, y):
    """The rule on one buoy summer (daily °C, indexed by date): day of year, 'left' (already warm on 15 May),
    'not reached', or None (a missing day before the crossing, so the rule cannot decide)."""
    x = s.reindex(pd.date_range(f"{y}-05-15", f"{y}-09-30")).values
    if np.isnan(x[0]):
        return None
    if x[0] >= 15:
        return "left"
    for k in range(len(x) - 2):
        if np.isnan(x[: k + 3]).any():
            return None
        if (x[k: k + 3] >= 15).all():
            return may15(y) + k
    return "not reached"


def summer_numbers(counts, year):
    """The product's numbers for one cell and summer, from its 139 daily values as stored (counts, -32768 = no value):
    the same rule as build/make_product.py, written again here for the live recompute."""
    v = np.asarray(counts, int)
    valid, warm = v != FILL, v >= THRESHOLD
    n_valid, start = int(valid.sum()), may15(year)
    run = np.convolve(warm, np.ones(3, int), "valid") == 3
    onset = start + int(run.argmax()) if run.any() else -2
    if warm[0]:
        onset = -1
    if 0 < n_valid < len(v):
        onset = -3
    if n_valid == 0:
        onset = -9
    below = int((valid & ~warm)[onset - start:].sum()) if onset > 0 else 0
    smax = int(v.max()) if n_valid == len(v) else -3 if n_valid else -9
    return dict(onset_doy=onset, days_15_jun_sep=int(warm[17:].sum()), days_below_after=below, smax=smax,
                valid_days=n_valid, sst_0515=int(v[0]))


def air_link(place, point, dates):
    """April-May air temperature (ERA5, saved series in data/fallback/era5_spring.csv, read once by build/era5_link.py)
    against the crossing date, for the four beaches that have one; None elsewhere."""
    from scipy import stats
    saved = pd.read_csv("data/fallback/era5_spring.csv")
    beach = saved[(saved.beach == place) & (saved.inland_km == 30)]
    known = {"Brighton": (50.819, -0.137), "Plymouth": (50.364, -4.142), "Newquay": (50.417, -5.100),
             "Tynemouth": (55.0265, -1.4235)}            # the points build/era5_link.py used
    if known.get(place) != tuple(point) or beach.empty:
        return None
    pair = pd.DataFrame({"t": beach.set_index("year").t2m_apr_may, "d": dates}).dropna()
    if len(pair) < 10:
        return None
    left_out = len(beach) - len(pair)                # summers without a crossing date
    r = stats.pearsonr(pair.t, pair.d)[0]
    lo, hi = np.tanh(np.arctanh(r) + np.array([-1.96, 1.96]) / np.sqrt(len(pair) - 3))
    HEAD.update(r=round(float(r), 2), r_lo=round(float(lo), 2), r_hi=round(float(hi), 2), r_n=len(pair))
    link = ("a warm April-May does not clearly bring the date forward" if lo <= 0 <= hi else
            f"a warm April-May goes with {'an earlier' if r < 0 else 'a later'} date")
    return (f"{link} (r = {r:+.2f}, 95% range {lo:+.2f} to {hi:+.2f}, over the {len(pair)} summers that passed 15 °C"
            + (f"; the {left_out} that did not are left out" if left_out else "")
            + f"; ERA5 air over land at {fmt_ll(beach.era5_lat.iloc[0], beach.era5_lon.iloc[0])}, saved series)")


# ---------------------------------------------------------------------------------------------- the short answer
def answer(beach, o, years, km):
    """The typical date and the short answer for the beach's cell, into HEAD. The typical summer: the average date when
    every summer has one, or when at least half have one and none was already warm on 15 May (then the average of the
    summers that got there, as in the beach table); else the middle summer, counting "already warm" as earliest and
    "not reached" as latest (that middle summer can itself be one of those). Returns (typical, SOME, middle)."""
    dated, n = beach.days_after_15_may.dropna(), len(years)
    ranked = np.sort(np.where(o > 0, beach.days_after_15_may.fillna(0), np.where(o == -1, -1, 999)))
    middle = ranked[(n - 1) // 2]
    some = HEAD["n_dated"] < n and HEAD["n_left"] == 0 and 2 * HEAD["n_dated"] >= n
    if HEAD["n_dated"] == n:
        typical, word = dated.mean(), f"on average over {HEAD['years_label']} (mean of {n} summers)"
    elif some:
        typical, word = dated.mean(), "on average"
    elif 0 <= middle < 999:
        typical, word = float(middle), f"in the middle one of the {n} summers of {HEAD['years_label']}"
    else:
        typical, word = None, None
    HEAD["typical"] = date_of(typical) if typical is not None else None
    if len(dated):
        first, last = dated.idxmin(), dated.idxmax()
        HEAD.update(earliest=f"{date_of(dated[first])} ({first})", latest=f"{date_of(dated[last])} ({last})")
    states = [f"{HEAD['n_left']} already warm on 15 May"] * bool(HEAD["n_left"]) + \
             [f"{HEAD['n_not']} not reached by 30 Sep"] * bool(HEAD["n_not"])
    reach = f"it got there in {'all' if HEAD['n_dated'] == n else str(HEAD['n_dated']) + ' of'} {n} summers"
    others = f"; in the other {HEAD['n_dated']} it passed 15 °C between {HEAD['earliest']} and {HEAD['latest']}" if HEAD["n_dated"] else ""
    early = HEAD.get("earliest")
    if len(dated):   # an early date is fragile if under a quarter of the June-September days from it on reached 15 °C
        d15 = int(beach.days_15C_jun_sep[first])
        left = 122 - max(0, int(dated[first]) - 17)   # June-September days from the crossing on (1 Jun = 15 May + 17)
        if 4 * d15 < left:
            early = f"{early[:-1]}: just {d15} days that warm)"
    if some:
        when = (f"the sea passed 15 °C in **{HEAD['n_dated']} of {n}** summers of {HEAD['years_label']}, on "
                f"{HEAD['typical']} {word} when it did, from {HEAD['earliest']} to {HEAD['latest']}")
    elif HEAD["typical"]:
        when = (f"the sea passed 15 °C on **{HEAD['typical']}** {word}, as early as {HEAD['earliest']} and as late as "
                f"{HEAD['latest']}; {reach}" + (f" ({', '.join(states)})" if states else ""))
    elif middle < 0:
        when = (f"the sea was already at or above 15 °C on 15 May in **{HEAD['n_left']} of {n}** summers of "
                f"{HEAD['years_label']}, so it passed the line before this record's 15 May start{others}")
    else:
        when = f"the sea did not pass 15 °C by 30 September in **{HEAD['n_not']} of {n}** summers of {HEAD['years_label']}{others}"
    HEAD["when"] = (f"at the nearest sea cell, {km:.0f} km away, " if km > 10 else "") + when
    n_fell = int((beach.days_below_15C_after_crossing > 0).sum())   # summers that fell back below after the crossing
    after = "every crossing" if n_fell == HEAD["n_dated"] else f"{n_fell} of the {HEAD['n_dated']} crossings"
    fell = f" It fell back below 15 °C after {after}." if n_fell else ""
    when = HEAD["when"].replace(HEAD["earliest"], early, 1) if early else HEAD["when"]   # the short answer flags it
    HEAD["answer"] = (f"on average the sea there is at or above 15 °C on **{HEAD['days15_text']} of the 122 days** of "
                      f"June-September. {when[0].upper()}{when[1:]}.{fell}")
    return typical, some, middle


# ---------------------------------------------------------------------------------------------------- the figures
LAND, GREY, DARK, BLUE = "#efe7d4", "#aab6c2", "#5f6870", "#0072B2"
HALO = [withStroke(linewidth=3, foreground="white")]
# Colour: a one-hue orange scale (lightness carries the value) with greys and one blue: readable with the common
# colour-vision deficiencies. EOCIS sea temperature is blue in every line figure.


def ticks_dates(lo, hi, margin=5):
    t = [v for v in (17, 31, 47, 61, 78, 92, 109, 123) if lo + margin <= v <= hi - margin]   # 1 Jun, 15 Jun ... 15 Sep
    return [lo, *t, hi]


def map_axes(ax, lat):
    ax.set_aspect(1 / np.cos(np.radians(lat.mean())))
    ax.set(xlabel="longitude (°, east positive)", ylabel="latitude (°N)")


def hero_figure(path, place, lat, lon, extent, classes, mean_after, beach, o, typical, some, middle, iy, ix):
    """Left: the average crossing date in every cell dated every summer, greys elsewhere. Right: each summer at the
    beach. Returns the figure description."""
    sea, some_c, never, warm = classes
    fig = plt.figure(figsize=(13, 6.6))
    grid = fig.add_gridspec(1, 2, width_ratios=[1, 1.5], wspace=0.2)
    ax = fig.add_subplot(grid[0])
    cats = np.full(sea.shape, np.nan)
    for value, mask in ((0, ~sea), (1, some_c), (2, never), (3, warm)):
        cats[mask] = value
    palette = [LAND, GREY, DARK, BLUE]
    ax.imshow(cats, origin="lower", extent=extent, cmap=ListedColormap(palette), vmin=-0.5, vmax=3.5, interpolation="nearest")
    lo_d, hi_d = np.nanpercentile(mean_after, [2, 98])
    m = ax.imshow(mean_after, origin="lower", extent=extent, cmap="Oranges_r", vmin=lo_d, vmax=hi_d, interpolation="nearest")
    mark, = ax.plot(lon[ix], lat[iy], marker="o", ms=11, mfc="none", mec="black", mew=2, clip_on=False, ls="none", label=place)
    map_axes(ax, lat)
    ax.set_title(f"Average date the sea passes 15 °C, {HEAD['years_label']}\n(coloured where it did so in every summer: "
                 f"{HEAD['full_pct']}% of sea cells)", fontsize=11)
    cb = fig.colorbar(m, ax=ax, orientation="horizontal", pad=0.09, shrink=0.95, label="average date of passing 15 °C")
    t = ticks_dates(lo_d, hi_d)
    cb.set_ticks(t, labels=[date_of(v) for v in t])
    handles = [mark] + [plt.matplotlib.patches.Patch(color=c, label=txt) for c, txt, mask in zip(
        palette, ["land", "reached in some summers only", "never reached by 30 Sep", "already 15 °C on 15 May in some summers"],
        (~sea, some_c, never, warm)) if mask.any()]
    ax.legend(handles=handles, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.36), frameon=False, ncol=2)

    bx = fig.add_subplot(grid[1])
    ok = beach.days_after_15_may.notna()
    bx.scatter(beach.index[ok], beach.days_after_15_may[ok], s=52, c=beach.days_after_15_may[ok], cmap="Oranges_r",
               vmin=lo_d, vmax=hi_d, edgecolor="#7a2e0e", lw=0.8, zorder=3, label="date of passing 15 °C (3 days in a row; map colours)")
    for code, y_, mk, text in ((-2, 139, "^", "not reached by 30 Sep"), (-1, 0, "v", "already warm on 15 May")):
        yrs = beach.index[o == code]
        if len(yrs):
            bx.scatter(yrs, [y_] * len(yrs), s=46, marker=mk, facecolor="none", edgecolor=DARK, lw=1.5, zorder=3, label=text)
    n, label_avg = len(beach), "average" if HEAD["n_dated"] == len(beach) else "average, summers that got there" if some else "middle summer"
    if HEAD["typical"]:
        bx.axhline(typical, color=DARK, ls="--", lw=1)
        bx.annotate(f"{label_avg}: {HEAD['typical']}", (beach.index[0], typical), xytext=(0, 5), textcoords="offset points",
                    fontsize=9, color="#3d444a")
    yt = [0, 17, 31, 47, 61, 78, 92, 109, 123, 139]
    bx.set_yticks(yt, labels=["15 May"] + [date_of(v) for v in yt[1:-1]] + ["30 Sep"])
    span = beach.days_after_15_may.agg(["min", "max"]).fillna(70)      # zoom on the dates, unless a marker sits at an end
    bx.set_ylim(-6 if HEAD["n_left"] else span["min"] - 8, 145 if HEAD["n_not"] else span["max"] + 8)
    bx.xaxis.set_major_locator(plt.MaxNLocator(integer=True))
    bx.set_xlabel("summer")
    bx.set_title(f"Each summer, 5 km cell at {place}\n({HEAD['cell']}, circled on the map)", fontsize=11)
    bx.spines[["top", "right"]].set_visible(False)
    bx.grid(axis="y", color="#e5e5e5", lw=0.6)
    bx.legend(fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3)
    fig.suptitle(f"The sea off {place} passes 15 °C in {HEAD['n_dated']} of {n} summers, around {HEAD['typical']} when it does"
                 if some else f"The sea off {place} passes 15 °C around {HEAD['typical']}" if HEAD["typical"] else
                 f"The sea off {place} is already at 15 °C on 15 May in {HEAD['n_left']} of {n} summers" if middle < 0
                 else f"The sea off {place} passes 15 °C in {HEAD['n_dated']} of {n} summers", fontsize=13)
    fig.text(0.01, -0.1, f"{SST_CREDIT}.", fontsize=7)
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.show()
    return (f"*Figure description:* left, a map of the sea: {HEAD['full_pct']}% of sea cells passed 15 °C in every summer "
            f"and are coloured from early (dark orange) to late (pale) dates, from {date_of(lo_d)} to {date_of(hi_d)}; grey "
            f"cells reached 15 °C in some summers only or never; a black circle marks {place}. Right, one point per summer "
            f"{HEAD['years_label']} at {place}'s cell: "
            + (f"the date it passed 15 °C, from {HEAD['earliest']} to {HEAD['latest']}"
               + (f", with a dashed line at the {label_avg}, {HEAD['typical']}" if HEAD["typical"] else "")
               if HEAD["n_dated"] else "no summer passed 15 °C by the rule")
            + (f"; {HEAD['n_not']} summers did not reach it by 30 Sep (triangles at the top)" if HEAD["n_not"] else "")
            + (f"; {HEAD['n_left']} were already warm on 15 May (triangles at the bottom)" if HEAD["n_left"] else "") + ".")


TILES = "https://eodatahub.org.uk/titiler/core/cog"   # the EO DataHub's TiTiler (no key needed for open data)
LAND_COVER_COG = ("https://eocis.org/data/chuk_geospatial/EOCIS-CHUK_GEOSPATIAL_INFORMATION-L4-"
                  "LANDCOVER-MERGED-2023-fv1.1.tif")
SHORE_COLOURS = {16: "#e6c35cff", 18: "#e6c35cff", 15: "#8c8c8cff", 17: "#8c8c8cff",   # sediment yellow, rock grey
                 19: "#4d9a5aff", 20: "#3d444aff", 21: "#7d858cff"}                   # saltmarsh, urban, suburban; rest clear


def warmest_map(path, lat, lon, sea, extent, typ_warm, places, nearest_cell, band, area):
    """Every sea cell's typical warmest day, the 15 °C line and the beaches of the table. Returns the description."""
    fig, ax = plt.subplots(figsize=(7.6, 7.8))
    cmap_w = plt.get_cmap("Oranges").copy()
    cmap_w.set_bad(GREY)
    m = ax.imshow(np.ma.masked_invalid(np.where(sea, typ_warm, np.nan)), origin="lower", extent=extent, cmap=cmap_w,
                  vmin=12, vmax=20, interpolation="nearest")
    ax.imshow(np.where(sea, np.nan, 0), origin="lower", extent=extent, cmap=ListedColormap([LAND]), interpolation="nearest")
    line = ax.contour(lon, lat, np.where(sea, typ_warm, np.nan), levels=[15], colors=BLUE, linewidths=1.4)
    ax.clabel(line, fmt="15 °C", fontsize=8)
    for _, b in places.iterrows():
        j, i = nearest_cell(b.lat, b.lon)
        ax.plot(lon[i], lat[j], "o", ms=5, mfc="black", mec="white", mew=1, clip_on=False)
        left = b.beach in ("Newquay", "Skegness")     # labels to the right, except where they would cover a neighbour
        ax.annotate(f"{b.beach} {typ_warm[j, i]:.1f} °C", (lon[i], lat[j]), xytext=(-7 if left else 7, 0),
                    textcoords="offset points", ha="right" if left else "left", va="center", fontsize=8, path_effects=HALO,
                    annotation_clip=False)
    map_axes(ax, lat)
    ax.set_title(f"How warm the sea gets: typical warmest day, {HEAD['years_label']}\n(blue line: 15 °C)", fontsize=11)
    cb = fig.colorbar(m, ax=ax, orientation="horizontal", pad=0.08, shrink=0.9, extend="both",
                      label="typical warmest day of the summer, °C (median of 21 summers)")
    cb.ax.text(0.5, -3.2, textwrap.fill(f"{SST_CREDIT}.", 100), transform=cb.ax.transAxes, ha="center", va="top", fontsize=6.5)
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.show()
    return (f"*Figure description:* a map of the sea from {area}, coloured by the typical warmest day of the summer, from "
            f"pale (12 °C or less) to dark orange (20 °C or more): the median over sea cells falls from {band.iloc[0]:.1f} °C "
            f"at {band.index[0]} to {band.iloc[-1]:.1f} °C at {band.index[-1]}. A blue line marks 15 °C. Black dots mark the "
            f"beaches of the table, each labelled with its value.")


YEAR_PAL = [LAND, GREY, DARK, BLUE]                  # the classes under the colours of VIEWS: 0 to 3
YEAR_CLASSES = ["land", "gap in the record that summer", "not reached by 30 Sep", "already 15 °C on 15 May"]


def _year_grid(lat, lon):
    """Extent, aspect (1 / cos(latitude)) and height-to-width ratio of the grid's maps."""
    ext = [lon.min() - 0.025, lon.max() + 0.025, lat.min() - 0.025, lat.max() + 0.025]
    aspect = 1 / np.cos(np.radians(lat.mean()))
    return ext, aspect, (ext[3] - ext[2]) * aspect / (ext[1] - ext[0])


def _line15(ax, lat, lon, a, lw):
    v = a[np.isfinite(a)]
    if len(v) and v.min() < 15 < v.max():
        return ax.contour(lon, lat, a, levels=[15], colors=BLUE, linewidths=lw)


def year_frames(lat, lon, years, views, iy, ix, place, at_beach):
    """Each summer's map on one fixed colour scale, as a picture: a slider (and Play) through the summers and buttons
    between the views, drawn from arrays already in memory (no request). Needs only ipywidgets. Returns the widget box."""
    import ipywidgets as widgets
    ext, aspect, tall = _year_grid(lat, lon)

    def one_view(mode):
        s = views[mode]
        fig_ = Figure(figsize=(min(8.0, 6.0 / tall) + 1.0, 8.2), layout="constrained")
        ax_ = fig_.add_subplot()
        base = ax_.imshow(s["cls"][0], origin="lower", extent=ext, cmap=ListedColormap(YEAR_PAL), vmin=-0.5, vmax=3.5, interpolation="nearest")
        top = ax_.imshow(s["data"][0], origin="lower", extent=ext, cmap=s["cmap"], vmin=s["lim"][0], vmax=s["lim"][1], interpolation="nearest")
        ax_.plot(lon[ix], lat[iy], marker="o", ms=11, mfc="none", mec="black", mew=2, ls="none", clip_on=False)
        east = lon[ix] > ext[0] + 0.8 * (ext[1] - ext[0])
        ax_.annotate(place, (lon[ix], lat[iy]), xytext=(-9 if east else 9, 0), textcoords="offset points", va="center",
                     ha="right" if east else "left", fontsize=9, path_effects=HALO, annotation_clip=False)
        ax_.set_aspect(aspect)
        ax_.set(xlabel="longitude (°, east positive)", ylabel="latitude (°N)")
        cb_ = fig_.colorbar(top, ax=ax_, orientation="horizontal", shrink=0.9, extend="both", label=s["label"])
        if s.get("dates"):
            t = ticks_dates(*s["lim"], margin=10)
            cb_.set_ticks(t, labels=[date_of(v) for v in t])
        shown = np.unique(s["cls"][np.isfinite(s["cls"])]).astype(int)
        fig_.legend(handles=[plt.matplotlib.patches.Patch(color=YEAR_PAL[c], label=YEAR_CLASSES[c]) for c in shown],
                    loc="outside lower center", ncol=2, fontsize=8, frameon=False)
        state = dict(line=None)

        def draw(k):
            base.set_data(s["cls"][k])
            top.set_data(s["data"][k])
            if state["line"] is not None:
                state["line"].remove()
            state["line"] = None if s.get("dates") else _line15(ax_, lat, lon, s["data"][k], 1.4)
            ax_.set_title(f"Summer {years[k]}: {mode}\n{place}: {at_beach(mode, k)}", fontsize=11)
            buf = io.BytesIO()
            fig_.savefig(buf, format="png", dpi=100)
            return buf.getvalue()
        return draw

    draws, frames = {mode: one_view(mode) for mode in views}, {}
    summer = widgets.IntSlider(value=int(years[-1]), min=int(years[0]), max=int(years[-1]), description="summer")
    play = widgets.Play(value=int(years[-1]), min=int(years[0]), max=int(years[-1]), interval=800)
    widgets.jslink((play, "value"), (summer, "value"))
    view_of = widgets.ToggleButtons(options=list(views), style={"button_width": "auto"})
    picture = widgets.Image(format="png")

    def show(_=None):
        key = (view_of.value, list(years).index(summer.value))
        if key not in frames:                        # each frame is drawn once, then reused
            frames[key] = draws[key[0]](key[1])
        picture.value = frames[key]

    summer.observe(show, "value")
    view_of.observe(show, "value")
    show()
    return widgets.VBox([widgets.HBox([play, summer]), view_of, picture])


def year_panel(path, lat, lon, years, views, iy, ix, place):
    """Every summer of the first view of `views` as a small map, on one colour scale, saved to `path` and shown."""
    ext, aspect, tall = _year_grid(lat, lon)
    s = views[next(iter(views))]
    ncol = min(7, len(years))
    nrow = -(-len(years) // ncol)
    fig, axs = plt.subplots(nrow, ncol, figsize=(1.45 * ncol, 1.45 * tall * nrow + 0.8), squeeze=False, layout="constrained")
    for k, ax_ in enumerate(axs.flat):
        ax_.set_axis_off()
        if k >= len(years):
            continue
        ax_.imshow(s["cls"][k], origin="lower", extent=ext, cmap=ListedColormap(YEAR_PAL), vmin=-0.5, vmax=3.5, interpolation="nearest")
        mk = ax_.imshow(s["data"][k], origin="lower", extent=ext, cmap=s["cmap"], vmin=s["lim"][0], vmax=s["lim"][1], interpolation="nearest")
        _line15(ax_, lat, lon, s["data"][k], 0.8)
        ax_.plot(lon[ix], lat[iy], marker="o", ms=5, mfc="none", mec="black", mew=1.2, ls="none", clip_on=False)
        ax_.set_aspect(aspect)
        ax_.text(0.03, 0.97, str(years[k]), transform=ax_.transAxes, ha="left", va="top", fontsize=9, path_effects=HALO)
    cb = fig.colorbar(mk, ax=axs, orientation="horizontal", shrink=0.5, aspect=40, extend="both", label=s["label"])
    cb.ax.text(0.5, -3.4, textwrap.fill(f"{SST_CREDIT}.", 110), transform=cb.ax.transAxes, ha="center", va="top", fontsize=6.5)
    fig.suptitle(f"Warmest day of each summer, {HEAD['years_label']}, on one colour scale (blue line: 15 °C; circle: {place})",
                 fontsize=11)
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.show()


def _css_gradient(cmap, n=11):
    stops = ", ".join(f"rgb({r},{g},{b}) {100 * k / (n - 1):.0f}%"
                      for k, (r, g, b) in enumerate((np.array(cmap(np.linspace(0, 1, n)))[:, :3] * 255).astype(int)))
    return f"linear-gradient(to right, {stops})"


def year_map(lat, lon, sea, years, views, iy, ix, place, at_beach, have_lonboard):
    """Each summer as one lonboard map of the sea cells, on the fixed colour scales of the static maps, with the CHUK
    land cover drawn by EODH's TiTiler from zoom 8. Its slider and Play step through the summers and its buttons switch
    the view: only the cells' colours (precomputed here) are sent again, never the cells. Click a cell to read its
    values. The map draws only where the browser has anywidget's code, which a tab loads on reload after a fresh install.
    So the slider of static maps (year_frames) shows first, and a hidden probe widget, whose browser code sets
    alive=True, swaps the map in. Without lonboard, the slider of static maps alone. Returns the widget box to display."""
    fallback = year_frames(lat, lon, years, views, iy, ix, place, at_beach)
    if not have_lonboard:
        return fallback
    try:   # here, not at the top: this file is imported before setup() installs them
        import anywidget
        import ipywidgets as widgets
        import shapely
        import traitlets
        from arro3.core import Array, DataType, Table
        from geoarrow.rust.core import from_shapely
        from lonboard import BitmapTileLayer, Map, PolygonLayer, ScatterplotLayer
    except ImportError as e:
        print(f"lonboard could not start ({e}), so the slider of static maps is shown instead.")
        return fallback

    class Alive(anywidget.AnyWidget):
        """Draws nothing. Its browser code sets alive=True, which happens only where anywidget's browser code runs."""
        _esm = "export default { render({ model }) { model.set('alive', true); model.save_changes(); } };"
        alive = traitlets.Bool(False).tag(sync=True)

    years = [int(y) for y in years]
    modes = list(views)
    jj, ii = np.nonzero(sea)
    boxes = shapely.box(lon[ii] - 0.025, lat[jj] - 0.025, lon[ii] + 0.025, lat[jj] + 0.025)
    table = Table.from_pydict({"cell": Array([fmt_ll(lat[j], lon[i]) for j, i in zip(jj, ii)], type=DataType.string()),
                               "geometry": from_shapely(boxes, crs="EPSG:4326")})
    pal = np.array([np.array(to_rgb(c)) * 255 for c in YEAR_PAL], dtype=np.uint8)
    rgb = {}                                         # view -> (summers, cells, 3) uint8: every frame, computed once
    for mode, s in views.items():
        cmap, (lo, hi) = plt.get_cmap(s["cmap"]), s["lim"]
        out = np.empty((len(years), len(jj), 3), np.uint8)
        for k in range(len(years)):
            v, c = s["data"][k][jj, ii], s["cls"][k][jj, ii]
            out[k] = (np.asarray(cmap(np.clip((np.nan_to_num(v, nan=lo) - lo) / (hi - lo), 0, 1)))[:, :3] * 255).round()
            has = np.isfinite(c)
            out[k][has] = pal[c[has].astype(int)]
        rgb[mode] = out
    # opaque, so a cell shows exactly the legend colour (the basemap would lighten it)
    layer = PolygonLayer(table=table, get_fill_color=rgb[modes[0]][-1], opacity=1.0, stroked=False, pickable=True,
                         auto_highlight=True)
    tiles = BitmapTileLayer(   # 100 m land cover drawn by EODH's TiTiler; the browser fetches the tiles (zoom 8 and in)
        data=f"{TILES}/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png?url={LAND_COVER_COG}"
             + "&colormap=" + urllib.parse.quote(json.dumps(SHORE_COLOURS)),
        tile_size=256, min_zoom=8, max_zoom=14, extent=(-15, 47, 11, 62), max_requests=4, opacity=0.9)
    ring = ScatterplotLayer(table=Table.from_pydict({"geometry": from_shapely(
        shapely.points([lon[ix]], [lat[iy]]), crs="EPSG:4326")}), get_radius=6000, radius_min_pixels=7, filled=False,
        stroked=True, get_line_color=[0, 0, 0], line_width_min_pixels=2.5, pickable=False)
    m = Map([layer, tiles, ring], height=520, show_side_panel=False,
            view_state={"longitude": float(lon[ix]), "latitude": float(lat[iy]), "zoom": 6})

    summer = widgets.IntSlider(value=years[-1], min=years[0], max=years[-1], description="summer", continuous_update=False)
    play = widgets.Play(value=years[-1], min=years[0], max=years[-1], interval=1200)
    widgets.jslink((play, "value"), (summer, "value"))
    view_of = widgets.ToggleButtons(options=modes, style={"button_width": "auto"})
    title, legend, readout = widgets.HTML(), widgets.HTML(), widgets.HTML()
    picked = {"cell": (iy, ix)}

    def legend_html(mode):
        s = views[mode]
        lo, hi = s["lim"]
        ticks = ticks_dates(lo, hi, margin=10) if s.get("dates") else list(range(int(np.ceil(lo)), int(hi) + 1, 2))
        lab = date_of if s.get("dates") else (lambda v: f"{v:g} °C")
        marks = "".join(f'<span style="position:absolute; left:{100 * (t - lo) / (hi - lo):.1f}%; white-space:nowrap; '
                        f'transform:translateX({0 if t == lo else -100 if t == hi else -50}%); font-size:11px">{lab(t)}</span>'
                        for t in ticks)
        shown = sorted({int(c) for c in np.unique(s["cls"][np.isfinite(s["cls"])]) if c > 0})
        swatches = " ".join(f'<span style="display:inline-block; width:12px; height:12px; background:{YEAR_PAL[c]};'
                            f' vertical-align:middle"></span> {YEAR_CLASSES[c]}&nbsp;&nbsp;' for c in shown)
        return (f'<div style="max-width:520px; font-size:12px">{s["label"]}<br>'
                f'<div style="height:12px; background:{_css_gradient(plt.get_cmap(s["cmap"]))}"></div>'
                f'<div style="position:relative; height:18px">{marks}</div>{swatches}<br>Zoom in to the shore to see '
                "the CHUK land cover drawn by EODH's TiTiler. Yellow is sand, shingle or mud, grey is rock or suburbs, "
                "dark grey is towns and green is saltmarsh (EOCIS CHUK 2023, CC BY 4.0). Your browser fetches these "
                "tiles itself, so MAX_REQUESTS_EODH does not count them.</div>")

    def cell_text(j, i, k):
        if not sea[j, i]:
            return f"{fmt_ll(lat[j], lon[i])}: land"
        parts = []
        for mode, s in views.items():
            v, c = s["data"][k, j, i], s["cls"][k, j, i]
            parts.append(f"{mode}: " + (YEAR_CLASSES[int(c)] if np.isfinite(c) else
                                        date_of(v) if s.get("dates") else f"{v:.1f} °C"))
        return f"<b>{fmt_ll(lat[j], lon[i])}, summer {years[k]}</b>: " + "; ".join(parts)

    def show(_=None):
        k, mode = years.index(summer.value), view_of.value
        layer.get_fill_color = rgb[mode][k]         # only the colours travel; the cells stay in the browser
        title.value = f"<b>Summer {years[k]}: {mode}</b><br>{place}: {at_beach(mode, k)}"
        legend.value = legend_html(mode)
        j, i = picked["cell"]
        readout.value = ("Clicked cell. " if (j, i) != (iy, ix) else f"{place} (circle). Click any cell for its values. "
                         ) + cell_text(j, i, k)

    def on_click(coord):
        x, y = coord
        j, i = int(np.abs(lat - y).argmin()), int(np.abs(lon - x).argmin())
        if abs(lat[j] - y) <= 0.026 and abs(lon[i] - x) <= 0.026:   # inside the grid, not off its edge
            picked["cell"] = (j, i)
            show()

    m.on_click(on_click)
    summer.observe(show, "value")
    view_of.observe(show, "value")
    show()
    map_box = widgets.VBox([widgets.HBox([play, summer]), view_of, title, m, legend, readout])

    note = widgets.HTML("<i>The interactive map takes this slider's place when the notebook has finished running. If "
                        "the slider is still here then, reload the browser tab (not the kernel) and run this cell "
                        "again.</i>")
    slot = widgets.VBox([fallback])
    probe = Alive()

    def alive(change):
        if change["new"]:
            slot.children = [map_box]
            note.value = "<i>Drag to pan, scroll to zoom and click a cell for its values. Play steps through the summers.</i>"

    probe.observe(alive, "alive")
    box = widgets.VBox([note, slot, widgets.Box([probe], layout=widgets.Layout(display="none"))])
    box.parts = dict(probe=probe, note=note, slot=slot, fallback=fallback, map_box=map_box, layer=layer, summer=summer,
                     view_of=view_of, title=title, rgb=rgb)   # handles for checks/check_year_map.py
    return box


def trust_figure(path, trust):
    """Buoy crossing dates against the satellite cell's."""
    fig, ax = plt.subplots(figsize=(5, 4.6))
    lim = [min(trust.buoy_day.min(), trust.satellite_day.min()) - 5, max(trust.buoy_day.max(), trust.satellite_day.max()) + 5]
    ax.fill_between(lim, [v - 7 for v in lim], [v + 7 for v in lim], color="#eef1f4")
    ax.plot(lim, lim, color="#8a939c", lw=1)
    ax.scatter(trust.buoy_day, trust.satellite_day, s=30, color=BLUE, edgecolor="white", lw=0.8, zorder=3)
    ax.annotate("same date", (lim[1] - 3, lim[1] - 3), ha="right", va="bottom", fontsize=8, color=DARK, rotation=45,
                rotation_mode="anchor")              # direct labels instead of a legend
    ax.annotate("within 7 days", (lim[1] - 2, lim[1] - 12), ha="right", va="top", fontsize=8, color=DARK)
    ax.annotate(f"{len(trust)} buoy summers", (lim[0] + 2, lim[1] - 4), ha="left", va="top", fontsize=8, color=BLUE)
    ticks = [17, 47, 78, 109]                        # 1 Jun, 1 Jul, 1 Aug, 1 Sep
    ax.set_xticks(ticks, labels=[date_of(v) for v in ticks])
    ax.set_yticks(ticks, labels=[date_of(v) for v in ticks])
    ax.set(xlim=lim, ylim=lim, xlabel="date the buoy passed 15 °C", ylabel="date the satellite cell passed 15 °C")
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title("Buoys against the satellite record", fontsize=11)
    fig.text(0.01, -0.1, textwrap.fill(f"{BUOY_CREDIT}. {SST_CREDIT}.", 110), fontsize=6.5)
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.show()
