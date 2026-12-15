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
sea gets. To test the satellite dates, it uses seven moored buoys. When you run it, each summer is also a map you can
move (lonboard), with Play, the values of any cell you click, and the CHUK land cover drawn by EODH's TiTiler when you
zoom in to the shore.

I'm Loïc Houpert. I work at Development Seed, and this is a personal project, done in my spare time. It was
developed with AI assistance. I chose the question, the beaches, the rules and the trade-offs, and I ran the notebook on the EO DataHub. Claude Code (Anthropic) drafted the
code and the text from my question and decisions, Claude agents ran review passes (science, reader, clean rerun, data
access), and the scripts in `checks/` test the results.

## Run it on EODH in 3 steps (about 1.5 min)

1. Start the [EO DataHub notebook service](https://docs.eodatahub.org.uk/) (Python image). Clone this repository into
   your workspace (Git integration) or upload the whole folder, because the notebook reads `beach_helpers.py`, `data/`
   and `outputs/` next to it.
2. Open `When_does_my_sea_pass_15C.ipynb` and run all cells. The setup cell installs the packages it needs and prints
   what it did. You don't need a login, a key or a password. Section 4.4 then reads one summer from CEDA (139 requests). That
   took 71-89 s in the runs measured in `REPRODUCE.md`, so let it run. In section 5.2, the interactive map of each summer takes the place of a slider of static maps when the run
   ends. If the slider stays, reload the browser tab once (not the kernel) and run that cell again.
3. To look at another beach, change `PLACE` and `POINT` (latitude, longitude) in the parameter cell ("Try your beach")
   and choose Restart Kernel and Run All Cells. The saved dates cover 47-61.5° N, 12° W-10° E, which is the British Isles with Shetland,
   the North Sea, the Channel and Brittany.

## Rebuild and check it

`REPRODUCE.md` lists every file, how the saved data were built (`build/`), the requests the notebook sends, the
measured run times and the checks (`checks/`).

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
