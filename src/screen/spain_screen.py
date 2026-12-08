"""Spain-wide screen: which removed barriers could carry satellite flood evidence for a town?

Criteria (from the Duero probe: Sentinel-1 sees floods on big rivers, not small ones):
  - removal year 2015-2024 (Sentinel-1 images on both sides; S1 started Oct 2014)
  - upstream catchment >= MIN_KM2 (HydroRIVERS)
  - a settlement (GeoNames) or an official T100 population-risk zone within 5 km along the river
Inputs: DRE Spain removals, MITECO ENRR (all districts), HydroRIVERS Spain clip, GeoNames ES,
        SNCZI T100 population risk (peninsula, simplified)
Output: data/processed/spain_screen.csv (one row per removal that passes, with score)
"""
from collections import defaultdict

import geopandas as gpd
import numpy as np
import pandas as pd

MIN_KM2 = 800
YEARS = (2015, 2024)
REACH_KM, BUFFER_M, SNAP_M, DEDUP_M = 5.0, 1000, 1000, 150

# --- removals: DRE (Spain) + ENRR (all), deduplicated
dre = pd.read_csv("data/processed/dre_removals_spain.csv")
dre = gpd.GeoDataFrame(dre, geometry=gpd.points_from_xy(dre.lon, dre.lat), crs=4326).to_crs(25830)
dre = dre.rename(columns={"name": "dre_name", "year": "dre_year"})[["dre_name", "dre_year", "geometry"]]
dre["dre_id"] = range(len(dre))
en = gpd.read_file("data/raw/enrr/220311_Azudes_demolidos.shp").to_crs(25830)
en = en.rename(columns={"CODIGO": "enrr_id", "NOMBRE": "enrr_name", "CAUCE": "river", "MUNICIPIO": "municipality",
                        "ALTURA__M_": "height_m", "DEMOLICI__": "enrr_year", "DH": "district"})
en = en[["enrr_id", "enrr_name", "river", "municipality", "height_m", "enrr_year", "district", "geometry"]]
j = gpd.sjoin_nearest(en, dre, how="left", max_distance=DEDUP_M, distance_col="match_m").drop(columns="index_right")
j = j.sort_values("match_m").drop_duplicates("enrr_id")
j.loc[j.duplicated("dre_id") & j.dre_id.notna(), ["dre_id", "dre_name", "dre_year"]] = None
rem = pd.concat([j, dre[~dre.dre_id.isin(set(j.dre_id.dropna()))]], ignore_index=True)
rem = gpd.GeoDataFrame(rem, geometry="geometry", crs=25830)
rem["name"] = rem.enrr_name.fillna(rem.dre_name)
rem["year"] = rem.enrr_year.where(rem.enrr_year > 0, rem.dre_year)
rem["sources"] = np.where(rem.enrr_id.notna() & rem.dre_id.notna(), "ENRR+DRE", np.where(rem.enrr_id.notna(), "ENRR", "DRE"))
rem["removal_id"] = [f"ES{i:05d}" for i in range(1, len(rem) + 1)]
print("Spain removals (merged):", len(rem))

# --- snap to HydroRIVERS
riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_spain_bbox.gpkg").to_crs(25830)
riv = riv[["HYRIV_ID", "NEXT_DOWN", "UPLAND_SKM", "DIS_AV_CMS", "LENGTH_KM", "HYBAS_L12", "geometry"]]
rem = gpd.sjoin_nearest(rem, riv[["HYRIV_ID", "UPLAND_SKM", "geometry"]], max_distance=SNAP_M, distance_col="snap_m")
rem = rem.sort_values("snap_m").drop_duplicates("removal_id").drop(columns="index_right")
near = gpd.sjoin(rem[["removal_id", "geometry"]].assign(geometry=rem.buffer(400)), riv[["UPLAND_SKM", "geometry"]], predicate="intersects")
rem["max_upland_400m"] = rem.removal_id.map(near.groupby("removal_id").UPLAND_SKM.max())
rem["snap_ambiguous"] = rem.max_upland_400m >= 5 * rem.UPLAND_SKM
# a big river within 400 m counts if the snap was ambiguous (weir likely on the main channel)
rem["upstream_km2"] = np.where(rem.snap_ambiguous, rem.max_upland_400m, rem.UPLAND_SKM)

dated = rem.year.between(*YEARS)
big = rem.upstream_km2 >= MIN_KM2
print(f"dated {YEARS[0]}-{YEARS[1]}: {dated.sum()} | big river: {big.sum()} | both: {(dated & big).sum()}")
cand = rem[dated & big].copy()

