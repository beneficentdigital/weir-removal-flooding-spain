# Analysis plan: control-reach comparison (written before running it)

**Fixed on:** 2026-11-20, before any control-reach data was computed.
**Commit:** this file's first commit is the timestamp.

## Question
At the same river flow, did flooded floodplain area near removed barriers change after
removal more than at comparable reaches with no removal?

## Sites
- **Primary**: the 5 radar-measurable sites (signal-to-noise ≥ 3): Badajoz,
  La Bañeza, Manlleu, Ribadesella / Cangas de Onís, Villagonzalo.
- **Secondary** (reported but not used for conclusions): the other 6.

## Control reaches (chosen by rule, before looking at results)
For each site, up to 2 control reaches, each a 10 km stretch of river buffered 1 km
either side. Each must:
- lie 10–60 km from the site along the river network, or on another river
  within 40 km;
- have no known removal (DRE or ENRR, any year) within 10 km;
- have an upstream catchment 0.5–2× the site's;
- have eligible floodplain (HAND < 10 m, slope < 5°, not built-up, not
  permanent water) within 0.5–2× the site's.

Where more than 2 qualify, take the 2 closest in catchment area.

## Measurement
- Same Sentinel-1 scenes and reference stacks as at the site, for every
  site event.
- Same rule: VV < −15 dB and a drop of more than 3 dB.
- Same dry-land false-alarm correction, computed for the control
  reach's own surroundings.

## Model
For site + controls pooled per site:

    log(excess% + 0.1) ~ log(Q) + after + site_reach + after × site_reach

- Q = the site's GloFAS peak flow (one flow per event, shared by site and
  controls).
- The **effect** is the `after × site_reach` coefficient: the change at
  the removal site beyond the change at the controls.
- It is reported as a multiplier with a 95% interval (±2 SE).
- Primary sites are pooled by inverse-variance weighting.

## Decision rules
- "Flooding worse after removal": pooled interval entirely above 1.
- "Flooding reduced after removal": pooled interval entirely below 1.
- Otherwise: "no detectable change". Report the interval in words (for
  example, "between 20% less and 30% more").
- Upstream and downstream are reported separately as well as combined.
  The physics expectation is a reduction upstream.

## Validation, reported alongside
- Radar masks compared with Copernicus EMS delineation maps where an
  activation overlaps a site (IoU, precision, recall).
- Visual check of the largest before and after event per primary site.

No change to these rules after seeing results without a dated note here
saying what changed and why.

---

## Addendum 1: town flooding (written 2026-11-20, before any town data was looked at)

### Question
Did the towns next to removed barriers suffer more or less flood damage or flooding after
removal than comparable towns without a removal, for floods of similar size?

### Outcome 1: insured flood claims (primary town outcome)
- **Source**: Consorcio de Compensación de Seguros (CCS), flood claims (number and amount
  paid) per municipality per year, 2005 to the latest year available.
- **Treated towns**: municipalities containing or within 5 km along the river of a primary
  site (La Bañeza, Manlleu, Badajoz, Villagonzalo, Ribadesella / Cangas de Onís / Parres),
  plus secondary sites, reported separately.
- **Control towns**: for each treated town, up to 5 municipalities in the same province
  that meet all of these:
  - on a river with a catchment 0.5–2× the treated town's river;
  - with a T100 population-risk zone;
  - with no removal (DRE / ENRR) within 10 km;
  - with population 0.5–2× the treated town's.
  Where more qualify, take the 5 closest in population.
- **Model**: count of claims per year ~ after × treated, with town and year fixed effects
  (Poisson, clustered by town). Effect = exp(after × treated).
- **Removal year** excluded.
- **Decision rule**: as in the main plan (95% interval fully above or below 1).

### Outcome 2: radar signal of flooding in built-up land (exploratory)
- **Method**: built-up pixels (WorldCover 50) with HAND < 10 m where VV rises > 3 dB versus
  the same-orbit reference (double-bounce).
- **Validation first**: test against EMS EMSR773 (Valencia DANA 2024) urban delineations.
- **Use**: only if precision and recall are ≥ 0.5 there. Otherwise reported as not usable.
- Exploratory either way; no conclusions rest on it alone.

### Outcome 3: documented flood incidents (descriptive)
- **Sources**:
  - basin authority flood reports ("partes de avenida")
  - civil-protection / 112 incidents
  - municipal reports and local press
- **Use**: counted per town and year before and after removal; descriptive only.

### Visual check of floodplain masks
For each primary site, the largest-flow before event and the largest-flow after event are
shown with the radar image, the reference and the mask. Labels: correct / over-called /
missed. Only the user labels; the analysis does not change after seeing them, unless masks
are judged mostly wrong, in which case the floodplain results are withdrawn.

---

## Addendum 2: flood frequency per field from GFM (written 2026-11-21, in force from 2026-11-26)

**Status:** approved by the user on 2026-11-26 ("continue ... with our new method approaches")
and committed before any GFM before/after number was computed. Only GFM archive coverage
(acquisition counts per year) had been looked at. Results from the main plan and
Addendum 1 stay reported as they are. The freeze note at the end of this addendum fixes the
details the draft left open.

### Why the change (dated note, as required above)
- **Our own flood rule over-calls.** It counts wet ground as flood (EMS check: precision
  0.55–0.73). It also merges two passes on the same day that are 12 hours apart.
- **One image per flood is fragile.** The image is often taken days after the peak,
  and the timing differs between before and after (loss of S1B).
- **The method was not grounded in published practice.** The new design follows
  published methods:
  - Copernicus GFM for the flood maps;
  - observed flood recurrence per pixel and per land-cover class (Utcubamba, *Remote
    Sens.* 2026, 18, 3756; Majuli, *GIS Odyssey* 2026, 6(1));
  - functional zones and a before/after scorecard (Jarrett & Hölbling, GI_Forum 2023).

### Data
- **Flood maps:** Copernicus GFM `ensemble_flood_extent`, 20 m. This is the majority
  vote of the DLR, LIST and TU Wien algorithms, from the public EODC STAC, every
  Sentinel-1 IW acquisition from 2015 to the latest available. Each acquisition (pass) is
  one observation and is never merged with another pass.
- **Valid pixel:** flood value 0 or 1, not in `exclusion_mask`, not in
  `reference_water_mask`. The excluded share of each zone is reported (often riverside
  woodland).
- **Flow on each acquisition day:** the gauge where available, otherwise GloFAS (as now).
- **Parcels:** SIGPAC *recintos* (official farm parcels) with their land-use code. The
  land-use code from before the removal is used throughout, so a change of use can't
  pose as a change in flooding.

### Zones (Jarrett-style, fixed per site before any counting)
- **Z1 backwater:** from the weir upstream for L = weir height ÷ bed slope (at least 1 km).
  This is where physics expects lower water after removal.
- **Z2 downstream:** the first 1 km below the weir.
- **Z3 town edge:** parcels within 500 m of the town's built-up edge.
- **Z4 rest:** the rest of the existing 5 km stretch.
- **Controls:** the control reaches already fixed in the main plan.
- **Missing heights:** where weir height is unknown, use 1.5 m and report 1 m and 2 m
  as sensitivity runs.

### Outcome
- For each zone (and each parcel, for the maps), on each acquisition, the share of valid
  floodplain pixels flooded.
- **Primary observations:** acquisitions with flow above that site's Q95 (daily flow,
  2015–present).
- **Secondary:** all acquisitions, with flow as a covariate.
- **Removal year** excluded.

### Model
- Binomial GLM on flooded / valid pixels per acquisition × zone:

      flooded ~ log(Q) + month + orbit + after + site_zone + after × site_zone

  The model is fitted with controls, and standard errors are clustered by acquisition date.
- **Effect:** exp(after × site_zone). It is the change in the odds that a floodplain
  pixel is under water at the same flow, beyond the change at the controls.
- **Reporting:** per zone, and pooled over primary sites by inverse-variance weighting.

### Checks fixed in advance
- **Placebo:** the same model with a fake removal date 2 years before the real one,
  using only real before-removal data. The spread of placebo effects gives the smallest
  change we can detect. It is reported before the real effect.
- **Our rule against GFM:** agreement on matched passes (IoU), reported as a
  validation result.
- **Optical images** (Sentinel-2, Planet if granted) are used only for illustration and
  spot checks, never as the outcome.

### Decision rules
As in the main plan: "worse" or "reduced" only if the pooled 95% interval is entirely
above or below 1; otherwise "no detectable change", with the interval stated in words.
Z1 is expected to go down. Z3 (town edge) is the zone mayors care about most and is
reported first.

### Outputs
- **Per-site maps:** how often each parcel flooded before and after at flood flows.
- **Per-zone scorecard:** better / same / worse, with intervals.

### Freeze note (2026-11-26, before any GFM outcome was computed)
These fix details the draft left open. They were decided from data availability only.
- **Flow source:** GloFAS daily flow at the site for every acquisition (as in the main plan).
  Gauge records end in 2022 at most sites, so "gauge where available" would switch the
  flow source at the removal date.
- **Q95:** the GloFAS daily flow exceeded on 5% of days, 2015-01-01 to the latest day.
  An acquisition counts as primary if the flow on its day is above Q95.
- **Acquisition:** all GFM items with the same sensing time (within 2 minutes) are
  mosaicked into one observation. **Orbit:** GFM STAC items carry no relative orbit, so
  orbit is the pass time of day (UTC, to the nearest 10 minutes). It stands in for
  relative orbit, because a given track passes at the same time each visit.
- **Floodplain pixel:** the main plan's eligible land (HAND < 10 m, slope < 5°, JRC
  occurrence < 80%, not WorldCover built-up), 20 m grid in EPSG:25830. It is valid on an
  acquisition when GFM flood is 0 or 1 and the pixel is outside the exclusion and
  reference-water masks.
- **Coverage:** a zone × acquisition is used only if at least 20% of its floodplain pixels
  are valid on that pass.
- **Study area:** the existing 5 km reach polygons (union), as in the main plan. Zones are
  cut by each pixel's position along the main-stem river centreline (HydroRIVERS, nearest
  point).
  - Z1 is the stretch from the weir to L upstream, where L = height ÷ bed slope, at least
    1 km, capped at the reach.
  - Z2 is the first 1 km downstream.
  - **Bed slope:** MERIT Hydro elevation drop over the 5 km upstream centreline (or as
    much as exists).
  - **Overlap order:** Z3 first, then Z1, then Z2, with Z4 the rest.
  - **Z3 built-up edge:** WorldCover 2020 built-up (class 50), keeping patches of 1 ha
    or more, so the built-up layer is from before any removal.
- **Weir height:** the ENRR height where known (Manlleu 2.5 m, Cavia 0.9 m), otherwise
  1.5 m (sensitivity runs at 1 m and 2 m).
- **Parcels:** the model uses pixels. SIGPAC parcels are used only for the per-parcel maps,
  when they are loaded.
- **Model fitting:** fitted per site, on the site's zones plus its controls (one zone,
  "control", the baseline). Primary sites without a control reach (Ribadesella) are
  reported as site-only before/after, not as an effect.
- **Placebo:** a fake removal on 1 January of (removal year − 2), using only data before
  the removal year. Placebo after is the two years before removal. No placebo year is
  excluded, because the fake date is exact.
- **Secondary (all acquisitions)** is run after the primary. It is about 20 times the
  download.

### Amendment (2026-11-26, after building zones, before any GFM outcome was computed)
- **Overlap order changed to Z1, then Z2, then Z3, with Z4 the rest.**
- **Why:** the weirs at La Bañeza and other sites sit inside the town. With Z3 first, the
  500 m town-edge band swallowed almost all of Z1 and Z2 (La Bañeza: Z1 0.6 ha, Z2 0 ha).
  That would remove the one zone with a physics prediction.
- **Z3 now means** town-edge land outside the immediate weir zones. The share of Z1 and Z2
  that also lies within 500 m of the town is reported alongside.
- This was decided from zone areas only; no flood outcome had been read.


### Amendment 2 (2026-11-26, after the first model run)
- **Rule added: an effect is reported only if the zone and the controls both show at
  least one flooded GFM pixel before and after.** Otherwise the odds ratio has no finite
  estimate, so this is a mathematical condition, not a choice. Zones that fail it are left
  out of the fit and reported as "not estimable", with the number of flooded passes in
  each period.
- **Why:** GFM detects flooding on very few passes above Q95 at most sites. Without the
  rule the model returned multipliers of about 10¹³.
- **No other rule was changed.** The confounds found in the same run are reported, not
  corrected (see research.md, section F): the GFM processing-version break in April 2024,
  and after-period flows above any before-period flow.

---

## Addendum 3: hydraulic model with and without each weir (written 2026-11-26, before any model run)

