# Feature Specification: Basin flood story: before and after dam removal

**Feature Branch**: `001-basin-flood-story`
**Created**: 2026-11-20
**Status**: Clarified
**Input**: "Take a basin in Spain, find all the dams that were removed, find the
extreme weather events, and use satellite images from those dates to compare
flooding before and after removal. Tell the story of the impact."

## Context and what we already know (2026-11-20)

- **Removal records.** Dam Removal Europe (DRE) publishes a Google My Maps
  of removals across Europe. We downloaded it as KML: 9,190 removals with
  coordinates, about **1,019 of them in Spain** (parsed into
  `data/processed/dre_removals_spain.csv`). The records give a name, a year
  and a point, but no height, type or river name. 182 Spanish records have
  no year.
- MITECO also publishes an official layer, "Azudes y pequeñas presas
  obsoletas demolidas" (ENRR), with 621 removals from 2000 to 2021. Its
  download server (`gis.miteco.gob.es`) reset our connection, so it still
  needs a manual download or a second attempt. The 2000–2019 DRE records
  for Spain look like they come from this same layer: both have 74 records
  with no date.
- **Where the Spanish removals are**, by HydroBASINS level-4 basin (a rough
  grouping; the official district boundaries are still to be obtained):

  | Area | Removals | 2015–19 | 2020–25 |
  |---|---|---|---|
  | Cantabrian coast (Galicia to Basque Country, many small rivers) | 574 | 51 | 318 |
  | Duero | 268 | 11 | 74 |
  | Mediterranean group (Ebro + Catalonia + Júcar, still mixed) | 103 | 26 | 35 |
  | Tajo | 40 | 9 | 7 |
  | Guadalquivir / Guadiana | 33 | 0 | 20 |

- Some removed "barriers" are gauging-station weirs, fords or bridges.
  They must be tagged by type, because their flood effect differs from a
  weir's.
- **Physics expectation.** Removing a weir mostly lowers water levels and
  flood extent upstream of it, over a short distance, and the effect is
  strongest in small and medium floods. Downstream effects are usually
  small. The comparison should therefore centre on the reach
  **immediately upstream** of each removal.

## User Scenarios & Testing

### User Story 1: Removal inventory for the chosen basin (Priority: P1)

A single, clean list of every removed barrier in the basin, with a type,
removal year, height (where known), river name, and its position snapped
to the river. Each record says which sources it came from (DRE, MITECO
ENRR, basin authority).

**Why this priority**: every later step depends on knowing where and when
removals happened.

**Independent Test**: open the list on a map. Spot-check 20 records against
before-and-after aerial photos (PNOA historic) to confirm the barrier was
there before and is gone after.

**Acceptance Scenarios**:
1. **Given** the DRE and MITECO sources, **When** they are merged,
   **Then** duplicates within 100 m and with the same year are collapsed
   into one record that lists both sources.
2. **Given** a record with no year, **When** the year can't be recovered
   from another source, **Then** the record is kept but marked "unusable for
   before/after".

### User Story 2: Flood event catalogue (Priority: P1)

A list of significant flood events in the basin, each with a date, the
affected rivers, and a size: the peak flow at the nearest gauge and its
return period. Events come from gauge records (ROEA yearbooks / SAIH),
Copernicus EMS activations, EM-DAT and news reports.

**Why this priority**: we can only compare like with like if we know how
big each event was.

**Independent Test**: for each removal site, list its events before and
after the removal, with their peak flows.

**Acceptance Scenarios**:
1. **Given** a removal site, **When** its nearest representative gauge is
   found, **Then** the site is linked to that gauge, with the distance and
   the share of catchment area the two have in common.
2. **Given** an event, **When** its peak flow is known, **Then** it
   carries a return-period class (for example <2 yr, 2–5 yr, 5–10 yr, >10 yr).

### User Story 3: Satellite flood comparison at removal sites (Priority: P2)

For each removal site that has at least one pair of similar-sized events,
one before and one after the removal: a flood-extent map for each event, the
flooded area within a fixed window upstream and downstream, and the same
measurement at a control reach that had no removal.

**Why this priority**: this is the core evidence for the story.

**Independent Test**: for 3 sites, a person can look at the paired images
and masks and agree that the flood outline is right.

**Acceptance Scenarios**:
1. **Given** an event date, **When** imagery is searched, **Then**
   Sentinel-1 radar within ±3 days of the peak is preferred, then
   Sentinel-2 or Landsat if they are cloud-free. Each image stores its
   time from the peak.
2. **Given** a flood mask, **When** it is compared with a Copernicus EMS
   map of the same event, **Then** the agreement score is recorded.
3. **Given** a removal from before 2015, **When** there is no Sentinel
   coverage, **Then** Landsat or JRC Global Surface Water is used and the
   coarser 30 m resolution is noted.

### User Story 4: The story (Priority: P2)

