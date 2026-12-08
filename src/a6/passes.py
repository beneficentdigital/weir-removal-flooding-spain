"""Addendum 6: flooded share of the eligible floodplain in each zone (Z1, Z2, C1, C2) on every Sentinel-1 pass.

Flood maps: src/floodmap/tuw_bayes.py (Bauer-Marschallinger et al. 2022, TU Wien outlier rule), one parameter set
per relative orbit fitted on 2015-01-01..2020-12-31 for all dates (frozen plan). Passes 2015-01-01..2025-12-31.
A pass = one relative orbit on one day; slices of that day are mosaicked.
Per zone and pass: n_elig = eligible floodplain pixels, n_valid = eligible pixels classed 0/1, n_flood = eligible
pixels classed 1. All on a 20 m EPSG:25830 grid. Computed in Earth Engine; only these counts come back.

Run as Earth Engine batch tasks (live requests hit the memory limit and need ~30 min per site): one task per site,
exported as a small CSV to the Google Drive folder 'a6_passes' of the Earth Engine account, then downloaded.
Counts are unweighted (pixel centres inside the zone).

Usage: python src/a6/passes.py submit CODIGO [...]   |   python src/a6/passes.py fetch CODIGO [...]
Writes data/processed/a6/passes/<code>.csv (one row per zone x pass).
"""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import ee
import geopandas as gpd
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from floodmap import tuw_bayes as tb  # noqa: E402
from a6.sites import ELIG  # noqa: E402  (same eligible-floodplain image as the site/control rule)

ee.data.setDeadline(240000)
FIT = ("2015-01-01", "2021-01-01")
START, END = "2015-01-01", "2026-01-01"
OUT = "data/processed/a6/passes"
THREADS = int(os.environ.get("THREADS", 8))
PROJ = ee.Projection("EPSG:25830").atScale(tb.SCALE)


def zone_fc(code, geoms):
    g = geoms[(geoms.code == code) & geoms.part.isin(["Z1", "Z2", "C1", "C2"])]
    return [(r.part, ee.Geometry(r.geometry.__geo_interface__)) for r in g.itertuples()]


def unit(zone, zgeom, orbit, year):
    """All passes of one orbit in one year over one zone -> list of dicts."""
    region = zgeom.buffer(100)  # pad so the 3x3 majority filter sees neighbours at the edge
    par = tb.params(region, orbit, *FIT, PROJ)
    col = tb.s1(region, f"{year}-01-01", f"{year + 1}-01-01").filter(ee.Filter.eq("relativeOrbitNumber_start", orbit))
    days = sorted(set(time.strftime("%Y-%m-%d", time.gmtime(t / 1000)) for t in col.aggregate_array("system:time_start").getInfo()))
    if not days:
        return []
    elig = ELIG.reproject(PROJ)
    feats = []
    for d in days:
        dc = col.filterDate(d, ee.Date(d).advance(1, "day"))
        first = ee.Image(dc.first())
        img = dc.mosaic().setDefaultProjection(first.select("VV").projection()).set("system:time_start", first.get("system:time_start"))
        cls = tb.classify(img, par, PROJ, region).select("cls")
        stack = ee.Image.cat([elig.rename("n_elig"), elig.And(cls.lte(1)).rename("n_valid"), elig.And(cls.eq(1)).rename("n_flood")])
        r = stack.reduceRegion(ee.Reducer.sum().unweighted(), zgeom, crs=PROJ, maxPixels=1e9)
        feats.append(ee.Feature(None, r).set({"date": d, "time": first.get("system:time_start")}))
    res = ee.FeatureCollection(feats).getInfo()["features"]
    return [{"zone": zone, "orbit": orbit, **f["properties"]} for f in res]