### Question
At a given flood flow, how much did each weir change water levels along the reach and at
the town? How far upstream did the change reach? Could removal raise flood levels anywhere?

### Why (dated note)
- Satellite flood frequency cannot answer the question at these sites (research.md, F).
- A model with and without the weir measures the weir's own effect directly. Every
  uncertainty is shared by both runs, so the result is their **difference**, not
  absolute flood levels.

### Published method followed
HEC-RAS 1D steady flow (USACE Hydraulic Reference Manual v5.0, 2016), implemented in
Python and followed as written:
- **Energy equation:** standard step method (Eq. 2-1, 2-2), with discharge-weighted reach
  length (2-3).
- **Conveyance:** Manning conveyance (2-4, 2-5), subdivided into left overbank, channel
  and right overbank. Mean kinetic energy coefficient α from Eq. 2-11. Friction slope by
  the default average-conveyance equation (2-13).
- **Transition losses (2-17):** contraction 0.1 and expansion 0.3, for gradual transitions
  (Table 3-3). At the weir, 0.3 and 0.5 ("typical bridge sections"; Ch. 8 sends users to
  Table 3-3).
- **Iteration:** 0.003 m tolerance, a 70% second trial, then the secant method (2-18),
  20 iterations at most. Subcritical profile, with critical depth used if the solution
  cannot balance (as in the manual).
- **Inline weir:** standard weir equation Q = C·L·H^1.5 (8-6), with H the upstream energy
  head above the crest. Broad-crested C: 1.44 to 1.71 SI (2.6 to 3.1 US, Table 8-1).
  - **Submergence:** HEC-RAS uses the FHWA curve (Ref. Manual Fig. 5-8), which is printed
    only as a figure. We use the Villemonte (1947) equation instead,
    Q/Q_free = (1 − (h_d/H)^1.5)^0.385, which HEC-RAS uses for sharp-crested weirs.
  - **Drowned weir:** above 0.95 submergence (the HEC-RAS default), the weir section is
    solved by the energy equation, with the area below the crest blocked.
- **Boundaries:** normal depth at the downstream end, 8 km below the weir, at the reach
  bed slope.
- **Physics, as stated in the guidance:**
  - River Weirs Good Practice Guide (EA 2003), §2.3.2: weir influence is greatest at low
    flows, and a drowned weir's effect on upstream levels is not significant.
  - Same guide, §2.3.8, and EA SC070024 (2013), §3.3.3: removal lowers upstream levels
    throughout the flow range.
  - EA SC070024 (2013): removal can raise risk downstream, through released sediment and
    lost storage. That is assessed separately below, because steady 1D flow cannot show it.

### Geometry
- **Elevation model:** FABDEM v1.2, 30 m, with buildings and forest removed (Hawker et
  al. 2022), from the Earth Engine community catalogue. The IGN 5 m elevation data is
  rounded to whole metres, and Copernicus GLO-30 still contains buildings.
- **Cross sections:** every 100 m along the HydroRIVERS main-stem centreline used for the
  GFM zones, from 8 km downstream to 8 km upstream of the weir. Each runs perpendicular,
  ±1.5 km, sampled every 30 m. The channel centre is the lowest point within 150 m of the
  centreline.
- **Main channel:**
  - The elevation model shows the water surface, not the bed, so a rectangular channel of
    width B is cut below it.
  - B is the median river width over the reach, measured from OSM river-area polygons,
    falling back to JRC water occurrence ≥ 50%.
  - The bed line is a straight line at the reach bed slope, through (elevation-model
    surface − normal depth at the median daily flow), fitted on the downstream 8 km. It
    is extended upstream at the same slope, so the weir pool does not leak into the bed.
  - The bed is the same in both runs: this is the state just after removal, before any
    bed erosion.
- **Weir:** crest at bed + P across the main channel, placed at the cross section nearest
  the weir point.

### Flows
- **Flood flows Q2, Q10 and Q100:** a GEV fit to annual maxima of daily mean flow,
  in water years.
  - Gauge records (ROEA) are used where they have 20 years or more: Badajoz, Villagonzalo,
    Ribadesella (Arriondas, scaled by catchment area).
  - Otherwise GloFAS from 1984 on: La Bañeza and Manlleu.
  - Q100 is extrapolated and labelled as such.
- **The median daily flow** is also run, to show the low-flow effect.

### Sensitivity set (all combinations, run with and without the weir)
- **Weir height P:** 0.5, 1.0, 1.5, 2.0 and 2.5 m (Manlleu: 2.5 m known, run alone).
- **Weir coefficient C:** 1.44 and 1.71.
- **Manning's n, channel:** 0.030, 0.040 (central) and 0.050 (Table 3-1, natural main
  channels).
- **Manning's n, floodplain:** 0.035, 0.045 (central) and 0.070 (Table 3-1, cultivated
  land to light brush and trees).
- **Submergence:** Villemonte vs no submergence reduction (the bounding case).

### Outputs
- **Water-level change:** Δh(x) = water level with the weir − water level without, for
  every flow and combination.
- **Per site and flow:** Δh at the weir, the maximum Δh in the town-edge zone (Z3 and the
  town-edge share of Z1/Z2), and the distance upstream where Δh first falls below 0.05 m.
  Each is given at central values and as the range over the sensitivity set.
- **Flooded width:** change in flooded top width at the town sections.
- **Downstream storage:** the storage the weir pool holds at Q10, ΔV = ∫Δh·top width dx,
  given as minutes of Q10 flow (ΔV/Q10). This bounds any attenuation of the flood peak
  that removal could lose. Released sediment is described, not modelled.

### Checks fixed in advance (reported alongside)
1. **Weir step:** the elevation model's water-surface step across the weir, compared with
   the modelled low-flow step for each P. This is a check on plausible heights, not a fit.
2. **Satellite flood extent:** modelled flooded extent at the flow of the satellite flood
   pass with the most detected water (GFM, Badajoz and Villagonzalo), compared with the
   GFM extent (IoU). Reported as a validation of the model, not tuned to.
3. **Official zones:** modelled Q100 extent vs SNCZI T100 population-risk polygons. This
   shows overlap only, because the layer is not a full flood extent.
- **No calibration:** n and C are not tuned. The ranges above stand in for calibration.

### Reading rules
- **Upstream effect:** "removal lowered flood levels in town by up to X cm at Q10" uses
  the central value, with the sensitivity range stated.
- **Negligible:** an effect is called negligible where Δh < 0.05 m for every combination.
  That is about the vertical precision of a 1D model's water levels and below the
  elevation model's accuracy.
- **Downstream:** steady 1D cannot raise downstream levels. Any downstream statement
  rests on the storage check and the sediment caveat only.
- **Sites:** primary sites as before. Manlleu is modelled on the Gurri, where the weir is,
  with flows scaled by catchment area from the Ter. It is flagged as weak: the town reach
  is dominated by the Ter.

### Amendment (2026-11-26, after checking flow data, before any model run)
- **Flow records:** none of the primary sites has 20 or more years of gauge record in our
  data.
  - Badajoz: 1913–31 only.
  - Villagonzalo: 13 years, ending in 2022.
  - Ribadesella: 7 years, ending in 2022.
- **GloFAS annual peaks disagree with the gauges in both directions:**
  - Villagonzalo: median annual maximum, gauge vs GloFAS, 70 vs 236 m³/s. Largest
    1,414 vs 473 m³/s.
  - Ribadesella: median annual maximum 524 vs 211 m³/s.
  - So fixed design flows from either source would be unreliable.
- **Change: each model runs over a flow sweep.**
  - 25 flows, log-spaced from the median daily flow to twice the largest flow seen in
    any source.
  - Δh is reported as a function of flow.
  - Q2, Q10 and Q100 from each available source are marked on the sweep: GloFAS GEV,
    gauge GEV (record length stated), and the largest recorded daily flow.
- **Reading rule:** the town statement uses the lowest Q2 among the sources, so it errs
  towards smaller floods, where the weir matters more. The sweep shows every other flow.
- **Everything else in Addendum 3 is unchanged.**

### Amendment 2 (2026-11-28, after building the geometry, before any model run on a real site)
- **Problem found in the geometry:** the elevation-model river surface slope differs
  upstream and downstream of the weir. Downstream vs upstream fit: Ribadesella 0.71 vs
  1.80 m/km, La Bañeza 1.66 vs 2.47 m/km. At Manlleu the downstream reach is the Ter and
  the upstream reach is the Gurri. Extended upstream at the downstream slope, the
  registered bed line would cut the channel about 9 m too deep 8 km above the
  Ribadesella weir and about 3 m too deep under the La Bañeza town sections. That
  defeats the rule's stated purpose, keeping the pool out of the bed.
- **Change: one bed line per side, joined at the weir.**
  - Downstream: as registered. A straight line fitted to the river surface on 0–8 km
    downstream, lowered by the normal depth at the median daily flow.
  - Upstream: a straight line through the downstream surface line's value at the weir,
    with its slope fitted by least squares on the sections 2–8 km upstream. The 2 km
    nearest the weir are left out, so a pool surface there cannot steepen the bed. It is
    lowered by the normal depth at the median daily flow at that slope.
  - If the upstream fit is flatter than 0.1 m/km, the downstream slope is used. A flat or
    adverse fit would be DEM noise.
- **Solver checks run before this (synthetic channel only):** normal depth matches the
  analytic value to 0.1 mm. Free weir head matches (Q/CL)^(2/3) exactly. Δh is zero
  downstream of the weir.
- **Noted, not changed:** for a deeply drowned weir, the Villemonte factor is far
  stronger than the FHWA broad-crested curve that HEC-RAS uses. Example: a 0.3 m weir
  at 800 m³/s on the synthetic channel gives Δh 0.55 m. The "no submergence reduction"
  case already bounds this from below. Both are reported as registered. Wherever the
  Villemonte case alone gives a non-negligible effect, the result says so.
- **Manlleu:** run as registered and flagged weak. With the per-side bed, the Gurri
  slope is used upstream.
- **Everything else unchanged.**

### Amendment 3 (2026-11-28, after checking section placement, before any model run on a real site)
- **Problem found:** the HydroRIVERS centreline is often off the real river. The check
  compared the chosen channel centre with OSM `waterway=river` lines.

  | Site | Median distance | More than 150 m off |
  |---|---|---|
  | Manlleu | 26 m | 10 of 159 sections |
  | Badajoz | 33 m | 29 of 115 sections |
  | Villagonzalo | 56 m | 58 of 157 sections |
  | La Bañeza | 312 m | 110 of 159 sections |
  | Ribadesella | 19 m | 17 of 123 sections |

  - At La Bañeza the weir point is 8 m from the Río Tuerto, but the HydroRIVERS centreline
    runs a median 970 m from the Tuerto. PNOA photos show sections crossing fields and an
    industrial estate. The 150 m lowest-point search cannot recover a river that far away.
- **Change: centreline from OSM.**
  - Start at the OSM `waterway=river` way nearest the weir point.
  - Walk downstream along the way direction; OSM waterways are drawn in flow direction.
    At a confluence, continue into the receiving river.
  - Walk upstream on ways of the same name. Where several join, take the longest chain.
  - The channel centre is the lowest elevation-model sample within 30 m of the OSM line
    (one cell), instead of 150 m. A wider search would jump to other low ground.
- **Unchanged:** section spacing, length and sampling, the B rule, the town flag, the bed
  rule (Amendment 2) and everything else.
- **Note on Addendum 2:** the GFM zones used the same HydroRIVERS centreline. At La Bañeza
  they were drawn around the wrong channel, so that site's Addendum 2 result (already
  "not estimable") carries no information. At the other sites the offsets (median
  19–56 m) are small next to the zone widths. This is recorded in research.md, and the
  zones are not redone.

### Amendment 4 (2026-11-28, after checks 2–3, before any LiDAR data was downloaded or seen): LiDAR terrain
- **Post hoc:** this follows the poor extent fit (IoU 0.18–0.20 against GFM; the model covers
  22–48% of T100). Results from it are labelled post hoc wherever they appear.
- **Why:** in Horritt & Bates (2002, J. Hydrol. 268:87–99), 1D HEC-RAS matched the 2D models.
  Their reason: the step that "determines the quality of the inundation predictions" is projecting
  the water levels onto a high-resolution, accurate terrain model (LiDAR, about 15 cm). FABDEM is
  30 m with errors of metres. Weir step check 1 with FABDEM gave −0.85 m (Badajoz) and −0.08 m
  (Villagonzalo): noise, not a step.
