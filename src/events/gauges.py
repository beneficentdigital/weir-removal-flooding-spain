"""ROEA Duero gauges: locations, flood frequency, flood events, and removal-gauge links.

Inputs : data/raw/roea/DUERO/{estaf,afliq}.csv, HydroRIVERS clip, duero_removals.gpkg
Outputs: data/processed/gauges.csv          station, location, river segment, Q2/Q5/Q10 (daily-mean)
         data/processed/gauge_events.csv    peaks-over-Q2 (7-day declustered) with return period
         data/processed/removal_gauge.csv   best gauge per removal (same flow path, area ratio 0.5-2)
Flows are daily means (the ROEA yearbook to Sept 2022); instantaneous peaks are higher.
"""
from collections import defaultdict

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.stats import genextreme

D = "data/raw/roea/DUERO"
MIN_YEARS = 15
DECLUSTER_DAYS = 7
MAX_PATH_KM = 150


def dms(v):
    """ROEA stores coordinates as signed DDMMSS integers."""
    s = -1 if v < 0 else 1
    v = abs(int(v))
    return s * (v // 10000 + (v // 100 % 100) / 60 + (v % 100) / 3600)


# --- stations
st = pd.read_csv(f"{D}/estaf.csv", sep=";", encoding="latin-1")
st["lat"] = st.latwgs84.map(dms)
st["lon"] = st.longwgs84.map(dms)
st["lugar"] = st.lugar.str.strip()
st = gpd.GeoDataFrame(st[["indroea", "lugar", "cod_saih", "lat", "lon"]],
                      geometry=gpd.points_from_xy(st.lon, st.lat), crs=4326).to_crs(25830)

riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_duero_bbox.gpkg").to_crs(25830)
st = gpd.sjoin_nearest(st, riv[["HYRIV_ID", "UPLAND_SKM", "geometry"]], max_distance=1000, distance_col="snap_m")
st = st.sort_values("snap_m").drop_duplicates("indroea").drop(columns="index_right")

# --- daily flows -> annual maxima (water year Oct-Sep) -> GEV
q = pd.read_csv(f"{D}/afliq.csv", sep=";", usecols=["indroea", "fecha", "caudal"])
q["fecha"] = pd.to_datetime(q.fecha, format="%d/%m/%Y")
q = q.dropna(subset=["caudal"])
q["wy"] = q.fecha.dt.year + (q.fecha.dt.month >= 10)
ok_years = q.groupby(["indroea", "wy"]).size().loc[lambda s: s >= 300].reset_index()[["indroea", "wy"]]
amax = q.merge(ok_years).groupby(["indroea", "wy"]).caudal.max().reset_index()

fits = []
for sid, g in amax.groupby("indroea"):
    if len(g) < MIN_YEARS or g.caudal.max() <= 0:
        continue
    c, loc, scale = genextreme.fit(g.caudal.values)
    rp = {f"Q{T}": genextreme.ppf(1 - 1 / T, c, loc, scale) for T in (2, 5, 10, 25)}
    fits.append({"indroea": sid, "n_years": len(g), "first_wy": g.wy.min(), "last_wy": g.wy.max(),
                 "gev_c": c, "gev_loc": loc, "gev_scale": scale, **rp})
fits = pd.DataFrame(fits)
gauges = st.merge(fits, on="indroea")
gauges.drop(columns="geometry").round(3).to_csv("data/processed/gauges.csv", index=False)

# --- events: peaks over Q2, declustered
ev = []
for r in fits.itertuples():
    s = q[q.indroea == r.indroea].set_index("fecha").caudal.sort_index()
    above = s[s >= r.Q2]
    # cluster consecutive exceedances separated by < DECLUSTER_DAYS
    groups = (above.index.to_series().diff().dt.days.fillna(999) >= DECLUSTER_DAYS).cumsum()
    for _, grp in above.groupby(groups.values):
        peak_day = grp.idxmax()
        peak = grp.max()
        T = 1 / max(1e-9, 1 - genextreme.cdf(peak, r.gev_c, r.gev_loc, r.gev_scale))
        ev.append({"indroea": r.indroea, "peak_date": peak_day.date(), "peak_q": peak,
                   "return_period_yr": round(T, 1), "days_above_q2": len(grp)})
ev = pd.DataFrame(ev)
ev["rp_class"] = pd.cut(ev.return_period_yr, [0, 5, 10, 25, 1e9], labels=["2-5", "5-10", "10-25", ">25"])
ev.to_csv("data/processed/gauge_events.csv", index=False)

# --- link removals to gauges on the same flow path
nd = riv.set_index("HYRIV_ID").NEXT_DOWN.to_dict()
ln = riv.set_index("HYRIV_ID").LENGTH_KM.to_dict()


def downstream_path(hid):
    out, km = {}, 0.0
    while hid and hid in nd and km <= MAX_PATH_KM:
        out[hid] = km
        km += ln[hid]
        hid = nd[hid]
    return out


rem = pd.read_csv("data/processed/duero_removals.csv").dropna(subset=["HYRIV_ID"])
g_by_seg = defaultdict(list)
for g in gauges.itertuples():
    g_by_seg[int(g.HYRIV_ID)].append(g)
g_paths = {g.indroea: downstream_path(int(g.HYRIV_ID)) for g in gauges.itertuples()}

links = []
for r in rem.itertuples():
    rid = int(r.HYRIV_ID)
    cands = []
    for seg, km in downstream_path(rid).items():  # gauges downstream of the removal
        for g in g_by_seg.get(seg, []):
            cands.append((g, km, "downstream"))
    for g in gauges.itertuples():  # gauges upstream of the removal
        if rid in g_paths[g.indroea] and int(g.HYRIV_ID) != rid:
            cands.append((g, g_paths[g.indroea][rid], "upstream"))
    best = None
    for g, km, where in cands:
        ratio = g.UPLAND_SKM / r.upstream_km2 if r.upstream_km2 else np.nan
        if 0.5 <= ratio <= 2:
            score = abs(np.log(ratio)) + km / 100
            if best is None or score < best[0]:
                best = (score, g, km, where, ratio)
    if best:
        _, g, km, where, ratio = best
        links.append({"removal_id": r.removal_id, "indroea": g.indroea, "gauge_name": g.lugar,
                      "gauge_side": where, "river_km": round(km, 1), "area_ratio": round(ratio, 2),
                      "gauge_first_wy": g.first_wy, "gauge_last_wy": g.last_wy})
links = pd.DataFrame(links)
links.to_csv("data/processed/removal_gauge.csv", index=False)

print(f"gauges with >= {MIN_YEARS} yrs: {len(gauges)} | events over Q2: {len(ev)}")
print("events by class:", ev.rp_class.value_counts().sort_index().to_dict())
print(f"removals linked to a gauge: {len(links)}/{len(rem)}")
