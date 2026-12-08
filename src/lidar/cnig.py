"""CNIG download-centre file search (list only, no downloads). Same query as src/lidar/screen_pairs.py,
but taking any GeoJSON polygon. CNIG only answers over HTTP/1.1 (urllib default)."""
import http.cookiejar
import json
import re
import time
import urllib.parse
import urllib.request

URL = "https://centrodedescargas.cnig.es/CentroDescargas/archivosTotalesSerieVisor"
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
op.addheaders = [("User-Agent", "Mozilla/5.0 (research script; dam removal floods)")]


def search(serie, geom):
    """geom: GeoJSON Polygon or MultiPolygon mapping (EPSG:4326). Returns sorted [(file, listed)] or None on failure."""
    geo = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": geom}]}
    out = set()
    for page in range(1, 20):
        data = urllib.parse.urlencode({"numPagina": page, "codSerie": serie, "coordenadas": json.dumps(geo)}).encode()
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
        found = set(re.findall(r"(\S+\.(?:laz|LAZ)) \( ([\d, \-]+) \)", txt))
        if not found - out:
            break
        out |= found
        time.sleep(1)
    return sorted(out)


def campaign(name):
    m = re.search(r"PNOA[_-](\d{4})", name)
    return int(m.group(1)) if m else None
