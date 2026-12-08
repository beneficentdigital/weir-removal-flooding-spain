# Implementation Plan: Basin flood story (Duero, town-focused)

**Branch**: `001-basin-flood-story` | **Date**: 2026-11-20 | **Spec**: [spec.md](spec.md)

## Summary

For the Duero, build the full removal inventory. Shortlist the 5–8
removals with a town at stake and good enough data. For those, compare
floods of the same size before and after removal using satellite images
and gauges, then publish a plain-language page per town. A hydraulic model
of 1–2 sites is optional and comes last.

## Technical Context

- **Language**: Python 3.11. Main libraries: geopandas, rasterio/GDAL
  (`/vsicurl/` streaming), pystac-client (Earth Search / Planetary
  Computer STAC for Sentinel-1/2 and Landsat), xarray. Earth Engine is the
  fallback for long archives (JRC Global Surface Water monthly 1984–2021,
  Landsat).
- **Flood mapping**: (a) a Sentinel-1 VV/VH threshold mask (Otsu on the
  local histogram, with a HAND/slope mask) as the transparent baseline;
  (b) Prithvi-EO-2.0 Sen1Floods11 fine-tune (Hugging Face, open) run on
  Kaggle as a second opinion. Both are validated against Copernicus EMS
  delineation maps.
- **Data**: see [research.md](research.md).
- **Storage**: raw rasters are streamed, never stored. Only clipped site
  chips (≤ a few MB each) and tables go into `data/processed/`.
- **Testing**: pytest for parsers and joins. Every stage ends with a
  person reviewing its outputs (contact sheets, as in How Many Dams).
- **Constraints**: free tools only for US1–US4. No GPU training on the
  laptop.

## Constitution Check

| Principle | How the plan complies |
|---|---|
| 1. Evidence only | Flood pairs matched by size, a control reach per site, null and negative results reported, cause claimed only with US5 |
| 2. Official first | MITECO ENRR, CHD/ROEA gauges, SNCZI/ARPSI flood-risk areas, Copernicus EMS used before anything of our own |
| 3. Free/open | Open data and open models, Kaggle for GPU |
| 4. Stream + resumable | STAC + `/vsicurl/`, per-site checkpoint files, probe one site first |
| 5. Provenance | Every row carries source columns, every chip carries scene ID and time from peak |
| 6. Phase-gated | Phases below, each ends with a review note |
| 7. Licences | Attribution file, no public coordinates until licences are checked |

## Phases

### Phase 0: Research (unknowns to settle) → `research.md`
1. Get the official MITECO ENRR removals layer (server blocked us; retry,
   or download in a browser) and the official Duero district boundary.
2. Confirm where gauge data comes from: the ROEA yearbook (CEDEX, daily
   and instantaneous peak flows) and the SAIH Duero (15-minute data).
   Note their formats and how far back they go.
3. Confirm the ARPSI / SNCZI flood-hazard layers (T10/T100/T500) for the
   Duero and how to get them.
4. List Copernicus EMS activations in the Duero (rapid and risk mapping).
5. Check that Prithvi Sen1Floods11 runs on Kaggle, and how fast it is per
   chip.

### Phase 1: Inventory (US1)
- Merge DRE and ENRR (and CHD project lists if found): deduplicate within
  100 m, classify the type (weir / dam / gauging station / ford / bridge /
  other), snap to EU-Hydro rivers (reuse `howmanydamsinspain` scaffold
  code), and compute upstream catchment area.
- Output: `data/processed/duero_removals.csv` plus a review page.
  Spot-check 20 records in historic PNOA photos.

### Phase 2: Events + gauges (US2)
- Annual peak flows per gauge, then return periods (Gumbel/GEV per
  gauge), then events above the 2-year flood. Add EMS and EM-DAT events.
- Link each removal to its representative gauge.
- Output: `events.csv`, `site_gauge.csv`.

### Phase 2b: Town shortlist (new, from clarifications)
- For each removal, find towns (IGN populated places / built-up areas)
  within ~5 km upstream and downstream along the river. Record whether the
  town overlaps an ARPSI / T100 flood zone, the river width (whether it's
  visible at 10 m), the removal year (2016–2023 is best for Sentinel), and
  the number of matched before/after event pairs.
- Score and rank the removals. **A person reviews the top 15 and picks
  5–8.** The score never uses any flood result.
- Output: `shortlist.csv` plus a review page with a map.

### Phase 3: Satellite comparison (US3), shortlisted sites only
- Per site and event: find the scenes nearest the peak (S1 first), clip
  the town and the reach, build the threshold and Prithvi masks, check
  them against EMS, and measure the flooded built-up area and the flooded
  reach area. Do the same at the control reach.
- Probe 1 site end-to-end first, then the rest.
- Output: `site_events.csv`, image chips, a review contact sheet.

### Phase 4: Story (US4)
- One page per town (Spanish + English) and a basin overview map.
  Published as an artifact for review first.

### Phase 5 (optional): Hydraulic model (US5)
- The 1–2 best sites, using Iber (Spanish, free) or LISFLOOD-FP. DEM from
  IGN LiDAR 2–5 m. Weir geometry from removal project documents.
  Calibrated on one observed satellite flood. Run with and without the weir.

## Project Structure

```
specs/001-basin-flood-story/   spec.md, plan.md, research.md, tasks.md
src/removals/    inventory parsing, merging, snapping
src/events/      gauges, return periods, event catalogue
src/shortlist/   town proximity, scoring
src/imagery/     STAC search, chip extraction (adapted from howmanydamsinspain)
src/floodmap/    S1 threshold, Prithvi wrapper, EMS validation
src/story/       page builder
data/raw/        gitignored, small source files only
data/processed/  tables + chips
tests/
```

## Complexity Tracking

| Risk | Mitigation |
|---|---|
| Most Duero rivers are narrow (<20 m) and invisible at 10 m | The shortlist favours wider rivers. For narrow ones, use gauges + PNOA aerial photos taken after floods where they exist |
| Only 2–3 winters after the 2022–24 removals; maybe no big flood since | Include the 2009–11 wave with Landsat / JRC GSW; report "no comparable flood yet" honestly |
| Sentinel-1 misses the flood peak (6–12 day revisit) | Store the time from the peak; prefer events with long-lasting floodplain inundation |
| MITECO servers block downloads | Manual browser download fallback |
