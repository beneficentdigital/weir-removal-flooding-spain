# Research (Phase 0): Duero

Last updated 2026-11-20.

## Removals
- **Decision**: the main source is the DRE Google My Maps KML (map id
  `1ZjKy-VPjAUDqgjUcuZP_eFMCPS-tGLw`, export `google.com/maps/d/kml?mid=...&forcekml=1`).
  It has 268 Duero records (HydroBASINS L4, approximate) in two waves:
  2009–11 and 2022–24. Records from 2020 on have no country field, so
  country is assigned spatially.
- The official MITECO ENRR layer (`azudes_enrr.rar`, 621 records,
  2000–2021) sits on `gis.miteco.gob.es`, which resets our connections.
  **Needs a browser download.** It is probably the source of DRE's Spanish
  records up to 2019 (both have 74 records with no date). Use it for
  height and type.
- Still to check: CHD project lists or reports for 2022–24 removals,
  which would give height and photos.

## Gauges
- **Decision**: use the ROEA yearbook (MITECO/CEDEX), downloaded as CSV,
  Duero only. Files are kept in `data/raw/roea/DUERO/` (111 MB).
  - 218 stations, data 1911 to hydrological year 2021-22.
  - `anual_a`: annual peak daily flow (`qc`) and instantaneous peak
    (`qci`), with dates.
  - `afliqi`: monthly instantaneous peaks. `estaf`: station locations
    (ETRS89 x/y) and `cod_saih`.
  - 100 stations have at least 15 years of data since 2005 that run to
    2021. 112 have instantaneous peaks.
- **Gap**: the yearbook stops at September 2022. The SAIH Duero public
  site (`saihduero.es/risr/<code>/historico/...`) only shows a rolling
  window of about 3 months of hourly data (CSV button), not a long
  history.
- **Options for October 2022 to now**:
  (a) ask CHD for SAIH series for the shortlisted gauges (free,
  standard request);
  (b) GloFAS v4 reanalysis daily discharge (modelled, free via CDS) as a
  stopgap to size events, labelled as modelled;
  (c) start a daily scraper now, to collect from this point on.
- **First run (`src/events/gauges.py`)**:
  - 142 gauges have at least 15 complete water years. A GEV fitted to
    annual maximum daily-mean flow gives each gauge's Q2/Q5/Q10/Q25.
  - 8,592 flood peaks above Q2 (declustered over 7 days).
  - 110/268 removals are linked to a gauge on the same flow path
    (catchment ratio 0.5–2).
  - Of the 85 removals that have both a year and a gauge, 27 have at
    least one flood of 5 years or more both before and after removal.
    These are mostly the 2009–15 removals.

## Official flood-risk areas
- **Decision**: use the SNCZI T100 risk layers (population and economic
  activity, peninsula) as the "town at risk" signal, plus the ARPSI list.
- The zip downloads are on `gis.miteco.gob.es` (blocked). WMS and OGC
  API-Features endpoints are listed in INSPIRE. Try the OGC API first,
  then a browser download.

## Flood maps to validate against
- No Copernicus EMS flood activation was found for the Duero in Castilla
  y León. **Consequence**: validate the satellite flood masks against EMS
  maps of other Spanish floods with similar landscapes, such as Madrid /
  Toledo March 2025 (EMSR794) and Andalusia January 2026. Also check them
  against the SNCZI T10 zones.

## Disk
- Only about 4.5 GB is free. Rasters are streamed only. The full ROEA
  zip (800 MB unzipped) was deleted after extracting the Duero files.

## Modelled flow (GloFAS v4 via Open-Meteo): first validation (2026-11-20)
- 38 of the 53 linked gauges were validated before the free-tier hourly
  limit stopped the download. Each 40-year series counts as about 1,000
  API calls, so only about 4 fit in an hour.
- **Cell placement is the main problem.** At about half the gauges the
  nearest 5 km GloFAS cell sits on a different, smaller river (mean flow
  ratio below 0.3).
- **Where the cell is on the right river** (ratio 0.5–2: Palencia, Abia,
  Sta. Eulalia, Morla, Ávila, Peral de Arlanza), the model ranks big and
  small years well (Spearman 0.8–0.9).
- **It only matches about half** of the measured ≥5-yr floods within
  ±3 days.
- **By river size**, median rank correlation: under 300 km² 0.55,
  300–1000 km² 0.72, over 1000 km² 0.80.
- **Decision**:
  - Use GloFAS only to size events, and only where the chosen cell's
    mean flow matches the gauge.
  - Search the neighbouring cells to find the right one.
  - Treat it as weak evidence on rivers under 300 km².
  - Switch to a bulk download from Copernicus EWDS (GloFAS) and CDS
    (ERA5-Land) instead of the rate-limited API. Both need a free ECMWF
    account.

## Site picks, storm pairs and the first radar test (2026-11-20, night)
- **Picks**: Claude picked 10 sites at the user's request
  (`data/processed/picked_sites.csv`, with reasons). Aguilar de Campoo was
  skipped because its gauge sits below a reservoir; Vilaza because it is
  only a hamlet.
- **Rain is not flood.** Similar 3-day rain gave a 1-yr flow in one storm
  and a 30-yr flow in another (Cavia). Pairs are now flow-matched wherever
  a gauge measured both storms, and rain-matched only as a fallback.
- **Strict pairing gives too few comparisons.**
  - Flow-matched pairs exist only at Santa Croya (2) and Villamanín (1),
    and their "before" floods are from 2000–06, before Sentinel-1.
  - The recent sites have rain-matched pairs at most.
  - Renedo, Guardo, Aranda and Cavia have none.
- **Sentinel-1 probe** (`src/floodmap/s1_flood.py`):
  - Small rivers show nothing. At Segovia (Ciguiñuela, 256 km²) it found
    0–0.2 ha on every date: floods pass in hours, and the passes came
    2–5 days after the peak.
  - Big rivers do show up. Husillos (Carrión, 2,250 km²): 57 ha in the
    April 2016 flood (11-yr at the Palencia gauge), 4.4 ha in October
    2024. Santa Croya (Tera): 66.6 ha in January 2016 (10-yr flood).
- **Design change (proposed)**: replace strict pairs with an
  extent-vs-flow curve per site. Plot flooded area against peak flow for
  every Sentinel-1-observed storm, before vs after. Use it on big-river
  sites (Husillos, Santa Croya, La Bañeza, Cavia, Renedo). Post-2022 flow
  comes from GloFAS, which validates well at Palencia (Spearman 0.80,
  mean ratio 1.11), or from CHD data when it arrives. Small-river sites
  (Segovia, Aranda, Sotopalacios, Villamanín, Guardo) need other evidence:
  gauge water levels, local reports, PNOA aerial photos.

## Spain-wide screen (2026-11-20, late)
- The user asked to broaden the search, since only big rivers give satellite
  evidence. Script: `src/screen/spain_screen.py`.
- Funnel:
  - 1,046 merged removals in Spain (DRE + ENRR)
  - 563 dated 2015–2024
  - 84 on rivers ≥ 800 km²
  - 50 that meet both conditions
  - **38 with a settlement or T100 zone on the reach**
- Data notes:
  - Settlements now come from GeoNames, because the Overpass server was
    overloaded.
  - The T100 population-risk layer now covers the whole peninsula,
    simplified to 10 m.