A page for local mayors and residents: a basin map of the removals, 2–4
featured sites with before/after image pairs, a plain-language summary of
what changed (or didn't), and a "how sure are we" note for each claim.

**Independent Test**: a reader with no technical background can say, for
each featured site, what changed and how confident we are.

### User Story 5: Hydraulic model at 1–2 sites (Priority: P3, optional)

For the best 1–2 sites, a 2D flood model (Iber or LISFLOOD-FP) built from
IGN LiDAR and gauge flows. The same flood is run with and without the weir,
and the model is checked against an observed satellite flood extent.

**Why this priority**: it turns before-and-after evidence into cause and
effect, but it needs channel and weir geometry that may not be available.

### Edge Cases

- A removal sits on a river too narrow to see at 10 m resolution (most
  small rivers): the site is kept in the inventory but marked "not
  observable by satellite". Gauges are its only evidence.
- Several removals on the same reach in the same year are treated as one
  intervention.
- Other works on the same reach in the same period (dykes, river
  restoration, dredging) would confound the comparison. Check for them and
  flag them.
- Flooding caused by an upstream reservoir release, not by rain: tag it
  from the gauge or reservoir data where possible.

## Requirements

### Functional Requirements

- **FR-001**: Merge removal records from DRE and MITECO ENRR (and basin
  authority lists if found), with deduplication, source tags and type
  classification.
- **FR-002**: Snap each removal to the river network and record its
  upstream catchment area.
- **FR-003**: Build an event catalogue from gauge peak flows plus
  Copernicus EMS and EM-DAT, each event with a date, a size and a
  return-period class.
- **FR-004**: For each site, select before/after event pairs of matching
  size, plus a control reach (similar river, no removal within a set
  distance).
- **FR-005**: Find and process satellite imagery near each event peak into
  flood masks (Sentinel-1 first), storing the source, the time from the peak
  and a quality flag.
- **FR-006**: Validate the flood masks against Copernicus EMS maps where
  they exist, and report the agreement.
- **FR-007**: Compute the flooded area in fixed upstream/downstream windows
  for each site, event and control, and record the change between before
  and after.
- **FR-008**: Produce the story page and a per-site evidence table.
- **FR-009**: Phase gate: each user story produces its outputs and a short
  review note before the next one starts.

### Key Entities

- **Removal**: id, name, sources, type, year, height, river, snapped
  location, catchment area, observable-by-satellite flag.
- **Gauge**: id, network, location, catchment area, flow record period.
- **Flood event**: date, peak flow per gauge, return-period class,
  sources (gauge / EMS / EM-DAT).
- **Scene**: sensor, acquisition time, time from peak, cloud/quality flag.
- **Flood mask**: scene, method, agreement with EMS, flooded area per
  window.
- **Site comparison**: removal, event pairs, control reach, change in
  flooded area, confidence.

## Success Criteria

- **SC-001**: Inventory of removals for the basin with ≥90% of records
  having a year and type. Spot-check: ≥18/20 records confirmed in historic
  aerial photos.
- **SC-002**: 5–8 shortlisted town sites, each with at least one matched
  before/after flood pair that satellite imagery can observe (or gauge
  evidence where it can't).
- **SC-003**: Flood masks agree with Copernicus EMS maps at IoU ≥ 0.6
  where both exist.
- **SC-004**: The story page states every claim with its evidence and a
  confidence level, including null results.
- **SC-005**: Phases 1–4 (US1–US4) run on free tools only.

## Clarifications

### Session 2026-11-20
- Q: Which basin? → A: **Duero** (recommendation accepted).
- Q: Who is the audience? → A: **Local mayors and residents** who believe
  flooding gets worse after a dam is removed. The story is about **towns**.
- Q: Every removal, or a selection? → A: **A shortlist.** Pick the
  removals with the most at stake and the clearest story: those close to
  towns, especially where a town sits upstream or downstream of a removal.
- Q: What counts as "flood impact"? → A: Flooding **in and around towns**
  (built-up area flooded, plus water levels at the nearest gauge). The
  fixed 2 km upstream/downstream windows are kept only as a check.

### Consequences for the stories
- US1 still builds the full Duero inventory, because the shortlist is
  chosen from it. Satellite work (US3) and the story (US4) cover the
  **shortlisted sites only**.
- A new step after US2 ranks removals on four things:
  - whether a town lies within a few km upstream or downstream;
  - whether the town is in an official flood-risk area (ARPSI / SNCZI
    flood-hazard maps);
  - whether the river is wide enough for satellites to see;
  - whether there are matched before/after floods and a nearby gauge.
  The top 5–8 go forward.
- Selection must not decide the answer. Sites are shortlisted on how much
  is at stake and how good the data is, never on the result. A site where
  flooding got worse is reported just as prominently as the others.
- The story page is written in plain Spanish (with an English version):
  one page per town, with before/after images of the town in floods of the
  same size, and a short "what this does and doesn't show" note.

## Assumptions

- The DRE map and the MITECO ENRR layer together are the most complete
  removal list available. Basin authority lists will be added if found.
- Sentinel-1 (from late 2014) is the main sensor. Removals before about
  2016 get a weaker, Landsat-based comparison.
- We already have the How Many Dams code (registry merging, imagery
  pulls, water masks, review pages), and it can be adapted.
