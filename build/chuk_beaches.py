"""Build data/chuk_beaches.csv: for each beach in data/beaches.csv, what lies in the 5 km square around it, from two EO
DataHub datasets of the EOCIS CHUK geospatial information (2023, 100 m cells, British National Grid, CC BY 4.0):
  - land cover (collection eocis-chuk-geospatial-landcover): cells of each class; the beach type is the most common of
    sediment (supralittoral or littoral sediment: sand, shingle, mud), rock (supralittoral or littoral rock) and
    saltmarsh if it has at least 1.5 times the cells of the next ("mixed A and B" otherwise; rule fixed after seeing
    Scarborough's 44 rock against 43 sediment cells); "none mapped" when the square has none of them;
  - built area (collection eocis-chuk-geospatial-builtarea, urban_area): the mean urban fraction over the LAND cells of
    the square (land = every class except saltwater, freshwater and no data, -1 and 0), so the sea does not dilute it.
The square is 50 x 50 cells (5 km), its corner snapped to the 100 m grid, centred on the beach point.

The files are cloud-optimised GeoTIFFs on https://eocis.org/data/chuk_geospatial/ (the items' "data" and "urban_area"
assets). They are read by HTTP range requests, not by GDAL's /vsicurl, so that every request is counted and capped:
one GET for each file's header (its first 64 kB, which hold the tile index), then one GET per 512 x 512 tile the square
touches (1, at most 4). Since 11 Dec 2026 the notebook (section 5.2) reads the same squares through EODH's TiTiler
(identical for all fifteen beaches); this CSV gives its other rows and its fallback.
Bounds enforced HERE: --cap N (default 40) GETs in all, counted before each is sent; at least 0.2 s apart; the first
failure stops the run (no retry). Every request is printed and written to build/logs/chuk_requests.jsonl.
--new-only reads only the beaches not yet in data/chuk_beaches.csv and keeps the saved rows as they are (used on
9 Dec 2026 evening for the 4 northern beaches, cap 20; 11 Dec 2026 for Shetland and three east-coast beaches). For each
beach read it prints the land-cover class of the 100 m cell under the point and how far the nearest sediment cell is.
Usage: chuk_beaches.py [--cap 40] [--new-only]
"""
import argparse
import csv
import datetime as dt
import json
import os
import struct
import sys
import time

import numpy as np
import requests
from rasterio.io import MemoryFile
from rasterio.warp import transform as warp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHUK = "https://eocis.org/data/chuk_geospatial/EOCIS-CHUK_GEOSPATIAL_INFORMATION-L4-"
FILES = {"land cover": CHUK + "LANDCOVER-MERGED-2023-fv1.1.tif", "urban": CHUK + "BUILTAREA_URBAN-MERGED-2023-fv1.1.tif"}
GROUPS = {"sediment": (16, 18), "rock": (15, 17), "saltmarsh": (19,)}
NOT_LAND = (-1, 0, 13, 14)                           # no data, (undocumented 0), saltwater, freshwater
HALF = 25                                            # cells either side: 50 x 50 cells of 100 m = 5 km


class Capped:
    def __init__(self, cap, gap=0.2):
        self.cap, self.gap, self.n, self.last, self.log = cap, gap, 0, -1e9, []

    def get(self, url, start, stop):
        if self.n >= self.cap:
            raise RuntimeError(f"cap {self.cap} reached")
        time.sleep(max(0.0, self.gap - (time.perf_counter() - self.last)))
        self.last = t0 = time.perf_counter()
        self.n += 1                                  # counted before it is sent
        r = requests.get(url, headers={"Range": f"bytes={start}-{stop - 1}"}, timeout=30)
        self.log.append(dict(n=self.n, url=url, range=f"{start}-{stop - 1}", status=r.status_code, bytes=len(r.content),
                             s=round(time.perf_counter() - t0, 2)))
        print(json.dumps(self.log[-1]))
        if r.status_code != 206:
            raise RuntimeError(f"HTTP {r.status_code} (want 206)")
        return r.content, int(r.headers["Content-Range"].split("/")[1])


def tile_index(head):
    """Width, tile size, tile offsets and byte counts of the first (full-resolution) image of a tiled (Big)TIFF header."""
    e = "<" if head[:2] == b"II" else ">"
    big = struct.unpack(e + "H", head[2:4])[0] == 43
    word, fmt = ("Q", 8) if big else ("I", 4), {3: "H", 4: "I", 16: "Q"}
    pos = struct.unpack(e + word[0], head[word[1]: 2 * word[1]])[0]
    n = struct.unpack(e + ("Q" if big else "H"), head[pos: pos + (8 if big else 2)])[0]
    pos, size, tags = pos + (8 if big else 2), (20 if big else 12), {}
    for k in range(n):
        ent = head[pos + k * size: pos + (k + 1) * size]
        tag, typ = struct.unpack(e + "HH", ent[:4])
        cnt = struct.unpack(e + word[0], ent[4: 4 + word[1]])[0]
        if typ not in fmt:
            continue
        val = ent[4 + word[1]:]
        if struct.calcsize(fmt[typ]) * cnt > len(val):  # stored elsewhere: must lie inside the header read
            off = struct.unpack(e + word[0], val[: word[1]])[0]
            val = head[off: off + struct.calcsize(fmt[typ]) * cnt]
        tags[tag] = struct.unpack(e + fmt[typ] * cnt, val[: struct.calcsize(fmt[typ]) * cnt])
    return tags[256][0], tags[322][0], tags[323][0], tags[324], tags[325]