- **New strong candidates outside the Duero**:
  - Murcia / Segura: Azud del Rincón de Beniscornia, 2021, about 31k
    people in T100
  - Lleida / Segre: Vado de Butsenit, 2022
  - Aranjuez / Tajo: RECCA gauging structure, 2022
  - Badajoz / Guadiana: ford, 2023
  - Villagonzalo / Guadiana: 2023
  - Manlleu / Ter: 2021
  - Ribadesella / Sella: 2024
  - Teruel / Turia: Carburos, 2017
- Many of these are fords or gauging structures rather than tall weirs,
  so each card states the barrier type.
- Gauges: ROEA covers the intercommunity basins (Segura, Tajo, Guadiana,
  Ebro, Cantábrico), so re-extract those from the yearbook zip. The Ter is
  in Catalonia's internal basins (ACA), which are not in ROEA.

## First Spain-wide Sentinel-1 curves (2026-11-20, late)
- **Coverage.** 446 GloFAS peaks above Q95 from Oct 2014 on, across 11
  sites. 425 had an S1 scene within 4 days (`data/processed/s1_curves.csv`).
- **GloFAS checked against gauges** (`glofas_site_check.csv`). It catches
  65–100% of the top-20 measured peaks, with mean flow ratios of 1.0–1.7.
  Aranjuez and Badajoz have no overlapping gauge data.
- **Raw medians suggested "more flooding after"** at about half the sites.
- **Flow-adjusted** (log area ~ log Q + after), most 95% ranges include 1:
  - Aranjuez 1.85 (0.44–7.7)
  - Badajoz 1.34 (0.6–2.9)
  - Husillos 0.89 (0.2–4.5)
  - La Bañeza 0.55 (0.2–1.7)
  - Murcia 1.05 (0.8–1.4)
  - Renedo 1.16 (0.3–4.9)
  - Ribadesella 1.52 (0.8–3.0)
  - Villagonzalo 1.97 (0.9–4.2)
  - Manlleu 2.22 (1.1–4.5). This is the only range above 1, but 50% of
    its "after" peaks fall in summer, against 29% before.
- **Known artefact risks**:
  - S1B was lost in December 2021, so fewer orbits feed the "after"
    period.
  - Irrigation and rice fields read as water.
  - Murcia's Segura is channelised, so S1 shows about 0 flooding there.
- **Next check**: a dry-land false-alarm control
  (`src/floodmap/s1_false_alarm.py`), plus a visual check of the masks.
  No claims before both.

## False-alarm control and corrected result (2026-11-20, late)
- **False alarms rose after 2021.** Dry-land false-alarm rate (land
  15–60 m above drainage, same rule, same images): median 0.09% of dry
  land before 2022, 0.20% from 2022. It is 5× higher in May–September.
  - It rose at exactly the sites with apparent "more flooding after":
    Manlleu 0.01→0.85%, Badajoz 0.06→0.37%, Villagonzalo 0.04→0.41%,
    Husillos 0.58→2.56%.
  - So the raw increases are largely artefacts (loss of S1B, more summer
    peaks).
- **Corrected comparison** (`src/floodmap/compare_before_after.py`):
  excess = floodplain % minus dry-land %, fit on log(excess + 0.1%).
  - **Not measurable by radar** (signal-to-noise < 3): Aranjuez,
    Husillos, Lleida, Murcia, Renedo.
  - **Measurable, no clear change** (flow-adjusted multiplier, 95%
    range):
    - Badajoz 0.98 (0.41–2.38)
    - La Bañeza 0.80 (0.39–1.62)
    - Manlleu 1.15 (0.60–2.21)
    - Ribadesella 1.54 (0.62–3.84)
    - Villagonzalo 1.42 (0.70–2.88)
  - **Cavia**: only 1 image before.
  - **Pooled** over the 5 measurable sites: **1.13 (0.81–1.58)**, with no
    sign that the sites differ (Q = 1.9, df = 4).
- **Reading**: no evidence that flooding got worse after removal. The data
  cannot rule out changes from about −20% to +60%.
- **Still to do**: visual check of the masks before any public claim.

## Upstream vs downstream (pre-stated physics test, 2026-11-20)
- Spec expectation: any reduction shows just upstream of the removed
  barrier, where it held water back.
- **Upstream** (flow-adjusted, noise-corrected multiplier):
  - La Bañeza 0.70 (0.27–1.81)
  - Ribadesella 0.62 (0.25–1.53)
  - Manlleu 1.26 (0.62–2.53)
  - Badajoz and Villagonzalo: no upstream reach traced
  - **Pooled 0.89 (0.55–1.43)**
- **Downstream** pooled 1.14 (0.82–1.59).
- **Reading**: the direction matches the physics at 2 of 3 sites, but no
  single result is certain. Results in `before_after_by_side.csv`.

## A: EMS validation (2026-11-20, evening)
- Script: `src/floodmap/ems_validate.py`. Compared on study-eligible land
  against 16 EMS DEL maps (EMSR794 Tajo/Henares March 2025; EMSR861
  Andalusia/Galicia/Portugal January–February 2026).
- **Results**:
  - vs EMS maps that are also from Sentinel-1 (9 maps): pooled
    precision 0.73, recall 0.72, IoU 0.57.
  - vs independent high-resolution SAR (ICEYE, PAZ, COSMO-SkyMed,
    TerraSAR-X, RADARSAT; 7 maps): precision 0.55, recall 0.90,
    IoU 0.52. These are often hours to a day apart.
- **SC-003 (IoU ≥ 0.6) is narrowly missed.** Our rule over-calls wet
  ground but rarely misses floods. The bias is shared before and after,
  so it mostly cancels in the comparison and mainly widens the intervals.
- Older EMS activations (before 2022) need a login on the
  rapidmapping API.

## E: local records and confounders (2026-11-20)
- **Badajoz**:
  - Separate works on the La Granadilla weir (same urban stretch of the
    Guadiana; adding a bottom outlet) started in June 2024, 24 months,
    €5.4m. **Confounds the after period.**
  - Storm Leonardo (February 2026): Guadiana above 2,400 m³/s at
    Badajoz, and isolated houses evacuated.
- **Ribadesella / Cangas de Onís**:
  - "Restauración del Bajo Sella" (removes obstacles and weirs, builds a
    levee towards Triongo) started in August 2025, 12 months, €4.1m.
    **Confounds the after period from August 2025.**
  - Arriondas is an "extreme risk" ARPSI, with flood-defence works in
    phases.
- **Manlleu**:
  - The removed "Resclosa Can Grau o Salami" (2021) is on the **Gurri**,
    a tributary, at its confluence with the Ter. The measured reach is
    dominated by Ter floods, so this site is a weak test of that weir.
    Flag it.
  - ACA awarded removal of the Can Buxó weir (2 m) on the Ter at Manlleu
    in November 2024. Its note says partial removal lowers water levels
    in all simulated floods, so an ACA hydraulic study exists. The note's
    PDF is blocked (403); request the study from ACA.
- **La Bañeza**:
  - Tuerto and Órbigo reached red level in February 2026.
  - The 2009–13 bank works are long before the 2022 removal, so they do
    not confound.
- **Insurance claims (CCS)**: the CCS publishes municipal flood-claim
  averages (Visor CCS) and the "Estadística de Riesgos Extraordinarios
  1971–2024" spreadsheet. Municipal annual series likely need a request.

