# Tasks: Basin flood story (Duero)

[P] = can run in parallel. Each phase ends with a review gate.

## Phase 1: Inventory (US1)
- [x] T001 Parse the DRE KML (`src/removals/parse_dre_kml.py`)
- [x] T002 Get the MITECO ENRR layer (`data/raw/enrr/220311_Azudes_demolidos.shp`, 559 rows, 188 Duero)
- [x] T003 Merge DRE + ENRR for the Duero: deduplicate (≤150 m and year ±1), keep both sources, classify type from the name (weir / dam / gauging station / ford / bridge / other) → `data/processed/duero_removals.csv`
- [x] T004 [P] Snap each removal to HydroRIVERS. Record the upstream area and mean flow (used as a proxy for river width)
- [ ] T005 [P] Map + spot-check page: 20 records checked against historic PNOA photos
- [ ] GATE 1: inventory reviewed

## Phase 2: Gauges + events (US2)
- [x] T006 Load ROEA Duero stations + annual peaks. Fit GEV/Gumbel per station (≥15 yrs). Assign return periods
- [ ] T007 [P] Find a SAIH Duero historical data route for Oct 2022 onwards
- [x] T008 Link each removal to its representative gauge (same river, catchment-area ratio 0.5–2)
- [x] T009 Event catalogue: peaks above the 2-year flood per gauge, merged into basin events by date
- [ ] GATE 2: events reviewed

## Phase 2b: Town shortlist
- [x] T010 Towns (OSM / IGN places with population) within 5 km of each removal, measured along the river, upstream and downstream
- [x] T011 [P] Overlay the SNCZI T100 risk areas (needs the browser download)
- [ ] T012 Score: town at stake × visible from satellite × matched event pairs × gauge nearby. Top 15 go on a review page; the user picks 5–8
- [ ] GATE 3: shortlist chosen

## Phase 3: Satellite comparison (US3)
- [ ] T013 STAC search for S1/S2/Landsat scenes near each event peak, per site
- [ ] T014 S1 threshold flood mask (baseline). Probe 1 site end to end
- [ ] T015 [P] Prithvi-EO-2.0 Sen1Floods11 on Kaggle (second opinion)
- [ ] T016 Validate against EMS maps of other Spanish floods (EMSR794 etc.) and SNCZI T10
- [ ] T017 Flooded built-up area + reach area per site/event, plus the control reach
- [ ] GATE 4: masks reviewed

## Phase 4: Story (US4)
- [ ] T018 Per-town pages (ES + EN), basin overview, "what this does and doesn't show"
- [ ] GATE 5: user review, then share

## Phase 5 (optional): Hydraulic model (US5)
- [ ] T019 Iber / LISFLOOD-FP for 1–2 sites, with and without the weir
