# Constitution: Dam Removal & Flooding (Spain)

**Version**: 1.0.0 | **Ratified**: 2026-11-20

The question: for one Spanish river basin, what happened to flooding near
dams and weirs after they were removed? These principles are fixed. The plan
and the tasks must follow them, never the other way round.

## Principles

1. **Say what the evidence supports, and nothing more.** Before-and-after
   comparisons are confounded by storm size. Every result must be compared
   on events of similar size (or normalised for flow), and checked against
   at least one control reach where nothing was removed. We only claim
   "the removal caused this" when a hydraulic model run for that site backs
   it up. A null result ("no measurable change") is still a valid finding
   and gets reported as one.

2. **Official sources first.** Use official definitions and inventories
   (MITECO ENRR removals, basin authority gauge networks (SAIH/ROEA),
   SNCZI flood-hazard maps, Copernicus EMS) before building our own. Check
   what already exists, here and in `howmanydamsinspain`, before saying data
   is missing.

3. **Free and open by default.** Use open data (Sentinel-1/2, Landsat, JRC
   Global Surface Water, IGN LiDAR, gauge records) and open models (for
   example, Prithvi-EO-2.0 fine-tuned on Sen1Floods11). GPU work runs on
   Kaggle or Colab, not on the laptop. Paid tools are optional, small, and
   proposed with their cost.

4. **Stream data, don't store it, and make every pipeline resumable.** Disk
   space is tight. Read rasters remotely (`/vsicurl/`, STAC, Earth Engine).
   Cache only small, derived outputs. Every pull can stop and restart.
   Probe the worst-case unit before a full run.

5. **Every number traces back to its source.** Each removal, event, image
   and flood mask records where it came from, its date, and how it was
   derived. Results can be traced back to raw inputs.

6. **Phase-gated.** Each phase must produce something usable on its own,
   and the next phase starts only after the current one has been reviewed:
   inventory, then events, then satellite comparison, then the story, then
   the optional hydraulic model.

7. **Licences checked before anything is published.** Credit MITECO, IGN,
   Copernicus and DRE as their terms require. Don't publish derived
   coordinates until the licence is confirmed.

## Locked decisions

- Repo: `beneficentdigital/dam-removal-floods` (private). Local folder:
  `~/dam-removal-floods`.
- Code reuse: borrow from `beneficentdigital/dam-removal (the How Many Dams repo)` instead of
  rewriting (registry consolidation, imagery pulls, NDWI/water detection,
  review tooling).