- **Change (terrain only):**
  - FABDEM is replaced by CNIG MDT02 (2 m, LiDAR ground model) for Badajoz, Villagonzalo and
    Ribadesella. The coverage used is the latest flown before each removal (2023, 2023, 2024),
    so the weir is still in it. Coverage and flight date are recorded.
  - Tiles are cropped to the model domain plus 500 m, in EPSG:25830, and the full sheets deleted
    (disk).
  - Cross-section samples every 10 m instead of 30 m, taken from the 2 m grid. Still ±1.5 km.
  - The channel centre is still the lowest sample within 30 m of the OSM line.
  - The flood map is projected on a 5 m grid (2 m terrain block-averaged) instead of 20 m.
  - B is unchanged. Without bathymetry, the LiDAR still shows the water surface, so the
    rectangular cut and the per-side bed rule (Amendment 2) stay as they are.
- **Unchanged:** centreline (Amendment 3), flows and the sweep, sensitivity set (P, C, n,
  submergence), no calibration, outputs, checks 2–3 and the reading rules.
- **Reporting:**
  - Every output is given for both terrains side by side.
  - The text uses the LiDAR run, because it is the better data on Horritt & Bates' evidence.
    This is fixed now, before seeing it, and does not depend on whether the IoU improves.
- **Weir step (check 1) with LiDAR:**
  - Same definition: mean centre elevation 0–500 m upstream minus 0–500 m downstream. Also
    given at 0–100 m, where a weir step is sharpest.
  - Compared with the modelled step for each P at the flow on the flight date. The flow comes
    from the gauge if it covers that date, otherwise GloFAS (source stated).
  - Also reported: the structural-height estimate of Swan & Griffin (2020, Trans. GIS
    24:174–188). That is the highest terrain point on the line across the weir, minus the
    channel surface within 90 m downstream. Their validation: r = 0.78, RMSE 1.27 m, MAE 1.08 m
    (n = 34 dams, 2–19 m). Their method excludes structures under 2 m, so for these weirs it is
    descriptive only.
  - **Reading:** a P is called implausible if its modelled step at the flight-date flow differs
    from the LiDAR step by more than 0.5 m. That is about 4× the vertical RMSE of PNOA-LiDAR
    ground models; the RMSE itself is to be read and cited from the CNIG specification before use.
    Implausible P values are still run and shown, but the town statement then uses the central
    value over the plausible P only. If the LiDAR step is within ±0.2 m of zero, or the water
    surface is flattened or has gaps at the weir, P is not narrowed.

## Addendum 5 (FROZEN 2026-11-29, before any "after" point cloud was analysed; started 2026-11-28): before/after LiDAR at removals across Spain

**Status: frozen 2026-11-29 (user approved).** Method from Wheaton (2008, PhD thesis, Southampton, ch. 3.3 and 4, read in full) and Song & Jung (2023, wet mask), plus our own labelled rules. Any later change goes in a dated amendment below, never edited in place. Before the freeze, only point classes were counted in the 3rd-coverage files (no heights compared). Originally the method sections waited on reading Wheaton (2008, PhD thesis,
Southampton, ch. 3–4) in full. Already seen before this was written: one 3rd-coverage point cloud
at Villagonzalo, flown 2023-08-04, likely before demolition (research.md K/L), and the 2nd-coverage
MDT02 profiles at Badajoz, Villagonzalo and Ribadesella (research.md K).

### Question
At removed weirs with an airborne LiDAR survey before and after removal: how much did the
water level at survey time, and the exposed bed, change upstream of the old weir? Over what
distance? And how tall was each weir (step in the before survey)?
- LiDAR is flown in calm, dry conditions, so this measures everyday conditions, not floods.
- Flood effects come from the hydraulic model (Addendum 3), with the weir heights measured here
  as input.

### Sites (rule fixed now)
- All Spanish removals in our inventory from 2016 to 2024 (`data/processed/dre_removals_spain.csv`).
- Screened by `src/lidar/screen_pairs.py` (CNIG file search only, no downloads).
- **Before:** a 1st- or 2nd-coverage point cloud whose campaign year is earlier than the removal
  year.
- **After:** a 3rd-coverage point cloud whose campaign year is later than the removal year.
- **Same-year cases** go in only if the flight date (GPS time in the file, `src/lidar/laz_dates.py`)
  and a documented removal date place the flight after removal. Otherwise they are excluded and
  listed.
- Campaign year as a lower bound on the flight year is checked on a sample of files before use.

### Data
- PNOA point clouds (LAZ), not MDT02. Terrain models are built from ground points only, with
  reservoirs flattened by hand (PNOA processing note), so they cannot show water levels faithfully.
- Vertical accuracy per specification: 2nd coverage RMSEz ≤ 0.20 m, 3rd coverage ≤ 0.10 m.

### Method (bed change filled 2026-11-29 from Wheaton 2008, ch. 3.3 and ch. 4, read in full; water level still TO FILL)
Wheaton splits the job into three steps (§4.3): the error in each survey, propagating it into the
difference, and testing whether a change is real. We follow those steps.
- **Difference (DoD):** after − before, cell by cell on one common grid (§3.3.1.2), only where
  both surveys have ground points. Cell size: no finer than the ground-point spacing of the sparser
  survey, because interpolation error is smallest when cells are no larger than the point spacing
  (§4.7.3). Results are also shown at 2× that cell size as a check.
- **Wet cells:** airborne LiDAR does not see through water (§4.7.4, fn 72), so cells under water in
  either survey are left out of the bed-change sums. They are counted and mapped. This follows
  Lane et al. 2003, who used separate error classes for wet and dry cells (§4.3.2).
- **Error in each survey, δ(z):**
  - Starting value: the CNIG specification RMSEz (0.20 m for the 2nd coverage, 0.10 m for the 3rd).
  - The specification is a point accuracy. Wheaton shows that terrain-model error also grows with
    slope (bootstrap, §4.3.1.3, Table 4.4: mean error 3 cm on 0–2 % slopes, 15 cm above 20 %).
  - So for each point cloud we repeat his bootstrap: hold back a random 10 % of ground points,
    rebuild the grid, and measure |z_point − z_grid| in his slope bins (0–2, 2–5, 5–10, 10–20,
    >20 %). Three repeats.
  - δ(z) in each slope bin is the larger of the specification RMSEz and the bootstrap value.
    Taking the larger of the two is our own conservative rule; it is not in Wheaton.
- **Propagation:** δ(DoD) = √(δ(z)_before² + δ(z)_after²), cell by cell (Eq. 4.10, after
  Brasington et al. 2000; cell-by-cell use per Brasington et al. 2004).
- **Is the change real:** t = |DoD| / δ(DoD) (Eq. 4.11). A change counts as real at t ≥ 1.96, a 95 %
  two-tailed confidence level. With specification values on flat ground this is the 0.44 m limit.
- **Bias check first:**
  - The test assumes the errors are random and unbiased, with systematic errors removed beforehand
    (Wheaton fn 30, citing Lane et al. 2003, pp. 253–254).
  - At each site, the mean and SD of the DoD are measured on stable ground: flat, unvegetated,
    never flooded, away from the river and the works.
  - Wheaton gives no rule for what to do about an offset. Ours: report it. If |mean| exceeds
    δ(DoD)/2, subtract it and show results with and without the correction.
- **Sensitivity, reported, not the headline:**
  - (a) the 68 % level (t ≥ 1, as used by Lane et al. 2003);
  - (b) a sweep of the confidence level from 50 to 99 % (his Fig. 4.32);
  - (c) his spatial-coherence update (§4.4.2): a 5×5 window, linear transform from x_min = 15 to
    x_max = 25, and Bayes' rule on each cell (Eq. 4.12–4.14), applied to the uniform-by-slope prior
    (his "pathway 5").
- **Not adopted as the headline:** Wheaton's preferred fuzzy inference system ("pathway 4",
  §4.4.1, §4.7.1). Its output membership functions were calibrated to rtkGPS repeat surveys, and he
  says that using it for other survey methods "requires further research" and calibration (§4.7.4).
  We have no repeat LiDAR survey of unchanged ground to calibrate it with.
- **Reporting** as in his Table 4.11 and Fig. 4.22:
  - erosion, deposition and net volumes before and after the threshold;
  - the % of change discarded ("information loss");
  - areal and volumetric elevation-change histograms;
  - the thresholded DoD map over the after-survey hillshade.
- **Wet-cell mask (filled 2026-11-29 from Song & Jung 2023, arXiv 2301.06567v1, read in full):**
  - Their two steps, at their default settings:
    - (1) Starting water cells: rasterise all returns to a 0.5 m grid; p = non-empty cells / all
      cells; in a 9×9 window the count of non-empty cells follows Binomial(81, p/2); the centre
      cell is water when the count is below the lower bound at z = 2.
    - (2) Water-elevation region merging: seed elevation = 10th percentile of the segment;
      connected cells within ±0.1 m are merged; only segments ≥ 500 m²; run twice.
  - Their building buffer is skipped: none of our sites has tall buildings at the river.
  - Their sensitivity values (z 1.5 / 2.5, ±0.05 / ±0.15 m, 100 / 1000 m²) are shown as a check.
  - Validation in the paper covers water *extent* only (against USGS NHDPlus HR). It is used here
    only to decide which cells are wet.