def run(code, geoms, out=OUT, threads=THREADS):
    """Live-request route (parallel small requests: one zone x orbit x year each). Same classifier, parameters and
    per-day mosaics as the batch route; output has the batch CSV's columns."""
    os.makedirs(out, exist_ok=True)
    zs = zone_fc(code, geoms)
    allz = ee.FeatureCollection([ee.Feature(g) for _, g in zs]).geometry(1).buffer(100, 1)
    orbits, dropped = useful_orbits(zs, allz)
    jobs = [(z, g, o, y) for z, g in zs for o in orbits for y in range(2015, 2026)]
    print(code, "zones", [z for z, _ in zs], "orbits", orbits, "units", len(jobs), flush=True)
    rows, t0 = [], time.time()

    def go(j):
        for k in range(4):
            try:
                return unit(*j)
            except Exception as e:
                print("  retry", j[0], j[2], j[3], str(e)[:150], flush=True)
                time.sleep(5 + 10 * k)
        raise RuntimeError(f"unit failed {j[0]} {j[2]} {j[3]}")

    with ThreadPoolExecutor(threads) as ex:
        fut = {ex.submit(go, j): j for j in jobs}
        for n, f in enumerate(as_completed(fut), 1):
            rows += f.result()
            if n % 10 == 0 or n == len(jobs):
                print(f"  {code} units {n}/{len(jobs)}  {time.time() - t0:.0f}s", flush=True)
    df = pd.DataFrame(rows).sort_values(["zone", "date", "orbit"])[["zone", "orbit", "date", "n_elig", "n_valid", "n_flood"]]
    df.to_csv(f"{out}/{code}.csv.tmp", index=False)
    os.replace(f"{out}/{code}.csv.tmp", f"{out}/{code}.csv")
    return df


def useful_orbits(zs, region, ndays=5, min_cover=0.2):
    """Speed-up, not a rule change: a pass is only usable if an impact zone AND a control are both >= 20 % valid
    (analysis rule). Orbits whose footprint never covers >= 20 % of an impact zone and of a control on any of
    `ndays` sample days in 2019 are dropped before the task is built. Pilot check (2026-12-04): at 773 this drops
    exactly the two orbits (81, 147) that gave 0 usable passes; at 352, 680, 794 it drops nothing."""
    col = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(region).filterDate(START, END)
           .filter(ee.Filter.eq("instrumentMode", "IW")).filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")))
    orbits = sorted(set(col.aggregate_array("relativeOrbitNumber_start").getInfo()))
    c19 = col.filterDate("2019-01-01", "2020-01-01")
    res = {}
    for o in orbits:
        co = c19.filter(ee.Filter.eq("relativeOrbitNumber_start", o))
        days = co.aggregate_array("system:time_start").map(lambda t: ee.Date(t).format("YYYY-MM-dd")).distinct().slice(0, ndays)

        def make(co):  # closure, not a default argument: EE replaces mapped functions' defaults with placeholders
            def frac(d):
                d = ee.Date.parse("YYYY-MM-dd", d)
                fp = co.filterDate(d, d.advance(1, "day")).geometry().dissolve(100)
                return ee.Dictionary({z: ee.Number(g.intersection(fp, 10).area(10)).divide(g.area(10)) for z, g in zs})
            return frac
        res[str(o)] = days.map(make(co))
    res = ee.Dictionary(res).getInfo()
    keep = []
    for o in orbits:
        ok = any(max(d.get("Z1", 0), d.get("Z2", 0)) >= min_cover and max(d.get("C1", 0), d.get("C2", 0)) >= min_cover
                 for d in res[str(o)])
        if ok or not res[str(o)]:  # no 2019 image: keep (cannot judge)
            keep.append(o)
    return keep, [o for o in orbits if o not in keep]


def site_fc(code, geoms):
    """Server-side: every pass of every orbit over the site's zones -> FeatureCollection of counts."""
    zs = zone_fc(code, geoms)
    zfc = ee.FeatureCollection([ee.Feature(g, {"zone": z}) for z, g in zs])
    region = zfc.geometry(1).buffer(100, 1)
    elig = ELIG.reproject(PROJ)
    orbits, dropped = useful_orbits(zs, region)
    if dropped:
        print(code, "dropping orbits that never cover an impact zone and a control together:", dropped, flush=True)
    if only is not None:  # memory fallback: one orbit per task (same fit, same numbers, smaller job)
        orbits = [o for o in orbits if o in only]
    out = []
    for o in orbits:
        par = tb.params(region, o, *FIT, PROJ)
        col = tb.s1(region, START, END).filter(ee.Filter.eq("relativeOrbitNumber_start", o))
        days = col.aggregate_array("system:time_start").map(lambda t: ee.Date(t).format("YYYY-MM-dd")).distinct()

        def make(o, col, par):
          def per_day(d):
            d = ee.Date.parse("YYYY-MM-dd", d)
            dc = col.filterDate(d, d.advance(1, "day"))
            first = ee.Image(dc.first())
            img = dc.mosaic().setDefaultProjection(first.select("VV").projection()).set("system:time_start", first.get("system:time_start"))
            cls = tb.classify(img, par, PROJ, region).select("cls")
            st = ee.Image.cat([elig.rename("n_elig"), elig.And(cls.lte(1)).rename("n_valid"), elig.And(cls.eq(1)).rename("n_flood")])
            r = st.reduceRegions(zfc, ee.Reducer.sum().unweighted(), crs=PROJ)
            return r.map(lambda f: f.set({"date": d.format("YYYY-MM-dd"), "orbit": o}).setGeometry(None))
          return per_day

        out.append(ee.FeatureCollection(days.map(make(o, col, par))).flatten())
    return ee.FeatureCollection(out).flatten(), orbits


