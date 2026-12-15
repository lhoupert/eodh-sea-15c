---
participant_full_name: "Loïc Houpert"
email_address: "houpertloic@gmail.com"
notebook_authors: [ # Must contain at least one entry
    "Loïc Houpert"
]
notebook_title: "When does the sea off my beach pass 15 °C?"
coding_language_used: "Python" # One of "R" or "Python"
makes_use_of_eodh_data: true # Must be true
runs_on_eodh_jupyter_environment: true # Either true or false
data_sources_used: ["eocis-sst-cdrv3", "eocis-chuk-geospatial-landcover", "eocis-chuk-geospatial-builtarea"] # Must contain at least one EODH Catalogue data source e.g. "Sentinel-1", "Sentinel-2", etc.
all_declarations_affirmed: true # Must be true
---

# Submission

## Abstract (100 words)

I wanted to know when the sea off a UK beach passes 15 °C, the Met Office's line for cold water shock, and for how
long. The notebook opens 4,478 daily EOCIS sea-temperature files on the EO DataHub. In each 5 km cell it dates the
first of three days at or above 15 °C, 2003-2023, then recomputes 2023 live. Off Tynemouth the sea is that warm on 10
June-September days a year, and it passed 15 °C in 12 of 21 summers. CHUK land cover labels fifteen beaches by type, and moored
buoys check the dates.

## AI Disclosure: Describe how you used AI in authoring this notebook (100 words)

I used Claude Code (Anthropic) to draft the code and the text from my question and my decisions. Claude agents ran
review passes on the science, on how it reads, on a clean rerun and on the data access. I chose the question, the
beaches, the rules and the trade-offs, and I ran the notebook on the EO DataHub. Every number in the text is computed
by the notebook. The scripts in checks/ test the notebook's structure, rerun it to confirm identical results, recompute the
numbers independently and re-point it to other beaches.

## References: Provide the URLs of any code sources that you used in authoring this notebook (optional)

- https://github.com/EO-DataHub/pyeodh
- https://github.com/earth-mover/icechunk
- https://github.com/zarr-developers/VirtualiZarr
- https://github.com/developmentseed/lonboard
- https://registry.opendata.aws/earthmover-era5/ (the saved ERA5 series)
- https://docs.eodatahub.org.uk/ (EODH TiTiler endpoints)

## Commercial Data: Potential for Future Inclusion of Commercial Data: How could your notebook make use of the commercial datasets on the EODH and how would you adapt the notebook to do this? Not requiring commercial data is a valid response. (100 words)

The notebook doesn't need commercial data, because its record is open. It is weakest in the last few kilometres, where
a 5 km cell mixes shore and sea. I don't think the EO DataHub's commercial collections have thermal bands, so they
can't measure the water's temperature, but they could map the beach at metre scale (sand, rock or built shore) in place of
the 100 m CHUK land cover. I would search the commercial catalogue over the beach and cut the same 5 km square.

## Declarations
By submitting this notebook:
- I agree to abide by the competition rules.
- I confirm this submission is my/our own original work.
- I grant the Earth Observation Data Hub a non-exclusive license to use, reproduce, modify, and display my/our work for promotional and educational purposes, including featuring it in the EODH Processes Catalogue and Documentation Site.
- I confirm that the code submitted may be published under the MIT license.
- I agree for the provided email address to be shared with the prize awarding organisations in the case that my/our notebook is a winning selection.

## Additional Notes (optional)

On the EO DataHub on 15 Dec 2026, this version took 82 s, with 139 requests to CEDA and 2 to eodatahub.org.uk.
On a laptop on 11 Dec 2026 the whole notebook took 78-96 s when CEDA was answering, of
which the live recompute's 139 requests took 71-89 s. With CEDA unreachable it took about 50 s: the recompute waits
through its retries and then uses the saved dates. The live laptop runs of 14 Dec 2026 took 80-96 s.
