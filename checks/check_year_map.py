"""Check: the year map of "Summer by summer" (beach_helpers.year_map), on the kernel side, without a browser.

- with lonboard: the slider of static maps shows until the hidden probe reports alive (anywidget's browser code ran);
  then the map takes its place, and the note changes;
- for every summer and view, the map's cell colours equal a recompute written here from the notebook's VIEWS (colour
  scale and classes), and its title names that summer and view;
- without lonboard (have_lonboard=False): the slider of static maps alone, with no lonboard or anywidget import.
VIEWS and at_beach are rebuilt from data/onset_product.npz as the notebook builds them. Added 14 Dec 2026.
Usage: python checks/check_year_map.py   (exit 1 and one line per failure if anything is wrong)
"""
import os
import sys

os.environ.setdefault("MPLBACKEND", "Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import to_rgb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import beach_helpers as bh  # noqa: E402

PLACE, POINT = "Tynemouth", (55.0265, -1.4235)
P = np.load("data/onset_product.npz")
lat, lon, years = P["lat"], P["lon"], P["years"].astype(int)
onset = P["onset_doy"].astype(int)
sea = (P["valid_days"] > 0).any(0)
after = onset - np.array([bh.may15(y) for y in years])[:, None, None]
iy, ix, _ = bh.nearest(lat, lon, sea, *POINT)
land = np.broadcast_to(~sea, onset.shape)
smax_y = np.where(~land & (P["smax"] > 0), P["smax"] / 100, np.nan).astype(np.float32)
date_y = np.where(~land & (onset > 0), after, np.nan).astype(np.float32)
VIEWS = {   # as in the notebook's "Summer by summer" cell
    "warmest day of the summer (°C)": dict(
        data=smax_y, cls=np.where(land, 0, np.where(np.isnan(smax_y), 1, np.nan)).astype(np.float32), cmap="Oranges",
        lim=(12, 20), label="warmest day of the summer, °C (15 May-30 Sep)"),
    "date the sea passed 15 °C": dict(
        data=date_y, cls=np.where(land, 0, np.select([onset == -2, onset == -1, onset > 0], [2, 3, np.nan], 1)).astype(np.float32),
        cmap="Oranges_r", lim=tuple(np.nanpercentile(date_y, [2, 98])), dates=True,
        label="date the sea passed 15 °C (3 days in a row)")}


def at_beach(mode, k):
    v = VIEWS[mode]["data"][k, iy, ix]
    if mode.startswith("warmest"):
        return f"{v:.1f} °C" if np.isfinite(v) else "gap in the record"
    return bh.doy_text(years[k], onset[k, iy, ix])


def expected(mode, k):
    """Each sea cell's colour (row-major order of the sea cells) for summer k: the class colour where the view has a
    class (gap, not reached, already warm), else the view's colour map on its fixed scale."""
    s = VIEWS[mode]
    jj, ii = np.nonzero(sea)
    lo, hi = s["lim"]
    v = np.nan_to_num(s["data"][k][jj, ii], nan=lo)
    out = np.asarray(plt.get_cmap(s["cmap"])(np.clip((v - lo) / (hi - lo), 0, 1)))[:, :3] * 255
    c = s["cls"][k][jj, ii]
    for code, colour in ((1, bh.GREY), (2, bh.DARK), (3, bh.BLUE)):
        out[c == code] = np.array(to_rgb(colour)) * 255
    return out


fail = []
try:
    plain = bh.year_map(lat, lon, sea, years, VIEWS, iy, ix, PLACE, at_beach, False)   # first: nothing imported yet
    if hasattr(plain, "parts") or not any(type(w).__name__ == "Image" for w in plain.children):
        fail.append("have_lonboard=False does not return the slider of static maps alone")
    if {"lonboard", "anywidget"} & set(sys.modules):
        fail.append("have_lonboard=False imported lonboard or anywidget")
    box = bh.year_map(lat, lon, sea, years, VIEWS, iy, ix, PLACE, at_beach, True)
    parts = box.parts
except Exception as e:                               # e.g. before year_map exists
    print(f"FAIL year_map did not build: {type(e).__name__}: {e}")
    print("check_year_map: FAIL")
    sys.exit(1)

slot, probe = parts["slot"], parts["probe"]
if slot.children[0] is not parts["fallback"]:
    fail.append("before the probe reports alive, the slot does not hold the slider of static maps")
note_before = parts["note"].value
probe.alive = True                                   # what the probe's JavaScript does in a browser with anywidget
if slot.children[0] is not parts["map_box"]:
    fail.append("after the probe reports alive, the slot does not hold the map")
if parts["note"].value == note_before:
    fail.append("after the probe reports alive, the note did not change")

checked = 0
for mode in VIEWS:
    parts["view_of"].value = mode
    for k, y in enumerate(years):
        parts["summer"].value = int(y)
        got = np.array(parts["layer"].get_fill_color.to_pylist(), np.float64)
        want = expected(mode, k)
        if got.shape != want.shape or np.abs(got - want).max() > 1:
            fail.append(f"{mode}, summer {y}: cell colours differ from the recompute")
        elif f"Summer {y}: {mode}" not in parts["title"].value:
            fail.append(f"{mode}, summer {y}: title is {parts['title'].value!r}")
        else:
            checked += 1

print(f"{checked} of {len(VIEWS) * len(years)} summer-view pairs match; probe swap and fallback checked")
for f in fail:
    print("FAIL", f)
print("check_year_map:", "FAIL" if fail else "PASS")
sys.exit(1 if fail else 0)