- **Water level at survey time (filled 2026-11-29; our own rule, user's choice of option 2):**
  - Neither Wheaton nor Song & Jung gives a validated method. Song & Jung's segment elevation is a
    by-product and was never checked against measured water levels. Their flat-water assumption
    also fits a weir pool but not a sloping free-flowing reach. So the rule below is ours, and the
    gauge check is its evidence.
  - Point classes in the 3rd-coverage files (counted 2026-11-29; heights not looked at):
    1 unclassified, 2 ground, 3–5 vegetation, 6 building, 7 noise, 12 overlap, 17 bridge deck.
    There is no water class (9). The 2nd-coverage class list is checked the same way before use.
  - Per cross section, within a 10 m band along the section line:
    - **Primary:** median elevation of class 1, 2 and 12 points that fall in the wet mask. Report
      the median, the interquartile range and n.
    - **Fallback** when fewer than 20 such points: median of class 2 points within 2 m outside the
      wet-mask edge (the waterline on the banks), with the same report.
    - Each section records which of the two was used.
  - Uncertainty of a level: the larger of the specification RMSEz and IQR/1.349 (the SD of a
    normal from its IQR). The change between surveys uses Wheaton's Eq. 4.10 and the t ≥ 1.96 test,
    as for bed change.
  - The 10 m band, 20 points and 2 m are our choices, set now before any after-flight is analysed.
  - **Gauge check:**
    - Where a river gauge recorded the level at the flight hour (flight time from the points' GPS
      times), the LiDAR level at the gauge's section is compared with it, after resolving the
      gauge datum. The difference is reported for every gauge found, good or bad.
    - If the mean |difference| over all gauges exceeds 0.44 m (the detection limit), water-level
      changes are reported as indicative only.
- Weir step (before survey): as Amendment 4, with the 0.5 m margin restated as about 2.5× RMSEz.

### Outputs (fixed now)
- Per site: weir step before; water-level change at survey time at 0–100 m and 0–500 m upstream;
  distance upstream to where the change falls below detection; bed change volume in the old pool,
  with its uncertainty.
- Summary across sites, with every excluded site listed with its reason.

### Amendment 1 to Addendum 5 (FROZEN 2026-12-03, drafted 2026-11-30, before any "after" point cloud was analysed): download, crop, Navarra
**Status: frozen 2026-12-03 (user approved), with one change at approval: CNIG batches ≤ 5 GB (was ≤ 10 GB), because free disk fell to 12 GB.** Seen so far: the screen (`pairs_screen.csv`, file names
only); point counts and classes in the two 2023 tiles already on disk (no heights compared); the
Navarra and Gipuzkoa server listings (research.md M).

**Why:** about 2,600 CNIG files (≈ 300 GB) cover the pairs; the disk has 17 GB free. Whole tiles
cannot be kept, so each is cropped on arrival and the full tile deleted. What is cropped away is
gone, so the crop is fixed here.

- **Crop corridor (our rule):**
  - Centreline: the nearest OSM `waterway=river|stream|canal` way within 50 m of the weir point,
    joined on shared nodes and oriented as drawn (OSM ways run downstream), as in Addendum 3
    Amendment 3. No way within 50 m: the site is excluded and listed.
  - Kept: **all points, all classes**, within ±150 m of the centreline, from 2,000 m upstream to
    500 m downstream of the weir. All classes because the wet mask (Song & Jung step 1) counts
    gaps among all returns; dropping classes would make false gaps.
  - Stable ground for the bias check: class 2 only, in a band 150–400 m either side of the
    centreline over 0–1,000 m upstream (cheap: ground only).
  - If the change is still above detection at 2,000 m upstream, that distance is reported as
    "> 2,000 m" (censored), not extrapolated.
  - Measured size (two 2023 tiles): 26–63 MB per km², all classes. Estimate ≈ 45 MB per site for
    both surveys, ≈ 20 GB for 440 sites.
- **Crop safety:** the full tile is deleted only after the crop is written, re-opened, and its
  point count matches the count of source points inside the corridor. File name, size, SHA-256,
  point count and flight dates (`laz_dates.py`) of every source tile are logged before deletion.
- **Navarra as a source (filescartografia.navarra.es, open HTTP):**
  - Used where it covers the site; CNIG otherwise. Surveys: 2011–12 (ALS60, ~1 pt/m²),
    2017 (SPL100, ~10 pts/m²), 2024.
  - Heights are ellipsoidal: converted to orthometric with the IGN EGM08-REDNAP geoid (as PNOA)
    before any comparison. The conversion is checked on the downstream reach against the PNOA
    2nd coverage at the same site, without looking upstream.
  - **The 2017 SPL flight sees up to 3 m into water** (Navarra readme). That breaks the
    "LiDAR does not see through water" premise (Wheaton fn 72) and the dropout wet mask. So
    Navarra 2017 is used for bed change on dry cells only; its water levels are not used, and
    a site whose only before or after is Navarra 2017 gets no water-level output.
  - Accuracy: no published RMSEz found yet; until one is read, 0.20 m (2nd-coverage value) is used.
  - Navarra 2017 also counts as an "after" survey for 2016 removals (flown autumn 2017).
- **Gipuzkoa/Basque servers:** aerial LiDAR ends in 2017 (later years are mobile mapping, not
  used). Not needed: CNIG already supplies before clouds there.
- **Order:** Villagonzalo end to end first (before tile in hand; after tile from CNIG), then
  Navarra (scripted), then CNIG in user-downloaded batches of ≤ 5 GB.
- **Campaign-year check:** flight dates of every tile downloaded are logged; the check in the
  Sites section is run on the first 30 CNIG tiles before any pair is analysed.

### Amendment 2 to Addendum 5 (DRAFT 2026-12-03, before any "after" point cloud was analysed): which waterway to snap to
**Status: draft, awaiting user approval.** Seen so far: OSM ways near Gamarra (idx 247) and the
corridor drawn on the PNOA ortho (`reports/lidar/corridor_247_gamarra.jpg`). No point clouds.

**Why:** at Gamarra, the first site run, two ways lie within 50 m of the weir point: an unnamed
`stream` at 21 m and the river Zadorra at 24 m. Amendment 1's "nearest way" picked the stream, whose
downstream chain ends after 84 m. Inventory weir points are only good to a few tens of metres, so a
side stream or a mill canal can be nearer than the river the weir actually stood on.

- **Rule (replaces "the nearest way" in Amendment 1):** of the OSM ways within 50 m, take the
  highest class first (`river` > `stream` > `canal`), then the nearest within that class.
  Canals come last because a weir usually feeds a canal but stands on the river.
- Every site records the number of ways within 50 m and the way chosen
  (`data/processed/lidar/corridors/<idx>.geojson`), so the sites where this rule changed the choice
  can be listed in the summary.
- Unchanged: the 50 m limit, joining on shared nodes, and the corridor and band sizes.

**Villagonzalo (research.md N):** excluded under the Sites rule. The ortho taken during its
2023-08-04 LiDAR flight shows the crossing partly demolished, and no later LiDAR exists. The first
end-to-end site is therefore Gamarra (idx 247, Zadorra, removed 2022; before PNOA 2016, after
PNOA 2024), chosen because it needs one tile per survey at the weir point and is wide enough for the
wet mask. The order of sites does not change any result: all pairs are analysed.

**Addendum 5 stopped (2026-12-03, user decision):** the LiDAR route needs about 2,600 hand downloads
and is no longer pursued. Weir heights come from the official ENRR register instead (Addendum 6).
Amendment 2 above stays a draft and is not needed. No "after" point cloud was ever analysed.

## Addendum 6 (FROZEN 2026-12-03, before any before/after flood outcome was computed): own Sentinel-1 flood maps at removals across Spain, paired-control design
**Status: frozen 2026-12-03 (user approved the draft: "ok continue"; pooling method then filled from Viechtbauer 2010, read in full, before any outcome).** Seen so far: the ENRR register (counts by year and height);
one pilot flood map at Villagonzalo on 2026-02-14 compared with GFM (research.md O). No flood
outcome at any removal, before or after, has been computed with this method.

### Question
At Spanish weir removals with an official height, did the share of floodplain under water near the
old weir change after removal, compared with a control reach seen on the same satellite passes? Does
the change grow with weir height?

### Why (dated note)
GFM's record changes algorithm at April 2024, so its before and after maps are not comparable
(research.md F). We now make every map ourselves with one fixed method. We also have no measured
flows after 2022, so flood size is taken from the control reach on the same pass, not from GloFAS.

### Sites
- ENRR register (MITECO, edition 2022-03-11): removals with demolition year 2016–2021 and height
  > 0 m. **n = 180** (0–1 m: 45, 1–2 m: 71, 2–3 m: 43, 3–5 m: 12, > 5 m: 9).
- Excluded by rule, each listed with its reason:
  - no OSM waterway within 50 m (centreline rule as Addendum 5 Amendment 2: river > stream > canal);
  - fewer than 50 floodplain pixels (2 ha) in the impact zone;
  - fewer than 3 flood events before or after removal (see Events).

### Flood maps
- Method: Bauer-Marschallinger et al. 2022, as implemented in `src/floodmap/tuw_bayes.py`, with the
  outlier mask from TU Wien's own code (research.md O). Pilot agreement with GFM-TUW: IoU 0.65.
- **One parameter set for all sites and dates:** harmonic fit 2015-01-01 to 2020-12-31 (the paper's
  six years). Before and after passes at every site are classified with the same parameters.
- Every Sentinel-1 IW pass over the site, 2015-01-01 to 2025-12-31.

### Zones (as Addendum 2, already approved)
- **Floodplain pixel:** HAND < 10 m, slope < 5°, JRC occurrence < 80 %, not WorldCover built-up,
  20 m grid. Valid on a pass if our class is 0 or 1.
- **Impact zones:** Z1 backwater, weir upstream for L = height ÷ bed slope (at least 1 km); Z2, the
  first 1 km downstream. Each within 1 km of the centreline. Reported separately.
- **Control:** the main plan's rule (10 km reach, 10–60 km away on the network or another river
  within 40 km, no DRE/ENRR removal within 10 km, catchment 0.5–2×, floodplain area 0.5–2×; the two
  closest in catchment area).
- A zone × pass is used only if ≥ 20 % of its floodplain pixels are valid.

### Events (sampling dates)
- **Flood pass:** a pass on which a control reach has ≥ 0.5 % of its valid floodplain flooded.
  Chosen on the control only, which the removal cannot affect.
- **Independence:** passes within 7 days of each other form one event; the event keeps the pass with
  the highest control share. Stewart-Oaten et al. (1992) require dates far enough apart that one
  event does not affect two samples. The 0.5 % and 7 days are our choices.

### Analysis (Stewart-Oaten, Bence & Osenberg 1992, Ecology 73:1396, read in full)
- Per site and zone, on each event: D = impact share − control share (percentage points).
- **Effect:** mean D after − mean D before, Welch t interval (95 %). Their recommendation over
  randomization tests.
- **Checks, reported:** serial correlation of before-D (Ljung–Box); additivity (D against the
  control share in the before period). If D clearly depends on the control share, the per-site
  effect is taken instead from their regression approach: impact share regressed on control share,
  before vs after, compared at the site's median control share on flood events.
- **Across sites** (Viechtbauer 2010, J. Stat. Softw. 36(3), read in full; `src/stats/meta.py`,
  which reproduces every number the paper prints for its BCG example, `src/stats/test_meta.py`):
  - Input per site and zone: y_i = the site's effect (percentage points), v_i = its squared standard
    error (Welch, or the regression approach's prediction SE where that was used).
  - **Pooled effect:** random-effects model (their Eq. 1-2), tau² by REML, Knapp-Hartung adjustment
    (t with k − 1 df). Z1 and Z2 pooled separately. Report mu, 95 % interval, tau², I², Q.
  - **Height:** mixed-effects meta-regression (their Eq. 3) with official ENRR height (m) as the one
    moderator, REML, Knapp-Hartung (t with k − 2 df). Report the slope (pp per metre) with 95 %
    interval and the predicted effect at 1, 2, 3 and 5 m, as in their predict() example.
  - Random- not fixed-effects: we want to speak about Spanish weir removals in general, not only these
    sites (their Section 2.3, chosen before seeing data, as they advise).
  - **Independence** (the models assume independent site effects, their Section 6): sites that share a
    control reach or whose zones overlap are merged into one cluster; the cluster keeps the tallest
    removal and the others are listed. Our choice.
  - **Sensitivity, reported, not a gate:** leave-one-out pooled effect (their leave1out()) and
    externally standardised residuals (their rstudent()) to show whether one site drives the result.
- **Decision rules** (as the main plan): pooled interval entirely above 0 → "more floodplain
  flooding after removal"; entirely below 0 → "less"; otherwise "no detectable change", with the
  interval stated in words.

### Checks reported alongside
- Our map vs GFM-TUW on each site's three largest after-period events (IoU), reported, not a gate.
- Number of sites lost at each exclusion step.

### Outputs
- Per site: Z1 and Z2 effects with intervals, number of events before/after, checks.
- Pooled Z1 and Z2 effects; effect vs height plot; a map of all sites.

### Amendment 1 to Addendum 6 (FROZEN 2026-12-04, after the pilot showed the event rule fails, before any before/after outcome was computed): flood events by peaks over threshold
**Status: frozen 2026-12-04. The user accepted the draft and its secondary sourcing ("I'm happy with everything else then. And let's continue."). No before/after effect had been computed.** Gap filled at freeze: if no threshold at or above the noise floor gives λ ≥ 2, the noise floor is used and the site is flagged.

**Why.** On the two pilot sites with data (773 Guadaira, 680 Ter) the frozen rule "a control ≥ 0.5 %
flooded" marks 62 % and 29 % of all passes as flood passes (median control share 0.75 % and 0.10 %).
That is radar background (wet fields etc.), not floods. With a pass every 1–3 days, the "within 7 days =
one event" rule then chains most of a year into one "event". Real floods are visible (largest control
shares 6–25 %). Disclosure: while checking this, the flooded share of the impact zones was printed for
the 6 largest events at each of these two sites, with no before/after split and no effect computed.