def site_fc_stacked(code, geoms, only=None):
    """Same numbers as site_fc, computed so the per-pixel harmonic fit is shared: per orbit, every pass's
    (n_valid, n_flood) is one band of a single image, reduced over the zones in ONE reduceRegions. In site_fc each
    pass re-derived the fit from ~6 years of images (47-100 EECU-hours per site)."""
    zs = zone_fc(code, geoms)
    zfc = ee.FeatureCollection([ee.Feature(g, {"zone": z}) for z, g in zs])
    region = zfc.geometry(1).buffer(100, 1)
    elig = ELIG.reproject(PROJ)
    orbits, dropped = useful_orbits(zs, region)
    if dropped:
        print(code, "dropping orbits that never cover an impact zone and a control together:", dropped, flush=True)
    if only is not None:  # memory fallback: one orbit per task (same fit, same numbers, smaller job)
        orbits = [o for o in orbits if o in only]
    out = []
    for o in orbits:
        par = tb.params(region, o, *FIT, PROJ)
        col = tb.s1(region, START, END).filter(ee.Filter.eq("relativeOrbitNumber_start", o))
        days = col.aggregate_array("system:time_start").map(lambda t: ee.Date(t).format("YYYYMMdd")).distinct()

        def make(col, par):  # closure, not default args (EE replaces mapped functions' defaults)
            def per_day(d):
                dd = ee.Date.parse("YYYYMMdd", d)
                dc = col.filterDate(dd, dd.advance(1, "day"))
                first = ee.Image(dc.first())
                img = dc.mosaic().setDefaultProjection(first.select("VV").projection()).set("system:time_start", first.get("system:time_start"))
                cls = tb.classify(img, par, PROJ, region).select("cls")
                return elig.And(cls.lte(1)).rename(ee.String("v").cat(d)).addBands(elig.And(cls.eq(1)).rename(ee.String("f").cat(d)))
            return per_day
        stack = ee.ImageCollection(days.map(make(col, par))).toBands()  # band names "<i>_v<date>", "<i>_f<date>"
        bands = [elig.rename("n_elig"), stack]
        r = ee.Image.cat(bands).reduceRegions(zfc, ee.Reducer.sum().unweighted(), crs=PROJ)  # tileScale=8 reverted 2026-12-07: it tripled cost (memory: compute-budget-rules)
        out.append(r.map(lambda f, o=o: f.set("orbit", o).setGeometry(None)))
    return ee.FeatureCollection(out).flatten(), orbits


def orbits_for(code, geoms):
    zs = zone_fc(code, geoms)
    region = ee.FeatureCollection([ee.Feature(g, {"zone": z}) for z, g in zs]).geometry(1).buffer(100, 1)
    return useful_orbits(zs, region)[0]


def submit_stacked(code, geoms, prefix="a6s_", only=None, name=None):
    fc, orbits = site_fc_stacked(code, geoms, only)
    name = name or code
    t = ee.batch.Export.table.toDrive(collection=fc, description=f"{prefix}{name}", folder="a6_passes",
                                      fileNamePrefix=f"{prefix}{name}", fileFormat="GeoJSON")  # CSV keeps only the first row's columns
    t.start()
    print(code, "stacked, orbits", orbits, "task", t.id, flush=True)
    return t.id


