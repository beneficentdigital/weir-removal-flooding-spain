"""Catchment-average ERA5-Land daily rainfall for candidate removals, via Google Earth Engine.

Catchment = union of HydroBASINS level-12 units (WWF/HydroSHEDS/v1/Basins/hybas_12) that hold the
removal's HydroRIVERS segment and every segment upstream of it. Daily mean precipitation over that
polygon is pulled one year at a time (one Earth Engine call per year, all catchments at once).

Usage: python src/events/rainfall.py [removal_id ...]   (default: removals with a town or T100 zone)
Cache : data/raw/era5land/rain_<year>.csv (resumable: delete a year to refetch; current year always refetched)
Output: data/processed/rain_daily.csv  (date, removal_id, rain_mm, rain_3d_mm, rain_5d_mm)
"""
import os
import sys
from collections import defaultdict

import ee
import geopandas as gpd
import pandas as pd

PROJECT = os.environ["EE_PROJECT"]  # your Earth Engine Cloud project (env EE_PROJECT)
FIRST_YEAR = int(os.environ.get("FIRST_YEAR", 1984))
CACHE = "data/raw/era5land"
os.makedirs(CACHE, exist_ok=True)


def catchment_l12_ids(rem):
    riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_duero_bbox.gpkg").set_index("HYRIV_ID")
    ups = defaultdict(list)
    for hid, nd in riv.NEXT_DOWN.items():
        if nd:
            ups[nd].append(hid)
    out = {}
    for r in rem.itertuples():
        stack, seen = [int(r.HYRIV_ID)], set()
        while stack:
            h = stack.pop()
            if h in seen or h not in riv.index:
                continue
            seen.add(h)
            stack.extend(ups.get(h, []))
        out[r.removal_id] = sorted({int(riv.at[h, "HYBAS_L12"]) for h in seen})
    return out


def main():
    ee.Initialize(project=PROJECT)
    rem = gpd.read_file("data/processed/duero_removals.gpkg")
    if len(sys.argv) > 1:
        ids = set(sys.argv[1:])
    else:
        towns = pd.read_csv("data/processed/removal_towns.csv")
        risk = pd.read_csv("data/processed/removal_flood_risk.csv")
        ids = set(towns[towns.place.isin(["city", "town"])].removal_id) | set(risk.removal_id)
        if os.path.exists("data/processed/picked_sites.csv"):
            ids |= set(" ".join(pd.read_csv("data/processed/picked_sites.csv").removal_ids).split())
    rem = rem[rem.removal_id.isin(ids) & rem.snapped.astype(bool)]
    l12 = catchment_l12_ids(rem)
    print(f"{len(rem)} removals; median {pd.Series({k: len(v) for k, v in l12.items()}).median():.0f} L12 units per catchment")

    basins = ee.FeatureCollection("WWF/HydroSHEDS/v1/Basins/hybas_12")
    feats = []
    for rid, hb in l12.items():
        geom = basins.filter(ee.Filter.inList("HYBAS_ID", hb)).geometry()
        feats.append(ee.Feature(geom, {"removal_id": rid}))
    fc = ee.FeatureCollection(feats)
    # catchment areas as a sanity check against HydroRIVERS upstream area
    area = fc.map(lambda f: f.set("area_km2", f.geometry().area(100).divide(1e6))).aggregate_array("area_km2").getInfo()
    pd.DataFrame({"removal_id": list(l12), "catchment_km2": [round(a, 1) for a in area]}).to_csv(
        "data/processed/catchment_area_gee.csv", index=False)

    era = ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR").select("total_precipitation_sum")
    this_year = pd.Timestamp.today().year
    frames = []
    last = int(os.environ.get("LAST_YEAR", this_year))
    for y in range(FIRST_YEAR, last + 1):
        path = f"{CACHE}/rain_{y}.csv"
        if os.path.exists(path) and y < this_year and set(pd.read_csv(path, nrows=0).columns) >= set(l12):
            frames.append(pd.read_csv(path, parse_dates=["date"]))
            continue
        ic = era.filterDate(f"{y}-01-01", f"{y + 1}-01-01")
        dates = ic.aggregate_array("system:index").getInfo()  # YYYYMMDD
        img = ic.toBands().multiply(1000)  # metres -> mm
        red = img.reduceRegions(collection=fc, reducer=ee.Reducer.mean(), scale=11132, tileScale=4).getInfo()
        cols = {}
        for f in red["features"]:
            p = f["properties"]
            cols[p["removal_id"]] = [p.get(f"{d}_total_precipitation_sum") for d in dates]
        df = pd.DataFrame(cols, index=pd.to_datetime(dates, format="%Y%m%d"))
        df.index.name = "date"
        df.round(2).to_csv(path)
        frames.append(df.reset_index())
        print(y, "ok")
    wide = pd.concat(frames).set_index("date").sort_index()
    wide = wide[[c for c in wide.columns if c in l12]]
    long = []
    for rid in wide.columns:
        s = wide[rid].astype(float)
        long.append(pd.DataFrame({"date": s.index, "removal_id": rid, "rain_mm": s.round(1).values,
                                  "rain_3d_mm": s.rolling(3).sum().round(1).values,
                                  "rain_5d_mm": s.rolling(5).sum().round(1).values}))
    pd.concat(long).to_csv("data/processed/rain_daily.csv", index=False)
    print("done:", wide.index.min().date(), "to", wide.index.max().date())


if __name__ == "__main__":
    main()
