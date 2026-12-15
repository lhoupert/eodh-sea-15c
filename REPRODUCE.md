# Reproducing the notebook

The detail behind `README.md`: what the setup does, the measured run times, the requests the notebook sends, every
file, how the saved data were built, and the checks.

## Setup and other beaches

The setup cell installs `icechunk`, `zarr`, `xarray`, `google-crc32c` and `msgspec` at fixed versions into `cache/`, for this notebook only, and
prints what it did. If `lonboard` is missing, it adds it (0.17.0) and 6 helpers at fixed versions to the environment; a helper already
installed at another version is replaced. The pins in `cache/` replace nothing. The setup runs before anything imports `xarray`, and if an install fails the run stops with one
plain message.

If `POINT` is outside 47-61.5° N, 12° W-10° E, the notebook stops with one message. It uses the nearest 5 km sea
cell, and tells you if that cell is more than 10 km from `POINT`. `checks/check_repoint.py` tests a change of beach at `MAX_REQUESTS = 0` with Plymouth, Scarborough (5 summers not
reached), a cell already at 15 °C on 15 May in most summers, an inland point, Southwold (east of 0°, not in the table)
and a point outside that box.

## Run times

Section 5.4 of the notebook prints how long the whole notebook took.
On a laptop on 11 Dec 2026, the whole notebook took 78 s and 96 s of wall time with CEDA answering. The live recompute
took 71 s for its 139 requests, and 89 s in the run where one request was retried. With CEDA unreachable the notebook
took about 50 s, and 45 s of that were the recompute's two retry waits before it fell back to the saved file. If CEDA accepts the connection but never answers, the recompute can wait about 4 min (three 60 s timeouts and the 45 s of waits) before it falls back. On
the EO DataHub on 15 Dec 2026, this version took 82 s, with 139 requests to CEDA and 2 to eodatahub.org.uk. Live
runs on a laptop on 14 Dec 2026 took 80-96 s. The committed notebook and `outputs/` come from a run on 15 Dec 2026 (11:53 UTC): 90 s, with 139 requests to CEDA + 1 retry (recompute 85 s).

## Requests the notebook sends

Every request to CEDA goes through one function, `ceda_get` in `beach_helpers.py`. It sends one HTTP GET per stored
piece, with icechunk's split into parallel range requests and its own retries turned off. Requests are at least 0.5 s
apart, and each one is counted before it is sent and capped by `MAX_REQUESTS` (default 300; 0 = no CEDA reads). A
failure is retried after 15 s and then 30 s, and after a third failure no further CEDA read is tried.

The default run sends 139 requests to CEDA, all for the live recompute. It re-reads the latest summer (15 May-30 Sep 2023) at
the beach's 5 km cell through the store, one request a day, since one cell lies in one stored piece, east or west of
0°. It dates that summer by the same rule, then compares the result with the saved product and the 139 values with
`data/summer_2023_beaches.csv`. The recompute is all or nothing. When `MAX_REQUESTS` cannot cover it, it sends no
request and says so. If CEDA does not answer, it prints "Live recompute skipped, so the saved product is shown".