class Cog:
    """A COG read through counted range GETs: the header once, then only the tiles a window needs. GDAL decodes them
    from a sparse in-memory copy of the file (zeros wherever nothing was read)."""

    def __init__(self, url, http, head_bytes=65536):
        head, size = http.get(url, 0, head_bytes)
        self.url, self.http, self.buf, self.have = url, http, bytearray(size), set()
        self.buf[: len(head)] = head
        self.width, self.tw, self.th, self.offs, self.counts = tile_index(head)
        with MemoryFile(bytes(self.buf)) as m, m.open() as d:
            self.crs, self.transform, self.shape = d.crs, d.transform, d.shape

    def window(self, lat, lon):
        """The 50 x 50 cells around (lat, lon), or None if the square is not inside the raster."""
        (x,), (y,) = warp("EPSG:4326", self.crs, [lon], [lat])
        col, row = ~self.transform * (x, y)
        c0, r0 = int(np.floor(col)) - HALF, int(np.floor(row)) - HALF
        if c0 < 0 or r0 < 0 or c0 + 2 * HALF > self.shape[1] or r0 + 2 * HALF > self.shape[0]:
            return None, None
        across = -(-self.width // self.tw)
        for k in sorted({(r // self.th) * across + c // self.tw for r in (r0, r0 + 2 * HALF - 1) for c in (c0, c0 + 2 * HALF - 1)}):
            if k not in self.have:
                data, _ = self.http.get(self.url, self.offs[k], self.offs[k] + self.counts[k])
                self.buf[self.offs[k]: self.offs[k] + self.counts[k]] = data
                self.have.add(k)
        from rasterio.windows import Window
        with MemoryFile(bytes(self.buf)) as m, m.open() as d:
            corner = self.transform * (c0, r0 + 2 * HALF)
            return d.read(1, window=Window(c0, r0, 2 * HALF, 2 * HALF)), (round(corner[0]), round(corner[1]))


def describe(cover, urban):
    """The table columns of one beach from its land-cover and urban-fraction squares."""
    land = ~np.isin(cover, NOT_LAND)
    count = {g: int(np.isin(cover, v).sum()) for g, v in GROUPS.items()}
    top, second = sorted(count, key=count.get, reverse=True)[:2]
    kind = ("none mapped" if not count[top] else top if count[top] >= 1.5 * count[second] else f"mixed {top} and {second}")
    return dict(land_cells=int(land.sum()), sea_cells=int((cover == 13).sum()), **{f"{g}_cells": c for g, c in count.items()},
                beach_type=kind, urban_share_of_land=round(float(urban[land].mean()), 2) if land.any() else None)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cap", type=int, default=40)
    p.add_argument("--new-only", action="store_true")
    a = p.parse_args()
    http = Capped(a.cap)
    beaches = list(csv.DictReader(open(os.path.join(ROOT, "data", "beaches.csv"))))
    saved = {r["beach"]: r for r in csv.DictReader(open(os.path.join(ROOT, "data", "chuk_beaches.csv")))} if a.new_only else {}
    cogs = {k: Cog(u, http) for k, u in FILES.items()}
    rows = []
    for b in beaches:
        if b["beach"] in saved:
            rows.append(saved[b["beach"]])
            continue
        cover, corner = cogs["land cover"].window(float(b["lat"]), float(b["lon"]))
        urban, _ = cogs["urban"].window(float(b["lat"]), float(b["lon"]))
        sed = np.argwhere(np.isin(cover, GROUPS["sediment"]))   # is the point on the beach? (printed, not stored)
        dist = 100 * np.hypot(*(sed - HALF).T) if len(sed) else np.array([np.nan])
        at = ""
        if len(sed):                                 # centre of the nearest sediment cell, in latitude and longitude
            r, c = sed[np.nanargmin(dist)]
            (x,), (y,) = warp(cogs["land cover"].crs, "EPSG:4326", [corner[0] + (c + 0.5) * 100], [corner[1] + (2 * HALF - r - 0.5) * 100])
            at = f" (at {y:.4f}, {x:.4f})"
        print(f"{b['beach']}: class {int(cover[HALF, HALF])} under the point; nearest sediment cell {np.nanmin(dist):.0f} m away{at}")
        rows.append(dict(beach=b["beach"], square_x0=corner[0], square_y0=corner[1], **describe(cover, urban)))
    with open(os.path.join(ROOT, "data", "chuk_beaches.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    os.makedirs(os.path.join(ROOT, "build", "logs"), exist_ok=True)
    with open(os.path.join(ROOT, "build", "logs", "chuk_requests.jsonl"), "a") as f:
        for r in http.log:
            f.write(json.dumps(dict(at=dt.datetime.now().isoformat(timespec="seconds"), **r)) + "\n")
    for r in rows:
        print(r)
    print(f"wrote data/chuk_beaches.csv: {len(rows)} beaches, {http.n} GETs to eocis.org (cap {a.cap})")
    sys.exit(0)
