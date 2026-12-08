"""Spain-wide screen: is there ANY removed weir with a river gauge placed to see its effect on water level?

Physics: a weir raises the water surface upstream of itself (backwater), over roughly 1-3 km for these heights
(research.md H: 0.8-2.9 km). A gauge in that reach should show a lower stage at the same flow after removal, and
the drop should vanish at flood flows (weir drowned). A gauge just downstream sees nothing, unless the weir itself
was the gauge's control section.

Inputs: ENRR removals (559, year, height) + DRE Spain removals (1,019, year), merged (same weir if < 150 m apart);
ROEA gauges of 6 basins (estaf.csv coordinates; afliq.csv daily stage 'altura' and flow 'caudal', to 2022-09-30);
HydroRIVERS for the flow path. Along-river distance from the positions of both points on their segments.
Candidate: gauge UPSTREAM of the weir within MAX_UP_KM, or DOWNSTREAM within MAX_DOWN_KM; stage records with
>= MIN_YEARS years before and after the removal year (removal year itself excluded).
Output: data/processed/stage_screen.csv (every removal-gauge pair within reach) and printed candidates.
"""
import glob

import geopandas as gpd
import numpy as np
import pandas as pd

CRS = 25830
MAX_UP_KM, MAX_DOWN_KM, MIN_YEARS = 5.0, 0.5, 2
SNAP_W, SNAP_G = 300, 500


