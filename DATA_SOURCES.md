# Data sources

This file lists every input the notebook uses: where it comes from, its licence and credit, and the checksum of every
committed file.

Below, "the Moon notebook" means my earlier EODH notebook, "The Moon in the archive" (Sentinel-2 and EOCIS sea
temperature). This repository ships copies of its store and manifest (`data/sst_icechunk.zip`,
`data/manifests/sst_manifest.csv`); its other files, such as the hourly Cefas and ASTAN buoy extracts, are not part of this
repository.

## EOCIS / ESA SST CCI sea surface temperature, CDR v3.0 (the EO DataHub dataset)

- Dataset: `analysed_sst` from the ESA SST CCI Analysis v3.0 / EOCIS SST CDR v3 (daily, global 0.05°, 20 cm depth),
  catalogue collection `eocis-sst-cdrv3` in the EO DataHub CEDA STAC catalogue; files on `https://dap.ceda.ac.uk/`.
  The 2022 and 2023 days come from the record's interim extension: their file names read `OSTIA-GLOB_ICDR3.0` (all 426
  days of 2022-2023 in the Moon manifest), the earlier ones `CDR3.0`.
- Encoding (from the store's own attributes): int16 counts, `scale_factor` 0.01, `add_offset` 273.15 K, fill -32768.
  So °C = count / 100. The 15 °C line is applied as count >= 1500, an integer comparison.
- Licence: CC BY 4.0 (file attribute). Credit used in the notebook's figures: "Sea temperature: EOCIS SST CDR v3
  analysed_sst (ESA CCI, C3S, NERC EOCIS; Embury et al. 2024; CC BY 4.0) via EO DataHub and CEDA" (the Moon notebook
  uses "EOCIS SST CDR v3 (CC BY 4.0; Embury et al. 2024), via EODH and CEDA.").
