"""Pick control reaches per site, by the rules in specs/001-basin-flood-story/analysis-plan.md.

Candidates: HydroRIVERS segments 10-40 km (straight line) from the site, catchment 0.5-2x the site's,
no known removal (DRE or ENRR, any year) within 10 km. Each candidate's reach = 5 km down + 5 km up
(main branch), buffered 1 km. Eligible floodplain (same mask as the site) is measured in Earth Engine
and must be 0.5-2x the site's. Keep the 2 closest in catchment area, at least 10 km apart.
Output: data/processed/control_reaches.gpkg
"""
import os
from collections import defaultdict

import ee
import geopandas as gpd
import numpy as np
import pandas as pd

ee.Initialize(project=os.environ["EE_PROJECT"])
sites = pd.read_csv("data/processed/picked_sites_v2.csv")
curves = pd.read_csv("data/processed/s1_curves.csv")
riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_spain_bbox.gpkg").to_crs(25830)
R = riv.set_index("HYRIV_ID")
ups = defaultdict(list)
for h, nd in R.NEXT_DOWN.items():
    if nd:
        ups[nd].append(h)

dre = pd.read_csv("data/processed/dre_removals_spain.csv")
allrem = gpd.GeoSeries(gpd.points_from_xy(dre.lon, dre.lat), crs=4326).to_crs(25830)
enrr = gpd.read_file("data/raw/enrr/220311_Azudes_demolidos.shp").to_crs(25830).geometry
allrem = gpd.GeoDataFrame(geometry=pd.concat([allrem, enrr], ignore_index=True), crs=25830)


def reach_geom(start):
    segs, km, cur = [], 0.0, start
    while cur in R.index and km < 5:
        segs.append(cur); km += R.at[cur, "LENGTH_KM"]; cur = R.at[cur, "NEXT_DOWN"]
    km, cur = 0.0, start
    while km < 5:
        c = [u for u in ups.get(cur, []) if u in R.index]
        if not c:
            break
        cur = max(c, key=lambda u: R.at[u, "UPLAND_SKM"]); segs.append(cur); km += R.at[cur, "LENGTH_KM"]
    return R.loc[list(dict.fromkeys(segs))].geometry.union_all().buffer(1000)


gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
hand = ee.Image("MERIT/Hydro/v1_0_1").select("hnd")
slope = ee.Terrain.slope(ee.Image("NASA/NASADEM_HGT/001").select("elevation"))
built = ee.ImageCollection("ESA/WorldCover/v200").first().eq(50)
eligible = gsw.lt(80).And(hand.lt(10)).And(slope.lt(5)).And(built.Not()).multiply(ee.Image.pixelArea().divide(1e4))

pts = gpd.GeoDataFrame(sites, geometry=gpd.points_from_xy(sites.lon, sites.lat), crs=4326).to_crs(25830)
out = []
for s in pts.itertuples():
    near = riv[riv.intersects(s.geometry.buffer(400))]
    seg = near.loc[near.UPLAND_SKM.idxmax()]
    up0 = seg.UPLAND_SKM
    c = curves[curves.site_id == s.site_id]
    site_elig = (c.upstream_eligible_ha.fillna(0) + c.downstream_eligible_ha.fillna(0)).median()
    d = riv.geometry.distance(s.geometry)
    cand = riv[(d >= 10000) & (d <= 40000) & riv.UPLAND_SKM.between(0.5 * up0, 2 * up0)].copy()
    if cand.empty:
        print(s.site_id, "no candidates"); continue
    near_rem = gpd.sjoin(cand[["HYRIV_ID", "geometry"]].assign(geometry=cand.geometry.centroid.buffer(10000)),
                         allrem, predicate="intersects").HYRIV_ID.unique()
    cand = cand[~cand.HYRIV_ID.isin(near_rem)]
    cand["area_gap"] = np.abs(np.log(cand.UPLAND_SKM / up0))
    cand = cand.sort_values("area_gap")
    kept = []
    for cnd in cand.itertuples():
        if len(kept) == 2:
            break
        if any(cnd.geometry.centroid.distance(k["start_pt"]) < 10000 for k in kept):
            continue
        g = reach_geom(cnd.HYRIV_ID)
        if allrem.intersects(g).any():
            continue
        e = gpd.GeoSeries([g], crs=25830).to_crs(4326).iloc[0]
        ha = eligible.reduceRegion(ee.Reducer.sum(), ee.Geometry(e.__geo_interface__), 30, maxPixels=1e9).getInfo()
        ha = list(ha.values())[0] or 0
        if 0.5 * site_elig <= ha <= 2 * site_elig:
            kept.append({"site_id": s.site_id, "site_town": s.site_town, "control_n": len(kept) + 1,
                         "start_hyriv": cnd.HYRIV_ID, "upland_km2": round(cnd.UPLAND_SKM, 1),
                         "site_upland_km2": round(up0, 1), "eligible_ha": round(ha, 1), "site_eligible_ha": round(site_elig, 1),
                         "dist_km": round(cnd.geometry.distance(s.geometry) / 1000, 1),
                         "start_pt": cnd.geometry.centroid, "geometry": g})
    print(s.site_id, s.site_town, "controls:", len(kept), flush=True)
    out += kept

g = gpd.GeoDataFrame([{k: v for k, v in o.items() if k != "start_pt"} for o in out], crs=25830)
g.to_file("data/processed/control_reaches.gpkg", driver="GPKG")
print(g.drop(columns="geometry").to_string(index=False))
