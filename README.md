# When does the sea off my beach pass 15 °C?

![The average date the sea passes 15 °C in every 5 km cell, and each summer off Tynemouth](outputs/hero_onset.png)

I wanted to know when, in a typical summer, the sea off a beach gets past 15 °C. I picked that number because the Met
Office warns of cold water shock in water below 15 °C. Passing that line does not make the sea safe, so I read the dates
here as "past the cold water shock line".

The default beach is Tynemouth (Longsands, on Newcastle's coast). Over the summers of 2003-2023, the sea there is at
or above 15 °C on 10 of the 122 days of June-September, on average. It passed 15 °C (3 days in a row) in only 12 of
21 summers, and on 15 July on average when it did. In every one of those 12 summers it fell back below 15 °C afterwards.

This is my entry for the [EODH Community Notebook Competition 2026](https://github.com/EO-DataHub/eodh-community-notebook-competition).

## What the notebook does

`When_does_my_sea_pass_15C.ipynb` works for any beach from Brittany to Shetland. For each summer from 2003 to 2023 it
counts the days the sea is at or above 15 °C and finds the first day it got there. The data come from the EOCIS
sea-surface temperature record on the [EO DataHub](https://docs.eodatahub.org.uk/), which the notebook opens as one
array through an Icechunk store that holds only file addresses.

It recomputes the latest summer at your beach live from CEDA and checks it against the saved answer. It also compares
fifteen beaches, typed from EODH's CHUK land cover and built area (read through EODH's TiTiler), and maps how warm the
sea gets. To test the satellite dates, it uses seven moored buoys. When you run it, each summer is also a map you can move (lonboard), with Play, the
values of any cell you click, and the CHUK land cover drawn by EODH's TiTiler when you zoom in to the shore.

I'm Loïc Houpert. I work at Development Seed, and this is a personal project, done in my spare time. It was
developed with AI assistance. I chose the question, the beaches, the rules and the trade-offs, and I ran the notebook on the EO DataHub. Claude Code (Anthropic) drafted the
code and the text from my question and decisions, Claude agents ran review passes (science, reader, clean rerun, data
access), and the scripts in `checks/` test the results.

## Run it on EODH in 3 steps (about 1.5 min)

1. Start the [EO DataHub notebook service](https://docs.eodatahub.org.uk/) (Python image). Clone this repository into
   your workspace (Git integration) or upload the whole folder, because the notebook reads `beach_helpers.py`, `data/`
   and `outputs/` next to it.
2. Open `When_does_my_sea_pass_15C.ipynb` and run all cells. The setup cell installs `icechunk`, `zarr` and `xarray`
   at fixed versions into `cache/`, for this notebook only, and prints what it did. It adds `lonboard` 0.17.0 and 6
   helpers to the environment if they are missing, and changes nothing already installed. The setup runs before
   anything imports `xarray`, and if an install fails the run stops with one plain message. You don't need a login, a
   key or a password. Section 4.4 then reads one summer from CEDA (139 requests). That took 71-89 s in the measured
   runs below, so let it run. Section 5.4 prints how long the whole notebook took. In section 5.2, the interactive
   map of each summer takes the place of a slider of static maps when the run ends. If the slider stays, reload the
   browser tab once (not the kernel) and run that cell again.
3. To look at another beach, change `PLACE` and `POINT` (latitude, longitude) in the parameter cell ("Try your beach")
   and run all cells again. The saved dates cover 47-61.5° N, 12° W-10° E, which is the British Isles with Shetland,
   the North Sea, the Channel and Brittany. Outside that box the notebook stops with one message. It uses the nearest
   5 km sea cell, and tells you if that cell is more than 10 km from `POINT`. `checks/check_repoint.py` tests a change
   of beach at `MAX_REQUESTS = 0` with Plymouth, Scarborough (5 summers not reached), a cell already at 15 °C on 15 May in most
   summers, an inland point, Southwold (east of 0°, not in the table) and a point outside the box.

On a laptop on 11 Dec 2026, the whole notebook took 78 s and 96 s of wall time with CEDA answering. The live recompute
took 71 s for its 139 requests, and 89 s in the run where one request was retried. With CEDA unreachable the notebook
took about 50 s, and 45 s of that were the recompute's two retry waits before it fell back to the saved file. On
the EO DataHub on 15 Dec 2026, this version took 82 s, with 139 requests to CEDA and 2 to eodatahub.org.uk. Live
runs on a laptop on 14 Dec 2026 took 80-96 s.

### Requests the notebook sends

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

## What is in this folder

| Path | What it is |
|---|---|
| `When_does_my_sea_pass_15C.ipynb` | the notebook, executed for Tynemouth, with its figures |
| `beach_helpers.py` | the notebook's plumbing (setup, request caps and counters, the rule on one series, formatting, figures) |
| `data/sst_icechunk.zip` | the Icechunk store (4,478 days, references only, 1.6 MB; snapshot `ETY0B7Q388PQJWWCDBXG`); unzipped on first run |
| `data/onset_product.npz` | per summer 2003-2023 and 0.05° cell of 47-61.5° N, 12° W-10° E: the 15 °C date or its state, days >= 15 °C in June-September, days below 15 °C after the crossing, the sea on 15 May, the summer's warmest day |
| `data/summer_2023_beaches.csv` | the 139 daily values of summer 2023 at each table beach's cell, compared with the live recompute |
| `data/crop_manifest_wide.csv` | sha256 of each of the 2,919 wide daily crops behind the product (and of their 47-60° N, 12° W-0° part), with the read's log |
| `data/crop_manifest.csv` | byte address, length and sha256 of each of the 2,919 summer days of 47-60° N, 12° W-0° |
| `data/buoys_daily.csv`, `data/buoys.json`, `data/buoy_onsets.csv` | daily buoy sea temperature, its sources and cleaning, the build's buoy comparison |
| `data/fallback/era5_spring.csv` | April-May, March-May and May air temperature (ERA5) of Tynemouth, Brighton, Plymouth and Newquay, for the Interpretation's April-May sentence |
| `data/beaches.csv`, `data/chuk_beaches.csv` | the fifteen beaches of the table, and their CHUK land cover and urban share (fallback for the live read) |
| `outputs/` | what the notebook writes: cloud-optimised GeoTIFF, CSVs, figures, `headline.json`, `run_paths.json`; and `access_patterns_v2.csv` and `.png`, made by `build/access_patterns_v2.py` (offline) |
| `outputs/plymouth/` | the same for Plymouth (a second beach, in the south-west), made by `checks/check_repoint.py` |
| `build/` | how the product, the saved series and the notebook were made |
| `checks/` | the checks |

## How it was built

1. `build/make_sst_icechunk.py` built the Icechunk store on 19 Nov 2026, for an earlier notebook of mine, with
   VirtualiZarr from EOCIS's own kerchunk reference files (the `reference_file` asset of each `eocis-sst-cdrv3` item),
   one for each of the 4,478 days in `data/manifests/sst_manifest.csv`. The store holds no data, only references, and
   is copied here unchanged. To build it again, run `python build/make_sst_icechunk.py` (about 53 min, reading the
   reference files on gws-access.jasmin.ac.uk; package versions in `build/make_sst_icechunk.freeze.txt`), then zip the
   `data/sst_icechunk` folder it writes as `data/sst_icechunk.zip`. The copy of the script here has not been run itself.
2. `build/make_crop_manifest.py data/manifests/sst_manifest.csv` writes `data/crop_manifest.csv`, which this read checks each crop against. `build/rebuild_crops.py --wide --cap 6000 --out DIR` was run once, on 11 Dec 2026. It read all 2,919 summer days of
   47-61.5° N, 12° W-10° E through the store, 2 GETs a day, so 5,838 GETs with 0 failures. The second of two runs took
   25 min 38 s. Each crop's 47-60° N, 12° W-0° part matched `data/crop_manifest.csv`. The cap is enforced in the script
   and tested by `checks/check_rebuild_cap.py`.
3. `build/make_wide_manifest.py DIR`, then `build/make_product.py DIR data/crop_manifest_wide.csv` (offline), make the
   product from those crops, each checked against its sha256. `build/check_wide_product.py OLD_NPZ` showed every array
   equal to the earlier 47-60° N, 12° W-0° product on that area. `build/make_summer_series.py DIR` (offline) makes the
   2023 series of the live recompute.
4. `build/make_buoys.py`, `build/buoy_onset_check.py` and `build/era5_link.py` make the buoy
   file, the build-time trust check and the saved ERA5 series. The ERA5 window, 1 Apr-31 May,
   was fixed before any number was seen. Two of these need inputs that are not in this repository: `make_buoys.py IRISH_BUOY_DIR MOON_EXTRACTS_DIR` reads downloads whose sources and sha256 are in `data/buoys.json`, and `era5_link.py LIBS_DIR` needs pcodec installed in LIBS_DIR.
5. `build/chuk_beaches.py` reads the CHUK squares with counted range GETs to eocis.org. The notebook now reads the same
   squares through EODH's TiTiler, and they were identical for all 15 beaches on 11 Dec 2026.
6. `build/make_notebook.py` makes the notebook from `build/notebook_source.txt`. The result numbers in the text are
   filled from `outputs/headline.json` of the last run, so the order is build, run, build, run. `build/execute.py` runs
   it, and `build/run_copy.py` runs a copy with other parameters.

## Checks

`CROPS_DIR` is the folder of 2,919 daily wide crops (719 MB) that step 2 writes (`DIR` there). It is not in this repository, and remaking it sends 5,838 requests to CEDA (about 26 min). `OLD_NPZ`, the earlier 47-60° N, 12° W-0° product, is not in it either. `DIR` below is any empty scratch folder.

```
python checks/check_structure.py --submit   # template headings, data table, one parameter cell, 900-1,800 words, licence and notices filled, no DRAFT banner or TODO
python build/execute.py                 # a clean run of the whole notebook
python checks/check_run_twice.py        # a second run gives the same headline numbers
python checks/check_numbers.py          # every result number in the text comes from the last run
python checks/check_recompute.py        # the headline numbers match an independent recompute from the product
python checks/check_fall_back.py CROPS_DIR   # the product's "days below 15 °C after the crossing" against the daily (wide) crops
python checks/check_smax.py CROPS_DIR   # the product's warmest day of each summer against the daily (wide) crops
python build/check_wide_product.py OLD_NPZ   # one-off: the wide product equals the 47-60° N, 12° W-0° one on that area
python checks/check_repoint.py DIR      # six other places at MAX_REQUESTS = 0 (writes outputs/plymouth/)
python checks/check_live_compare.py DIR data/manifests/sst_manifest.csv   # the live recompute's plumbing and rule, offline
python checks/check_rebuild_cap.py CROPS_DIR DIR   # the rebuild script's request cap, offline (CROPS_DIR: wide daily crops)
python checks/check_addons.py [OUT_DIR]   # beach table, warmest day, CHUK columns, ERA5
python checks/check_year_map.py         # the summer map: slider first, map after the probe, colours of every summer and view
```

## Data credits

- EOCIS SST CDR v3.0 (ESA Climate Change Initiative, Copernicus Climate Change Service, NERC EOCIS; Embury et al.
  2024); CC BY 4.0; via the EO DataHub and CEDA.
- EOCIS CHUK geospatial information v1.1 (land cover, built area): Lloyd-Hughes, Griffiths and Roesch (2025),
  doi:10.5285/b766867ceadb409da64d480bdbe4057d, CC BY 4.0; via the EO DataHub (TiTiler), files on eocis.org.
- ERA5: Contains modified Copernicus Climate Change Service information [2026] (CC BY 4.0); saved extract, read from
  Earthmover's Icechunk copy on the Registry of Open Data on AWS.
- Irish Weather Buoy Network data courtesy of the Marine Institute, Ireland, CC BY 4.0.
- Cefas Liverpool Bay SmartBuoy and WaveNet: includes Crown copyright, Cefas 2026 (Open Government Licence v3.0).
- ASTAN buoy: Bozec, Loisel and Bureau (2025), SEANOE, doi:10.17882/106537, CC BY 4.0.
- Basemap of the interactive map: © OpenStreetMap contributors (ODbL), © CARTO.

Details, checksums and access dates: `DATA_SOURCES.md`. EO DataHub documentation: https://docs.eodatahub.org.uk/.

## Licence

Code: MIT (`LICENSE`). Text, figures and the files in `data/` made for this notebook: CC BY 4.0. Third-party data keep
their own licences (above).