## D: hydraulic model status
- ANUGA 3.2 is installed in `.venv-model` and passes a smoke test.
- The IGN 5 m DEM (WCS) is rounded to whole metres, too coarse for a
  1–2 m weir. MDT02 (2 m LiDAR) is needed from the CNIG download centre
  (browser): the pre-2022 coverage (weir present) and a post-removal
  coverage if one exists.
- Weir height is unknown (DRE-only record). Get it from CHD project
  documents, or run a sensitivity range (1, 1.5, 2 m).

## B: control-reach result, as pre-registered (2026-11-20, evening)
- Script: `src/floodmap/did_controls.py`; output: `did_results.csv`.
- **Primary sites with controls** (effect = site change ÷ control change,
  same flow, noise-corrected):
  - La Bañeza 1.26 (0.58–2.78)
  - Manlleu 1.65 (0.89–3.05). Weak site: the weir is on the Gurri
    tributary.
  - Badajoz 0.74 (0.26–2.16). Confounded by La Granadilla works from
    June 2024.
  - Villagonzalo 2.11 (0.87–5.07)
  - Ribadesella: no control reach.
- **Pooled**:
  - both sides 1.45 (0.98–2.16)
  - upstream 1.51 (0.90–2.55)
  - downstream 1.46 (0.97–2.18)
- **Verdict by the pre-set rule: "no detectable change".** But the
  estimate now leans towards more floodplain flooding at removal sites
  relative to controls. The control reaches flooded less after the
  removal year (control_change about 0.6–0.7) while the sites changed
  little.
- **Change from the uncontrolled analysis**: pooled 1.13, which was
  near neutral, moves up once controls are added.
- **Interpretation notes** (not rule changes):
  - The measured land excludes built-up areas, so this is floodplain
    fields, not streets.
  - Restoration projects often aim for more frequent floodplain
    flooding; whether that happened here is unverified.
  - Upstream does not show the reduction the physics expected.
- **Not measurable or not usable**: Aranjuez 3.50 (1.01–12.1) is low
  signal-to-noise and not primary, so it is reported only. Lleida and
  Cavia have too few events; Husillos and Ribadesella have no controls.

## F: GFM flood-frequency result, as pre-registered (Addendum 2, 2026-11-26)
- **Scripts:** `src/floodmap/gfm_zones.py`, then `gfm_fetch.py` (MODE=primary), then
  `gfm_model.py`.
- **Output:** `data/processed/gfm/effects_primary.csv`.
- **Primary observations:** acquisitions with GloFAS flow above Q95, 157–213 per site.
  GFM has data on about 40% of them; the other passes are no-data for that frame. On a
  covered pass, about 80% of the floodplain is valid, and 11–41% is under GFM's exclusion
  mask.
- **GFM flags flooding on very few of these passes.**
  - La Bañeza: 4–5 of 58 before, 0 of 23 after. Its controls show 2 before and 0 after.
  - Manlleu: its controls show no flooding before removal.
  - Ribadesella: 0 flooded passes after, outside Z3.
  - Result: Manlleu, La Bañeza and Ribadesella are **not estimable**.
- **Placebo (reported first):**
  - Only Badajoz gives placebo estimates: Z1 0.63, Z3 0.69, Z4 15.6 (2.5–97).
  - The spread (SD of log-effects 1.83) means changes smaller than about ×38 cannot be
    told apart from noise. This rests on only 3 estimates.
- **Real effects (vs controls, ±2 SE):**
  - Badajoz Z1 (backwater) 0.75 (0.28–2.03); Z3 (town edge) 0.52 (0.18–1.53);
    Z4 2.13 (0.68–6.74); Z2 not estimable.
  - Villagonzalo Z2 (1 km downstream) 21.2 (5.4–83), from 1 flooded pass before against
    26 after. Z4 2.51 (0.71–8.89); Z1 and Z3 not estimable.
  - Pooled: Z1 0.75 and Z3 0.52 (Badajoz only), no detectable change. Z4 2.30 (0.98–5.38),
    no detectable change. Z2 21.2 (Villagonzalo only), "worse" by the interval rule but
    inside the placebo noise.
- **Two confounds, found in this run and not corrected:**
  1. **GFM processing break.** The archive (GFM v3.1, "archive V02") ends in April 2024.
     Later passes are near-real-time: NRT v3.1, then v4.0 (2025), then v4.1.1 (2026).
     Nearly every after-period pass at every primary site comes from the near-real-time
     stream, and every before-period pass from the archive. So "after" coincides with a
     change of algorithm. Controls change too (Villagonzalo controls: 4 → 55 flooded
     passes; Badajoz: 13 → 72), and the odds model cannot be assumed to cancel this.
  2. **Bigger floods after.** Highest primary-pass flow before vs after: Badajoz 517 vs
     1,874 m³/s; Villagonzalo 281 vs 1,124 m³/s (Storm Leonardo, February 2026). The
     log(Q) term has to extrapolate beyond the before range.
- **Reading:** this approach, as registered, does not give a usable before/after answer.
  The one "worse" result is in a single zone, rests on one flooded pass before, lies
  inside the placebo noise, and coincides with both confounds.
- **Not yet run:** secondary sites (download still running), all-acquisitions analysis,
  parcel maps (SIGPAC), and the IoU check of our old rule against GFM.

## G: hydraulic model geometry (Addendum 3, 2026-11-28)
- **Centrelines rebuilt from OSM** (Amendment 3). The HydroRIVERS line missed the river at
  every site, and at La Bañeza it followed another channel about 1 km from the Tuerto. The
  La Bañeza GFM zones in Addendum 2 were drawn around that wrong channel, so its "not
  estimable" result carries no information.
- **New reaches:** 8 km up and 7.8 km down at every site except Ribadesella, which has
  6.0 km down to the estuary.
- **Channel width B:**
  - From OSM: Manlleu 72.9 m (the Ter, downstream of the confluence), Badajoz 89.5 m,
    Villagonzalo 132.4 m, Ribadesella 71.9 m.
  - La Bañeza: 15 m, measured by eye on PNOA at 250 m, 850 m and 2,050 m downstream
    (about 15, 10 and 20 m). Canopy hides the channel at 2 of the 5 sections checked.
    This value is weak. See `reports/N07_channel_width_pnoa.jpg`.
- **Flow sources:** GloFAS on Open-Meteo starts in July 1997, giving 29 complete water
  years. Gauge GEV fits on the Guadiana (9–10 years) give unusable Q10 and Q100 values.
  Q2 is usable.

## H: hydraulic with/without-weir result, first full run (Addendum 3, 2026-11-28)
- **Scripts:** `src/hydraulics/flows.py`, then `run.py`, then `summarise.py`.
- **Outputs:** `data/processed/hydraulics/summary_<site>.csv` and `results.csv`.
- **Solver bug found and fixed before this run.** The water surface was floored at the
  channel invert rather than at the section low point. At sections where the bed line lies
  above the ground, this pinned levels and gave Δh = P. Fixed to use the section low point,
  as HEC-RAS does. The synthetic checks still pass. The first run's output was discarded.
