# Project history

A dated record of what was done, what failed and why. The full decision record is in
`specs/001-basin-flood-story/analysis-plan.md` (frozen plans) and `research.md` (findings, sections A–Q).

## 2026-11-20: start, inventory, gauges
- Spec Kit project; constitution in `.specify/memory/constitution.md`.
- Removals: the Dam Removal Europe KML parsed to 9,190 European rows, 1,019 in Spain. The ENRR removals layer was
  downloaded by browser (the MITECO geoportal refused scripted requests).
- Duero inventory: 269 removals (187 in both sources, 81 DRE only, 1 ENRR only). 29 have a town within 5 km along the river.
- ROEA gauge yearbook (Duero, 218 stations, to 2021-22). Gap: SAIH real-time data keeps only about 3 months, so
  2022–24 removals have no "after" gauge data.
- First Sentinel-1 water rule and storm pairing; false-alarm control on dry land (research.md, early sections).

## 2026-11-21 to 2026-11-28: flood maps, GFM, hydraulics, LiDAR
- Methods moved to published ones, each read in full before use.
- Addendum 2: Copernicus GFM flood frequency at 5 towns. No usable answer: few flooded passes, and the GFM
  algorithm changes in April 2024 (research.md F).
- Addendum 3: 1D with/without-weir hydraulic model at 5 towns, 3 usable (research.md G–I). The weir's effect fades
  at flood flows. Extent checks against GFM and SNCZI T100 were poor (FABDEM terrain, uncalibrated).
- Addendum 5: before/after LiDAR of the river bed. Stopped on 2026-12-03: about 2,600 manual downloads and about 300 GB.

## 2026-12-03 to 2026-12-05: national comparison (Addendum 6)
- Own flood maps with the TU Wien Bayesian method in Earth Engine (pilot IoU 0.65 against GFM's TU Wien layer).
- 180 ENRR removals from 2016–2021, 109 eligible; impact zones and paired control rivers; events by peaks-over-threshold (Amendment 1).
- 43 sites computed (all eligible weirs over 2 m plus the case-study sites). Earth Engine quota was the bottleneck:
  the project exceeded its monthly quota and entered restricted mode.
- Bug fixed: 18 % of passes were dropped when two orbits passed on the same day (`passes.wide_to_long`); sites rebuilt from raw exports.
- Gauge-first case studies (Amendment 2): only 1 of 4 sites estimable; gauged "floods" on these rivers are mostly in-bank.
- Decision: no result to be reported until the method passes validation.

## 2026-12-07: validation and the statistics fix
- Amendment 3 (validation V1–V5) frozen.
- V3 placebo test failed (13 % false positives). Cause: zone minus control is not additive, and there are local year effects.
- Amendment 4: paired-catchment calibration estimator (Alila et al. 2009) plus randomization inference. Out-of-sample
  false positives are about 5 %.
- V1 (flood maps against GFM DLR and LIST at 10 random sites): **failed**. The analysis stopped as pre-specified, and
  the 66 low weirs were not computed.

## 2026-12-08: gauges and write-up
- Spain-wide screen for gauges inside a removed weir's backwater: 2 of 536 dated removals qualify. Neither shows a
  change at medium or high flows (research.md Q).
- Write-up and preparation for open release.