def wide_to_long(df):
    """Stacked export (one row per zone x orbit, columns v<date>, f<date>) -> the site_fc long format."""
    rows = []
    for r in df.to_dict("records"):
        # v == v: rows of one orbit also carry the other orbits' columns as NaN; two orbits on the same day share
        # a date key, so without this a NaN column could overwrite the real count (bug found 2026-12-05).
        fl = {k.split("_", 1)[1][1:]: v for k, v in r.items() if "_f" in k and k.split("_", 1)[0].isdigit() and v == v}
        for k, v in r.items():
            if "_v" in k and k.split("_", 1)[0].isdigit() and v == v:
                d = k.split("_", 1)[1][1:]
                rows.append({"zone": r["zone"], "orbit": int(r["orbit"]), "date": f"{d[:4]}-{d[4:6]}-{d[6:]}",
                             "n_elig": r["n_elig"], "n_valid": v, "n_flood": fl[d]})
    return pd.DataFrame(rows).sort_values(["zone", "date", "orbit"])


def submit(code, geoms):
    fc, orbits = site_fc(code, geoms)
    t = ee.batch.Export.table.toDrive(collection=fc, description=f"a6_{code}", folder="a6_passes", fileNamePrefix=f"a6_{code}",
                                      fileFormat="CSV", selectors=["zone", "orbit", "date", "n_elig", "n_valid", "n_flood"])
    t.start()
    print(code, "orbits", orbits, "task", t.id, flush=True)
    return t.id


def fetch(code, prefix="a6_", out=OUT):
    import google.auth.transport.requests as gr
    sess = gr.AuthorizedSession(ee.data._get_state().credentials if hasattr(ee.data, "_get_state") else ee.data._credentials)
    ext = ".csv" if prefix == "a6_" else ".geojson"
    q = f"name contains '{prefix}{code}' and name contains '{ext}' and trashed = false"
    files = sess.get("https://www.googleapis.com/drive/v3/files", params={"q": q, "fields": "files(id,name,modifiedTime)"}, timeout=120).json()["files"]
    files = [f for f in files if f["name"] == f"{prefix}{code}{ext}"]
    if not files:
        print(code, "not in Drive yet"); return None
    f = max(files, key=lambda f: f["modifiedTime"])
    r = sess.get(f"https://www.googleapis.com/drive/v3/files/{f['id']}", params={"alt": "media"}, timeout=300)
    r.raise_for_status()
    os.makedirs(out, exist_ok=True)
    open(f"{out}/{code}.csv.tmp", "wb").write(r.content)
    if prefix != "a6_":  # stacked export: wide -> long
        import json
        props = pd.DataFrame([f["properties"] for f in json.loads(r.content)["features"]])
        wide_to_long(props).to_csv(f"{out}/{code}.csv.tmp", index=False)
    os.replace(f"{out}/{code}.csv.tmp", f"{out}/{code}.csv")
    print(code, "fetched", len(r.content), "bytes", flush=True)
    return f"{out}/{code}.csv"


def eligible(sites_csv=f"data/processed/a6/sites.csv"):
    """Sites that pass the build-stage rules (centreline ok, >= 1 control, >= 2 ha floodplain in an impact zone),
    tallest first so the height question gets data earliest."""
    S = pd.read_csv(sites_csv, dtype={"code": str})
    ok = (S.status == "ok") & (S.n_controls.fillna(0) >= 1) & ((S.Z1_floodplain_ha.fillna(0) >= 2) | (S.Z2_floodplain_ha.fillna(0) >= 2))
    return S[ok].sort_values("height_m", ascending=False)


def queue(geoms):
    tasks = {t["description"]: t["state"] for t in ee.data.getTaskList() if t["description"].startswith("a6_")}
    for s in eligible().itertuples():
        if os.path.exists(f"{OUT}/{s.code}.csv") or tasks.get(f"a6_{s.code}") in ("READY", "RUNNING", "COMPLETED"):
            continue
        try:
            submit(s.code, geoms)
        except Exception as e:
            print(s.code, "SUBMIT FAILED", str(e)[:150], flush=True)


if __name__ == "__main__":
    mode, codes = sys.argv[1], sys.argv[2:]
    if mode == "queue":
        queue(gpd.read_file(os.environ.get("GEOMS", "data/processed/a6/geoms.gpkg")))
    if mode == "submit":
        geoms = gpd.read_file(os.environ.get("GEOMS", "data/processed/a6/geoms.gpkg"))
        for c in codes:
            submit(c, geoms)
    elif mode == "fetch":
        for c in codes:
            fetch(c)