# --- trace reaches (5 km up/down) for candidates
R = riv.set_index("HYRIV_ID")
ups = defaultdict(list)
for hid, nd in R.NEXT_DOWN.items():
    if nd:
        ups[nd].append(hid)


def trace(start, direction):
    out, km, cur = [], 0.0, start
    while cur in R.index and km < REACH_KM:
        out.append(cur)
        km += R.at[cur, "LENGTH_KM"]
        if direction == "down":
            cur = R.at[cur, "NEXT_DOWN"]
        else:
            c = [u for u in ups.get(cur, []) if u in R.index]
            cur = max(c, key=lambda u: R.at[u, "UPLAND_SKM"]) if c else None
    return out


# use the biggest segment within 400 m as the start when the snap was ambiguous
seg_start = {}
for r in cand.itertuples():
    if r.snap_ambiguous:
        c = riv[riv.intersects(r.geometry.buffer(400))]
        seg_start[r.removal_id] = int(c.loc[c.UPLAND_SKM.idxmax(), "HYRIV_ID"])
    else:
        seg_start[r.removal_id] = int(r.HYRIV_ID)
reach = []
for rid, s in seg_start.items():
    for d in ("down", "up"):
        segs = trace(s, d)[(1 if d == "up" else 0):]
        if segs:
            reach.append({"removal_id": rid, "direction": "downstream" if d == "down" else "upstream",
                          "geometry": R.loc[segs].geometry.union_all().buffer(BUFFER_M)})
reach = gpd.GeoDataFrame(reach, crs=25830)
reach.to_file("data/processed/spain_reaches.gpkg", driver="GPKG")

# --- settlements (GeoNames) and official T100 risk on the reaches
gn = pd.read_csv("data/raw/geonames/ES.txt", sep="\t", header=None, usecols=[1, 4, 5, 6, 7, 14],
                 names=["town", "lat", "lon", "fclass", "fcode", "population"], quoting=3)
gn = gn[gn.fclass == "P"]
gn["place"] = np.select([gn.population >= 20000, gn.population >= 2000, gn.population > 0 | gn.fcode.str.startswith("PPLA")],
                        ["city", "town", "village"], "hamlet")
gn = gpd.GeoDataFrame(gn, geometry=gpd.points_from_xy(gn.lon, gn.lat), crs=4326).to_crs(25830)
hit = gpd.sjoin(gn[gn.place != "hamlet"], reach, predicate="within")
rank = {"city": 3, "town": 2, "village": 1}
hit["prank"] = hit.place.map(rank)
best = hit.sort_values(["prank", "population"], ascending=False).drop_duplicates("removal_id").set_index("removal_id")
t100 = gpd.read_file("data/raw/t100/riesgo_poblacion_t100_pb_simpl.gpkg")
rk = gpd.sjoin(reach, t100[["NOM_MUNICI", "NUM_AFE_ZI", "DEMARCACIO", "geometry"]], predicate="intersects")
people = rk.groupby("removal_id").NUM_AFE_ZI.sum()
munis = rk.groupby("removal_id").NOM_MUNICI.agg(lambda s: ", ".join(sorted(set(s))))

cand["town"] = cand.removal_id.map(best.town)
cand["place"] = cand.removal_id.map(best.place)
cand["town_pop"] = cand.removal_id.map(best.population)
cand["people_t100"] = cand.removal_id.map(people).fillna(0)
cand["t100_municipalities"] = cand.removal_id.map(munis)
cand = cand[cand.town.notna() | (cand.people_t100 > 0)]

ll = cand.to_crs(4326)
cand["lat"], cand["lon"] = ll.geometry.y.round(5), ll.geometry.x.round(5)
cand["stakes"] = 0.7 * np.clip(np.log10(1 + cand.people_t100) / 4, 0, 1) + 0.3 * cand.place.map({"city": 1, "town": .8, "village": .5}).fillna(0)
cand["observable"] = np.clip((np.log10(cand.upstream_km2) - np.log10(MIN_KM2)) / 1.3, 0, 1)
cand["years_after"] = 2026 - cand.year
cand["after_window"] = np.clip((cand.years_after - 1) / 6, 0, 1)
cand["score"] = (0.5 * cand.stakes + 0.3 * cand.observable + 0.2 * cand.after_window).round(3)
cols = ["removal_id", "name", "year", "river", "district", "municipality", "town", "place", "town_pop", "people_t100",
        "t100_municipalities", "upstream_km2", "height_m", "sources", "snap_ambiguous", "lat", "lon", "score"]
cand = cand.sort_values("score", ascending=False)[cols]
cand.to_csv("data/processed/spain_screen.csv", index=False)
print("pass all criteria:", len(cand))
