# Data sources and their terms

Raw inputs are **not** redistributed in this repository. `data/processed/` holds small derived outputs, which carry
the terms of the sources they were made from. The licences below are given as we understood them when the work was
done (December 2026). **Check each provider's current terms before reuse or redistribution.** This is not legal
advice. Entries marked *verify* are ones we have not confirmed.

| Source | Used for | Derived files here | Terms (as understood) |
|---|---|---|---|
| MITECO ENRR, demolished weirs inventory (*Azudes demolidos*, to March 2022) | removals, heights, years | `data/processed/a6/sites.csv`, `duero_removals*`, `stage_screen*.csv` | Spanish public-sector information, reusable with attribution (Ley 37/2007); *verify* |
| Dam Removal Europe, removals map (Google My Maps KML) | removals outside ENRR, years | `dre_removals_*.csv` | *verify* with Dam Removal Europe before redistributing |
| CEDEX / MITECO, Anuario de Aforos (ROEA) | daily gauge level and flow | `site_gauge_daily.csv`, `gauge_events.csv`, `gauges.csv` | Spanish public-sector information, attribution; *verify* |
| Copernicus Sentinel-1 GRD (via Google Earth Engine) | flood maps | `data/processed/a6/passes/`, `s1_*`, `reports/a6_v1/` | free and open; attribute "contains modified Copernicus Sentinel data [year]" |
| Copernicus Global Flood Monitoring (GFM), EODC STAC | reference flood maps, V1 | `data/processed/gfm/`, `data/processed/a6/v1/` | Copernicus Emergency Management Service data, free with attribution; *verify* |
| Copernicus EMS rapid mapping | early validation | `ems_validation.csv` | free with attribution |
| GloFAS v4 (Copernicus EMS), via Open-Meteo | modelled daily flow | `glofas_*.csv`, `data/processed/hydraulics/` | Copernicus licence, attribution; Open-Meteo terms for the API |
| ERA5-Land (Copernicus Climate Change Service) | rainfall | `rain_daily.csv` (not tracked) | Copernicus licence, attribution |
| HydroSHEDS: HydroRIVERS, HydroBASINS | river network, basins | `spain_reaches.gpkg`, `removal_reaches.gpkg`, snapping | free with attribution (HydroSHEDS licence); *verify* version |
| MERIT Hydro | height above nearest drainage, catchment area | eligibility masks (computed in Earth Engine) | CC BY-NC 4.0 or ODbL 1.0 (dual); *verify* |
| NASADEM | slope | eligibility mask (Earth Engine) | NASA, public domain / open |
| FABDEM | hydraulic model terrain | `data/processed/hydraulics/dem20_*.npy`, `extent_*.npz`, `run_*.npz` | **CC BY-NC-SA 4.0: non-commercial, share-alike**; derived hydraulics files inherit this |
| JRC Global Surface Water | permanent water mask | eligibility mask (Earth Engine) | free with attribution (Copernicus / JRC) |
| ESA WorldCover 2021 | built-up mask | eligibility mask (Earth Engine) | CC BY 4.0 |
| OpenStreetMap (Overpass) | river centrelines, towns | `data/processed/a6/geoms.gpkg`, hydraulics geometry | ODbL 1.0: attribute "© OpenStreetMap contributors"; derived databases share-alike |
| SNCZI 100-year flood-risk zones (MITECO) | flood-risk overlay, extent check | `removal_flood_risk.csv`, `check_extent_t100.csv` | Spanish public-sector information; *verify* |
| Natural Earth, GeoNames | country outline, place names | small lookups | public domain (Natural Earth); CC BY 4.0 (GeoNames) |
| PNOA LiDAR / MDT02 (CNIG) | stopped LiDAR approach, channel checks | `data/processed/lidar/` | CC BY 4.0 (scne.es / CNIG); *verify* |

Literature used for methods is cited in `specs/001-basin-flood-story/analysis-plan.md` and `research.md`. The
papers themselves are not redistributed.