- `data/sst_icechunk.zip`: an Icechunk store of virtual references (no SST values inside) to the 4,478 EOCIS days
  the Moon notebook uses (2003-01-01 to 2023-09-30: January, February, part of March, and 15 May-30 Sep of every year),
  snapshot `ETY0B7Q388PQJWWCDBXG`. Copied unchanged from the Moon notebook (built 19 Nov 2026 by its
  `build/make_sst_icechunk.py`, copied here with its input `data/manifests/sst_manifest.csv`, with VirtualiZarr from
  EOCIS's own kerchunk files). Chunks are 1 day x 900 x 1800
  cells (16 chunks per day: one netCDF file per day, stored in 16 pieces); 47-60° N, 12° W-0° sits in one chunk; the
  product's area, 47-61.5° N, 12° W-10° E, spans two chunks (2 requests a day); one 5 km cell sits in one chunk, so
  the notebook's live recompute of one summer at a beach costs one request a day, east or west of 0°
  (`checks/check_live_compare.py` counts it for all fifteen beaches: 139 each).
  Checked: every virtual chunk points at a file listed in the Moon manifest (`checks/check_live_compare.py`).
- `data/crop_manifest.csv`: for each of the 2,919 days 15 May-30 Sep 2003-2023, the byte offset and length of the
  UK chunk in its EOCIS file and the sha256 of the decoded crop (260 x 240 int16, little-endian). A slice of the Moon
  notebook's `data/manifests/sst_manifest.csv` (sha256 `0aeca8cb…`), made by `build/make_crop_manifest.py`.
- `data/crop_manifest_wide.csv` (`build/make_wide_manifest.py`, offline, 11 Dec 2026): for each of the 2,919 days,
  the sha256 of the wide decoded crop (47-61.5° N, 12° W-10° E, 290 x 440 int16, little-endian), the sha256 of its
  47-60° N, 12° W-0° part (equal to `data/crop_manifest.csv` on every day, checked by the script), and from the read's
  log the tries, GETs and seconds of each day's read and the time its crop was saved. The crops were read through the
  store by `build/rebuild_crops.py --wide --cap 6000` on 11 Dec 2026: 5,838 GETs to dap.ceda.ac.uk (2 a day), 0
  failures, two runs (a restart after 2 days), crops saved 14:26:10-14:53:26 local time; they are kept outside the
  repository (719 MB).
- `data/onset_product.npz` (`build/make_product.py`, offline): per 0.05° cell of 47-61.5° N, 12° W-10° E (290 x 440
  since 11 Dec 2026; 47-60° N, 12° W-0°, 260 x 240, before) and per summer 2003-2023,
  the 15 °C onset day of year or a state code, the 1-day-rule onset (sensitivity), days >= 15 °C from 1 June to
  30 September (cut off there), days below 15 °C from the onset day to 30 September (dated summers only; the sea can
  fall back below the line after its first crossing; checked against the crops by `checks/check_fall_back.py`), valid
  days, the 15 May value, `smax` (the summer's warmest day: its highest daily value, 15 May-30 Sep, in counts; -3
  incomplete, -9 land; added 9 Dec 2026 evening, every other array unchanged; checked against the crops by
  `checks/check_smax.py`), and per-cell counts of each state, and `read` (the read's GETs, failures and times). Built
  on 11 Dec 2026 from the 2,919 wide crops read through the store, each checked against `data/crop_manifest_wide.csv`.
  `build/check_wide_product.py` compared it with the earlier product (built from the Moon notebook's crops, decoded
  from one HTTP range read per day of the chunk the store points at): rows 0-259 and columns 0-239 of every array are
  identical (PASS; build keys `built`, `manifest_sha256`, `source`, `units` not compared). The earlier product is still
  rebuilt exactly by `build/make_product.py MOON_CROPS data/crop_manifest.csv`. Since 11 Dec 2026 evening the notebook
  recomputes the latest summer (15 May-30 Sep 2023, 139 days) live at the beach's cell through the store, dates it by
  the same rule (`beach_helpers.summer_numbers`, written apart from `make_product.py`) and compares the crossing date,
  warm days, days below 15 °C after it, warmest day and valid days with the product's 2023 values at that cell, and the
  139 values with `data/summer_2023_beaches.csv`. It replaced a 10-day live check whose saved maps
  (`data/saved_days.npz`, `build/make_saved_days.py`) are no longer in the repository.
- `data/summer_2023_beaches.csv` (`build/make_summer_series.py CROPS_DIR`, offline, 11 Dec 2026): the 139 daily
  `analysed_sst` values of summer 2023 (°C to 0.01, the stored count / 100; empty = no value) at the 5 km sea cell
  nearest each beach of `data/beaches.csv`, from the wide crops, each checked against `data/crop_manifest_wide.csv`
  first. 14 kB.

## ERA5 2 m air temperature (land, March-May; a saved series only)

- ERA5 hourly single levels, `t2m`, ECMWF for the Copernicus Climate Change Service; read once by `build/era5_link.py`
  from Earthmover's public Icechunk copy `s3://earthmover-icechunk-era5/icechunkV2` (group `single/temporal`,
  anonymous; codec pcodec 1.1.0). Since 11 Dec 2026 the notebook no longer reads ERA5 live (no pcodec install, no
  Earthmover request): one sentence in its Interpretation gives the April-May correlation from the saved series.
- Licence: CC BY 4.0. Credit: "Contains modified Copernicus Climate Change Service information [2026]".
  Reference: Hersbach, H. et al. (2023) ERA5 hourly data on single levels. doi:10.24381/cds.adbb2d47.
- `data/fallback/era5_spring.csv` (`build/era5_link.py`, read 9 Dec 2026; Tynemouth added that evening, the three
  other beaches' rows unchanged by value): per beach (Brighton, Plymouth, Newquay, Tynemouth),
  land cell (>= 30 km and >= 10 km from the sea) and year 2003-2023, the mean 1 Apr-31 May (primary), 1 Mar-31 May and
  May air temperature, with that year's onset and 15 May sea temperature (onset empty in summers without a date).
  The notebook uses the April-May column at 30 km inland for these four beaches; elsewhere it prints no air sentence.

## EOCIS CHUK land cover and built area (the second EO DataHub dataset; section 5.2)

- Datasets: EOCIS CHUK Geospatial Information v1.1, 2023, 100 m cells on the British National Grid (EPSG:27700):
  land cover (collection `eocis-chuk-geospatial-landcover`, "Upscaled from the UKCEH 25m land cover data using majority
  resampling", 21 classes in `flag_meanings`) and built area (collection `eocis-chuk-geospatial-builtarea`,
  `urban_area`, the urban fraction of each cell from the UKCEH 10 m land cover). Produced by the Institute for
  Environmental Analytics for EOCIS.
- Access: the items' cloud-optimised GeoTIFF assets on `https://eocis.org/data/chuk_geospatial/`
  (`...-L4-LANDCOVER-MERGED-2023-fv1.1.tif`, 8,367,544 bytes; `...-L4-BUILTAREA_URBAN-MERGED-2023-fv1.1.tif`,
  40,252,866 bytes; both 512 x 512 tiles, LZW). Since 11 Dec 2026 the notebook reads the 5 km square through EODH's
  TiTiler (no key): `https://eodatahub.org.uk/titiler/core/cog/bbox/{x0},{y0},{x1},{y1}/50x50.npy?url=<COG URL>&coord_crs=epsg:27700&dst_crs=epsg:27700`,
  one request per map, which returns the 50 x 50 values and TiTiler's mask as a NumPy file; TiTiler's range reads to
  eocis.org happen on EODH's server. The square's corner is snapped to the maps' 100 m grid with the point's cell in
  the middle (x0 = 100 floor(x/100) - 2,500, y0 = 100 floor(y/100) - 2,400 in BNG metres): it equals every corner in
  `data/chuk_beaches.csv` for the fifteen beaches, and on 11 Dec 2026 a test of all fifteen through TiTiler (30
  requests, 0.75 MB) gave values identical to every row of that file, so it was not rebuilt. `build/chuk_beaches.py`
  made the file with counted HTTP range requests to eocis.org, never whole files and never from CEDA.
- Licence: CC BY 4.0 (`license: CC-BY-4.0` in the STAC collection records; the linked text begins "Creative Commons
  Attribution 4.0 International"). Citation (from the records' `sci:citation`): Lloyd-Hughes, B.; Griffiths, G.;
  Roesch, M. (2025): EOCIS: Geospatial Information Files V1.1. NERC EDS Centre for Environmental Data Analysis,
  doi:10.5285/b766867ceadb409da64d480bdbe4057d. Credit used in the notebook: "Land cover and built area: EOCIS CHUK
  geospatial information v1.1 (Lloyd-Hughes et al. 2025; CC BY 4.0) via EO DataHub".
- `data/beaches.csv` (typed for this notebook): the fifteen beach points of section 5.2. Brighton, Plymouth and Newquay
  are the points used since the first build; Blackpool, Tenby and Oban were typed by Claude Code on 9 Dec, and
  Scarborough's is the 5 km sea cell's centre (the point `checks/check_repoint.py` uses). Tynemouth (Longsands, the
  default beach since 9 Dec 2026 evening; its 5 km cell is shared with Whitley Bay), Portobello, Aberdeen and Ayr were
  added that evening from points chosen in an earlier exploration step, placed on each beach 0.01-0.21 km from the OpenStreetMap
  coastline (OSM was used only to place the points; no OSM data is stored). Shetland (St Ninian's), Margate, Cromer and
  Skegness were added on 11 Dec 2026 by Claude Code from known beach positions (no OpenStreetMap lookup was available
  from the build), each checked against the CHUK land-cover cell under the point: Cromer on a sediment cell; Skegness on
  an urban cell 100 m from sediment (the seafront); Shetland first fell on grassland 224 m from the tombolo's sand and
  was moved onto that sediment cell (59.9709° N, 1.3310° W); Margate on an urban cell whose nearest sediment cell is
  1.1 km east (CHUK maps 2 sediment cells in its square, so the Main Sands are not mapped as sediment). The CHUK columns move with the square (an 800 m shift moved Brighton's urban share from 0.42 to 0.57), so the
  notebook shows the urban share to the nearest 10% only. Newquay's point is equally far from two 5 km sea cells
  (50.425° N, 5.075° W and 5.125° W: 1.98223534571361 km and 1.98223534571367 km by the notebook's distance); the
  eastern one wins by 6e-14 km, a floating-point margin. The western cell would date Newquay's earliest summer 9 Jun,
  not 11 Jun; the average stays 24 Jun; moving the point a few metres removes the tie.
- `data/chuk_beaches.csv` (`build/chuk_beaches.py`, read 9 Dec 2026, 18 range GETs to eocis.org; the four northern
  rows added that evening with `--new-only --cap 20`, 14 GETs, the seven saved rows kept as they were; the four rows of
  11 Dec 2026 with `--new-only`: 12 GETs (cap 30), 8 (cap 12, Shetland and Margate again, to print where the nearest
  sediment cell is) and 6 (cap 8, Shetland at its moved point), 26 in all; the eleven saved rows byte-identical.
  Shetland's square, at 60° N, lies inside CHUK's map, which reaches 61.13° N): per beach, the
  5 km square around the point (50 x 50 cells, lower-left corner in BNG metres), its land and sea cell counts, the
  cells of sediment (classes 16, 18), rock (15, 17) and saltmarsh (19), the beach type, and the mean `urban_area` over
  land cells (every class except -1, 0, 13 saltwater, 14 freshwater). Value 0 is not in `flag_values`; it occurs at
  sea edges (10 cells in one 5 km square at Brighton, all with urban fraction 0) and is treated as no data. The
  notebook reads the same square live for the chosen beach (2 requests to EODH's TiTiler) and uses this file for the
  other rows and if TiTiler does not answer. Derived from CC BY 4.0 data, so CC BY 4.0.
- Check of the range reader: for the window E528000-533000, N101000-106000 it returned the same 2,500 land-cover
  classes as GDAL's own `gdal_translate` read over `/vsicurl` (a file from an earlier exploration step), cell for cell, and an urban
  share of land of 0.571 there (that file's square; the notebook's square, centred on the beach point, gives 0.42).

## Moored buoys (trust check of the onset dates)

`data/buoys_daily.csv` (`build/make_buoys.py`) holds the daily mean sea temperature, 15 May-30 Sep, from cached hourly
records (cleaning in `data/buoys.json`). `data/buoy_onsets.csv` (`build/buoy_onset_check.py`) puts the onset per buoy
and summer beside the nearest EOCIS cell's. The source files and their sha256 are in `data/buoys.json`. The files themselves are not in this repository, so `data/buoys_daily.csv` comes back byte for byte only from the same downloads; with the cached copies it did, on 15 Dec 2026.

- Irish Weather Buoy Network, buoys M2, M3, M4, M5: Marine Institute, Ireland, ERDDAP dataset `IWBNetwork`
  (`https://erddap.marine.ie/erddap/tabledap/IWBNetwork.csv`, variables station_id, longitude, latitude, time,
  SeaTemperature, QC_Flag, 2003-2023), downloaded 18 Nov 2026. M2's query and sha256 (`d37f61d2…`) are documented in
  the Moon notebook; M3-M5 were fetched the same day in the same session, presumably with only `station_id` changed
  (the fetch script was not kept). Licence CC BY 4.0. Credit: "Irish Weather Buoy Network data courtesy of the Marine
  Institute, Ireland, CC BY 4.0."
- Cefas Liverpool Bay SmartBuoy and WaveNet (2003-2014): Cefas Data Hub, hourly extracts made by the Moon notebook
  (recordsets 12945 and 12943). Licence Open Government Licence v3.0. Credit (exact): "includes Crown copyright, Cefas
  2026". Data paper: Morris et al. (2018), Earth System Science Data 10, 27-51, doi:10.5194/essd-10-27-2018.
- ASTAN cardinal buoy off Roscoff (2015-2019): Bozec, Y., Loisel, S. & Bureau, S. (2025), SEANOE,
  doi:10.17882/106537, hourly extract made by the Moon notebook. Licence CC BY 4.0.

## Committed data files and checksums

| File | Bytes | sha256 |
|---|---:|---|
| `data/onset_product.npz` | 5541017 | `6476a30617042d43e072790834e4ebe7ae92352137072f0decc3a0ef2f656226` |
| `data/summer_2023_beaches.csv` | 14275 | `1129ae52b9bab9480f1ab12fcd85d96b681bc1e98cef5930208262bd657cc8db` |
| `data/sst_icechunk.zip` | 1551375 | `29c4514ab14150c3a2e85b8745252f415cfa0f478066af4df538632b86edefaf` |
| `data/manifests/sst_manifest.csv` | 2110993 | `0aeca8cb223dfc85e1d3e2ff33d6646af336e18a6d3cc8c12ca07678fbadb344` |
| `data/crop_manifest.csv` | 260159 | `1a88f56da12d6974f2f30d1a51f058a3ba486f725d1c49fd63b524e958ab7ef1` |
| `data/crop_manifest_wide.csv` | 501825 | `6b106cd6457a72170f78e7aad50c1df42c49dd90bf4aa0b92fe18f0e493b923f` |
| `data/buoys_daily.csv` | 473493 | `ea867d44c721dd5eb766bf0f42ee73816a25103162f5c8d66bad8c1a56ce9601` |
| `data/buoys.json` | 3419 | `63ca8fdcaaaddeb8416c53acd3032e5d71ae7cf98d91a841630422d65712df9f` |
| `data/buoy_onsets.csv` | 5844 | `0501aae2d2a3b9d77732b97f832cc4967aeee99f0245e9d2e9a733469fac3ec9` |
| `data/fallback/era5_spring.csv` | 10425 | `38e92ea471d9a99c012a46901674da9b6d67d61e874b6a3eb8285333cd1be278` |
| `data/beaches.csv` | 371 | `a2e323196ab0c00ed7f31a77d9608d621eceb999ada33b0ac83b4caf4436f84b` |
| `data/chuk_beaches.csv` | 983 | `93ad81af84690dbb2052996b5cee5a3640593fc19e7e824d01a7b553eaf8be79` |
| `outputs/access_patterns_v2.csv` | 2052 | `e6f43466314356b97ab1994ed102d227877e1e982a508947a1fc35a2da3d1215` |
| `outputs/access_patterns_v2.png` | 112503 | `f7a1c438832f8389583e6c38f493e88dce1660448ae901a45282d61253194916` |

`onset_product.npz` stores its build date (key `built`), so rebuilding it from the same crops and manifest on another day changes only that key and the file's sha256; after a new read of the crops, `manifest_sha256` and `read` change too. The data arrays stay identical.

## Not data, but cited or drawn

- Met Office (2025), cold water shock: the 15 °C line, quoted as "Cold water shock is a sudden and involuntary response that occurs when the body is
  unexpectedly immersed in water below 15°C" from
  https://www.metoffice.gov.uk/blog/2025/cold-water-shock-how-to-stay-safe (fetched 9 Dec 2026 by a review agent;
  verified 9 Dec 2026). Quoted, not redistributed.
- Basemap of the interactive map (lonboard's default): © OpenStreetMap contributors (ODbL), © CARTO. Fetched by the
  reader's browser; nothing stored here.
- EO DataHub catalogue (`pyeodh`, https://eodatahub.org.uk): a look-up of the three EODH collections above in
  section 4.1 (20 s timeout each; result in `run_paths.json`) and one search there for one item (15 June 2023);
  nothing stored. EODH's TiTiler (https://eodatahub.org.uk/titiler/core/) for the CHUK squares (see above) and for
  the land-cover tiles of the interactive map, which the reader's browser fetches; documentation https://docs.eodatahub.org.uk/.

## What the notebook writes (`outputs/`, CC BY 4.0, regenerated on every run)

Each run writes `headline.json` (the numbers the text quotes), `run_paths.json` (what each step read live or from saved files, and
the request count for each host), `summers_at_beach.csv`, `trust_check.csv`, `beaches.csv` (the table of section 5.2), `onset_15C.tif` (a
cloud-optimised GeoTIFF since 11 Dec 2026, 2 bands: average days after 15 May to pass 15 °C where every summer did,
and the number of summers that did), `hero_onset.png`, `trust_check.png`,
`warmest_day_map.png`, `warmest_day_by_year.png`. `outputs/plymouth/` holds the same for Plymouth, written by
`checks/check_repoint.py`.

Two files in `outputs/` come from a build script, not from the notebook. `build/access_patterns_v2.py` writes
`outputs/access_patterns_v2.csv` and `outputs/access_patterns_v2.png` offline, with 0 requests. The script was copied
on 11 Dec 2026 from my data-access review and changed to read only repository files. It gives the requests, bytes and
wait for 21 summers at one beach (task A) and for the product's area (task B) under four ways of storing or reaching
the data, and flags each as measured, computed or assumed. The pace (1.90 reads a second, one read every 0.5 s, one
request in flight) comes from `data/crop_manifest_wide.csv`, the one-beach bytes from `data/crop_manifest.csv` and the
size of the shipped product from `data/onset_product.npz`. Two constants come from that review: the second chunk's
size (418 kB, median of 9 sampled references) and the stored-by-time chunk size (1.285 MB, from a compression test of
365 summer days). Section 2 quotes task A's first row and section 6 shows the chart.

A few numbers differ from the review's own CSV. The waits are 26 min, not 25, because the review sampled the pace
while the read was running and the whole read gives 26. Since the evening of 11 Dec 2026 the shipped rows are the live
recompute (139 requests, about 73 s at the measured pace) instead of the 10-request live check. Since the final
reviews (11 Dec 2026, night) their bytes count only what is read from CEDA, 106 MB (the 2023 pieces' lengths in
`data/crop_manifest.csv`; the 5.5 MB product ships in the repository and is named in the label). That is the same
number the notebook's 4.4 plan line prints. The basis also records the live timings, 71 s for 139 requests and 89 s
in a run where one request was retried.