def dms(v):
    s = -1 if v < 0 else 1
    v = abs(int(v))
    return s * (v // 10000 + (v // 100 % 100) / 60 + (v % 100) / 3600)


def removals():
    e = gpd.read_file("data/raw/enrr/220311_Azudes_demolidos.shp").to_crs(CRS)
    e = e.assign(src="ENRR", name=e.NOMBRE, river=e.CAUCE, height_m=e.ALTURA__M_,
                 year=pd.to_numeric(e.DEMOLICI__, errors="coerce"), rid="E" + e.CODIGO.astype(str))
    e = e[["rid", "src", "name", "river", "height_m", "year", "geometry"]]
    d = pd.read_csv("data/processed/dre_removals_spain.csv")
    d = gpd.GeoDataFrame(d.assign(src="DRE", river=None, height_m=np.nan, rid=["D" + str(i) for i in range(len(d))]),
                         geometry=gpd.points_from_xy(d.lon, d.lat), crs=4326).to_crs(CRS)
    d = d[["rid", "src", "name", "river", "height_m", "year", "geometry"]]
    j = gpd.sjoin_nearest(d, e[["rid", "geometry"]], max_distance=150, distance_col="dd", rsuffix="e")
    dup = set(j.rid_left)  # DRE weirs already in ENRR
    allr = pd.concat([e, d[~d.rid.isin(dup)]], ignore_index=True)
    allr = allr[(allr.year >= 1960) & (allr.year <= 2021)]
    return gpd.GeoDataFrame(allr, crs=CRS)


def gauges():
    st = []
    for f in glob.glob("data/raw/roea/*/estaf.csv"):
        g = pd.read_csv(f, sep=";", encoding="latin-1")
        g["basin"] = f.split("/")[-2]
        st.append(g[["indroea", "lugar", "longwgs84", "latwgs84", "basin"]])
    st = pd.concat(st).dropna(subset=["longwgs84", "latwgs84"])
    st["lon"], st["lat"] = st.longwgs84.map(dms), st.latwgs84.map(dms)
    return gpd.GeoDataFrame(st, geometry=gpd.points_from_xy(st.lon, st.lat), crs=4326).to_crs(CRS)


def snap(pts, riv, maxd):
    j = gpd.sjoin_nearest(pts, riv[["HYRIV_ID", "geometry"]], max_distance=maxd, distance_col="snap_m")
    j = j[~j.index.duplicated()]
    seg = riv.set_index("HYRIV_ID").geometry
    j["pos_km"] = [seg[h].project(p) / 1000 for h, p in zip(j.HYRIV_ID, j.geometry)]  # along the segment, from its start
    return j


def stage_years():
    out = {}
    for f in glob.glob("data/raw/roea/*/afliq.csv"):
        a = pd.read_csv(f, sep=";", usecols=["indroea", "fecha", "altura", "caudal"])
        a = a.dropna(subset=["altura"])
        a["y"] = pd.to_datetime(a.fecha, format="%d/%m/%Y").dt.year
        n = a.groupby(["indroea", "y"]).size()
        for (g, y), k in n.items():
            if k >= 300:  # a usable year of daily stage
                out.setdefault(int(g), set()).add(int(y))
    return out


def main():
    riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_spain_bbox.gpkg").to_crs(CRS)
    R = riv.set_index("HYRIV_ID")
    nd, ln = R.NEXT_DOWN.to_dict(), R.LENGTH_KM.to_dict()
    W = snap(removals(), riv, SNAP_W)
    G = snap(gauges(), riv, SNAP_G)
    print(f"removals snapped: {len(W)}; gauges snapped: {len(G)}")
    gby = {}
    for g in G.itertuples():
        gby.setdefault(int(g.HYRIV_ID), []).append(g)
    yrs = stage_years()

    def walk_down(h, start_pos, limit):
        """Yield (segment, km from the start point to that segment's START) going downstream."""
        km = -start_pos
        while h and h in nd and km <= limit:
            yield h, km
            km += ln[h]
            h = nd[h]

    rows = []
    for w in W.itertuples():
        hw = int(w.HYRIV_ID)
        # gauges downstream of the weir
        for h, k0 in walk_down(hw, w.pos_km, MAX_DOWN_KM):
            for g in gby.get(h, []):
                d = k0 + g.pos_km
                if 0 <= d <= MAX_DOWN_KM:
                    rows.append((w, g, "downstream", d))
        # gauges upstream: walk down from every gauge segment that could reach the weir (cheap: same tree)
    up_index = {}
    for g in G.itertuples():
        for h, k0 in walk_down(int(g.HYRIV_ID), g.pos_km, MAX_UP_KM):
            up_index.setdefault(h, []).append((g, k0))
    for w in W.itertuples():
        for g, k0 in up_index.get(int(w.HYRIV_ID), []):
            d = k0 + w.pos_km
            if 0 < d <= MAX_UP_KM:
                rows.append((w, g, "upstream", d))
    out = []
    for w, g, side, d in rows:
        ys = yrs.get(int(g.indroea), set())
        y = int(w.year)
        nb = sum(1 for k in ys if k < y)
        na = sum(1 for k in ys if k > y)
        out.append({"rid": w.rid, "src": w.src, "name": w.name, "river": w.river, "height_m": w.height_m, "year": y,
                    "indroea": int(g.indroea), "gauge": str(g.lugar).strip(), "basin": g.basin, "side": side,
                    "river_km": round(d, 2), "weir_snap_m": round(w.snap_m), "gauge_snap_m": round(g.snap_m),
                    "stage_years_before": nb, "stage_years_after": na,
                    "first_year": min(ys) if ys else None, "last_year": max(ys) if ys else None,
                    "candidate": nb >= MIN_YEARS and na >= MIN_YEARS})
    T = pd.DataFrame(out).sort_values(["candidate", "side", "river_km"], ascending=[False, False, True])
    T.to_csv("data/processed/stage_screen.csv", index=False)
    print(f"pairs within reach: {len(T)} ({(T.side == 'upstream').sum()} upstream <= {MAX_UP_KM} km, "
          f"{(T.side == 'downstream').sum()} downstream <= {MAX_DOWN_KM} km); with >= {MIN_YEARS} stage years each side: {T.candidate.sum()}")
    print(T.to_string(index=False, max_colwidth=28))


if __name__ == "__main__":
    main()
