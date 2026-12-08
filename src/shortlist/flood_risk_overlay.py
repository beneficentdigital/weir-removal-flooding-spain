"""Overlay official SNCZI T100 population-risk zones on each removal's 5 km reaches.

Output: data/processed/removal_flood_risk.csv: per removal and direction, the people living
in T100 risk polygons intersecting the reach buffer, the municipalities and the ARPSI codes.
"""
import geopandas as gpd
import pandas as pd

reach = gpd.read_file("data/processed/removal_reaches.gpkg")
risk = gpd.read_file("data/raw/t100/riesgo_poblacion_t100_duero.gpkg")[["COD_ARPSI", "NOM_MUNICI", "NUM_AFE_ZI", "geometry"]]
j = gpd.sjoin(reach, risk, predicate="intersects")
out = (j.groupby(["removal_id", "direction"])
         .agg(people_t100=("NUM_AFE_ZI", "sum"),
              municipalities=("NOM_MUNICI", lambda s: ", ".join(sorted(set(s)))),
              arpsi=("COD_ARPSI", lambda s: ", ".join(sorted(set(s)))))
         .reset_index())
out.to_csv("data/processed/removal_flood_risk.csv", index=False)
w = out.pivot_table(index="removal_id", columns="direction", values="people_t100", aggfunc="sum").fillna(0)
print(f"removals with an official T100 risk zone on the reach: {len(w)}")
print("... with >= 100 people at risk:", int((w.sum(axis=1) >= 100).sum()))