**Method followed: peaks over threshold (POT), as used for flood series in hydrology.** The series is the
control share on every pass (mean of the valid controls, as in Addendum 6). It is chosen on the control
only, which the removal cannot affect, so the whole record 2015–2025 is used.
- **Independence (USWRC 1976/1982, as adopted by Lang, Ouarda & Bobée 1999):** two successive peaks are
  separate events only if they are at least θ = 5 days + ln(A) apart (A = drainage area in square miles,
  here the mean catchment of the site's controls) **and** the control share between them drops below
  ¾ of the smaller peak. Otherwise only the larger peak is kept. The trough is read on the passes
  between the two peaks. If there is no pass between them, they are treated as one event.
- **Threshold (Lang et al. 1999 operational guideline):** per site, the largest threshold whose declustered
  series has a mean of at least **λ = 2 events per year**. (Lang et al. say λ > 2 or 3. 2 is the lower
  end, chosen because Spanish satellite records are short.) The threshold must also sit above the noise
  floor: at least the 90th percentile of all control passes. Dispersion index of yearly counts
  (Cunnane 1979; I = Var/mean, χ² test with n − 1 df) is **reported, not a gate**.
- Everything after this (D on each event, BACIP, ≥ 3 events before and after, pooling) is unchanged.

**Sourcing gap.** Lang et al. (1999, J. Hydrol. 225:103) is paywalled and could not be read in full. The two
rules above are taken from a secondary account that cites them: Swetapadma & Ojha (2021, HESSD preprint
hess-2021-570, Sect. 1 and 2.4, Eq. 13, read in full; the preprint was not accepted by HESS). Lang,
Rasmussen, Oberlin & Bobée (1997, Rev. Sci. Eau 10:279) was read but covers only modelling of occurrence counts.
Before freezing, either read Lang et al. (1999) in full (PDF from a library), or the user accepts the
secondary sourcing explicitly.

**Speed changes (no effect on results):** orbits whose footprint never covers ≥ 20 % of an impact zone and
of a control on any of 5 sample days in 2019 are not computed, because those passes could never be used
(`passes.useful_orbits`). Sites are queued tallest first. Sites may be computed as Earth Engine batch tasks or as
parallel live requests (`passes.run`), whichever has capacity. Same classifier and parameters either way; the
two routes were checked against each other on one pilot site (research.md).

### Amendment 2 to Addendum 6 (FROZEN 2026-12-04, before any gauge-defined before/after outcome was computed): gauge-first case studies
**Status:** frozen 2026-12-04 on the user's "Fine so let's do that". Disclosure: the Addendum 6 pipeline has already
written per-site results to `site_effects.csv` for 352, among others, using satellite-defined events. No result based
on gauge-defined events has been computed for any site.

**Why:** Addendum 6 picks flood events from the satellite record itself. A few sites where an independent measured
flow says when the river was in flood make the cases that can be shown and defended. They supplement the pooled
109-site result and do not replace it.

**Site rule (fixed; run by `src/a6/gauge_screen.py`, commit e5e03cd):**
1. An eligible Addendum 6 site.
2. A ROEA gauge on the same flow path within 60 km, catchment ratio 0.5–2. This is the rule already used in
   `src/events/site_gauges.py`. USGS StreamStats applies the drainage-area ratio within 0.5–1.5 (SIR 2008-5126).
3. Gauged flood events: peaks over threshold on daily mean flow, 1990 to 2022-09-30, with the Amendment 1 rules
   (largest threshold giving ≥ 2 events/yr; USWRC declustering on the gauge's catchment).
4. **Timing only:** an event is "seen" if a Sentinel-1 pass over the site falls on a day the gauge was above the
   threshold. A site qualifies with ≥ 1 seen event before and ≥ 1 after removal, excluding the removal year. What
   the satellite saw is never used to pick sites or events.
5. Sites within 200 m of each other on the same reach count as one site. 451 and 452 are 80 m apart, so 451 is kept.
6. Gauges below a reservoir (regulated flow) are excluded. 3071 SANTILLANA MANZANARES is the Manzanares inflow
   gauge upstream of the reservoir and is kept.

**Qualifying at freeze:** 458 Almonte (Monroy, at site), 451 Manzanares (Santillana inflow), 352 Arlanzón (Celada
del Camino, 7.7 km), 498 Anduña (Ochagavía, 8.8 km).

**Outcome per case:** on the seen passes, flooded share of Z1 (and Z2) minus the mean of its controls (the
Addendum 6 BACI quantity), modelled as `diff ~ log(gauge Q) + after` (OLS). Effect = the coefficient on `after`
(pp), with a 95% interval. Every seen pass is plotted against gauge flow, coloured before/after. With so few passes
this is a demonstration. It reports a direction only if the interval excludes 0, and it is not pooled with the main result.

**Expected direction stated beforehand:** small or none. Low weirs are drowned out at flood flows. The modelled
Can Buxó partial removal on the Ter (ACA) lowered flood levels only locally.

**Not doing (decided 2026-12-04):** nearby-river gauges, news searches, Planet imagery, Sentinel-1 soil wetness.
These may be revisited only by a new dated amendment.

### Note to Addendum 6 (2026-12-05, before any pooled estimate had been seen; the earlier runs returned NaN): code brought in line with the plan
- **Bug fixed:** the "< 50 floodplain pixels in the impact zone" exclusion was applied only to a site's Z1 and Z2
  together, not to each zone. It now applies per zone (`zone_px`, the zone's eligible pixel count).
- **Gap filled:** a zone whose before/after estimate has zero standard error is excluded as "effect not
  estimable". This happens when the impact share is 0 on every event, so the regression fits exactly
  (539 Z2). A zero variance would give it infinite weight in the meta-analysis.
- **Now implemented as planned:** clustering by shared control reach or overlapping zones (tallest kept; tie-break
  added: more Z1+Z2 floodplain, then lower code), leave-one-out pooled effect, externally standardised residuals,
  and predicted effect at 1, 2, 3 and 5 m.
- **Interim run on 43 of 109 sites (2026-12-05):** the compute queue ran tallest first, so these are every eligible
  site over 2 m plus the case-study sites. They are reported as interim ("weirs 0.9–5.5 m, mostly ≥ 2 m"). The
  66 lower weirs are added when computed. Decision rules apply only to the full set.

### Note 2 to Addendum 6 (2026-12-05, later): data bug fixed; case studies run
**Disclosure:** the interim pooled result above (Z1 +0.25 pp, Z2 +0.21 pp) had been seen before this bug was found.
- **Bug (data, not method):** `passes.wide_to_long` keyed flood counts by date only. When two orbits passed on the
  same day, the other orbit's empty column overwrote the real count with NaN, and `analyse.shares` then dropped
  the pass. Result: 45,550 of 255,969 zone × pass rows (18 %) lost, in 38 of 43 sites, flooded and dry passes
  alike. Fixed (skip NaN, as the n_valid loop already did). The 38 sites were rebuilt from their raw Earth Engine
  exports on Drive, with no recomputation: n_valid and every existing n_flood are identical, and only the NaNs are
  filled. The 5 sites from the older route (352, 473, 680, 773, 794) were not affected. Pre-fix files are kept in
  `data/processed/a6/passes_pre_fix_20261205/` and `site_effects_pre_fix_20261205.csv`.
- **I² vs Q (checked):** `meta.py` reproduces metafor's I² (τ² / (τ² + typical v), REML τ²) on the BCG example.
  A low I² with a high Q is expected when one precise outlier (794, Z1) supplies most of Q. Not a bug.
- **Case studies (Amendment 2), implementation decisions fixed before the first run:** only the site's computed
  orbits (those in `passes/<code>.csv`) are used. "After" means after the removal year, and the removal year is
  dropped, as in `analyse.py`. A zone × pass is used when ≥ 20 % valid (as Addendum 6). The model is fitted only
  with ≥ 1 pass before, ≥ 1 after and ≥ 4 in all. **Sensitivity, not pre-registered, reported:** passes within one
  gauged event are not independent, so the `after` interval is also given with standard errors clustered by event,
  and from one pass per event (the pass at the highest flow).

### Amendment 3 to Addendum 6 (FROZEN 2026-12-07): method validation before any result is reported
**Status: FROZEN 2026-12-07 on the user's approval ("we should do all of those steps").** Further disclosure: the
leave-one-out check of 2026-12-05 already showed that the Z1 decision changes without site 794, so V5 was approved
knowing it will likely fail for Z1 on the 43 sites.
**Implementation decisions, fixed 2026-12-07 before any V2–V5 number was computed (`src/a6/validate.py`):**
- Dry passes (V2): control share ≤ the site's median control share and no control share at or above the site's POT
  threshold. Change = mean after − mean before (removal year dropped). "Larger" compares absolute changes. A control
  zone's change uses its own share on the same dry passes.
- Placebo events (V3): POT events are found on the full series exactly as in `analyse.py`. Design (a) uses only
  the other control as control (its catchment area gives θ). Design (b) uses the real events and keeps those before
  the removal year. Events are not recomputed on a truncated series, because the POT rate λ is per 11 years.
- Fake year (V3): drawn uniformly from 2016–2024 years that leave ≥ 3 events on each side (the fake year itself is
  dropped, as in `bacip`). A unit with no such year gives no draw.
- Single-site interval (V3): Welch branch: the Welch interval from `bacip`. Regression branch: effect ± t ×
  se with n_before + n_after − 4 df (two OLS fits of 2 parameters each).
- Draws (V3): 200 replicates. Each draws a fresh fake year per unit. Pooled draws: per replicate and design, one
  placebo per cluster-kept site (design (a): C1 or C2 at random; design (b): per zone), pooled with `rma`. The 50-pixel
  and zero-variance rules apply as in the real analysis.
- V5: the decision is "more" if the pooled lower bound is > 0, "less" if the upper bound is < 0, otherwise "no
  detectable change". It is computed on the set left after the V2 and V4 exclusions.
**Previous status: DRAFT, awaiting the user's approval.** User decision of 2026-12-05: no result (pooled, interim or case
study) is reported until the method passes these tests. Disclosure: the interim 43-site estimates, the case-study
estimates, one control-vs-control placebo (39 tests) and the dry-day zone shares of the 43 sites have already been
printed (HANDOVER 2026-12-05). The pass marks below come from the sources, not from those numbers, except where
marked "our choice".

**Sources read in full for this amendment:** Roth et al. 2025 (Sci. Remote Sens. 11:100210, multi-event validation
of our exact algorithm); Bauer-Marschallinger et al. 2022 §2.7, 3.3, 4 (its own validation); GFM Annual Product and
Service Quality Assessment Report 2023 (JRC) §1, 3.1–3.3; Bertrand, Duflo & Mullainathan 2004 (NBER WP 8841, QJE
119:249) §3–4.

**V1. Flood maps agree with independent algorithms on the same radar image.**
- *Why this reference:* the GFM QA protocol validates with an independent method on the same Sentinel-1 scene,
  because no independent truth exists (GFM QA 2023 §3.3). Roth et al. 2025 use CEMS on-demand maps from the same
  scene. At our small rivers there are almost no CEMS maps. GFM publishes, for every archived pass, the separate
  flood layers of its two other algorithms, DLR (`dlr_flood_extent`) and LIST (`list_flood_extent`). Neither is
  our method. The TU Wien layer and the ensemble are reported too, but not used for the pass mark (same algorithm).
- *Sites:* 10 of the 43 computed sites, drawn at random (seed 20261205) **before** any map is made. Roth et al.
  chose sites independently of the algorithm's strengths. Event: the site's largest event by control share that
  has a GFM archive acquisition at the same sensing time (archive v3.x only, before April 2024; research.md F).
- *Pixels:* our floodplain mask (HAND < 10 m etc.) in the site's Z1, Z2, C1 and C2, valid in both maps. GFM
  exclusion mask and reference water are excluded (GFM QA §3.3; Roth §3).
- *Metrics* (Roth 2025 Eq. 2–3; GFM KPI-3): CSI, user's and producer's accuracy, bias. CSI is not computed if the
  reference has < 50 flooded pixels (reported as "no flood in reference").
- *Pass mark:* median CSI of ours vs DLR and ours vs LIST ≥ 0.70 (GFM Technical Specifications KPI-3a; Roth
  2025: 10 of 18 events). **Our choice:** because Roth found small floods score lower for every method, we also
  pass if our CSI is at least the DLR-vs-LIST CSI on the same pixels, i.e. we agree with each independent
  algorithm as well as they agree with each other.
- *Visual check (GFM QA §3.3 "visually controlled"; Roth §4):* for each event, a figure of the radar image
  itself with the three flood outlines (no filled colour). The user marks each figure pass/fail. **Our choice:**
  ≥ 8 of 10 pass.
- *Fail:* the maps are not fit for purpose. Stop and rethink the classifier before anything else.

**V2. Same skill before and after removal.** Both method papers warn that land-cover change breaks the harmonic
model (Bauer-Marschallinger 2022 §3.3 and §4; Roth 2025 §4.1.2, 4.3.1). Our fit (2015–2020) spans most removals,
and removal changes land cover in Z1. Check (laptop): change in the zone's flooded share on dry passes (control
share ≤ its median, not an event) from before to after removal, against the same change at the site's controls.
**Our choice:** a zone whose dry-day change is larger than both of its controls' changes and larger than 0.5 pp
is flagged. Flagged zones are excluded from the pooled estimate, and the estimate with them is reported alongside.

**V3. The statistics do not invent effects (Bertrand, Duflo & Mullainathan 2004 §3.1, 4.6).**
- *Placebo draws (laptop):* (a) at every site with two controls, C1 as a fake impact zone vs C2, and vice versa;
  (b) at every site, the real impact zones using only pre-removal passes. Each draw uses a fake removal year drawn
  at random from the years leaving ≥ 3 events on each side. The full pipeline is run unchanged (events, BACIP,
  regression switch).
- ≥ 200 single-site draws, and ≥ 200 pooled draws (one placebo per site, pooled with `rma` exactly as the real
  analysis). BDM use ≥ 200 draws.
- *Pass mark:* rejection rate at 5 % ≤ 8 %, the upper end of the binomial 95 % range around 5 % for 200 draws.
  BDM accept 6–7.75 % and call 9.5 % "nearly twice too large".
- *Fail (pre-specified fix, BDM §4.6):* replace the failing interval (single-site, pooled or both) by
  randomization inference: the 2.5 % and 97.5 % points of the placebo-effect distribution. Re-test.
- *Power (BDM §3.1):* add +1 pp and +3 pp to the fake impact zone after the fake date and report how often each is
  detected. This states the smallest effect the study can rule out.

**V4. The events are floods.** **Our choice:** a site's POT threshold must exceed the 99th percentile of its
control share on June–August passes (dry-season radar noise). Sites below it are reported as "no detectable
floods". They are counted, not pooled, and never described as "no effect".

**V5. No headline rests on one site.** **Our choice:** the decision words ("more", "less", "no detectable change")
are used only if every leave-one-out estimate (Viechtbauer 2010 leave1out(), already computed) gives the same
decision. Otherwise the result is stated as "depends on site X".

**Order and cost:** V2–V5 run on the laptop (no Earth Engine). V1 needs our per-pixel map for 10 passes, which
is one Earth Engine export per site (harmonic fit of one orbit plus one classified image). GFM layers come from
the free EODC catalogue. Before V1: export ONE site, read its `batch_eecu_usage_seconds`, and give the user the
estimate for 10 before submitting more (memory: compute-budget-rules).

### Amendment 4 to Addendum 6 (FROZEN 2026-12-07, before any run of the new estimator): calibration-regression estimator
**Why:** V3 failed (Amendment 3). Exploratory diagnosis (HANDOVER 2026-12-07): D = zone − control is not additive.
Zones barely flood when controls do, so D tracks flood size and placebo effects follow the flood-size difference
between periods. False positives come mostly from the regression branch, which is chosen by an additivity pre-test.
**Sources read in full:** Stewart-Oaten, Bence & Osenberg 1992 (Ecology 73:1396). Non-additivity: "transform the
data… If the data are multiplicative… transform to logs". Otherwise regress Impact on Control (and other
predictors) on the Before data and compare with the After data. Choosing a test by a preliminary test "is inferior"
(Gans 1981). Alila, Kuraś, Schnorbus & Hudson 2009 (WRR 45, W08416) §3.1–3.2, 4.1, 5.4: in the paired-catchment
method, the expected post-treatment value is predicted from the pre-treatment calibration regression of treatment
on the chronologically paired control (Eq. 1), often on natural-log values. Confidence limits come from the
regression's prediction uncertainty (Draper & Smith). Their frequency-paired alternative needs long series (27–93
post-treatment events); we have about 10, so it is not used. Its point (a change in variance, not only the mean)
is noted as a limitation.
**Estimator (replaces `bacip` Welch/regression switching; no pre-test):**
- Per site and zone, on the POT events (Amendment 1): y = ln(1 + zone %), x = ln(1 + control %) (control = mean of
  valid controls, as before). ln(1 + ·) because shares include 0 (**our choice** of the constant 1 pp).
