"""Read Copernicus Global Flood Monitoring (GFM) layers from the public EODC STAC catalogue.

GFM: ensemble of 3 Sentinel-1 flood algorithms (DLR, LIST, TU Wien), majority vote, 20 m, 2015 onwards
(archive reprocessed with GFM v3.x). No account needed: https://stac.eodc.eu/api/v1/collections/GFM

Layer values used here (per GFM product definition):
  ensemble_flood_extent : 1 = flooded, 0 = not flooded, 255 = no data
  exclusion_mask        : 1 = excluded (radar shadow/layover, urban, dense vegetation, permanent low backscatter)
  reference_water_mask  : 1 = normal (permanent/seasonal) water
"""
import json
import time
import urllib.parse
import urllib.request

import numpy as np
import rasterio
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling
from rasterio.transform import from_bounds

STAC = "https://stac.eodc.eu/api/v1/search"
LAYERS = ("ensemble_flood_extent", "exclusion_mask", "reference_water_mask", "ensemble_likelihood")


def search(geom, start, end, limit=200):
    """All GFM items intersecting a GeoJSON geometry between two ISO dates (follows paging)."""
    body = {"collections": ["GFM"], "intersects": geom, "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z", "limit": limit}
    items, req = [], urllib.request.Request(STAC, json.dumps(body).encode(), {"Content-Type": "application/json"})
    while req is not None:
        d = json.load(urllib.request.urlopen(req, timeout=120))
        items += d["features"]
        nxt = [l for l in d.get("links", []) if l.get("rel") == "next"]
        if not nxt:
            break
        n = nxt[0]
        req = (urllib.request.Request(n["href"], json.dumps(n["body"]).encode(), {"Content-Type": "application/json"})
               if n.get("method") == "POST" else urllib.request.Request(n["href"]))
    return items


def search_bbox(bbox, start, end, limit=200):
    """GET search by lon/lat bbox (the POST /intersects form returns 502 for long date ranges)."""
    q = urllib.parse.urlencode({"collections": "GFM", "bbox": ",".join(map(str, bbox)),
                                "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z", "limit": limit})
    url, out = f"{STAC}?{q}", []
    while url:
        for k in range(5):
            try:
                d = json.load(urllib.request.urlopen(url, timeout=180))
                break
            except Exception:
                if k == 4:
                    raise
                time.sleep(10 * (k + 1))
        out += d["features"]
        nxt = [l for l in d.get("links", []) if l.get("rel") == "next"]
        url = nxt[0]["href"] if nxt else None
    return out


def read_layer(href, bounds, width, height, crs="EPSG:4326"):
    """Read one GFM COG resampled (nearest) onto a fixed lon/lat grid."""
    with rasterio.open(href) as src, WarpedVRT(src, crs=crs, resampling=Resampling.nearest,
                                                transform=from_bounds(*bounds, width, height),
                                                width=width, height=height, nodata=255) as vrt:
        return vrt.read(1)


def read_item(item, bounds, width, height, layers=LAYERS, crs="EPSG:4326"):
    out = {}
    for k in layers:
        if k not in item["assets"]:
            continue
        for n in range(4):
            try:
                out[k] = read_layer(item["assets"][k]["href"], bounds, width, height, crs)
                break
            except Exception:
                if n == 3:
                    raise
                time.sleep(5 * (n + 1))
    return out


def mosaic(items, bounds, width, height, crs="EPSG:4326"):
    """Combine the tiles/frames of one acquisition: flooded wins, then valid not-flooded, else no data."""
    flood = np.full((height, width), 255, np.uint8)
    excl = np.zeros((height, width), bool)
    refw = np.zeros((height, width), bool)
    for it in items:
        if not all(k in it["assets"] for k in ("ensemble_flood_extent", "exclusion_mask", "reference_water_mask")):
            continue  # ~0.2% of items lack exclusion_mask: their pixels can't be judged valid, so they stay no-data
        L = read_item(it, bounds, width, height, ("ensemble_flood_extent", "exclusion_mask", "reference_water_mask"), crs)
        f = L["ensemble_flood_extent"]
        flood = np.where(f == 1, 1, np.where((f == 0) & (flood == 255), 0, flood)).astype(np.uint8)
        excl |= L["exclusion_mask"] == 1
        refw |= L["reference_water_mask"] == 1
    return flood, excl, refw