- **Run diagnostics** (mean critical-depth sections per profile, maximum unbalanced):

  | Site | Critical-depth sections | Unbalanced (max) |
  |---|---|---|
  | Badajoz | 0.1 | 1 |
  | Villagonzalo | 0.1 | 0 |
  | Ribadesella | 0.4 | 0 |
  | La Bañeza | 18 | 3 |
  | Manlleu | 24 | 5 |

- **Not usable, geometry failure (stated after the run):**
  - **La Bañeza:** the bed line is above a bank at 88 of 159 sections. At the weir it lies
    about 1 m above the ground beside the river, so the modelled crest is effectively
    P + 1 m (Δh at Q2 0.99 m for P = 0.5 m). The straight downstream bed fit is pulled
    by the Órbigo valley below the confluence.
  - **Manlleu:** bed above a bank at 24 sections, 24 critical-depth sections per profile.
    The modelled flow is the Gurri's, but the reach below the weir is the Ter. It was
    already flagged weak.
  - Neither number is reported as a result.
- **Check 1, weir step:** the elevation-model water-surface step across the weir is
  −0.85 m (Badajoz), −0.08 m (Villagonzalo) and −0.31 m (Ribadesella). These are noise
  level, with no positive step. The elevation data (TanDEM-X 2011–15) predates every
  removal. The modelled low-flow step is 0.3–0.5 m even for P = 0.5. So the check cannot
  confirm any height, and it gives no support to P ≥ 1 m. Badajoz is listed in DRE as a
  *vado* and Villagonzalo as a *badén* (fords).
