"""Amendment 3, V1 step 1 (free; no Earth Engine compute): draw the 10 sites (seed 20261205) and pick each site's
event pass. The event is the site's largest POT event by control share whose Sentinel-1 sensing time has a GFM
archive acquisition (EODC STAC, same day, within 2 min) with both dlr_flood_extent and list_flood_extent. Archive v3.x
only, so the pass must be before 2024-04-01.
Output: data/processed/a6/v1/selection.csv (one row per site), plus every candidate tried, in candidates.csv.
"""
import datetime as dt
import os
import sys

import ee
import geopandas as gpd
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from a6 import validate as V  # noqa: E402
from floodmap import gfm  # noqa: E402

SEED, N_SITES, ARCHIVE_END = 20261205, 10, "2024-04-01"
OUT = "data/processed/a6/v1"


def sensing_time(geom, day, orbit):
    c = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(geom).filterDate(day, ee.Date(day).advance(1, "day"))
         .filter(ee.Filter.eq("relativeOrbitNumber_start", int(orbit))))
    t = c.aggregate_array("system:time_start").getInfo()
    return dt.datetime.fromtimestamp(min(t) / 1000, dt.timezone.utc) if t else None


def main():
    os.makedirs(OUT, exist_ok=True)
    ee.Initialize(project=os.environ["EE_PROJECT"])
    ee.data.setDeadline(120000)
    S, E, data, kept = V.load()
    codes = sorted(data)
    pick = sorted(np.random.default_rng(SEED).choice(codes, N_SITES, replace=False))
    print("drawn sites:", pick, flush=True)
    G = gpd.read_file("data/processed/a6/geoms.gpkg")
    G["code"] = G.code.astype(str)
    sel, cand = [], []
    for code in pick:
        g = G[(G.code == code) & G.part.isin(["Z1", "Z2", "C1", "C2"])].to_crs(4326)
        bbox = list(g.total_bounds)
        geom = ee.Geometry.Rectangle(bbox)
        ev = data[code]["ev"]
        ev = ev[ev.date < ARCHIVE_END].sort_values("ctrl", ascending=False)
        chosen = None
        for r in ev.itertuples():
            day = r.date.strftime("%Y-%m-%d")
            t = sensing_time(geom, day, r.orbit)
            items = gfm.search_bbox(bbox, day, day) if t else []
            near = [i for i in items if t and abs((dt.datetime.fromisoformat(i["properties"]["datetime"].replace("Z", "+00:00")) - t).total_seconds()) <= 120]
            ok = [i for i in near if "dlr_flood_extent" in i["assets"] and "list_flood_extent" in i["assets"]]
            row = {"code": code, "date": day, "orbit": int(r.orbit), "ctrl_share": r.ctrl, "s1_time": t,
                   "gfm_items_day": len(items), "gfm_items_match": len(near), "gfm_items_dlr_list": len(ok)}
            cand.append(row)
            print(row, flush=True)
            if ok:
                chosen = {**row, "bbox": ",".join(f"{b:.5f}" for b in bbox), "item_ids": ";".join(i["id"] for i in ok)}
                break
        sel.append(chosen or {"code": code, "status": "no event with a matching GFM DLR+LIST acquisition"})
    pd.DataFrame(cand).to_csv(f"{OUT}/candidates.csv", index=False)
    pd.DataFrame(sel).to_csv(f"{OUT}/selection.csv", index=False)
    print(pd.DataFrame(sel).drop(columns=["item_ids"], errors="ignore").to_string())


if __name__ == "__main__":
    main()
