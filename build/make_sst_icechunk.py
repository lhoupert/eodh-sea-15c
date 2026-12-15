"""Build data/sst_icechunk: the Icechunk store of virtual references for every day in the SST manifest, following
developmentseed/mursst-icechunk-updater: VirtualiZarr (KerchunkJSONParser over EOCIS's own per-day kerchunk JSONs on
JASMIN) -> xarray concat on time -> vz.to_icechunk into a local-filesystem Icechunk repo whose chunks stay on
dap.ceda.ac.uk. Time comes from the file date (12:00 UTC); lat/lon are loaded once from the first day. Every day's UK
chunk (0.3.1) must have the manifest's file, offset and length, or nothing is written.

Provenance only: the notebook reads the committed store and never runs this script. The committed store (snapshot
ETY0B7Q388PQJWWCDBXG, 4,478 days, 3,175 s; build/logs/sst_icechunk.build.json) was built on 19 Nov 2026 by this
code, run from a research folder outside this repository with the manifest and an output path as arguments; only the
default paths and the place of the build log differ here. This copy was run only in its trial mode (N_DAYS = 5), on 15 Dec 2026.

Usage: build/make_sst_icechunk.py [MANIFEST_CSV [STORE_DIR [N_DAYS]]]
  defaults: data/manifests/sst_manifest.csv and data/sst_icechunk (relative to this repository; STORE_DIR is replaced);
  N_DAYS: an evenly spaced sample of N days, for a trial. The build log goes to build/logs/sst_icechunk.build.json for
  a full build, next to STORE_DIR for a trial.
Network: gws-access.jasmin.ac.uk (reference files) and dap.ceda.ac.uk, 2 workers. About 53 minutes on a laptop.
Pins (Python 3.13; full list in build/make_sst_icechunk.freeze.txt): virtualizarr 2.8.0, icechunk 2.3.1, zarr 3.4.2,
xarray 2026.9.0, obstore 0.12.1, obspec-utils 0.9.0."""
import csv, json, os, shutil, sys, time, warnings
from concurrent.futures import ThreadPoolExecutor

# Each file's 1-element time variable has an oversized chunk; it is dropped below and rebuilt from the file date.
warnings.filterwarnings("ignore", message=r"Variable\(s\) \['time'\] have a chunk shape larger")

import icechunk as ic
import numpy as np
import xarray as xr
from obspec_utils.registry import ObjectStoreRegistry
from obstore.store import HTTPStore
from virtualizarr import open_virtual_dataset
from virtualizarr.parsers import KerchunkJSONParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
man = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data", "manifests", "sst_manifest.csv")
store_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "data", "sst_icechunk")
rows = list(csv.DictReader(open(man)))
if len(sys.argv) > 3:
    rows = rows[:: max(1, len(rows) // int(sys.argv[3]))][: int(sys.argv[3])]
build_log = (os.path.join(ROOT, "build", "logs", "sst_icechunk.build.json") if len(sys.argv) <= 3
             else store_dir.rstrip("/") + ".build.json")
JASMIN, CEDA = "https://gws-access.jasmin.ac.uk/", "https://dap.ceda.ac.uk/"
registry = ObjectStoreRegistry({JASMIN: HTTPStore.from_url(JASMIN), CEDA: HTTPStore.from_url(CEDA)})
parser = KerchunkJSONParser()


def parse(row, tries=4):
    for i in range(tries):
        try:
            vds = open_virtual_dataset(row["ref_url"], registry=registry, parser=parser, loadable_variables=[])
            v = vds[["analysed_sst"]].drop_vars(["time", "lat", "lon"], errors="ignore")
            e = v["analysed_sst"].data.manifest.dict()["0.3.1"]
            same = (e["path"], e["offset"], e["length"]) == (row["nc_url"], int(row["offset"]), int(row["length"]))
            return row["day"], v, same, None
        except Exception as err:  # transient JASMIN errors: back off and retry
            last = err
            time.sleep(3 * (i + 1))
    return row["day"], None, False, f"{type(last).__name__}: {str(last)[:120]}"


t0 = time.time()
first = open_virtual_dataset(rows[0]["ref_url"], registry=registry, parser=parser, loadable_variables=["lat", "lon"])
lat, lon = first["lat"].values, first["lon"].values
with ThreadPoolExecutor(2) as ex:  # 2 workers, as for every EOCIS read in this project
    results = []
    for k, r in enumerate(ex.map(parse, rows)):
        results.append(r)
        if (k + 1) % 250 == 0:
            print(f"{k + 1}/{len(rows)} parsed, {time.time() - t0:.0f} s", flush=True)
failed = [(d, err) for d, v, same, err in results if v is None]
mismatch = [d for d, v, same, err in results if v is not None and not same]
print(f"parsed {len(results) - len(failed)}/{len(rows)} in {time.time() - t0:.0f} s; failed {len(failed)}; "
      f"UK-chunk byte range differs from manifest: {len(mismatch)}", flush=True)
if failed or mismatch:
    print("failed:", failed[:10], "mismatch:", mismatch[:10])
    sys.exit(1)

days = [d for d, v, same, err in results]
times = np.array([np.datetime64(f"{d[:4]}-{d[4:6]}-{d[6:]}T12:00:00", "ns") for d in days])
cube = xr.concat([v for d, v, same, err in results], dim="time", coords="minimal", compat="override",
                 combine_attrs="override")
cube = cube.assign_coords(time=("time", times), lat=("lat", lat), lon=("lon", lon))
for name in ("lat", "lon"):
    cube[name].attrs = first[name].attrs
print(cube, flush=True)

shutil.rmtree(store_dir, ignore_errors=True)
config = ic.RepositoryConfig.default()
config.set_virtual_chunk_container(ic.VirtualChunkContainer(CEDA, ic.http_store()))
repo = ic.Repository.create(ic.local_filesystem_storage(store_dir), config=config,
                            authorize_virtual_chunk_access={CEDA: ic.Credentials.HttpAccess()})
session = repo.writable_session("main")
cube.vz.to_icechunk(session.store)
snap = session.commit(f"EOCIS SST CDR v3 L4: virtual references for {len(days)} days ({days[0]}-{days[-1]})")
os.makedirs(os.path.dirname(build_log), exist_ok=True)   # build/logs/ is git-ignored, so a fresh clone has none
json.dump({"days": len(days), "first": days[0], "last": days[-1], "snapshot": snap,
           "seconds": round(time.time() - t0)}, open(build_log, "w"), indent=1)
print("commit", snap, f"total {time.time() - t0:.0f} s")
