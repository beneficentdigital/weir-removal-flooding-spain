# Data behind the write-up figures

Made by `python3 src/story/export_writeup_data.py` from the files in `data/processed/` (and the ROEA yearbook for the
gauge tables). All values are as computed. None is an effect estimate from the satellite pipeline, which did not
pass validation.

## hydraulics_level_vs_flow.csv
1D steady with/without-weir model (analysis-plan.md Addendum 3), central settings: weir coefficient 1.575, Manning n
0.040 channel / 0.045 floodplain, Villemonte submergence. Sites: Badajoz and Villagonzalo (Guadiana), Ribadesella (Sella).
| column | meaning |
|---|---|
| case, weir_height_m | "no weir" (0) or the weir height modelled. Heights are uncertain; the write-up uses 0.5 and 1.0 m |
| flow_m3s | modelled flow (25-step sweep) |
| level_at_weir_m, level_500m_up_m, level_1km_up_m | water surface (m above sea level) at the first section upstream of the weir, about 500 m and about 1 km upstream |
| rise_* | that level minus the no-weir level at the same flow and place (m) = what the weir adds |
Flow markers for the write-up: 2-year flood from gauge records, Badajoz 263 m³/s, Villagonzalo 72 m³/s, Ribadesella 161 m³/s.

## hydraulics_long_profile.csv
Water surface along the whole modelled reach (chainage_m: negative = upstream of the weir, 0 = weir), bed level
(`bed_m`), for no weir and weirs of 0.5 m and 1.0 m, at every flow in the sweep.

Caveats (write-up section "What a weir does to a flood"): FABDEM terrain, uncalibrated roughness, simplified
channel. Modelled flood extents were too small. Read the rises as upper values. Terrain-derived values inherit
FABDEM's CC BY-NC-SA 4.0 licence.

## v1_map_check_by_site.csv
V1 map check, 10 random sites (seed 20261205), each on its largest event with a GFM archive pass. Pixels are
eligible floodplain in the site's zones, valid in both maps, outside GFM's exclusion mask and reference water.
`*_flooded_px` / `*_flooded_pct` are flooded pixels and the share of pixels judged. CSI is the critical success index
(blank where the reference has fewer than 50 flooded pixels). `no_flood_in_reference` is true where neither DLR nor
LIST mapped 50 or more flooded pixels. `control_flooded_pct_ours` is the control-river flooded share in our map
that made this pass the site's largest event.

## placebo_false_alarms.csv
Fake removals (placebos), 200 replicates. `share_flagged` at `added_effect_pp` = 0 is the false-alarm rate (pass
mark ≤ 8 %). At +1 or +3 it is the power to detect a real change of that many percentage points. Design a uses one
control river as a fake impact zone; design b uses the real zones in pre-removal years only. Two methods: the
original, and Amendment 4 before its randomization-inference fix.

## placebo_ri_retest.csv
Amendment 4 with randomization inference. `c` is the critical value set on one half of the placebos; `reject` is
the false-alarm rate on the other half, or power for rows starting "power".

## gauge_flow_ratios_by_year.csv
Median daily ratio of the candidate gauge's flow to its neighbour's, per hydrological year (October–September) and
flow class (thirds of the neighbour's flow). Pairs: Cistierna 2103 / Riaño outlet 2102 (weir removed 2010) and
Villamanín 2098 / León 2115 (dam 2011, weir 2012). Source: CEDEX/MITECO ROEA yearbook.

## gauge_stage_at_fixed_flow.csv
Median gauge water level (m, local gauge datum) on days with flow within ±15 % of fixed flows (the 20th, 50th, 90th
and 99th percentiles), per hydrological year. ROEA flows are computed from level by the station's rating curve, so
this table only shows changes in the rating.
