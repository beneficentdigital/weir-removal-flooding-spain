"""Snap Duero removals to HydroRIVERS and add catchment area, mean flow and a width estimate.

HydroRIVERS only has rivers with >10 km2 catchment and is ~500 m resolution, so the
snap distance is recorded and anything >1 km away is flagged, not forced.
Width estimate: hydraulic-geometry rule of thumb w ~ 2.7 * Q_mean^0.5 (rough, for ranking only).
"""
import geopandas as gpd
import numpy as np

MAX_SNAP_M = 1000

rem = gpd.read_file("data/processed/duero_removals.gpkg")
riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_duero_bbox.gpkg").to_crs(25830)
riv = riv[["HYRIV_ID", "NEXT_DOWN", "MAIN_RIV", "UPLAND_SKM", "DIS_AV_CMS", "ORD_STRA", "LENGTH_KM", "geometry"]]

j = gpd.sjoin_nearest(rem, riv, how="left", max_distance=MAX_SNAP_M, distance_col="snap_m")
j = j.sort_values("snap_m").drop_duplicates("removal_id").sort_values("removal_id")
j = j.drop(columns="index_right")
# Width is not estimated: rule-of-thumb hydraulic geometry badly underestimates wide Spanish rivers.
j["snapped"] = j.HYRIV_ID.notna()
# Flag ambiguous snaps: a much bigger river (>=5x upstream area) within 400 m of the point.
near = gpd.sjoin(rem[["removal_id", "geometry"]].assign(geometry=rem.buffer(400)), riv[["UPLAND_SKM", "geometry"]], predicate="intersects")
biggest = near.groupby("removal_id").UPLAND_SKM.max().rename("max_upland_400m")
j = j.merge(biggest, on="removal_id", how="left")
j["snap_ambiguous"] = j.max_upland_400m >= 5 * j.UPLAND_SKM
j = j.rename(columns={"UPLAND_SKM": "upstream_km2", "DIS_AV_CMS": "mean_flow_m3s", "ORD_STRA": "strahler"})
j.to_file("data/processed/duero_removals.gpkg", driver="GPKG")
j.drop(columns="geometry").to_csv("data/processed/duero_removals.csv", index=False)

print("ambiguous snaps:", int(j.snap_ambiguous.sum()))
print(f"snapped {j.snapped.sum()}/{len(j)} within {MAX_SNAP_M} m; median snap {j.snap_m.median():.0f} m")