- Calibration: OLS y = b0 + b1·x on the Before events (removal year dropped). Effect = mean over After events of
  (y − b0 − b1·x), i.e. the mean log-ratio of observed to expected (1 + zone %).
- SE² = s²·(1/n_A + 1/n_B + (x̄_A − x̄_B)²/Sxx_B); t with n_B − 2 df (Draper & Smith prediction of a mean of n_A
  new observations).
- Minimum events: n_B ≥ 5 (a calibration with ≥ 3 residual df; **our choice**), n_A ≥ 3. The 50-pixel and
  zero-variance (s = 0) rules are unchanged. Pooling with `rma` on the log effects, as before.
- Reported for readers as a ratio exp(effect): "floodplain wet share (+1 pp) was X times what the controls
  predicted".
**Validation:** V3 (both designs, same draws, seed, pass mark ≤ 8 %) and V5 are rerun with this estimator. V2 and
V4 are not affected (they do not use the estimator). If V3 still fails, the pre-specified randomization-inference
fix of Amendment 3 applies. The real removals are estimated only after V3 passes.

### Note 1 to Amendment 4 (2026-12-07): V3 result with the calibration estimator; randomization inference (frozen before computing it)
**V3 with Amendment 4** (200 replicates, seed 20261207): single-site 13.2 % (design a, FAIL) and 5.6 % (b, pass).
Pooled: 3.5 % (a, pass), Z1 0.0 % (b, pass), Z2 27.5 % (b, FAIL).
**Diagnosis (exploratory):** calibration residuals over 2015–2025 show significant year effects in 22 % of
control-vs-control pairs (one-way ANOVA by year, the check of Stewart-Oaten et al. 1992; 5 % expected) and trends in
17 %. Local year-to-year shifts make events within a year dependent, so the analytic intervals are too narrow.
Design (b) pooled draws are close to degenerate: most units allow one fake year only (2018), so the 200 draws repeat
2–4 configurations. Its 27.5 % is decided by whether site 736 (SE 0.041) draws 2017 or 2018. It is reported as
failed, as pre-specified.
**Pre-specified fix applied (Amendment 3, V3 "Fail"; BDM 2004 §4.6): randomization inference, on t-statistics.**
- Single site: critical value c₁ = 95th percentile of |effect / se| over the design (a) placebo draws (delta 0).
  The interval is effect ± c₁·se. t-statistics (not raw effects) because sites differ in scale (**our choice**).
- Pooled: c_p = 95th percentile of |μ / se(μ)| over the design (a) pooled placebo draws. The interval is
  μ ± c_p·se(μ). Design (b) draws are not used to set c, because they are near-degenerate.
- **Re-test (out of sample):** sites split at random into two halves (seed 20261208). c₁ is set on half 1 and the
  rejection rate is measured on half 2, and vice versa. Pooled: c_p is set on replicates 0–99 and tested on
  100–199 (design a), and also applied to the design (b) pooled draws. Pass mark ≤ 8 %, as V3. Power is
  recomputed with c₁ and c_p.
**Re-test result (2026-12-07, `src/a6/ri.py`):** c₁ = 3.73. Single-site out-of-sample false positives are 5.6 % and
4.6 % (PASS); design (b) 0.0 %. c_p = 1.90, out of sample 4.0 % and 9.0 % (100 draws each; the binomial 95 % upper
bound at 5 % is about 10 %). c_p is below the analytic Knapp–Hartung t (about 2.1), so the analytic pooled interval
is kept, which is the more conservative choice; this departs from the literal wording above. Design (b) Z2 stays at
27.5 % with any c (one site, 736, decides it).
**Disclosed post-hoc sensitivity:** with the frozen V2 and V4 exclusions applied to the placebo pooling (as in the
real pipeline, where V4 sites are "counted, not pooled"), pooled false positives are 0.0 % in all four
design × zone sets (200 draws each). The pre-specified test did not include these exclusions and is reported as failed.
**Power with c₁:** a single site detects +3 pp only 17–26 % of the time, so single sites are descriptive. Pooled
detects +1 pp in 99–100 % of draws.

### Note 2 to Amendment 4 (2026-12-07): V1 visual check dropped
The V1 visual check (the user marks each radar figure pass/fail; ≥ 8 of 10) is infeasible. The user reported that at
20 m on floodplain strips a few pixels wide, water cannot be told from speckle by eye ("not visible to human eye").
This was decided after seeing one figure (site 473) and before any other V1 result. V1 is decided on the
quantitative pass mark only (median CSI vs DLR and vs LIST ≥ 0.70, or ≥ the DLR-vs-LIST CSI). Sites whose GFM
reference has < 50 flooded pixels are reported as "no flood in reference". If most of the 10 are in that class,
V1 cannot pass as specified, and the result is reported as: the events our method finds at these sites are mostly
not floods visible to GFM.

### V1 result (2026-12-07): FAIL
10 sites (seed 20261205), each on its largest event with a GFM archive acquisition (`data/processed/a6/v1/summary.csv`,
`metrics.csv`; figures in `reports/a6_v1/`).
- In 6 of 10 sites (473, 559, 679, 680, 736, 773), neither DLR nor LIST maps ≥ 50 flooded pixels, so these are "no flood
  in reference". Ours flags 5–24 % of the valid floodplain at those same sites.
- Computable CSIs vs DLR/LIST: 0.885 (495 vs DLR), 0.243 (785 vs DLR), 0.281 (726 vs LIST), 0.022 (531 vs DLR).
  Median 0.26, below the 0.70 mark. The relative rule cannot rescue it: DLR-vs-LIST is computable only at 726 (0.04).
- Ours flags 1–46 × the flooded area of the GFM algorithm that sees the most. Our map agrees with GFM's own TU Wien
  layer (the same algorithm; CSI 0.25–0.78, typically 0.6–0.8 where it floods), so the implementation is faithful.
  The excess is the TU Wien method on these small rivers, which the other two algorithms do not confirm.
  DLR and LIST also disagree with each other wherever either sees flooding.
- **Decision (pre-specified):** "the maps are not fit for purpose. Stop and rethink the classifier before anything
  else." The 66 low-weir sites are not computed. No A6 effect estimate is reported.
- **Cost:** V1 used 132.7 EECU-h (estimate 61; per-site 3–29 h; area-based estimates were up to 4 × low).

## Addendum 7 (agreed 2026-12-09; drafted 2026-12-08, before any new hydraulic run): rebuild the hydraulic model to a checked standard
**Why:** the user wants the model run for every barrier in Spain and shown on the site ("Calcular"). The model as run
has known defects. It must pass the checks below before any number from it is used again.

### Known defects (from research.md and the 08 Dec diagnostics)
- **D1, sections cross ridges.** Sections are straight ±1.5 km lines. At Ribadesella's weir the section crosses a 47 m
  ridge into low ground below the river bed; the 1D model counts it as flow area and the flood bypasses the weir.
  Diagnostic (sections cut at the first ground 10 m above the bed): Villagonzalo unchanged; Ribadesella P 1.0 Δh at
  ~Q2 0.01 → 0.19 m.
- **D2, downstream structures ignored.** The straight bed line runs through structures (Badajoz: 2.4–2.7 m drop at +3.7 km).
- **D3, inline weir method.** Δh < 0 at the weir section in the energy branch (to −0.20 m); a patch failed a synthetic
  test and was reverted. HEC-RAS manual ch. 8 (inline structures) not yet read in full or followed.
- **D4, crest across the floodplain at ground level**, so the weir equation carries floodplain flow at high flows.
- **D5, Sella low-flow artefact** (no-weir water below the bed at 17–30 m³/s).
- **D6, extent fit poor** (IoU 0.08–0.25 vs GFM). Not addressed here; recorded with every result.

### Method
1. **Reference solver: HEC-RAS itself** (USACE, Linux build, RasSteady), run on the same geometry and flows.
   Our solver is kept only if it matches HEC-RAS (check H below); otherwise HEC-RAS results are used.
2. **D3/D4:** read HEC-RAS Hydraulic Reference Manual ch. 8 in full and follow it (weir crest only across the structure,
   energy vs weir flow choice as the manual states). Changes recorded here before they are run.
3. **D1:** ineffective / disconnected flow area as in HEC-RAS: each section ends at the first ground point outward from
   the channel above a set level (the highest modelled no-weir water surface + 2 m), and low ground behind a higher point
   is ineffective until the water overtops it. Cut-level sensitivity: +1, +2, +5 m.
4. **D2:** other barriers within the reach are added as inline weirs (position and height from the inventory, or from
   LiDAR where measured), and the bed line steps at them.
5. Outputs to `data/processed/hydraulics_v2/`; the current outputs are not overwritten.

### Checks (all must pass; set before any run)
- **S, synthetic reaches** (saved as tests in `src/hydraulics/tests/`): prismatic channel, no weir → normal depth
  within 0.01 m of Manning; free weir → upstream level within 0.02 m of the weir equation; Δh ≥ −0.01 m at every section
  for every flow and weir height; a section with a ridge and a disconnected low area gives the same result as the same
  section cut at the ridge.
- **H, HEC-RAS agreement** (Villagonzalo, Ribadesella, Badajoz; central settings; all 25 flows; P 0.5–2.5):
  no-weir water surface within 0.10 m at 95 % of sections; Δh at the weir within 0.10 m or 20 % (whichever is larger)
  in 95 % of cases. Disagreements listed, not averaged away.
- **G, geometry flags per site** (a flagged site is not reported): centreline > 150 m from OSM at > 10 % of sections;
  bed above a bank at > 10 % of sections; section truncated inside the channel; another structure in the reach
  without a known height.
- **R, real-site checks recorded with every result** (not pass/fail): weir step vs LiDAR (check 1), GFM extent IoU (check 2).
- **Pilot before any national run:** 50 random inventory barriers; time per site, share flagged by G.

### Status
AGREED 2026-12-09: the user approved the checks as written. Work starts with S (synthetic tests) and D1 (ridge cut); HEC-RAS install follows once disk space was freed (26 GB free).

### Log
- **2026-12-09, S written** (`src/hydraulics/tests/test_synthetic.py`, 24 cases). Baseline on the unchanged solver:
  S1 pass; S3 pass (on a regular two-floodplain reach; the real-site dips are not reproduced here, so S3 alone does
  not clear D3, which H must settle); S2 fail by 0.025 m; S4 fail.
- **S2 cause, a bug:** the weir crest was sampled on a 1 m grid including both end points, so a 20 m crest counted as
  21 m. Fixed: 0.5 m strips at their midpoints. This also changes v1 results slightly if v1 is rerun.
