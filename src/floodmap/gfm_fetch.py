"""Read Copernicus GFM flood extent for every acquisition over each site and control reach.

Addendum 2 (analysis-plan.md). For each area in data/processed/gfm/zones.csv:
  1. STAC search (cached in data/raw/gfm/items_<area>.json), year by year.
  2. Items with the same sensing time (within 2 min) form one acquisition; orbit = pass time of day
     rounded to 10 min (STAC items have no relative orbit).
  3. Flow = the site's GloFAS daily flow on the acquisition's UTC date. MODE=primary keeps flow > Q95
     (GloFAS daily, 2015-01-01 onwards); MODE=all keeps every acquisition.
  4. Per zone: floodplain pixels, valid pixels (flood 0/1, not excluded, not reference water), flooded.
Output: data/processed/gfm/obs_<MODE>/<area>.csv (resumable) and per-acquisition masks in
        data/processed/gfm/masks/<area>/<acq>.npz (flood + valid, packed bits) for the maps.
Usage: python3 src/floodmap/gfm_fetch.py [area ...]   (env MODE=primary|all, THREADS=12)
"""
import csv
import datetime as dt
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from floodmap import gfm  # noqa: E402

MODE = os.environ.get("MODE", "primary")
THREADS = int(os.environ.get("THREADS", 12))
D = "data/processed/gfm"
RAW = "data/raw/gfm"
os.makedirs(RAW, exist_ok=True)
os.makedirs(f"{D}/obs_{MODE}", exist_ok=True)
FIELDS = ["area", "site_id", "acq", "datetime", "date", "orbit", "q_m3s", "q95", "zone", "floodplain_px", "valid_px", "flooded_px"]
ZNAME = {1: "Z1", 2: "Z2", 3: "Z3", 4: "Z4", 5: "control"}

zones = pd.read_csv(f"{D}/zones.csv")
glofas = pd.read_csv("data/processed/glofas_sites.csv", parse_dates=["date"])
glofas = glofas[glofas.date >= "2015-01-01"]
Q = {s: g.set_index(g.date.dt.date).q_m3s for s, g in glofas.groupby("site_id")}
Q95 = {s: float(q.quantile(0.95)) for s, q in Q.items()}
lock = threading.Lock()


def items_for(area, bbox4326):
    f = f"{RAW}/items_{area}.json"
    if os.path.exists(f):
        return json.load(open(f))
    out = []
    for y in range(2015, dt.date.today().year + 1):
        for it in gfm.search_bbox(bbox4326, f"{y}-01-01", f"{y}-12-31"):
            out.append({"id": it["id"], "datetime": it["properties"]["datetime"],
                        "assets": {k: {"href": it["assets"][k]["href"]} for k in gfm.LAYERS[:3] if k in it["assets"]}})
    json.dump(out, open(f, "w"))
    return out


def acquisitions(items):
    """Group items by sensing time (within 2 minutes)."""
    items = sorted(items, key=lambda i: i["datetime"])
    groups, cur, t0 = [], [], None
    for it in items:
        t = dt.datetime.fromisoformat(it["datetime"].replace("Z", "+00:00"))
        if cur and (t - t0).total_seconds() > 120:
            groups.append((t0, cur))
            cur = []
        if not cur:
            t0 = t
        cur.append(it)
    if cur:
        groups.append((t0, cur))
    return groups


def orbit_of(t):
    m = round((t.hour * 60 + t.minute) / 10) * 10
    return f"{'A' if t.hour >= 12 else 'D'}{m // 60:02d}{m % 60:02d}"


def run_area(area):
    z = np.load(f"{D}/zones_{area}.npz")
    zone, elig, tr = z["zone"], z["eligible"], z["transform"]
    h, w = (int(v) for v in z["shape"])
    bounds = (tr[2], tr[5] - h * tr[0], tr[2] + w * tr[0], tr[5])
    import pyproj
    T = pyproj.Transformer.from_crs(25830, 4326, always_xy=True)
    lon, lat = T.transform([bounds[0], bounds[2], bounds[0], bounds[2]], [bounds[1], bounds[1], bounds[3], bounds[3]])
    bbox = (min(lon), min(lat), max(lon), max(lat))
    sid = zones.set_index("area").at[area, "site_id"]
    q, q95 = Q[sid], Q95[sid]
    OUTCSV = f"{D}/obs_{MODE}/{area}.csv"
    done = set()
    if os.path.exists(OUTCSV):
        prev = pd.read_csv(OUTCSV, usecols=["area", "acq"])
        done = set(prev[prev.area == area].acq)
    acqs = []
    for t, its in acquisitions(items_for(area, bbox)):
        d = t.date()
        if d not in q.index:
            continue
        if MODE == "primary" and not q[d] > q95:
            continue
        acq = t.strftime("%Y%m%dT%H%M%S")
        if acq not in done:
            acqs.append((acq, t, its, float(q[d])))
    os.makedirs(f"{D}/masks/{area}", exist_ok=True)
    print(f"{area}: {len(acqs)} acquisitions to read (Q95 = {q95:.1f} m3/s)", flush=True)

    def one(a):
        acq, t, its, qd = a
        flood, excl, refw = gfm.mosaic(its, bounds, w, h, crs="EPSG:25830")
        valid = elig & ((flood == 0) | (flood == 1)) & ~excl & ~refw
        fl = valid & (flood == 1)
        np.savez_compressed(f"{D}/masks/{area}/{acq}.npz", flood=np.packbits(fl), valid=np.packbits(valid), shape=(h, w))
        rows = []
        for k in np.unique(zone[zone > 0]):
            m = (zone == k) & elig
            rows.append({"area": area, "site_id": sid, "acq": acq, "datetime": t.isoformat(), "date": t.date().isoformat(),
                         "orbit": orbit_of(t), "q_m3s": qd, "q95": round(q95, 2), "zone": ZNAME[int(k)],
                         "floodplain_px": int(m.sum()), "valid_px": int((m & valid).sum()), "flooded_px": int((m & fl).sum())})
        return rows

    new = not os.path.exists(OUTCSV)
    with ThreadPoolExecutor(THREADS) as ex:
        futs = [ex.submit(one, a) for a in acqs]
        for i, f in enumerate(as_completed(futs)):
            try:
                rows = f.result()
            except Exception as e:  # leave it for the next (resumed) run
                print(f"  {area} read failed: {e}", flush=True)
                continue
            with lock, open(OUTCSV, "a", newline="") as fh:
                wr = csv.DictWriter(fh, FIELDS)
                if new:
                    wr.writeheader()
                    new = False
                wr.writerows(rows)
            if (i + 1) % 25 == 0:
                print(f"  {area} {i + 1}/{len(acqs)}", flush=True)


if __name__ == "__main__":
    areas = sys.argv[1:] or list(zones.area)
    for a in areas:
        run_area(a)
