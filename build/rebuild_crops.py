"""Rebuild the daily crops behind data/onset_product.npz by reading every 15 May-30 Sep day (2003-2023: 2,919 days)
through the Icechunk store data/sst_icechunk.zip, one HTTP GET per day to dap.ceda.ac.uk. Then run
`build/make_product.py OUT_DIR data/crop_manifest.csv` on the folder (without --wide; with --wide, see below).

Run once, with --wide, on 11 Dec 2026: `--wide --cap 6000`, 5,838 GETs (2 a day), 0 failures, every crop's
47-60 N, 12 W-0 part equal to the manifest's sha256 (so equal to the Moon notebook's crops, which were decoded from direct
HTTP range reads of the same chunks); two runs (a restart after 2 days); the second run saved its 2,917 crops between
14:27:48 and 14:53:26 local time (25 min 38 s). Those wide crops are the committed product's source: build/make_wide_manifest.py, then
`build/make_product.py WIDE_DIR data/crop_manifest_wide.csv`.

Cost without --wide: 2,919 GETs and 2.07 GB of compressed chunks (2,073,968,324 bytes: the manifest's `length` column
summed over those days; median 719 kB a day); at the wide read's measured pace (one day every 0.53 s at --gap 0.5, one
request in flight) about 26 minutes.

Bounds enforced HERE, not outside:
  --cap N   at most N GETs in total across all runs into OUT_DIR, counted from OUT_DIR/attempts.jsonl BEFORE each
            send; retries count. Required.
  one GET per day (icechunk per-object concurrency 1, icechunk retries off; retries happen here and are counted);
  starts at least --gap seconds apart; after a failure wait 15 s then 30 s; a day that fails 3 times is a gap;
  3 failed days in a row -> stop (CEDA not answering). Saved days are skipped on rerun (resume). A file named PAUSE in
  OUT_DIR stops the run before the next GET (a natural boundary: each day is written whole or not at all).
  A crop whose sha256 differs from the manifest stops the run (the file may have been reprocessed).
Test without network: --fake-from DIR reads DIR/YYYYMMDD.npy instead of the store; --fake-fail K makes the first K
attempts fail; --waits sets the retry waits (default 15,30).
--wide reads 47-61.5 N, 12 W-10 E instead (chunks 3.1 and 3.2: 2 GETs a day, 5,838 in all, counted as 2 each); the
47-60 N, 12 W-0 part of each crop must match the manifest sha256, so the wider crops agree with the original ones.
Usage: rebuild_crops.py --cap N --out OUT_DIR [--wide] [--manifest data/crop_manifest.csv] [--gap 0.5] [--fake-from DIR] [--fake-fail K] [--waits 15,30]
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import sys
import time
import zipfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROWS, COLS = slice(2740, 3000), slice(3360, 3600)   # 47-60 N, 12 W-0 in the store's 3600 x 7200 grid: inside chunk 3.1
WIDE_ROWS, WIDE_COLS = slice(2740, 3030), slice(3360, 3800)   # --wide: 47-61.5 N, 12 W-10 E: chunks 3.1 and 3.2, 2 GETs
OLD_PART = (slice(0, 260), slice(0, 240))           # where the 47-60 N, 12 W-0 crop sits inside a --wide crop
DAYS = [str(d) for y in range(2003, 2024) for d in np.arange(np.datetime64(f"{y}-05-15"), np.datetime64(f"{y}-10-01"))]


def store_reader(rows=ROWS, cols=COLS):
    import icechunk as ic
    import xarray as xr
    store = os.path.join(ROOT, "data", "sst_icechunk")
    if not os.path.isdir(store):
        zipfile.ZipFile(store + ".zip").extractall(os.path.join(ROOT, "data"))
    cfg = ic.RepositoryConfig.default()
    cfg.max_concurrent_requests = 1
    cfg.storage = ic.StorageSettings(   # without this icechunk 2.3.1 splits one chunk GET into several range GETs
        concurrency=ic.StorageConcurrencySettings(max_concurrent_requests_for_object=1, ideal_concurrent_request_size=64 * 2**20),
        retries=ic.StorageRetriesSettings(max_tries=1))
    cfg.set_virtual_chunk_container(ic.VirtualChunkContainer(
        "https://dap.ceda.ac.uk/", ic.http_store({"connect_timeout": "30s", "timeout": "120s"})))
    repo = ic.Repository.open(ic.local_filesystem_storage(store), config=cfg,
                              authorize_virtual_chunk_access={"https://dap.ceda.ac.uk/": ic.Credentials.HttpAccess()})
    sst = xr.open_zarr(repo.readonly_session("main").store, consolidated=False, chunks=None, mask_and_scale=False).analysed_sst
    index = {str(t)[:10]: k for k, t in enumerate(sst.time.values)}
    return lambda day: sst.isel(time=index[day], lat=rows, lon=cols).values


def fake_reader(folder, fail_first):
    state = {"n": 0}

    def read(day):
        state["n"] += 1
        if state["n"] <= fail_first:
            raise IOError("planted failure")
        return np.load(os.path.join(folder, day.replace("-", "") + ".npy"))
    return read


def run(read, out, cap, gap=0.5, waits=(15, 30), sha=None, sleep=time.sleep, clock=time.perf_counter, per_read=1, part=None):
    """The capped loop. Returns (days saved this run, GETs logged in total, reason it stopped). per_read: GETs one read
    sends (2 for --wide); part: the slice of a crop whose sha256 must match the manifest (the old area inside --wide)."""
    os.makedirs(out, exist_ok=True)
    log = os.path.join(out, "attempts.jsonl")
    used = sum(json.loads(x).get("gets", 1) for x in open(log)) if os.path.exists(log) else 0
    started = dt.datetime.now().isoformat(timespec="seconds")
    done = in_a_row = 0
    last = -1e9
    for day in DAYS:
        path = os.path.join(out, day.replace("-", "") + ".npy")
        if os.path.exists(path):
            continue
        arr = None
        for attempt, wait in enumerate((*waits, None)):
            if os.path.exists(os.path.join(out, "PAUSE")):
                return done, used, "PAUSE file found"
            if used + per_read > cap:
                return done, used, f"cap {cap} reached"
            sleep(max(0.0, gap - (clock() - last)))
            last = t0 = clock()
            used += per_read                             # counted before the request is sent
            try:
                arr, ok, err = read(day), True, ""
            except Exception as e:
                arr, ok, err = None, False, str(e).replace("\n", " ")[-300:]
            with open(log, "a") as f:
                f.write(json.dumps(dict(run=started, day=day, attempt=attempt + 1, n=used, gets=per_read, s=round(clock() - t0, 2),
                                        ok=ok, err=err)) + "\n")
            if ok:
                break
            if wait is not None:
                sleep(wait)
        if arr is None:
            in_a_row += 1
            if in_a_row >= 3:
                return done, used, f"3 days failed in a row (last {day})"
            continue
        in_a_row = 0
        arr = np.ascontiguousarray(arr, dtype="<i2")
        check = np.ascontiguousarray(arr[part]) if part is not None else arr
        if sha is not None and hashlib.sha256(check.tobytes()).hexdigest() != sha[day.replace("-", "")]:
            return done, used, f"{day}: bytes differ from the manifest (file reprocessed?)"
        np.save(path + ".part.npy", arr)
        os.replace(path + ".part.npy", path)             # a day is written whole or not at all
        done += 1
    return done, used, "all days saved"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cap", type=int, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--manifest", default=os.path.join(ROOT, "data", "crop_manifest.csv"))
    p.add_argument("--gap", type=float, default=0.5)
    p.add_argument("--waits", default="15,30")
    p.add_argument("--fake-from")
    p.add_argument("--fake-fail", type=int, default=0)
    p.add_argument("--wide", action="store_true", help="47-61.5 N, 12 W-10 E: 2 GETs a day, old area checked against the manifest")
    a = p.parse_args()
    sha = {r["day"]: r["crop_sha256"] for r in csv.DictReader(open(a.manifest))} if a.manifest else None
    read = fake_reader(a.fake_from, a.fake_fail) if a.fake_from else (
        store_reader(WIDE_ROWS, WIDE_COLS) if a.wide else store_reader())
    done, used, why = run(read, a.out, a.cap, a.gap, tuple(float(w) for w in a.waits.split(",")), sha,
                          per_read=2 if a.wide else 1, part=OLD_PART if a.wide else None)
    saved = sum(f.endswith(".npy") for f in os.listdir(a.out))
    print(f"stopped: {why}. {done} days saved this run, {used} GETs logged in total, {saved} of {len(DAYS)} days in {a.out}")
    sys.exit(0 if why == "all days saved" else 1)