- **D1 implemented as HEC-RAS levee stations:** `Section(..., connected=True)` (v2 only; v1 default unchanged):
  ground behind a higher point takes no water until the water overtops that point; the solver's lowest level is the
  channel invert, not the section low point (expected to remove D5). The section-end cut (no-weir level + 2 m,
  sensitivity +1/+5 m) is applied in the v2 geometry build, not yet written.
- **After both changes: S 24/24 pass.** Not yet done: D3/D4 (ch. 8), D2, geometry v2, check H, check G, pilot.
- **2026-12-09, D3/D4: what the manual says** (HEC-RAS 5.0 Hydraulic Reference Manual, CPD-69, 2016; read from the
  PDF; User's Manual "Inline Structures" web page for crest entry):
  - Layout (ch. 8 p. 8-3 to 8-6): four sections; the weir sits *between* section 3 (headwater, just upstream; physical
    channel) and section 2 (tailwater, just downstream); ineffective areas at 2 and 3 with 1:1 expansion/contraction
    until overtopped; C/E coefficients from Table 3-2.
  - Crest (User's Manual): stations/elevations of the weir *and embankment* across the section, "filled in down to the
    ground". So a crest at ground level outside the weir is HEC-RAS practice; D4 is not a departure from the manual.
  - Weir flow (5-22, 8-13): Q = C L H^1.5, H = energy head at section 3; crest split into segments, L, H, submergence
    and Q per segment, summed.
  - Submergence (5-22 and 8-12): depth over the weir at section 2 / energy head over the weir at section 3. Broad-
    crested: FHWA (Bradley 1978) curve, Fig. 5-8; ogee: EM 1110-2-1603; **Villemonte only for sharp-crested**.
    Fig. 5-8 digitised by eye from the PDF image (percent submergence: factor): 76: 1.00, 84: 0.985, 88: 0.958,
    90: 0.928, 92: 0.878, 94: 0.82, 96: 0.72, 98: 0.575, 99.4: 0.40, 100: 0.
  - Switch (5-22, 5-25): above 0.95 submergence (default) the headwater is computed by the energy equation.
- **D3/D4 changes (recorded before running):**
  1. Submergence for azudes (broad-crested): Fig. 5-8 curve, linear between the digitised points. Villemonte kept
     only as a sensitivity case (it reduces flow far more: factor 0.48 vs 0.93 at 90 %, so v1 overstated drowned
     weirs).
  2. Layout: the weir lies between the headwater section k (unblocked ground, as surveyed) and the tailwater
     section k+1. Weir branch unchanged (energy at k from the weir equation; ws at k on the unblocked section).
     Energy branch (submergence > 0.95): standard step from k+1 to an internal structure section (section k ground
     with the channel filled to the crest) over L/2, then from it to the unblocked section k over L/2. The reported
     ws at k is the unblocked section's, not the blocked one's (v1 reported the blocked section: suspected D3 cause).
  3. Ineffective areas at k and k+1: not added in this step (a weir spanning the whole channel with ground-level
     embankment has no gate constriction to contract to); revisit if H fails.
  Tests: S as agreed; plus a diagnostic rerun of `check_weir_dip.py` on the three sites (not a result).
- **2026-12-09, results of the D3/D4 changes on S (in order):**
  1. Changes 1-2 as recorded: S2 passed with C 1.44 but S3 failed badly (dh to -1.06 m). Cause found: in the energy
     branch the secant trials did not converge stepping up from the blocked structure section and the solver fell
     back to *critical depth* (2.93 m) although a subcritical balance existed (4.01 m). Likely also the v1 D3 cause.
     Fix (v2 only, `step(..., robust=True)`): if the trials fail or end at/below critical, bisect for the
     subcritical root above critical depth before falling back to critical.
  2. Then, using HEC-RAS's default rule alone (weir unless submergence > 0.95): S3 still failed (dh to -0.40 m) on
     submerged weirs: with the crest at ground level across the floodplain the weir equation ignores floodplain
     friction. Kept v1's rule "energy answer if the weir answer is lower", citing the manual's advice for structures
     at floodplain ground level / high tailwater (5-26, 5-27).
  3. That rule then failed S2 at C 1.71 (energy method 0.03-0.17 m above the lossless weir in free flow). **Decided
     after seeing the test:** the energy floor applies only when the weir is submerged (tailwater above the crest);
     in free flow the weir equation controls, as in HEC-RAS. Check H must confirm this rule; if HEC-RAS differs, H
     decides.
  4. v2 drops the free-flow (no submergence) sensitivity case: HEC-RAS always applies submergence.
  **S 24/24 pass** with: FHWA submergence, v2 layout, robust root, energy floor for submerged weirs only.
- **2026-12-09, D2 rule (recorded before any v2 site run)** (`src/hydraulics/geometry_v2.py`):
  - Candidate structures: LiDAR (MDT02) channel low points; a drop that persists (median of 3 sections above minus
    median of 3 below, reach slope removed) > 0.5 m; the main weir (|pos| <= 150 m) excluded. On FABDEM the same
    test picks mostly noise (7 candidates at Badajoz), so D2 uses LiDAR only.
  - **Modelled as an inline weir only if confirmed** by an OSM waterway=weir/dam within 200 m of the river at that
    position (fetched 2026-12-09: `data/raw/osm/weirs/`). Crest = median low point of the 3 sections above.
  - Unconfirmed candidates are listed with every result; one >= 1.0 m inside the weir's effect reach raises the
    G flag "another structure without a known height".
  - Found: Badajoz +3.65 km, drop 2.28 m, OSM dam 56 m away -> modelled. Villagonzalo: -4.95 km (1.04 m),
    -1.75 km (0.67 m), +6.25 km (0.95 m), none confirmed. Ribadesella: 7 candidates 0.50-0.88 m (steep river,
    riffles likely), none confirmed. OSM weir coverage is thin (1 feature within 10 km at N06 and N10).
  - Bed line: per stretch between modelled structures, Amendment 2 method (fit, lowered by normal depth).
- **2026-12-09, first v2 site runs (diagnostic, not results; `src/hydraulics/run_v2.py`, central settings, MDT02):**
  - Section ends: sections reaching ground at the cut level on both sides: Badajoz 44/159, Villagonzalo 68/159
    (wide flat floodplains within ±1.5 km), Ribadesella 137/140. Open ends act as vertical walls in both models.
  - Found a v2 artefact: the weir effect fell to ~0.1 m then jumped to ~0.8 m between neighbouring flows
    (Badajoz, Ribadesella). Cause: rule 3 above judged "free flow" by the main crest only, so drowned ground-level
    floodplain strips acted as lossless spillways. **Changed after seeing this:** the weir equation alone controls
    only when every strip carrying flow is free; otherwise the higher of weir and energy answers. S still 24/24.
    Effects then fall smoothly with flow and rise with weir height at all three sites.
  - Remaining dh < -0.01 m: Badajoz P 2.0/2.5, one flow (2867 m3/s), 2.9-7.6 km upstream, min -0.087 m (+0.013 m at
    the weir); Villagonzalo P 1.0, one flow (1305 m3/s), 2.2-3.3 km upstream, min -0.02 m. Suspected near-critical
    sections upstream; check H to show whether HEC-RAS does the same. Ribadesella: none.
- **2026-12-10, check H, synthetic reach (HEC-RAS 7.0.2 on a GitHub Windows runner, default inline-weir settings:
  broad-crested, C 1.575, max submergence 0.95):**
  - No-weir water surface: **100 %** of section-flows within 0.10 m of HEC-RAS (pass).
  - Weir effect, free flow (2, 10, 30 m3/s): identical (e.g. 1.366 vs 1.367 m).
  - Weir effect, submerged (60-800 m3/s): **HEC-RAS on default settings gives water LOWER with the weir**: -0.08 to
    -0.17 m at the headwater section, still -0.04 m 500 m upstream. Ours (energy floor): +0.02 to +0.16 m. dh check
    37.5 % (fail as written).
  - So the "lower with the weir" artefact is also produced by HEC-RAS itself with a ground-level crest across the
    floodplain; it is the case the manual warns about (5-26, 5-27).
  - **Not decided (user's call):** which HEC-RAS setting counts for H. Next run adds a third plan per project: the
    same weir with max submergence 0.01 (energy method once submerged, the manual's advice for this case). Both
    HEC-RAS settings will be reported.
- **2026-12-10, first site comparison (48 HEC-RAS runs):** no-weir agreement only 47-70 % (max 1.2-4.2 m). Cause found
  and confirmed: the D1 ridge rule was in our solver but not in the HEC-RAS files. Same sections without the rule:
  Ribadesella **100 % within 0.10 m (max 0.09 m)**. So the standard-step hydraulics match HEC-RAS on real geometry.
- **D1 changed to HEC-RAS's form (so both models see identical geometry):** one levee station per side, at the
  highest point between the channel and the lowest ground cut off from it (`Section(connected="levee")`), written as
  HEC-RAS `Levee=` lines (format from HEC's BaldEagle.g01). S 24/24. Effect on our diagnostics: Villagonzalo P 1.0
  min dh -0.02 -> -0.149 m.
- The max-submergence 0.01 plan (p03) gave results identical to the default (p02) although HEC-RAS stored 0.01 and
  used the right geometry: the setting does not change this inline weir's steady result. Not yet understood.
  - Site projects failed first time: HEC-RAS rejected duplicate station-elevation points (bank point equal to the
    bed where the bed is clamped). Fixed in the writer (dedupe on printed values).
- 2026-12-10, run 8 (levees in HEC-RAS): all 45 site plans hung on a HEC-RAS data-error dialog, "Right levee
  station is less than left bank station". In some sections the one-levee rule had picked a high point inside the
  channel (e.g. a bar). HEC-RAS accepts levees only on the floodplain side of the banks. Fix, applied to both
  models alike so they still see the same geometry: cut-off points and levees are searched outside the channel
  only (the bank point may be the levee). Site diagnostics unchanged (min dh at P1.0: N06 -0.149, N10 -0.003,
  N05 -0.003). The writer now refuses a levee inside the channel; the workflow skips a project's plans if p01 hangs.
- 2026-12-10, run 9 (all 45 site plans + synthetic ran). No-weir agreement within 0.10 m: N06 97.8 %, N10 98.8 %
  (pass); N05 84.3 % (fail). Weir effect at the weir, HEC-RAS default: N06 0.00-0.68, N10 0.32-0.84 (fail). p03
  (MaxSub 0.01) again identical to p02. Two bugs in OUR solver found from the disagreements (fixed, tests 24/24):
  1. The weir-equation search started at the main crest, so the upstream level could never be below the crest even
     where floodplain ground beside the weir is lower (water goes around the weir there). Now starts at the lowest
     point of the crest profile (v2 only). N06 P2.5 at 5.8 m3/s: dh 2.30 -> 0.90 m (HEC-RAS 1.07).
  2. The blocked section used for the energy branch recomputed levees with the channel raised to the crest, so the
     weir itself became a "levee" cutting off the floodplain. Now keeps the original section's levees. Removed a
     +0.6 m jump in our dh from 99 m3/s up (N06 P2.5).
  After both fixes, re-scored against run 9 (N06, N10 geometry unchanged; N05 geometry changed via its second
  structure, needs run 10): weir-effect pass 60.8 %. All 98 failures: ours HIGHER than HEC-RAS (median +0.16 m,
  max +0.96 m), all at drowned flows, where our rule takes the energy answer if it is higher than the weir answer.
  Variant with HEC-RAS's own rule (weir equation unless submergence > 0.95; opt-in energy_floor=False): pass 89.6 %,
  but our model then also gives dh < 0 at the weir in 6.4 % of cases (to -0.135 m), which check S forbids.
  HEC-RAS itself gives dh < 0 at the weir in 35 % of comparisons (high flows). Check H FAILS under both rules
  (95 % needed). Per Method 1, the fallback is HEC-RAS results. Decision put to the user 2026-12-10.
- 2026-12-10, run 10 (N05 with the updated geometry): N05 no-weir agreement fell to 76.3 % (max 8.2 m). Cause, OUR
  solver: at the existing 2.28 m structure (+3.65 km), with the weir search now starting below the crest, the weir
  answer's energy fell below the section's critical energy; ws_from_energy capped the critical-depth search at that
  energy and returned a near-empty section (bed + 0.01 m), and the sections upstream went to 165-171 m. Fix:
  critical depth searched without the cap, so the answer is never below critical depth. Tests 24/24; N06/N10
  unchanged; N05 geometry changed again (sections closed both sides 42 -> 44 of 159). Run 11 pushed for N05.
- 2026-12-10, user decision: use HEC-RAS results for the study (Method 1 fallback, check H failed), after one more run
  to obtain HEC-RAS's energy method for drowned weirs; then redo the study where results change.
  Why p03 = p02: the current HEC-RAS documentation (Hydraulic Reference Manual, inline structures; User's Manual,
  inline structure editor) has no energy switch for inline weirs without gates; submergence only reduces the weir
  coefficient (FHWA curve for broad-crested shape). The "maximum submergence -> energy" rule cited earlier (5-22) is
  for bridge/culvert roadway overflow, not inline weirs. New p03 (recorded before running): the tested weir as raised
  ground in an extra cross-section 45 m below the headwater section (crest profile as ground, same levees and n), no
  inline structure, so HEC-RAS uses the energy equation through it (as the manual describes for drop structures
  modelled with cross sections). Other structures in the reach stay inline weirs. Run 12.
- 2026-12-10, run 12 (p03 = weir as cross-section, energy method): no-weir N05 84.7 % (fail), N06 97.8 %, N10 98.8 %.
  Weir effect at the weir, all 375 site cases: vs HEC-RAS default 61.6 % (HEC-RAS dh < 0 in 36.8 %, to -0.07 m);
  vs HEC-RAS energy (weir as XS) 87.2 %, HEC-RAS dh never < 0 at the weir (min +0.002 m). Of 48 failures, 43 ours
  higher; all at low flows with tall weirs (P >= 1.5), where HEC-RAS levels off at ~0.8-1.1 m.
  Cause (geometry, both models): the crest covered only the modelled channel (width B), but the LiDAR river is
  wider (ground beside the channel 0.3-0.4 m above the bed at all three sites: water surface at survey). The weir
  left a slot at bed level (N10: -20 to -16 m), so water passed beside the crest. Change (recorded before run 13):
  the crest spans bank top to bank top: from each bank station outward until the ground reaches the crest or falls
  > 0.1 m below the highest point so far. Low floodplain beyond the bank top stays a path around the weir. Same span
  in our solver (weir equation and blocked section) and in HEC-RAS (g02, g03), for the tested weir and the other
  structures. Spans now: N10 P2.5 -20 to 56 m (was -16), N06 P2.5 -80 to 76 m (was -56). Tests 24/24.
- 2026-12-10, run 13 (crest bank top to bank top): weir effect vs HEC-RAS energy (weir as XS) 95.7 % of 375 (PASS
  the 95 % mark); HEC-RAS energy dh at the weir never < 0 (min +0.002 m); vs HEC-RAS default 72.8 %. No-weir:
  N06 97.8 %, N10 98.8 % (pass), N05 84.6 % (fail).
  N05 no-weir cause, found at the downstream boundary (normal depth): areas and wetted perimeters identical to
  HEC-RAS's output, conveyance 14 % lower at high flows. HEC-RAS computes overbank conveyance separately for each wet
  stretch separated by dry ground; with that rule ours reproduces HEC-RAS's right-overbank conveyance exactly
  (56,693 at 1,678 m3/s; 35,164 at 982 m3/s) and the left overbank exactly at 982 m3/s (39,844); the left overbank
  at 1,678 m3/s is still 9 % low (not understood). Change: v2 sections use per-wet-stretch overbank conveyance
  (channel lumped, as in HEC-RAS). Tests 24/24. Geometry changes at all three sites (cut level), run 14 needed.
  Noted: at the highest flow (1,840 m3/s) N10 shows dh -0.22 m about 0.9 km upstream of the weir in our model, and
  HEC-RAS's energy run shows -0.23 m there too: a flip between two valid water levels where floodplain ridges go
  under water (1D multiple roots), not a weir effect. Reported with every result, not hidden.
- 2026-12-10, run 14 (per-wet-stretch conveyance): **check H result.** No-weir within 0.10 m: N05 95.9 %, N06
  99.3 %, N10 98.9 % (all pass). Weir effect at the weir vs HEC-RAS with the weir as a cross-section (energy
  method): 359/375 = 95.7 % (pass); vs HEC-RAS inline weir default (weir equation): 277/375 = 73.9 % (fail; HEC-RAS
  default gives dh < 0 at the weir in 36.8 % of cases). The 16 energy-reference failures are all tall weirs
  (P 2.0-2.5) except one; ours mostly higher. NOTE: which HEC-RAS method is the reference was chosen after the
  default failed (the plan says "HEC-RAS itself"); put to the user.
- 2026-12-10, **check G** (`src/hydraulics/check_g.py`, output `data/processed/hydraulics_v2/check_g.csv`):
  G1 0 % at all sites (centreline is OSM by construction). G2 bed above a bank: N05 19.5 %, N06 17.6 % (FLAG, > 10 %;
  excess median 0.20 / 0.69 m, max 0.52 / 1.66 m), N10 3.6 %. G3 cut inside the channel: N05 1 section, N06 4
  (incl. 150 m upstream of the weir, 36 m inside), N10 10 (FLAG at all three). G4: unconfirmed LiDAR steps listed
  (N05 2, N06 3, N10 7); under the agreed D2 rule they are not structures, so not counted as a flag.
  Cause: the channel is a rectangle of fixed photo width B centred on the lowest LiDAR point. Tested (not adopted):
  best-fit placement of the B-wide window lowers G2 only to 17.0 / 13.2 / 1.4 % and clears G3. LiDAR trough width
  (ground within 0.3-0.5 m of the low point) varies 30-260 m along the reaches (medians 70-90 / 70-80 / 40-50 m vs
  B 89.5 / 132.4 / 71.9 m). A per-section channel from LiDAR is a geometry method change: put to the user.
- 2026-12-10, **user decisions**: (1) check H reference = HEC-RAS with the weir as a cross-section (energy method);
  the HEC-RAS inline-weir default (weir equation) is reported alongside as a sensitivity. (2) Channel edges per
  section from LiDAR. Paper source: the user's Downloads holds only the PDF (identical to docs/); no .tex found.
- **Geometry change for G (recorded before run 15)** (`run_v2.lidar_banks`, `geometry_v2.bed_line_stepped`):
  bank stations per section = first crossing, outward from the low point near the OSM centreline, of the low point
  + 0.5 m (linear interpolation, width >= 5 m), replacing the photo width B centred on the low point. Bed lowered by
  the low-flow normal depth for that section's width. Bed line never above the local LiDAR low point (the straight
  line through N06 ran 0.6-1.5 m above the river for 2 km downstream of the weir's own step).
  Check G after: G1 0/0/0 %, G2 0/0/0 %, G3 N05 1 section (pos +7050: OSM line ~130 m from the river, low point
  picked on a terrace), N06 0, N10 0. N05 stays FLAGGED (not reported; it is a check-H site only, same geometry in
  both models). N06 and N10 pass G.
  Our model, new geometry: dh at the weir never < 0; elsewhere dips at high flows (N10 P2.5 to -0.67 m at 842 m3/s,
  850 m upstream, 28 of 3,500 cells < -0.05 m; N06 P2.5 to -0.22 m, 20 of 3,975). Run 15 to see if HEC-RAS shares them.
- 2026-12-10, run 15: all site plans hung on HEC-RAS data errors ("bank station not in station elevation data"):
  with LiDAR-interpolated banks, the Bank Sta line printed more digits (or fewer, :g = 6 significant) than the
  8-character station table. Fix in the writer only (no model change): bank and levee stations written exactly as
  the table prints them. A local validator now checks every geometry file before upload (7,009 sections, 0 bad).
  Run 16 pushed. Meanwhile (v2 solver, central geometry): sensitivity runs (19 settings x 2 sites) and the v2
  calibration test have run; results not reported until H and G pass on this geometry.
- 2026-12-10 (night), **run 16**: all 48 plans finished. Check H FAILS on the new geometry: no-weir within 0.10 m
  N05 68.8 %, N06 94.6 %, N10 88.4 % (all < 95 %). Weir effect vs HEC-RAS energy: N05 100 %, N06 96-100 %,
  N10 76-100 % (P2.5 76 %). N05 cause found: at section k 131 (just overtopping a levee, area jumps 80 -> 799 m2)
  `critical_ws` golden-section search converged onto the jump and returned the midpoint just BELOW it (Fr 6,
  velocity head 75 m); every section upstream then sat at 251 m (HEC-RAS ~169 m). Fix (solver, recorded before
  running): `critical_ws` returns whichever of the bracket ends / midpoint has the lower specific energy.
  Tested first on the frozen run-16 geometry (same sections as HEC-RAS), then a full rerun if it changes the cut.
  Result on frozen run-16 geometry: N05 no-weir 68.8 -> 87.9 %; N06 and N10 unchanged (94.6 / 88.4 %).
- 2026-12-10 (night), **remaining check-H misses explained**: in every flow with misses, HEC-RAS (and usually our
  solver) failed to balance the energy equation somewhere and defaulted to critical depth (HEC-RAS "Critical Water
  Surface" = its water surface). Away from those cells the two models agree to the cm (conveyance equal to 5
  digits). Two differences: (a) where the energy curve has several minima, ours took the global one, often AT a
  levee top; HEC-RAS (Hydraulic Ref. Manual CPD-69 p. 2-15 and App. C-4) takes the lowest-energy minimum that is
  not at a break caused by a levee, and only if all are at breaks the lowest-energy one (N06 k78 Q 2185: ours
  221.92 at the levee 221.915, HEC-RAS 221.18; N10 k95). (b) N10 downstream boundary: HEC-RAS returned critical
  depth instead of normal depth at 7 of 25 flows (e.g. Q 260: normal 1.78 m, HEC-RAS -1.57 m = its critical depth;
  ours is the root of K sqrt(S) = Q). Fixes (recorded before running): (a) `critical_ws` follows the manual rule
  (local minima on the grid, each refined; a minimum within 1.5 grid steps of a levee elevation is a break);
  (b) HEC-RAS downstream boundary = known water surface equal to our normal depth (same start in both models; the
  check is of the step and structure methods, not of the boundary routine).
  After (a) on the frozen geometry: N06 98.3 % (passes); N05 91.7 %; N10 89.9 % (boundary misses need the rerun).
- 2026-12-10 (night), **N05 low flows at the existing structure** (k 116, Q 6-23: ours 0.76-0.91 m below HEC-RAS):
  the crest profile written to both models includes ground BEHIND the section's levees (stations 690-720 and
  1390-1440 at 161.6-162.5 m, behind the right levee at 360 m, 168.9 m). Our weir let water flow over those strips
  at any level; HEC-RAS's answer (163.01 m at Q 6.1) is what the reachable notch at stations 290-300 (162.5 m,
  inside the levee) alone gives. Fix (recorded before running): a crest strip behind a levee of the headwater
  section takes flow only once the energy level is above that levee (as the section's own conveyance does);
  the search starts at the lowest reachable crest point.
  Result: N05 low flows now equal HEC-RAS to 1 cm (163.00 vs 163.01 m at Q 6.1). Frozen-geometry H: N05 94.2 %.
- 2026-12-10 (night), **critical-depth pick refined**: p. 2-15 says "the one with the minimum energy", App. C-4
  "the lowest valid minimum". HEC-RAS's actual picks in run 16 (6 cases with several minima: N05 k131 at Q 336.6,
  439.9, 2867, 3748; N06 k78 Q 2185; N10 k95 Q 1513) all equal the LOWEST-ELEVATION minimum not at a levee break,
  else the lowest-elevation minimum; the lowest-energy rule disagrees at 2 of 6 (N05 k131 Q 336.6, minima 1 mm of
  energy apart, a 5 m slot section; Q 3748). `critical_ws` changed to the lowest-elevation rule (before running).
  Frozen run-16 geometry after this: N05 98.7 %, N06 98.2 %, N10 89.7 % (N10 misses = HEC-RAS boundary fallback).
- 2026-12-10 (night), **run 17** (commit 1cde2a6; all three fixes; full rebuild, so the cut geometry follows the
  fixed solver; HEC-RAS boundary = known WS = our normal depth): 48/48 plans finished. **Check H PASSES**:
  no-weir within 0.10 m N05 99.1 %, N06 99.2 %, N10 98.6 % (>= 95 %); weir effect vs HEC-RAS energy (weir as XS)
  N05 100 %, N06 96-100 %, N10 96-100 % (>= 95 %). HEC-RAS default (inline weir equation) 60-100 %, reported as
  sensitivity only (user decision). Check G (rerun): N06, N10 pass; N05 flagged (G3, 1 section), check-H site only.
  With-weir minus no-weir below -0.05 m anywhere on the reach: ours 0-32 cells of 3,975 / 3,500 per height, HEC-RAS
  (energy) 0-23; never the same cells (1 shared of 116); always at a few flows (N06 465-1305, N10 260-842 m3/s) and
  away from the weir (rise at the weir never < 0 in either model). Read as 1D two-solution flips (both models;
  see critical-depth defaults above), not a weir effect; disclosed in the paper, not removed.
  Sensitivity (19 settings) and calibration rerun with the run-17 solver (old outputs kept in sens_run16/).
