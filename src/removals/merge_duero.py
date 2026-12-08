"""Merge DRE and MITECO ENRR removal records for the Duero into one inventory.

Usage: python src/removals/merge_duero.py
Inputs : data/processed/dre_removals_spain.csv, data/raw/enrr/220311_Azudes_demolidos.shp
Output : data/processed/duero_removals.csv (+ .gpkg)
"""
import re
import geopandas as gpd
import pandas as pd

DUERO_MAIN_BAS = 2040019150  # HydroBASINS L4 main basin (approximate Duero)
DEDUP_M = 150

TYPE_RULES = [  # first match wins; applied to lower-cased name
    ("gauging_station", r"aforo|gauging|gauge|saih|hidrol[oó]gic"),
    ("bridge", r"puente|bridge|pont\b"),
    ("ford", r"vado|bad[eé]n|ford"),
    ("culvert", r"culvert|tubo|caño|alcantarilla"),
    ("dam", r"\bpresa\b|\bdam\b|embalse|pantano"),
    ("weir", r"azud|weir|pesquera|presilla|molino|mill|fábrica|central|obst"),
]


def classify(name: str) -> str:
    n = (name or "").lower()
    for t, pat in TYPE_RULES:
        if re.search(pat, n):
            return t
    return "unknown"


def main():
    dre = pd.read_csv("data/processed/dre_removals_spain.csv")
    dre = dre[dre.MAIN_BAS == DUERO_MAIN_BAS].copy()
    dre = gpd.GeoDataFrame(dre, geometry=gpd.points_from_xy(dre.lon, dre.lat), crs=4326).to_crs(25830)
    dre = dre.rename(columns={"name": "dre_name", "year": "dre_year"})[["dre_name", "dre_year", "geometry"]]
    dre["dre_id"] = range(len(dre))

    en = gpd.read_file("data/raw/enrr/220311_Azudes_demolidos.shp").to_crs(25830)
    en = en[en.DH == "Duero"].copy()
    en = en.rename(columns={"CODIGO": "enrr_id", "NOMBRE": "enrr_name", "CAUCE": "river",
                            "PROVINCIA": "province", "MUNICIPIO": "municipality",
                            "ALTURA__M_": "height_m", "KM_CONECTA": "km_reconnected",
                            "DEMOLICI__": "enrr_year", "ADMINISTRA": "authority",
                            "OBSERVACIO": "enrr_notes"})
    en = en[["enrr_id", "enrr_name", "river", "province", "municipality", "height_m",
             "km_reconnected", "enrr_year", "authority", "enrr_notes", "geometry"]]

    # Match each ENRR record to its nearest DRE record within DEDUP_M and year +-1.
    j = gpd.sjoin_nearest(en, dre, how="left", max_distance=DEDUP_M, distance_col="match_m")
    ok = j.dre_id.notna() & ((j.enrr_year - j.dre_year).abs().le(1) | j.dre_year.isna() | j.enrr_year.isna())
    j.loc[~ok, ["dre_id", "dre_name", "dre_year", "match_m"]] = None
    j = j.sort_values("match_m").drop_duplicates("enrr_id")  # one ENRR row each
    used = set(j.dre_id.dropna().astype(int))
    # A DRE record can only match one ENRR record; keep the closest.
    j.loc[j.duplicated("dre_id", keep="first") & j.dre_id.notna(), ["dre_id", "dre_name", "dre_year", "match_m"]] = None

    dre_only = dre[~dre.dre_id.isin(used)].copy()
    rows = pd.concat([j.drop(columns="index_right", errors="ignore"), dre_only], ignore_index=True)
    rows = gpd.GeoDataFrame(rows, geometry="geometry", crs=25830)

    rows["name"] = rows.enrr_name.fillna(rows.dre_name)
    rows["year"] = rows.enrr_year.where(rows.enrr_year.notna() & (rows.enrr_year > 0), rows.dre_year)
    rows["sources"] = rows.apply(lambda r: "+".join(s for s, k in [("ENRR", "enrr_id"), ("DRE", "dre_id")] if pd.notna(r[k])), axis=1)
    rows["barrier_type"] = rows["name"].map(classify)
    # ENRR only lists weirs and small dams, so unnamed ENRR records are weirs.
    rows.loc[(rows.barrier_type == "unknown") & rows.enrr_id.notna(), "barrier_type"] = "weir_assumed"
    rows["x_25830"], rows["y_25830"] = rows.geometry.x.round(1), rows.geometry.y.round(1)
    ll = rows.to_crs(4326)
    rows["lat"], rows["lon"] = ll.geometry.y.round(6), ll.geometry.x.round(6)
    rows["removal_id"] = [f"DU{i:04d}" for i in range(1, len(rows) + 1)]
    rows["usable_before_after"] = rows.year.notna()

    cols = ["removal_id", "name", "barrier_type", "year", "river", "municipality", "province", "height_m",
            "km_reconnected", "authority", "sources", "enrr_id", "dre_name", "match_m", "lat", "lon",
            "x_25830", "y_25830", "usable_before_after", "enrr_notes"]
    rows = rows[cols + ["geometry"]]
    rows.to_file("data/processed/duero_removals.gpkg", driver="GPKG")
    rows.drop(columns="geometry").to_csv("data/processed/duero_removals.csv", index=False)

    print(f"{len(rows)} Duero removals | sources: {rows.sources.value_counts().to_dict()}")
    print("types:", rows.barrier_type.value_counts().to_dict())
    print("with year:", rows.year.notna().sum(), "| with height:", rows.height_m.gt(0).sum())


if __name__ == "__main__":
    main()
