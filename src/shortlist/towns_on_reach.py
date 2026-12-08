"""For each removal, find settlements on the river within REACH_KM upstream and downstream.

Traces the HydroRIVERS network: downstream via NEXT_DOWN, upstream along the main
branch (largest upstream area). The traced reach is buffered by BUFFER_M (HydroRIVERS
is ~500 m resolution) and OSM places inside the buffer are listed with an approximate
along-river distance.
Output: data/processed/removal_towns.csv (one row per removal x town).
"""
import json
from collections import defaultdict

import geopandas as gpd
import pandas as pd

REACH_KM = 5.0
BUFFER_M = 1000
RANK = {"city": 4, "town": 3, "village": 2, "hamlet": 1}

riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_duero_bbox.gpkg").to_crs(25830).set_index("HYRIV_ID")
rem = gpd.read_file("data/processed/duero_removals.gpkg")
rem = rem[rem.snapped.astype(bool)]

ups = defaultdict(list)
for hid, nd in riv.NEXT_DOWN.items():
    if nd:
        ups[nd].append(hid)

with open("data/raw/osm/places.json") as f:
    els = json.load(f)["elements"]
pl = pd.DataFrame([{"osm_id": e["id"], "town": e["tags"].get("name"), "place": e["tags"]["place"],
                    "population": pd.to_numeric(e["tags"].get("population"), errors="coerce"),
                    "lat": e["lat"], "lon": e["lon"]} for e in els])
pl = gpd.GeoDataFrame(pl, geometry=gpd.points_from_xy(pl.lon, pl.lat), crs=4326).to_crs(25830)


def trace(start, direction):
    """Return [(segment_id, cumulative_km_at_segment_start)] up to REACH_KM."""
    out, km, cur = [], 0.0, start
    while cur in riv.index and km < REACH_KM:
        out.append((cur, km))
        km += riv.at[cur, "LENGTH_KM"]
        if direction == "down":
            cur = riv.at[cur, "NEXT_DOWN"]
        else:
            cands = [u for u in ups.get(cur, []) if u in riv.index]
            cur = max(cands, key=lambda u: riv.at[u, "UPLAND_SKM"]) if cands else None
    return out


rows, reaches = [], []
for r in rem.itertuples():
    start = int(r.HYRIV_ID)
    for direction in ("down", "up"):
        segs = trace(start, direction)
        if direction == "up":
            segs = segs[1:] if len(segs) > 1 else []  # own segment counted as downstream side
        if not segs:
            continue
        seg = gpd.GeoDataFrame({"km": [k for _, k in segs]}, geometry=[riv.at[s, "geometry"] for s, _ in segs], crs=25830)
        seg["geometry"] = seg.buffer(BUFFER_M)
        reaches.append({"removal_id": r.removal_id, "direction": "downstream" if direction == "down" else "upstream",
                        "geometry": seg.union_all()})
        hit = gpd.sjoin(pl, seg, predicate="within").sort_values("km").drop_duplicates("osm_id")
        for h in hit.itertuples():
            rows.append({"removal_id": r.removal_id, "direction": "downstream" if direction == "down" else "upstream",
                         "town": h.town, "place": h.place, "population": h.population,
                         "approx_river_km": round(h.km, 1), "town_lat": round(h.lat, 5), "town_lon": round(h.lon, 5)})

gpd.GeoDataFrame(reaches, crs=25830).to_file("data/processed/removal_reaches.gpkg", driver="GPKG")
out = pd.DataFrame(rows)
out.to_csv("data/processed/removal_towns.csv", index=False)
big = out[out.place.isin(["city", "town", "village"])]
print(f"{len(out)} removal-town links; removals with any village+ on reach: {big.removal_id.nunique()}/{len(rem)}")
print("removals with a town/city:", out[out.place.isin(["city", "town"])].removal_id.nunique())
