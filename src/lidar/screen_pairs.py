"""Spain-wide screen: which removals have PNOA LiDAR point clouds before and after removal.

For each removal (data/processed/dre_removals_spain.csv, years 2016-2024) this queries the CNIG
download-centre file search (no downloads) for the 2nd (LIDA2) and 3rd (LIDA3) LiDAR coverages
over a small box around the point (+-0.002 deg), and records the files found with the campaign
year in the file name (PNOA_<year>_...) and the year the site lists.

Classification (campaign year is taken as a lower bound on the flight year; checked on a sample
with src/lidar/laz_dates.py, see research.md L):
  before_ok  : a LIDA2 (or 1st-coverage LIDAR) campaign year < removal year
  after      : 'clear' if a LIDA3 campaign year > removal year,
               'same_year' if only == removal year (needs flight date vs removal month),
               'none' otherwise
Output: data/processed/lidar/pairs_screen.csv (one row per removal). Polite: 1 request/second.
CNIG only answers over HTTP/1.1 (urllib default).
"""
import csv
import http.cookiejar
import json
import os
import re
import time
import urllib.parse
import urllib.request

import pandas as pd

URL = "https://centrodedescargas.cnig.es/CentroDescargas/archivosTotalesSerieVisor"
OUT = "data/processed/lidar/pairs_screen.csv"
D = 0.002

op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
op.addheaders = [("User-Agent", "Mozilla/5.0 (research script; dam removal floods)")]


def search(serie, lon, lat):
    poly = [[[lon - D, lat - D], [lon + D, lat - D], [lon + D, lat + D], [lon - D, lat + D], [lon - D, lat - D]]]
    geo = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": poly}}]}
    data = urllib.parse.urlencode({"numPagina": 1, "codSerie": serie, "coordenadas": json.dumps(geo)}).encode()
    for attempt in range(3):
        try:
            with op.open(URL, data=data, timeout=60) as r:
                t = r.read().decode("utf-8", "ignore")
            break
        except Exception:
            time.sleep(5 * (attempt + 1))
    else:
        return None
    t = re.sub(r"<script.*?</script>", "", t, flags=re.S)
    txt = " ".join(re.sub(r"<[^>]+>", " ", t).split())
    return sorted(set(re.findall(r"(\S+\.(?:laz|LAZ)) \( ([\d, \-]+) \)", txt)))


def campaign(name):
    m = re.search(r"PNOA[_-](\d{4})", name)
    return int(m.group(1)) if m else None


d = pd.read_csv("data/processed/dre_removals_spain.csv")
d = d[d.year.between(2016, 2024)].reset_index(drop=True)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
done = set()
if os.path.exists(OUT):
    done = set(pd.read_csv(OUT).idx)
with open(OUT, "a", newline="") as f:
    w = csv.writer(f)
    if not done:
        w.writerow(["idx", "name", "year", "lat", "lon", "lida1_campaigns", "lida2_files", "lida2_campaigns", "lida3_files",
                    "lida3_campaigns", "lida3_listed", "before_ok", "after"])
    for i, r in d.iterrows():
        if i in done:
            continue
        res = {}
        for s in ("LIDAR", "LIDA2", "LIDA3"):
            res[s] = search(s, r.lon, r.lat)
            time.sleep(1)
        if any(v is None for v in res.values()):
            w.writerow([i, r["name"], int(r.year), r.lat, r.lon, "", "ERR", "", "ERR", "", "", "", "error"])
            continue
        c1 = sorted({campaign(n) for n, _ in res["LIDAR"]} - {None})
        c2 = sorted({campaign(n) for n, _ in res["LIDA2"]} - {None})
        c3 = sorted({campaign(n) for n, _ in res["LIDA3"]} - {None})
        y = int(r.year)
        after = "clear" if any(c > y for c in c3) else ("same_year" if y in c3 else "none")
        w.writerow([i, r["name"], y, r.lat, r.lon, " ".join(map(str, c1)), len(res["LIDA2"]), " ".join(map(str, c2)), len(res["LIDA3"]),
                    " ".join(map(str, c3)), " ".join(sorted({l for _, l in res["LIDA3"]})),
                    any(c < y for c in c2 + c1), after])
        f.flush()
print("done", len(d))
