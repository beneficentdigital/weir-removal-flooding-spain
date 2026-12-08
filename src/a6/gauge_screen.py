"""Gauge-first case-study screen (draft Amendment 2 to Addendum 6).

For every eligible A6 site:
 1. Gauge: a ROEA river gauge on the same flow path within MAX_PATH_KM, catchment ratio 0.5-2 (the rule already
    used in src/events/site_gauges.py; the USGS drainage-area-ratio guideline is 0.5-1.5).
 2. Gauged flood events: peaks over threshold on the gauge's daily mean flow, with the frozen Amendment 1 rules
    (largest threshold giving >= 2 events/yr over the gauge record, USWRC declustering on the gauge catchment).
 3. Lines up: an event counts as SEEN if a Sentinel-1 pass over the site falls on a day the gauge was above the
    threshold. Timing only; what the satellite saw is never used here.
Outputs data/processed/a6/gauge_screen.csv (one row per site) and gauge_screen_events.csv (one row per event).
ROEA daily flows end 2022-09-30, so 'after' is short for 2021 removals.
"""
import glob
import os
import sys

import ee
import geopandas as gpd
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from a6 import passes as P  # noqa: E402
from a6.analyse import KM2_PER_MI2, LAMBDA, TROUGH  # noqa: E402

MAX_PATH_KM, CRS = 60, 25830
S1_START, ROEA_END = pd.Timestamp("2015-01-01"), pd.Timestamp("2022-09-30")
OUT = "data/processed/a6"


def dms(v):
    s = -1 if v < 0 else 1
    v = abs(int(v))
    return s * (v // 10000 + (v // 100 % 100) / 60 + (v % 100) / 3600)


def gauge_links(sites):
    st = []
    for f in glob.glob("data/raw/roea/*/estaf.csv"):
        e = pd.read_csv(f, sep=";", encoding="latin-1")
        e["basin"] = f.split("/")[-2]
        st.append(e[["indroea", "lugar", "longwgs84", "latwgs84", "basin"]])
    st = pd.concat(st).dropna(subset=["longwgs84", "latwgs84"])
    st["lon"], st["lat"] = st.longwgs84.map(dms), st.latwgs84.map(dms)
    st = gpd.GeoDataFrame(st, geometry=gpd.points_from_xy(st.lon, st.lat), crs=4326).to_crs(CRS)
    riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_spain_bbox.gpkg").to_crs(CRS)
    st = gpd.sjoin_nearest(st, riv[["HYRIV_ID", "UPLAND_SKM", "geometry"]], max_distance=1000).drop(columns="index_right")
    R = riv.set_index("HYRIV_ID")
    nd, ln = R.NEXT_DOWN.to_dict(), R.LENGTH_KM.to_dict()

    def down(h):
        out, km = {}, 0.0
        while h and h in nd and km <= MAX_PATH_KM:
            out[h] = km
            km += ln[h]
            h = nd[h]
        return out

    gpaths = {r.indroea: down(int(r.HYRIV_ID)) for r in st.itertuples()}
    pts = gpd.GeoDataFrame(sites, geometry=gpd.points_from_xy(sites.x, sites.y), crs=CRS)
    links = []
    for s in pts.itertuples():
        near = riv[riv.intersects(s.geometry.buffer(400))]
        row = {"code": s.code}
        if len(near):
            seg = near.loc[near.UPLAND_SKM.idxmax()]
            sp = down(int(seg.HYRIV_ID))
            best = None
            for g in st.itertuples():
                if int(g.HYRIV_ID) in sp:
                    km, side = sp[int(g.HYRIV_ID)], "downstream"
                elif int(seg.HYRIV_ID) in gpaths[g.indroea]:
                    km, side = gpaths[g.indroea][int(seg.HYRIV_ID)], "upstream"
                else:
                    continue
                ratio = g.UPLAND_SKM / seg.UPLAND_SKM
                if 0.5 <= ratio <= 2:
                    score = abs(np.log(ratio)) + km / 50
                    if best is None or score < best[0]:
                        best = (score, g, km, side, ratio)
            if best:
                _, g, km, side, ratio = best
                row.update(indroea=g.indroea, gauge=str(g.lugar).strip(), basin=g.basin, gauge_side=side,
                           river_km=round(km, 1), area_ratio=round(ratio, 2), gauge_km2=g.UPLAND_SKM)
        links.append(row)
    return pd.DataFrame(links)


def gauge_events(q, km2):
    """q: daily Series (date index). Largest threshold with >= LAMBDA declustered events/yr (USWRC)."""
    q = q.dropna()
    years = (q.index.max() - q.index.min()).days / 365.25
    theta = 5 + np.log(km2 / KM2_PER_MI2)
    d = (q.index.values.astype("datetime64[D]").astype(np.int64))
    x = q.values

    def decl(u):
        keep = []
        for j in np.where(x >= u)[0]:
            if not keep:
                keep.append(j); continue
            i = keep[-1]
            between = x[i + 1:j]
            if d[j] - d[i] >= theta and between.size and between.min() < TROUGH * min(x[i], x[j]):
                keep.append(j)
            elif x[j] > x[i]:
                keep[-1] = j
        return keep

    us = np.unique(np.quantile(x, np.linspace(0.90, 0.9999, 400)))[::-1]
    for u in us:
        k = decl(u)
        if len(k) / years >= LAMBDA:
            return u, k, theta
    return us[-1], decl(us[-1]), theta


def pass_dates(code, geoms):
    f = f"{P.OUT}/{code}.csv"
    if os.path.exists(f):
        return pd.to_datetime(pd.read_csv(f).date.unique()), "local"
    zs = P.zone_fc(code, geoms)
    reg = ee.FeatureCollection([ee.Feature(g) for z, g in zs if z in ("Z1", "Z2")]).geometry(1)
    ms = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(reg).filterDate("2015-01-01", "2022-10-01")
          .filter(ee.Filter.eq("instrumentMode", "IW")).aggregate_array("system:time_start").getInfo())
    return pd.to_datetime(sorted(set(pd.to_datetime(ms, unit="ms").normalize()))), "ee"


