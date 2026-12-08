"""Keep DRE removals inside Spain and assign each to a HydroBASINS main basin."""
import sys, geopandas as gpd, pandas as pd
dre, ne, hb, out = sys.argv[1:5]
d = pd.read_csv(dre)
g = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.lon, d.lat), crs=4326)
es = gpd.read_file(ne).query("ADM0_A3 == 'ESP'")[["geometry"]]
g = gpd.sjoin(g, es, predicate="within").drop(columns="index_right")
b = gpd.read_file(hb)[["HYBAS_ID", "MAIN_BAS", "geometry"]]
g = gpd.sjoin(g, b, predicate="within", how="left").drop(columns="index_right")
g["year"] = pd.to_numeric(g.year, errors="coerce").astype("Int64")
g.drop(columns="geometry").to_csv(out, index=False)
print(len(g), "Spanish removals")
