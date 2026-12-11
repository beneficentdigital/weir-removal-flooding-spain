# Do weir removals make flooding worse? (Spain)

An open research project that tried to measure, from satellites, river gauges and hydraulic models, whether
removing old weirs (*azudes*) in Spain changed flooding near towns.

**Short answer.** The physics, our hydraulic models, published removal studies and Spain's river authorities agree
that removing a low weir does not make river flooding worse. In a flood the weir is drowned and stops holding the
water up. We could **not** measure the effect directly from Sentinel-1 radar. Our flood maps failed an independent
check on rivers this small, so no satellite-based effect estimate is reported. Only two places in Spain have a
river gauge positioned to test it directly, and both show no change at medium and high flows.

The full write-up (methods, validation, negative results and references) is summarised below. The detailed record
of every decision is in [`specs/001-basin-flood-story/`](specs/001-basin-flood-story/).

Created by [@beneficentdigital](https://github.com/beneficentdigital).

## Version 2 (December 2026): hydraulic model rebuilt and checked against HEC-RAS

The working paper is [`docs/working-paper-2026-12-v2.pdf`](docs/working-paper-2026-12-v2.pdf) (LaTeX source in
[`paper/`](paper/); "Changes from the first version" is its section 7). The hydraulic model was rebuilt on the CNIG
2 m LiDAR (MDT02) with channel banks measured at each section, and checked against **HEC-RAS 7.0.2** run on identical
geometry under pass/fail checks agreed in advance (analysis-plan.md, Addendum 7): 99 % of no-weir water levels within
0.10 m, and the weir's effect within 0.10 m or 20 % at 97-100 % of flows. Reported numbers are HEC-RAS's.

- The direction is unchanged: a weir raises the water only upstream of itself, and at no flow was the water next to a
  weir lower with it than without it. Removal lowers flood levels upstream or leaves them unchanged.
- The sizes changed. At Villagonzalo (Guadiana) a 2-2.5 m weir held 10- to 100-year flood levels up by 0.4-1.5 m
  (v1: 0.5-0.9 m) over about 2.7 km. At Ribadesella (Sella) weirs up to 1.5 m add 0.10-0.15 m at flood flows (v1:
  0.01 m or less).
- The observed flood of 14 February 2026 no longer supports calling the values upper values; the paper says so.
- In a small share of cells far upstream (under 1 %), both our solver and HEC-RAS give a lower level with the weir
  than without, in different cells: a one-dimensional two-solution effect, reported in the paper (section 4.4).

Where things are: solver `src/hydraulics/step.py`, v2 runs `src/hydraulics/run_v2.py`, HEC-RAS project writer
`src/hydraulics/hecras_io.py` and projects `hecras/`, the GitHub Actions workflow that runs HEC-RAS
`.github/workflows/hecras.yml`, check summaries `data/processed/hydraulics_v2/hecras_run17/`, paper numbers and
figures `src/paper/v2_*.py` -> `exports/paper_v2/`.

This repository is published as a **starting point**: the code, the frozen analysis plans, the validation results
and the failures, so that others can build on them rather than repeat them.

---

## What was tried, and what happened

| # | Approach | Outcome | Where |
|---|---|---|---|
| 1 | Copernicus GFM flood archive, before/after at 5 shortlisted towns | No usable answer: GFM flags few floods on these rivers, and its algorithm changes in April 2024, which confounds "after removal" | `src/floodmap/gfm*.py`, research.md F |
| 2 | 1D with/without-weir hydraulic models at 5 towns | 3 usable (v1). Rebuilt in v2 on LiDAR and checked against HEC-RAS (see Version 2 above): the weir's effect is largest at low flow and shrinks as the flow deepens; how far it shrinks depends on the site | `src/hydraulics/`, research.md G–I |
| 3 | Our own Sentinel-1 flood maps (TU Wien Bayesian method) at 109 removals with paired control rivers, before/after/control/impact | Statistics validated after a fix (calibration regression and randomization inference). **The flood maps failed the independent check (V1)**, so no effect is reported. 43 of 109 sites computed | `src/a6/`, analysis-plan.md Addendum 6 and Amendments 1–4 |
| 4 | Spain-wide screen for river gauges inside a removed weir's backwater | Only 2 of 536 dated removals qualify (Esla at Cistierna; Bernesga at Villamanín). Both show no change at medium and high flows | `src/gauges/stage_screen.py`, research.md Q |
| – | Before/after LiDAR of the river bed (Addendum 5) | Stopped: about 2,600 manual tile downloads and about 300 GB | `src/lidar/` |

### Why the satellite route failed (V1)

For 10 random sites we compared our flood map with Copernicus GFM's two independent algorithms (DLR and LIST) on the
same radar image. At 6 of 10 sites neither saw any flood on the day our map marked 5–24 % of the floodplain as
flooded. Where they did see water, the median agreement (critical success index) was 0.26, against a pass mark of
0.70. Our implementation agrees much better with GFM's own TU Wien layer, which uses the same algorithm, so the
excess comes from the method on small rivers, not from the code. On floodplain strips a few 20 m pixels wide,
waterlogged fields and radar shadow look like flood water. This matches the literature on Sentinel-1 limits for
rivers under about 100 m wide. Details: `data/processed/a6/v1/`, `reports/a6_v1/`, analysis-plan.md "V1 result".

### What is reusable

- **`src/floodmap/tuw_bayes.py`**: the TU Wien Bayesian Sentinel-1 flood classifier (Bauer-Marschallinger et al.
  2022) in Google Earth Engine, each line referenced to the paper's sections and equations. Validated against GFM's
  TU Wien layer.
- **`src/a6/analyse.py`, `src/a6/validate.py`, `src/a6/ri.py`**: before/after/control/impact analysis with a
  paired-catchment calibration estimator, and a placebo (fake removal) harness for false-positive rate and power
  (Bertrand, Duflo & Mullainathan 2004 style).
- **`src/stats/meta.py`**: random-effects meta-analysis (REML, Knapp–Hartung), checked against metafor's published
  example (`src/stats/test_meta.py`).
- **`src/hydraulics/step.py`**: a small 1D steady standard-step solver with an inline weir, for with/without-weir
  runs.
- **`src/a6/sites.py`**: impact zones and matched control rivers for each removal from public data.
- **`src/gauges/stage_screen.py`**: matches removals to gauges along the river network.
- **The plans themselves**: every analysis was pre-registered (frozen) before it ran, with disclosures where
  anything had been seen first. `specs/001-basin-flood-story/analysis-plan.md` is a worked example of doing this
  for an observational environmental question.

---

## Repository map

```
specs/001-basin-flood-story/
  spec.md, plan.md, tasks.md   original Spec Kit specification and plan
  analysis-plan.md             frozen analysis plans: Addenda 1–6 and their amendments (the decision record)
  research.md                  findings log, sections A–Q, including failed approaches
src/
  removals/    parse and merge removal inventories (DRE, ENRR), snap to rivers
  shortlist/   towns on each reach, official flood-risk overlay, site scoring (never on outcomes)
  events/      gauges, GloFAS modelled flow, ERA5-Land rain, storm pairing
  floodmap/    Sentinel-1 flood mapping (first rule, then TU Wien Bayes), GFM access, EMS validation
  hydraulics/  with/without-weir 1D model: geometry, flows, solver, runs, extent checks
  lidar/       LiDAR availability screen and corridor cropping (stopped approach)
  a6/          national before/after/control/impact pipeline (Addendum 6), validation V1–V5, case studies
  gauges/      Spain-wide gauge-in-backwater screen
  stats/       meta-analysis
  story/       shortlist review page
data/processed/  small derived outputs (CSV, GeoPackage, NPZ); raw inputs are not in the repo (see below)
reports/         figures (V1 map checks, case studies, hydraulics, flood-mask checks)
exports/writeup_figures/  plain CSVs behind the write-up's figures, with a column guide
docs/            data-request drafts to Spanish agencies; project history
```

In the plan and research files, "the user" means the project lead. Their approvals are recorded verbatim, because
they mark when each plan was frozen.

---

## Running it

Python 3.9+ (`pip install -r requirements.txt`). The hydraulic pilot also used ANUGA in a separate environment
(`.venv-model`, optional).

**Earth Engine.** Flood mapping, site building and several checks run in Google Earth Engine. Set your own Cloud
project:

```bash
earthengine authenticate
export EE_PROJECT=your-cloud-project-id
```

Compute cost matters. The national pipeline cost about 3–29 EECU-hours per site on the final route (`passes.submit_stacked`),
and up to about 100 on earlier routes. Always run one site and read its `batch_eecu_usage_seconds` before queueing
more. `src/a6/run_all.py` has a run cap (`RUN_CAP_H`, `WORST_H`, `RUN_START_MS`), and submits nothing until the cap is set.

**Raw data** (put under `data/raw/`; not redistributed here; see [DATA_SOURCES.md](DATA_SOURCES.md)):

| Folder | Source | How |
|---|---|---|
| `enrr/` | MITECO ENRR demolished weirs (`220311_Azudes_demolidos.shp`) | browser download from the MITECO geoportal (scripted downloads were refused) |
| `dre/` | Dam Removal Europe map (Google My Maps KML) | export the KML, then `src/removals/parse_dre_kml.py` |
| `roea/<BASIN>/` | CEDEX/MITECO gauge yearbook (Anuario de Aforos), CSV per basin | download from CEDEX |
| `hydrorivers/`, `hydrobasins` | HydroSHEDS | hydrosheds.org |
| `t100/`, `snczi/` | SNCZI 100-year flood-risk layers | MITECO (browser) |
| `ne/`, `geonames/`, `osm/` | Natural Earth, GeoNames, OpenStreetMap (Overpass) | scripts fetch OSM; others by download |
| `glofas/` | GloFAS v4 via the Open-Meteo Flood API | `src/events/modelled_flow.py` (resumable; hourly rate limits) |
| `gfm/` | Copernicus GFM via the EODC STAC API | `src/floodmap/gfm.py` (no account needed) |

**Main pipeline (Addendum 6), in order:**

1. `python3 src/a6/sites.py`: sites, zones, controls (`data/processed/a6/sites.csv`, `geoms.gpkg`).
2. `python3 src/a6/passes.py submit <code>`, then `fetch <code>`: per-pass flooded counts per zone (batch tasks to Drive).
   For many sites, use `src/a6/run_all.py` with a run cap.
3. `python3 src/a6/validate.py 200`, then `A6_ESTIMATOR=calib python3 src/a6/validate.py 200`, then `python3 src/a6/ri.py`:
   validation checks V2–V5 and randomization inference.
4. `python3 src/a6/analyse_a4.py`: per-site and pooled effects under Amendment 4. **Not validated; see V1.**
5. V1 map check: `src/a6/v1_select.py`, then `v1_export.py submit <codes>`, then `fetch`, then `v1_compare.py <codes>`.

Effect estimates (`site_effects*.csv`) are deliberately not included. They can be regenerated, but no estimate from
this pipeline passed validation.

---

## Open questions others could take on

- A flood-mapping method that holds up on rivers 10–100 m wide: very high-resolution optical imagery (PlanetScope),
  an ensemble with GFM's exclusion mask, or a model trained on small-river labels. Re-run V1 (`src/a6/v1_*`) as the test.
- Direct gaugings (*aforos directos*) from the river basin authorities at Cistierna (2103) and Villamanín (2098),
  for a rating-independent test.
- Local hydraulic studies with MDT02 2 m LiDAR, calibrated roughness and surveyed weir heights.
- The 66 low weirs (0.25–2 m) not yet computed, once a validated flood map exists.

## Licence and citation

Code: MIT ([LICENSE](LICENSE)). Text in `specs/`, `docs/` and this README: CC BY 4.0. Derived data carry the terms
of their sources ([DATA_SOURCES.md](DATA_SOURCES.md)). Some terrain-derived files are non-commercial only.

If you use this work, please cite the repository (@beneficentdigital, 2026) and the underlying data sources.