- **Results, central settings (C 1.575, n 0.040 channel / 0.045 floodplain, Villemonte);
  range over C, n and submergence in brackets:**
  - **Badajoz** (the weir section is a town section). Δh in town:
    - Lowest Q2 (GloFAS, 57.6 m³/s; its cell carries only 0.18 of the river's mean flow):
      0.06 m for P = 0.5, 0.21 m (−0.04 to 0.36) for P = 1.0.
    - Gauge Q2 (263 m³/s, 1913–31): 0.07 m for P = 0.5, 0.12 m (0.00 to 0.26) for P = 1.0.
    - Negligible (< 0.05 m) at every P above about 1,300 m³/s.
    - The effect reaches 0.8–1.3 km upstream for P = 1.
  - **Villagonzalo** (no town sections in the reach). Δh at the weir:
    - Gauge Q2 (72 m³/s): 0.15 m for P = 0.5, 0.57 m (0.42 to 0.75) for P = 1.0.
    - Still 0.3 m for P = 1 at 1,000 m³/s, negligible only near 2,800 m³/s.
    - The effect reaches 1.2–2.9 km upstream.
  - **Ribadesella** (town sections only downstream, where steady 1D gives zero). At Q2
    (161 m³/s) Δh is negligible for P ≤ 1.5. For P = 1 it is negligible above about
    80 m³/s.
- **Reading:**
  - At the three usable sites the effect follows the guidance: it is largest at low flow
    and falls to nothing once the weir drowns.
  - For heights consistent with check 1 (about 0.5–1 m), removal lowered flood levels in
    Badajoz by up to about 0.1–0.2 m at Q2. The effect is negligible in large floods.
  - The low end of each range is the "no submergence reduction" case. Much of the spread
    comes from the submergence choice.
- Checks 2 and 3, flooded width and storage: see I below. (Each no-weir profile is saved under
  its own key in run_<site>.npz.)

## I: Addendum 3 checks 2–3, flooded width, storage (2026-11-28)
- **Scripts:** `src/hydraulics/width_storage.py`, `extent_checks.py`, `plot_extent_checks.py`
  (system `python3`, which has `ee`). Outputs: `data/processed/hydraulics/width_town.csv`,
  `storage.csv`, `check_extent_gfm.csv`, `check_extent_t100.csv`; maps in `reports/hydraulics/`.
- **Mapping a profile onto the ground** (as RAS Mapper does for 1D): 20 m grid, FABDEM resampled
  bilinear. Water level interpolated between sections by station along the river line, wet where
  above ground, kept only if connected to the river. The grid matches the model's section samples
  (median difference 0.0 m).
  - Bug found and fixed before any result: `resample()` on the FABDEM mosaic interpolated at
    Earth Engine's 1° default scale (ground 200 m too high, nothing wet). Native projection now set.
- **Check 2, GFM extent (validation, not tuned).** The pass with the most detected water among the
  Addendum 2 primary passes, re-read over the whole model domain. Both passes are after the 2023
  removals, so the no-weir model is the comparator, at the GloFAS flow of the pass date. Reference
  water is excluded from both maps.

  | Site | Pass | GloFAS flow | IoU | Hit rate | False-alarm ratio | GFM / model km² |
  |---|---|---|---|---|---|---|
  | Badajoz | 2026-02-15 06:26 | 1,126 m³/s | 0.18 | 0.33 | 0.71 | 2.6 / 3.0 |
  | Villagonzalo | 2026-02-14 18:26 | 680 m³/s | 0.20 | 0.25 | 0.53 | 2.5 / 1.3 |

  - **Fit is poor.** Benchmark, read in full: Horritt & Bates (2002, J. Hydrol. 268:87–99, eq. 11)
    use F = Num(Smod ∩ Sobs) / Num(Smod ∪ Sobs) × 100, the same measure as our IoU. They model a
    60 km Severn reach with HEC-RAS (1D, 19 surveyed sections), LISFLOOD-FP and TELEMAC-2D. Results
    were projected onto a LiDAR DEM (50 m, about 15 cm accuracy) and friction calibrated:
    - At optimum calibration all three models reach F of about 65% (1998, RADARSAT) and about 40%
      (2000, ERS-2; wind roughening left large areas of uncertain flood state) (Table 1).
    - Predictive runs (calibrated on another event or on travel time): HEC-RAS 38–65%, all models
      33–65% (Table 3).
    - They write that the re-projection onto the DEM "determines the quality of the inundation
      predictions", and that simple models do well where that DEM is "of high resolution and
      accuracy" (section 4).
    - Our 0.18–0.20 is below even their poor-image case. We use FABDEM, not LiDAR, an uncalibrated
      n, and no surveyed sections, which fits their reading. (Wing et al. 2017 not used: full text
      unreachable, 403 and empty mirror.) On the maps, at Villagonzalo the model stays in a narrow band along the channel, while
    GFM sees water across the floodplain. At Badajoz the model wets the vegetated multi-channel bed
    in the west, where GFM sees no flood, and misses floodplain water to the north-east.
  - **Diagnostic only (not used):** IoU over the flow sweep peaks at about 2,200 m³/s at both sites
    (0.21 and 0.37). Even the best flow fits poorly. So the poor fit is not only the flow source:
    the model gives too little extent at a given flow.
- **Check 3, T100 (overlap only, as registered).** Model at each source's Q100 where it lies inside
  the sweep. The Badajoz Q100s (GEV 1.7×10¹⁰ and 1.7×10¹¹ m³/s) and the Villagonzalo gauge Q100
  are not estimable. Ribadesella has no gauge GEV.

  | Site | Q100 | T100 area in domain | Model extent | T100 inside model | Model inside T100 |
  |---|---|---|---|---|---|
  | Villagonzalo | 1,099 (GloFAS) | 17.5 km² | 4.4 km² | 22% | 88% |
  | Ribadesella | 268 (GloFAS) | 4.9 km² | 2.4 km² | 48% | 99% |

  - The weir (P = 0.5 or 1.0) changes these by under 0.01 km².
  - The model sits inside the official zone but covers only a fifth (Villagonzalo) to a half
    (Ribadesella) of it. The GloFAS Q100 at Villagonzalo (1,099) is below the largest gauged daily
    flow (1,414), so the flow is probably low too.
- **Checks 2 and 3 agree:** the model floods too little. Likely causes, in no tested order:
  - flows too low (GloFAS underestimates on the Guadiana; research.md, H);
  - too much conveyance at a given stage (the rectangular channel cut of width B, n not calibrated);
  - 1D limits (no overbank storage cells or lateral spill paths);
  - GFM detecting rain ponding away from the river.
  - **Consequence for Δh:** if the real stage at a given flow is higher, the weir drowns sooner, so
    the Δh values in H are more likely too large than too small. They should be read as upper
    values, not best estimates. Not tested.
- **Flooded width at town sections** (Δ top width, with weir − without; central [range]):
  - **Badajoz** (7 upstream town sections, unweired width about 136–158 m):
    - Lowest Q2 (57.6 m³/s): 0.8 m [0.0–3.2] for P = 0.5, 3.0 m [0.0–6.3] for P = 1.0.
    - Gauge Q2 (263 m³/s): 0.9 m [0.0–2.5] and 2.0 m [0.0–7.3].
    - Larger only for P ≥ 1.5, which check 1 does not support (7–22 m).
  - **Villagonzalo and Ribadesella:** no town sections upstream of the weir, so nothing to report.
- **Storage (ΔV = Σ Δh·T·100 m; the exact ΣΔA agrees within about 5%).** Minutes of flow the
  weir pool held:
  - **Villagonzalo at Q10:**
    - GloFAS (568 m³/s): 1.8 min for P = 0.5, 3.1 min for P = 1.0, at most 18 min for P = 2.5
      (about 0.06–0.41 hm³).
    - Gauge (797 m³/s): 1.7, 2.9 and at most 14 min.
  - **Ribadesella at Q10** (GloFAS, 229 m³/s): 0.2–0.4 min for P ≤ 1.5. For P = 2.5, 9 min
    (18 at most).
  - **Badajoz:** Q10 is not estimable (unusable GEV). The bound over the whole sweep from the
    lowest Q2 upward is at most 3.5 min (P = 0.5) and 7.5 min (P = 1.0).
  - **Sweep-wide bounds elsewhere:** at most 5 min (P = 0.5) and 18 min (P = 1.0) at Villagonzalo,
    both near 77 m³/s, a small flow. At most 0.5–0.8 min at Ribadesella.
  - **Reading (downstream, per the registered rule):** these flood waves last days. A pool that
    holds minutes of flow cannot noticeably attenuate the peak, so lost storage gives no basis for
    a downstream increase at these sites. Released sediment is not modelled (caveat stands).
  - Small negative minimums (down to −0.3 min) come from Δh noise (H: −0.04 m at Badajoz).
    They are reported, not removed.
- **All registered Addendum 3 outputs now exist.** The remaining weakness is the model's absolute
  extent (checks 2–3), which bounds how far Δh can be trusted.

## J: LiDAR access and weir heights, first look (2026-11-28)
- **LiDAR (MDT02, 2 m):** not on the IGN WCS, which stops at 5 m and returns 16-bit whole metres
  (re-tested). The CNIG download centre refuses connections from this machine, so it needs a
  browser download. Model domains (lon/lat):
  - Badajoz −7.012..−6.837, 38.861..38.927
  - Villagonzalo −6.248..−6.131, 38.846..38.963
  - Ribadesella −5.147..−5.034, 43.394..43.481
- **Weir heights: none found in public documents.**
  - **Villagonzalo ("Badén de Valverde de Mérida").** Sources: MITECO feasibility report 991
    (CHGN), MITECO project page, environmental decision BOE-A-2010-18092. None gives a height. But:
    - The crossing had a vertical downstream face that the SAICA 403 water-quality station used
      for a steady intake, and a supply pipe was clamped to it.
    - The first design added a fish pass. The environmental decision suggested demolition
      instead.
    - The decision warns of "vaciado aguas arriba" (draining upstream).
    - So it held a pool with a real step, not a flat ford.
    - Tramo A starts at the crossing: ED50 UTM30 (223,505; 4,312,030).
    - Contract awarded 9 Feb 2023. Demolition window mid-September to December.
  - **Badajoz ("Vado"):** no project document found.
  - **Ribadesella (AS5511 "Omedina"):** the CHC Bajo Sella feasibility report (1019) mentions
    only "obstáculos en el cauce, sin una función específica". Omedina is not named.
  - **ENRR removals layer:** has a height column (ALTURA__M_), but our copy (March 2022) ends at
    2021. A newer edition is not found online.

## K: LiDAR (MDT02) in hand, first look (2026-11-28)
- **Tiles:** CNIG MDT02 exists only as the 2nd coverage (2015–2021), so all tiles predate the
  removals.
- **Access:** the CNIG site works over HTTP/1.1 (HTTP/2 stalls), and its file list can be queried
  (`archivosTotalesSerieVisor`). The download form has an anti-automation check, so files are
  downloaded by hand. File ids (detalleArchivo?sec=):
  - Badajoz: 0775-2 10410338, 0775-4 10410290, 0776-1 10410306, 0776-3 10410322
  - Villagonzalo: 0777-2 10410406, 0777-4 10410286, 0778-1 10410317, 0778-3 10410358
  - Ribadesella: 0031-1 11274894, 0031-3 11274896
- **Crop:** `src/hydraulics/mdt02_crop.py` writes `data/raw/mdt02/<site>_25830.tif` (2 m,
  EPSG:25830, domain + 500 m). Section-sample coverage:
  - Ribadesella 100%
  - Villagonzalo 72% (0778-1 missing)
  - Badajoz 16% (0775-4 missing, the town sheet)
- **Ribadesella profile** (lowest LiDAR value within 30 m of each section centre;
  `reports/hydraulics/lidar_profile_N10.png`):
  - Smooth where FABDEM had spikes of 2–3 m near the weir.
  - Weir step at the DRE point: 0.17 m over 0–100 m. Over 0–500 m it is 0.35 m, which is about the
    natural slope alone (0.71 m/km × 0.5 km), so the registered 0–500 m window is biased by slope.
  - A drop of about 1.1 m lies about 600 m downstream (+0.55 to +0.65 km). Either a natural riffle,
    or the DRE weir point is misplaced. To check on PNOA photos before any reading.
  - The pool upstream sits at 2.4–2.5 m over the last 550 m: a flat surface, possibly tidal.
  - Formal check 1 still needs the flight date, the flow on that date, and the CNIG vertical
    accuracy spec.
- **Badajoz profile** (all 4 tiles; `reports/hydraulics/lidar_profile_N05.png`):
  - The reach around the removed "Vado" is a flat pool on LiDAR, about 163.0–163.4 m, from about
    1 km upstream to 3.7 km downstream.
  - It ends in a sharp drop of about 2.4–2.7 m at +3.7 km (38.8926, −6.9612). Below the drop the
    water sits at about 160.5 m down to +7.5 km.
  - Weir step at the Vado itself: −0.69 m (0–100 m), −0.18 m (0–500 m). No step: at survey flow
    the Vado was drowned in that pool.
  - PNOA photo at the drop shows a gated structure on the south bank, with fresh works beside it,
    and a wide flat pool upstream. Its name is unconfirmed (the OSM query services were down).
  - La Granadilla (MITECO project page) is an "azud-vertedero", 425 m long, crest "cota 160,50",
    "junto al denominado Vado del Moro, a unos 2,5 km aguas abajo del Puente Real". Its crest
    matches the 160.5 m water level below the drop. So the reach below +3.7 km looks like the
    Granadilla pool, and the drop is a second, upstream structure. Not confirmed: the two height
    datums may differ, and Granadilla's coordinates are not on the page.
  - **Consequence:** the registered bed rule draws one straight line over the 8 km downstream,
    through this drop. It does not represent a downstream structure that holds the Vado's
    tailwater up by about 2.5 m at low flow. The Badajoz Δh in H assume a free tailwater, so they
    are likely overstated at low and moderate flows. Not yet quantified.
- **Villagonzalo 0778-1:** not downloaded (not on disk). Coverage stays at 72% until it is.
- **Villagonzalo profile** (all 4 tiles; `reports/hydraulics/lidar_profile_N06.png`):
  - Clear step at the badén: flat pool at about 216.0 m over the last 1 km upstream, then
    213.6–213.7 m below. That is a drop of about 2.3 m.
  - A spike to 219.3 m at −150 m is probably the structure itself or its abutment.
  - Registered windows: 1.57 m (0–100 m) and 2.80 m (0–500 m).
  - So the badén was far taller than the "0.5–1 m most plausible" reading assumed: about 2–2.5 m.
    This fits the vertical downstream face in the MITECO report.
  - Caveat for all three profiles: flat runs ending in steps (e.g. Villagonzalo +0.3 to +4.3 km)
    may be hydro-flattening of water in MDT02, not real pools. To read in the CNIG spec. The
    weir steps at Villagonzalo (crest spike) and Badajoz +3.7 km (gate structure on PNOA) have
    independent support.

## L: before/after LiDAR, Spain-wide (decided 2026-11-28, user: all of Spain)
- **Idea:** every removal between the 2nd LiDAR coverage (2015–21) and the 3rd (PNOA-2023
  campaign and later) has an aerial before/after pair. Our inventory lists about 325 Spanish
  removals in 2021–24.
- **3rd coverage at the weirs:**
  - Badajoz and Villagonzalo: MDT50CM COB3 (listed 2023) and LAZ point clouds (listed 2024).
  - Ribadesella: none yet.
- **The listed "Fecha" is not the flight date.** `src/lidar/laz_dates.py` reads point GPS times.
  The header flag is wrong in these Global Mapper files, so the time type is judged by value.
  - Badajoz PNOA_2023_EXT_679-4308: **flown 2023-07-23** (the site says "2024").
  - The Vado's removal month is unknown, so before/after status is not yet known.
- **Method literature: open copies not reachable from here.**
  - Wheaton et al. 2010 (esp.1886) and Anderson 2019 (esp.4551): paywalled, no OA copy per
    Unpaywall.
  - Bloede 2024 (esp.5850) is OA, but the Wiley, MDSOAR and NOAA copies refuse scripted downloads.
  - James et al. 2017 (esp.4125, SfM precision maps) was downloaded but is the wrong paper.
  - The user is fetching papers by hand. Nothing is written into the method until they are read.
  - **2026-11-29: Wheaton 2008 PhD thesis received** (Southampton, "Uncertainty in Morphological
    Sediment Budgeting of Rivers", 432 pp.; the user's copy is not in the repo). Read in full:
    §3.3.1.2–3.3.2 and chapter 4.
    - Key points:
      - Three steps: error in each DEM → propagate √(σ1²+σ2²) (Eq. 4.10) → t = |Δz|/σ_DoD
        (Eq. 4.11), with 1.96 = 95 %.
      - A uniform error with a confidence threshold ("pathway 6") gives the same result as a plain
        minLoD ("pathway 2"), the standard practice.
      - Bootstrap: terrain-model error grows with slope (Table 4.4).
      - Spatial coherence: 5×5 window, x_min 15, x_max 25, Bayes update.
      - The preferred fuzzy system needs calibration for other survey types (§4.7.4).
      - LiDAR does not penetrate water (fn 72).
      - Grid no coarser than the point spacing (§4.7.3).
      - Unbiased errors are assumed, so systematic error must be removed first (fn 30).
    - No method for water-surface extraction. Written into Addendum 5.
    - Equations did not survive text extraction. Their forms are taken from the surrounding text,
      and the equation numbers are cited.
  - **2026-11-29: Song & Jung 2023, arXiv 2301.06567v1** (Purdue, preprint submitted to Elsevier,
    not peer reviewed; downloaded from arXiv). Read in full.
    - Method: point-dropout binomial test (0.5 m grid, 9×9 window, Binomial(n, p/2), z = 2), then
      flat-water region merging (10th percentile, ±0.1 m, ≥ 500 m², two passes). No intensity used.
    - Tested on about 2,500 km² of USGS 3DEP data, 2–10 pts/m², validated for extent (overall
      accuracy, IoU vs NHDPlus HR).
    - **Water elevation is not validated.** Adopted for the wet mask only.
  - Höfle et al. 2009 (ESPL 34:1635): no open copy found. It is an extent method too (intensity +
    geometry, region growing). Only the 2008 EGU abstract is free.
  - Still needed: a published, validated LiDAR water-level method. Fallback: check against a gauge
    reading at the flight hour.
- **Villagonzalo PNOA_2023_EXT_743-4310: flown 2023-08-04.** This file stores full GPS seconds
  (no −1e9 offset), unlike the Badajoz tile. `laz_dates.py` now handles both.
  - Lowest point within 30 m of each section centre: upstream −450..−50 m 215.1–215.2;
    downstream +50..+150 m 214.2, +250..+450 m 213.6–213.7.
  - MDT02 (2015–21) at the same places: 216.0 upstream, 213.6–213.7 downstream.
  - The downstream level matches across surveys, so the datums agree. The pool is about 0.8 m
    lower in Aug 2023, and the step about 1.0 m against about 2.3 m.
  - Reading pending: works may have started before the planned Sept–Dec demolition window
    (contract awarded Feb 2023), or this is a flow difference. To check on the PNOA ortho from
    the same flight. Not used yet.
- **PNOA LiDAR specifications, read in full:**
  - **2nd coverage** (CNIG spec "Vuelo LiDAR", version 150129):
    - "vertical nadiral será inferior a 20cm RMSEz (1 sigma)"; "error máximo ≤ 0,40 m en el 95%
      de los casos"; "ningún punto con un error superior a 0,60 m".
    - Up to 3×RMSE "en zonas de vegetación cerrada y pendientes acentuadas", about 2×RMSE at
      swath edges.
    - Minimum density does not apply "en masas de aguas".
  - **3rd coverage** (LID3-SPC-LID-0036 Ed. 1.1): point-cloud RMSEz ≤ 0.10 m; ≤ 0.20 m in 95%;
    up to 3×RMSE in difficult areas.
  - **Processing note** ("Procesado y distribución de nubes de puntos PNOA-LiDAR"):
    - Terrain models are built from class 2 (ground) only.
    - Masks are "editando las masas de agua en los embalses".
    - So river water levels in MDT02 are interpolated from bank ground points, and reservoirs are
      flattened. That explains the stair-step profiles.
  - **Consequences:**
    - (a) Amendment 4's 0.5 m implausibility margin is about 2.5× the 2nd-coverage RMSEz
      (0.20 m), not "about 4×" as drafted.
    - (b) Combined error for a 2nd-vs-3rd coverage difference is √(0.20² + 0.10²) = 0.22 m (1σ),
      or 0.44 m at 95% (t = 1.96, the minimum-level-of-detection logic in the GCD documentation,
      after Lane et al. 2003; Wheaton thesis and paper still to read).
    - (c) Water-level comparisons should use the point clouds (water-edge points), not MDT02.
- **Availability screen, complete 2026-11-30** (`src/lidar/screen_pairs.py`, all 537 removals
  2016–24).
  - Two runs overlapped. Their duplicate rows were identical; the file is deduplicated. The one
    network error (San Lorenzo Azud No. 1.4) was re-run.
  - All 537 have a before cloud.
    - 497 from the 2nd coverage.
    - 40 from the 1st coverage only (2016–21 removals whose 2nd-coverage flight came after
      removal).
  - After (3rd coverage), all 537: 440 clear (campaign year > removal year), 77 same year only,
    20 none (all but one are 2024 removals).
  - **Usable pairs: 400** with a 2nd-coverage before and a clear after.
    - Plus 40 with a 1st-coverage before (lower density and accuracy).
    - Plus 77 same-year cases that need the flight date and removal month.
  - After campaigns are mostly PNOA_2024 (341 weirs), PNOA_2025 (110) and PNOA_2023 (71).
  - Caveats before these numbers are used:
    - They are file-name campaign years at the weir's point, not flight dates. The plan's check of
      campaign year vs flight year on a sample is still to do.
    - A point query does not prove the tile covers the whole reach up to 500 m upstream.
- **Bulk download:**
  - CNIG's old "descarga automática" manual (desarrolloweb.ign.es) returns 404 since the
    site's 2025 rebuild.
  - Basket mechanics not pursued (likely behind the same anti-automation check).
  - Options:
    - (a) ask CNIG for bulk access;
    - (b) regional LiDAR servers with open download (e.g. Basque Country, Navarra, Catalonia),
      for the removals in those regions;
    - (c) a fixed random sample small enough to download by hand.

## M: LiDAR download routes and storage (2026-11-30)
- **CNIG bulk:** the 3rd-coverage page (centrodedescargas.cnig.es/CentroDescargas/lidar-tercera-cobertura)
  filters by coordinates and has "Añadir todos" into a basket. No basket limit is stated on the
  page; FAQ and registration pages timed out. Scripted downloads from this machine are still
  refused (research J), so the user downloads in the browser. Tiles are 1 × 1 km.
- **Storage:** about 2,600 files for the pairs (lida2 1,458 + lida3 1,144 at the weir points),
  roughly 300 GB at 25–250 MB per tile. Disk free: 17 GB (2026-11-30). So crop on arrival.
- **Measured in the two tiles on disk** (counts and classes only, no heights):
  - Villagonzalo PNOA_2023 743-4310: 26 MB, 6.1 M points, 6.1 pts/m², point format 6.
    Classes %: 1 5.6, 2 52.7, 3 19.1, 4 5.9, 5 7.6, 6 0.4, 12 8.3, 17 0.3.
  - Badajoz PNOA_2023 679-4308: 63 MB, 8.7 M points, 8.7 pts/m², point format 8.
    Classes %: 1 4.9, 2 41.3, 3 15.7, 4 4.9, 5 16.9, 12 14.5, 17 1.7.
- **Navarra** (https://filescartografia.navarra.es/5_LIDAR/, open HTTP directory listings):
  - Folders: 2011 NAV_CENTRO, 2012 NAV_NORTE/SUR (2 × 2 km, ALS60, ~1 pt/m²),
    2017 NAV (1 × 1 km, SPL100 single-photon, ~10 pts/m²), 2020 C_Pamplona, 2024 NAV.
  - Names: `las_cam_{x}_{y}_2017_NAV_EPSG25830.laz`, `las_cam_{x}-{y}_2024_NAV_EPSG25830.laz`
    (x, y = km of the upper-left corner, EPSG:25830).
  - Readme: heights are **ellipsoidal**; 2017 shows "penetration into water bodies up to a maximum
    depth of 3m" (flown autumn 2017, low water). Overlap points in classes 21+.
  - 62 removals (2016–24) have both a 2017 and a 2024 tile at the weir point (HEAD checks).
- **Gipuzkoa** (b5m.gipuzkoa.eus/lidar, geo.euskadi.eus/lidar/DatosDescarga): open HTTP; aerial
  altimetry 2005, 2008, 2010, 2012, 2017 only; 2019–2025 folders are mobile mapping. `_RedNAP08`
  files are orthometric, others ellipsoidal. No accuracy figure found. CC BY (geoEuskadi).

## N: Villagonzalo settled — flown mid-demolition, excluded (2026-12-03)
- **Question:** was the 3rd-coverage flight (PNOA_2023_EXT_743-4310, 2023-08-04) before or after
  the removal? (Pending since L.)
- **Evidence:** IGN WMS `pnoa-historico`. Layer `OrtoExpeditaLIDAR2023` is the ortho taken *during*
  the LiDAR flight ("obtenidas de forma simultánea al vuelo LiDAR", GSD 25 cm).
  Figure: `reports/lidar/villagonzalo_ortho_2022_vs_2023flight.jpg`.
  - PNOA 2022: crossing intact, water spilling over the central section.
  - 2023-08-04 flight ortho: the west part of the crossing is cut and the river runs through the
    gap; the central spillway and the east deck still stand; rubble or rip-rap at the east end;
    cleared banks, a stockpile and new tracks on the west side.
  - `PNOA2023`, `PNOA2024` and `OrtoExpeditaLIDAR2024` are blank here (no coverage).
- **Reading:** works started before the planned mid-September window; at flight time the badén
  was partly demolished. The pool 0.8 m lower than in MDT02 (L) fits the breach.
- **Decision under the frozen rule (Addendum 5, Sites):** the flight is not after the removal,
  so it is not an "after" survey. No later LiDAR exists here (screen: 3rd coverage 2023 only).
  **Villagonzalo is excluded** from Addendum 5, reason "flown mid-demolition". It is not used as
  a before survey either (the rule takes before surveys from the 1st/2nd coverage only).
- Amendment 1's "Villagonzalo end to end first" therefore falls; the first end-to-end site is a
  pair screened `clear` (user's choice, 2026-12-03).

## O: own flood maps — TU Wien Bayes method in Earth Engine, pilot (2026-12-03)
- **Why:** GFM's before/after record mixes algorithm versions (archive v3.1 before April 2024,
  near-real-time v3.1 → v4.0 → v4.1.1 after; research.md F). Making every map ourselves with one
  fixed method removes that break.
- **Method:** Bauer-Marschallinger et al. 2022, Remote Sens. 14:3673 (TU Wien member of GFM), read in
  full from the TU Wien repository copy (MDPI refuses scripted downloads). Code:
  `src/floodmap/tuw_bayes.py` (paper section and equation cited per line), pilot
  `src/floodmap/tuw_pilot.py`. Differences forced by Earth Engine are listed in the module docstring
  (GEE S1_GRD preprocessing, ellipsoid incidence angle, MERIT Hydro HAND).
- **Engineering:** Earth Engine live requests time out on a 14 × 14 km area; the project has no
  asset storage, so parameters cannot be stored. Run as 100 × 100 px tiles, 8 in parallel:
  49 tiles in about 2 minutes. `mosaic()` drops the native 10 m grid and must be given it back.
- **Pilot:** Villagonzalo, Storm Leonardo, S1A pass 2026-02-14 18:27 UTC (orbit 147), harmonic fit
  2015–2020 (332 images), compared with GFM `tuw_flood_extent` (v4.1.0 NRT) and the ensemble.
  - **As printed** (Eq. 19 masks values more than 3 s_l from normal on *both* sides):
    IoU 0.29 vs GFM-TUW. 9,236 of GFM-TUW's 13,542 flood pixels come out unclassified; 93 % of
    them have P(flood) > 0.5; median drop 9.4 dB against 3 s_l ≈ 5 dB. The low-side outlier
    rule removes strong floods. Figure `reports/floodmap/tuw_pilot_N06_20260214_low1.png`.
  - **Diagnostic, Eq. 19 on the high side only:** IoU 0.65 vs GFM-TUW, 0.54 vs the ensemble
    (GFM-TUW vs ensemble: 0.72). Figure `..._low0.png`. Remaining differences: our HAND mask is
    blocky (MERIT 90 m); GFM's masks follow terrain at 20 m.
  - **Resolved from the authors' code (2026-12-03):** TU Wien's open implementation,
    `dask-flood-mapper` 0.1.5 (PyPI; Schobben, Beham, Harrison, TU Wien; "We replicate in this package
    the work of Bauer-Marschallinger et al. (2022)"), `processing.mask_outliers`: a pixel is kept if
    it lies within μ_l ± 3 s_l **or** below μ_w + 3 s_w; masked only if it fits neither. The
    printed Eq. 19 omits the water part. Adopted exactly; with it, IoU 0.65 vs GFM-TUW, 0.54 vs the
    ensemble (`reports/floodmap/tuw_pilot_N06_20260214_final.png`).
  - Same code confirms μ_w = −0.394181 θ − 4.142015, s_w = 2.754041, the 27–48° angle mask, the
    μ_w + 0.5 s_w conflict mask and the 0.2 uncertainty mask.
  - Two points where that code differs from the paper and we keep the paper: (1) speckle filter is a
    5 × 5 rolling median in the code, 3 × 3 majority in the paper (§2.6.1); (2) its
    `calc_prior_probability` uses s_w as the land SD and the land STD in the water normaliser, which
    contradicts Eq. 2 and 9 and looks like a slip. It has no HAND mask.
  - The code reads TU Wien's own precomputed parameters (EODC STAC: SENTINEL1_SIG0_20M,
    SENTINEL1_HPAR, SENTINEL1_MPLIA). An alternative input to Earth Engine if ever needed.

## P: Addendum 6 pipeline, implementation decisions (2026-12-03, before any outcome)
Fixed while building `src/a6/` and before any before/after number was computed. None changes a
frozen rule; each fills a gap the plan leaves open.
- **Pooling** filled from Viechtbauer (2010), read in full; `src/stats/meta.py` reproduces all 16
  printed BCG numbers (`src/stats/test_meta.py`). R is not installed, hence Python.
- **Removal date:** ENRR gives the year only, so passes in the demolition year are dropped
  (neither before nor after).
- **Two controls:** flood pass if any valid control has ≥ 0.5 % flooded; control share in D = mean
  of the controls valid on that pass.
- **Event pass:** chained ≤ 7 days, keep the highest control share; if the impact zone is invalid on
  that pass, the event is missing for that zone (not replaced by another pass).
- **Checks:** Ljung–Box lags 1..min(5, n − 1); additivity "clearly depends" = OLS slope p < 0.05.
- **Controls:** only straight-line 10–40 km candidates searched (same-river 40–60 km along the
  network not implemented; can only reduce candidates). Up to 40 candidates per site that pass the
  removal rule are measured, in catchment-gap order.
- **Site catchment** = MERIT upstream area, max within 100 m of the snapped point (OSM centrelines
  have no catchment attribute; HydroRIVERS lacks small streams).
- **River-name check** (reported, not a rule): `name_match` = register river name found in the
  snapped OSM way name. Pilot: Presa de Yecla de Yeltes (register "Yeltes") snaps to Río Huebra,
  the only way within 50 m.
- **Compute:** Earth Engine live requests run out of memory with the harmonic fit plus many passes,
  and take ~5 s per pass (~30 min per site). Each site therefore runs as one batch task exporting a
  small CSV (zone × pass counts) to the account's Google Drive folder `a6_passes`; the script
  downloads it. Pixel counts are unweighted (pixel centres in the zone).

## Q: Spain-wide gauge screen for a direct water-level test (2026-12-08, exploratory)
- **Question:** is there any removed weir with a ROEA gauge inside its backwater (upstream, within roughly h/S)?
  Script `src/gauges/stage_screen.py`, plus inline checks; outputs `data/processed/stage_screen*.csv`.
- **Removals:** ENRR + DRE, de-duplicated (536 with year 1960–2021). Gauges: ROEA 6 basins (1,114), daily stage
  and flow to 2022-09.
- **Screen:** 182 removals have a gauge within 5 km in a straight line; 58 have ≥ 2 years of stage on each side.
  - Side by MERIT channel elevation and HydroRIVERS position: 42 gauges downstream, 11 upstream but outside h/S,
    5 too close for the DEM. Of those 5, by network position 3 are downstream (Segovia, Salamanca, Monroy) and 2 are
    upstream.
  - **Only two configurations in Spain qualify:**
    1. Esla, Azud de Vegamediana (2.0 m, removed 2010), gauge 2103 Cistierna about 0.1–0.5 km upstream.
    2. Bernesga, gauge 2098 Villamanín, about 1.2–1.6 km upstream of a 15 m hydroelectric dam (1922, removed 2011)
       and about 0.1–0.5 km upstream of a weir of unknown height (2012).
- **ROEA flows are rating-curve flows from stage.** So stage at fixed flow (flat at Cistierna; slow rise at
  Villamanín, no drop after 2011) only shows re-ratings. Test used instead: the ratio of the gauge's flow to an
  independent neighbour gauge. With the rating kept, a removed backwater would lower the ratio.
  - Cistierna vs Riaño reservoir outlet (2102, 15 km upstream, area ratio 0.81): mid-flow ratio 1.20 → 1.17
    (−2 %), high 1.06 → 1.08 (+1 %), low 1.52 → 1.71 (+13 %; year-to-year range 0.83–3.96).
  - Villamanín vs León (2115, 44 km downstream): mid +2 %, high +4 %, low −54 % (year-to-year range 0.13–2.0;
    irrigation).
  - Cistierna vs Villomar (45 km): too noisy to read.
- **Reading:** at medium and high flows, neither gauge shows a change after removal (within a few %); low flows
  are too noisy. This is consistent with the hydraulics (effect gone at high flow) but weak:
  - only 2 sites;
  - a gauge with its own control section may be hydraulically isolated from a weir downstream;
  - re-ratings are unknown.
  Supporting evidence only, not a measurement of the effect.