def main():
    ee.Initialize(project=os.environ["EE_PROJECT"])
    sites = P.eligible()
    links = gauge_links(sites)
    print(f"{links.indroea.notna().sum()} of {len(links)} sites have a gauge on the same flow path (ratio 0.5-2)")
    geoms = gpd.read_file("data/processed/a6/geoms.gpkg")
    rows, evrows, flows = [], [], {}
    for l in links.merge(sites[["code", "year", "height_m", "name", "river"]], on="code").itertuples():
        r = {"code": l.code, "name": l.name, "river": l.river, "height_m": l.height_m, "removal_year": l.year}
        if pd.isna(getattr(l, "indroea", np.nan)):
            rows.append({**r, "status": "no gauge"}); continue
        r.update(gauge=l.gauge, indroea=int(l.indroea), gauge_side=l.gauge_side, river_km=l.river_km, area_ratio=l.area_ratio)
        if l.basin not in flows:
            flows[l.basin] = pd.read_csv(f"data/raw/roea/{l.basin}/afliq.csv", sep=";", usecols=["indroea", "fecha", "caudal"])
        q = flows[l.basin][flows[l.basin].indroea == l.indroea]
        q = pd.Series(q.caudal.values, index=pd.to_datetime(q.fecha, format="%d/%m/%Y")).sort_index()
        q = q[~q.index.duplicated()]
        qs = q[(q.index >= S1_START) & (q.index <= ROEA_END)].dropna()
        if len(qs) < 365 * 3:
            rows.append({**r, "status": "gauge has < 3 yr of flow in 2015-2022"}); continue
        q = q[q.index >= "1990-01-01"].dropna()
        u, k, theta = gauge_events(q, l.gauge_km2)
        try:
            pdays, src = pass_dates(l.code, geoms)
        except Exception as e:
            rows.append({**r, "status": f"pass dates error {str(e)[:80]}"}); continue
        pset = set(pdays)
        rem = pd.Timestamp(f"{int(l.year)}-01-01")
        nb = na = sb = sa = 0
        for j in k:
            t = q.index[j]
            if t < S1_START or t > ROEA_END or t.year == int(l.year):
                continue
            # the event's above-threshold run around its peak
            lo = hi = j
            while lo > 0 and q.iloc[lo - 1] >= u:
                lo -= 1
            while hi < len(q) - 1 and q.iloc[hi + 1] >= u:
                hi += 1
            run = q.index[lo:hi + 1]
            seen = [d for d in run if d in pset]
            after = t >= rem
            evrows.append({"code": l.code, "peak_date": t.date(), "peak_q": q.iloc[j], "days_above": len(run),
                           "after": after, "pass_dates": ";".join(str(d.date()) for d in seen)})
            if after:
                na += 1; sa += bool(seen)
            else:
                nb += 1; sb += bool(seen)
        rows.append({**r, "status": "ok", "threshold_q": round(u, 2), "theta_days": round(theta, 1), "pass_src": src,
                     "events_before": nb, "seen_before": sb, "events_after": na, "seen_after": sa,
                     "passes_ok": sb >= 1 and sa >= 1})
        print(l.code, l.gauge, f"seen {sb}/{nb} before, {sa}/{na} after", flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(f"{OUT}/gauge_screen.csv", index=False)
    pd.DataFrame(evrows).to_csv(f"{OUT}/gauge_screen_events.csv", index=False)
    print(R.status.value_counts().to_string())
    ok = R[R.get("passes_ok", False) == True]  # noqa: E712
    print(f"{len(ok)} sites pass the timing screen")
    print(ok[["code", "name", "river", "height_m", "removal_year", "gauge", "river_km", "area_ratio",
              "seen_before", "events_before", "seen_after", "events_after"]].to_string(index=False))


if __name__ == "__main__":
    main()