The catalogue look-ups of section 4.1 go through `pyeodh`, outside these caps, and the notebook stops waiting for each after 60 s (20 s for the three collection checks). The other requests go through `capped_get`. There are 2 to EODH's TiTiler, for the CHUK land cover and built area at
your beach. They are counted before they are sent, capped by `MAX_REQUESTS_EODH` (4), and sent at least 0.2 s apart, with timeouts of 5 s to
connect and 15 s between bytes. After a failure the saved CSV is used. TiTiler's own range reads of the CHUK files on
eocis.org happen on EODH's server, not from the notebook. The interactive map's tiles (the CARTO basemap, and the CHUK land cover from EODH's TiTiler when you zoom in to the shore) are fetched by your browser, so no cap counts them.

## Every file

| Path | What it is |
|---|---|
| `When_does_my_sea_pass_15C.ipynb` | the notebook, executed for Tynemouth, with its figures |
| `beach_helpers.py` | the notebook's plumbing (setup, request caps and counters, the rule on one series, formatting, figures) |
| `data/sst_icechunk.zip` | the Icechunk store (4,478 days, references only, 1.6 MB; snapshot `ETY0B7Q388PQJWWCDBXG`); unzipped on first run |
| `data/onset_product.npz` | per summer 2003-2023 and 0.05° cell of 47-61.5° N, 12° W-10° E: the 15 °C date or its state, days >= 15 °C in June-September, days below 15 °C after the crossing, the sea on 15 May, the summer's warmest day |
| `data/summer_2023_beaches.csv` | the 139 daily values of summer 2023 at each table beach's cell, compared with the live recompute |
| `data/crop_manifest_wide.csv` | sha256 of each of the 2,919 wide daily crops behind the product (and of their 47-60° N, 12° W-0° part), with the read's log |
| `data/crop_manifest.csv` | byte address, length and sha256 of each of the 2,919 summer days of 47-60° N, 12° W-0° |
| `data/manifests/sst_manifest.csv` | the 4,478 days of the record (netCDF URL, byte range, crop sha256, reference-file URL): input of build steps 1-2 and of `checks/check_live_compare.py` |
| `README.md`, `REPRODUCE.md`, `DATA_SOURCES.md`, `EODH_Submission_Form.md`, `LICENSE` | documentation, competition form, licence |
| `data/buoys_daily.csv`, `data/buoys.json`, `data/buoy_onsets.csv` | daily buoy sea temperature, its sources and cleaning, the build's buoy comparison |
| `data/fallback/era5_spring.csv` | April-May, March-May and May air temperature (ERA5) of Tynemouth, Brighton, Plymouth and Newquay, for the Interpretation's April-May sentence |
| `data/beaches.csv`, `data/chuk_beaches.csv` | the fifteen beaches of the table, and their CHUK land cover and urban share (fallback for the live read) |
| `outputs/` | what the notebook writes: cloud-optimised GeoTIFF, CSVs, figures, `headline.json`, `run_paths.json`; and `access_patterns_v2.csv` and `.png`, made by `build/access_patterns_v2.py` (offline) |
| `outputs/plymouth/` | the same for Plymouth (a second beach, in the south-west), made by `checks/check_repoint.py` |
| `build/` | how the product, the saved series and the notebook were made |
| `checks/` | the checks |

## How it was built

The offline steps below gave the committed files back on 15 Dec 2026 with Python 3.13, numpy 2.3.5, pandas 3.0.1, scipy
1.17.0, matplotlib 3.10.8, nbformat 5.11.1, icechunk 2.3.1, zarr 3.4.2 and xarray 2026.9.0. The notebook and the scripts in `build/` and `checks/` were also run with google-crc32c 1.9.0, msgspec 0.22.0, nbclient 0.11.0, ipykernel 7.4.0, requests 2.32.5, rasterio 1.5.0, shapely 2.1.0, ipywidgets 8.1.8, pyeodh 0.1.12 and the map packages of `MAP_PINS` in `beach_helpers.py`.

1. `build/make_sst_icechunk.py` built the Icechunk store on 19 Nov 2026, for an earlier notebook of mine, with
   VirtualiZarr from EOCIS's own kerchunk reference files (the `reference_file` asset of each `eocis-sst-cdrv3` item),
   one for each of the 4,478 days in `data/manifests/sst_manifest.csv`. The store holds no data, only references, and
   is copied here unchanged. To build it again, run `python build/make_sst_icechunk.py` (about 53 min, reading the
   reference files on gws-access.jasmin.ac.uk and the first day's coordinates on dap.ceda.ac.uk; Python 3.13 with the
   package versions in `build/make_sst_icechunk.freeze.txt`), then
   `cd data && zip -r sst_icechunk.zip sst_icechunk`. A rebuilt store gets a new snapshot id and zip sha256, so
   `checks/check_live_compare.py`, which expects `ETY0B7Q388PQJWWCDBXG`, fails on it. The copy of the script here was run
   in its trial mode (`python build/make_sst_icechunk.py data/manifests/sst_manifest.csv DIR 5`) on 15 Dec 2026: its 5
   days have the same file references and values as the committed store.
2. `build/make_crop_manifest.py data/manifests/sst_manifest.csv` writes `data/crop_manifest.csv`, which this read checks each crop against. `build/rebuild_crops.py --wide --cap 6000 --out DIR` was run once, on 11 Dec 2026. It read all 2,919 summer days of
   47-61.5° N, 12° W-10° E through the store, 2 GETs a day, so 5,838 GETs with 0 failures. The second of two runs took
   25 min 38 s. Each crop's 47-60° N, 12° W-0° part matched `data/crop_manifest.csv`. The cap is enforced in the script
   and tested by `checks/check_rebuild_cap.py`.
3. `build/make_wide_manifest.py DIR`, then `build/make_product.py DIR data/crop_manifest_wide.csv` (offline), make the
   product from those crops, each checked against its sha256. Both write over the committed files unless given an output
   path (`make_wide_manifest.py DIR OUT_CSV`, `make_product.py DIR MANIFEST OUT_NPZ`). From the 11 Dec crops, with their
   file times kept and the clock on UK time, the manifest comes back byte for byte. After a new read, compare its
   `crop_sha256` column with the committed one, because the read itself checks only each crop's 47-60° N, 12° W-0° part.
   Its timing columns (`read_s`, `saved_at`), the product's `read` and `manifest_sha256` keys and the pace in
   `outputs/access_patterns_v2.csv` change; the arrays do not. The product also stores the day it was made (key `built`), so a rebuild on another day differs in that key and in the file's sha256. `build/access_patterns_v2.py` (offline) then remakes
   `outputs/access_patterns_v2.csv` and `.png` from these files. `build/check_wide_product.py OLD_NPZ` showed every array
   equal to the earlier 47-60° N, 12° W-0° product on that area. `build/make_summer_series.py DIR` (offline) makes the
   2023 series of the live recompute.
4. `build/make_buoys.py`, `build/buoy_onset_check.py` and `build/era5_link.py` make the buoy
   file, the build-time trust check and the saved ERA5 series. The ERA5 window, 1 Apr-31 May,
   was fixed before any number was seen. Two of these need inputs that are not in this repository: `make_buoys.py IRISH_BUOY_DIR MOON_EXTRACTS_DIR` reads downloads whose sources and sha256 are in `data/buoys.json`, and `era5_link.py LIBS_DIR` needs pcodec installed in LIBS_DIR (`pip install --target LIBS_DIR pcodec==1.1.0`) and reads ERA5 anonymously from `s3://earthmover-icechunk-era5` (network). It was run on 9 Dec 2026 with the earlier 47-60° N, 12° W-0° product; with today's product it picks another land cell for Brighton at 30 km (ERA5 51.0° N 0.25° E instead of 51.25° N 0.25° W), so a rerun changes Brighton's 30 km rows. The other beaches' ERA5 cells are unchanged.
5. `build/chuk_beaches.py [--cap 40] [--new-only]` writes `data/chuk_beaches.csv`. It reads the CHUK squares with counted range GETs to eocis.org. The notebook now reads the same
   squares through EODH's TiTiler, and they were identical for all 15 beaches on 11 Dec 2026.
6. `build/make_notebook.py` makes the notebook from `build/notebook_source.txt`. The result numbers in the text are
   filled from `outputs/headline.json` of the last run, so the order is build, run, build, run. `build/execute.py` runs
   it, and `build/run_copy.py` runs a copy with other parameters.

## Checks

`CROPS_DIR` is the folder of 2,919 daily wide crops (719 MB) that step 2 writes (`DIR` there). It is not in this repository, and remaking it sends 5,838 requests to CEDA (about 26 min). `OLD_NPZ`, the earlier 47-60° N, 12° W-0° product, is not in it either; to remake it offline, save the `[:260, :240]` part of each `CROPS_DIR` crop as `YYYYMMDD.npy` in a new folder and run `python build/make_product.py THAT_FOLDER data/crop_manifest.csv OLD_NPZ` (every array equals the earlier product's). `DIR` below is any empty scratch folder.

```
python checks/check_structure.py --submit   # template headings, data table, one parameter cell, 900-1,800 words, licence and notices filled, no DRAFT banner or TODO
python build/execute.py                 # a clean run of the whole notebook
python checks/check_run_twice.py        # a second run gives the same headline numbers
python checks/check_numbers.py          # every result number in the text comes from the last run
python checks/check_recompute.py        # the headline numbers match an independent recompute from the product
python checks/check_fall_back.py CROPS_DIR   # the product's "days below 15 °C after the crossing" against the daily (wide) crops
python checks/check_smax.py CROPS_DIR   # the product's warmest day of each summer against the daily (wide) crops
python build/check_wide_product.py OLD_NPZ   # one-off: the wide product equals the 47-60° N, 12° W-0° one on that area
python checks/check_repoint.py DIR      # six other places at MAX_REQUESTS = 0 (no CEDA request; still the EODH catalogue and TiTiler, and PyPI if the pinned packages are missing; writes outputs/plymouth/)
python checks/check_live_compare.py DIR data/manifests/sst_manifest.csv   # the live recompute's plumbing and rule, offline
python checks/check_rebuild_cap.py CROPS_DIR DIR   # the rebuild script's request cap, offline (CROPS_DIR: wide daily crops)
python checks/check_addons.py [OUT_DIR]   # beach table, warmest day, CHUK columns, ERA5
python checks/check_year_map.py         # the summer map: slider first, map after the probe, colours of every summer and view
```
