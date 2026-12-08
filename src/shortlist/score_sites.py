"""Group removals into town sites and rank them on stakes + data quality (never on flood outcomes).

A site = removals sharing the same nearest town/city/village on their reach and the same removal
year (e.g. the three 2022 Ciguiñuela removals at Segovia are one story).

Score components (each 0-1, weights below):
  stakes      people in official T100 risk zones on the reach (log), and settlement size
  observable  upstream catchment area (log): wider floodplain = visible from satellite
  evidence    gauge-measured >=5-yr floods before AND after removal; removal in the Sentinel-1
              era (2016-2024, so S1 images exist on both sides); rainfall covers everyone
  barrier     weir/dam 1.0, gauging station 0.6, bridge/culvert/ford 0.5, unknown 0.7
Penalties: no removal year -> excluded; ambiguous river snap -> flagged for checking (not penalised).
Output: data/processed/site_shortlist.csv
"""
import numpy as np
import pandas as pd

W = {"stakes": 0.40, "observable": 0.20, "evidence": 0.30, "barrier": 0.10}
PLACE_RANK = {"city": 1.0, "town": 0.8, "village": 0.5, "hamlet": 0.2}
BARRIER = {"weir": 1.0, "weir_assumed": 1.0, "dam": 1.0, "gauging_station": 0.6,
           "bridge": 0.5, "culvert": 0.5, "ford": 0.5, "unknown": 0.7}

rem = pd.read_csv("data/processed/duero_removals.csv")
rem = rem[rem.year.notna() & rem.snapped.astype(bool)].copy()
rem["year"] = rem.year.astype(int)
towns = pd.read_csv("data/processed/removal_towns.csv")
risk = pd.read_csv("data/processed/removal_flood_risk.csv")
link = pd.read_csv("data/processed/removal_gauge.csv")
ev = pd.read_csv("data/processed/gauge_events.csv", parse_dates=["peak_date"])

# main settlement on each removal's reach: biggest place class, then nearest
towns["prank"] = towns.place.map(PLACE_RANK)
main_town = (towns.sort_values(["prank", "approx_river_km"], ascending=[False, True])
             .drop_duplicates("removal_id").set_index("removal_id"))
rem = rem.join(main_town[["town", "place", "prank", "direction", "approx_river_km"]], on="removal_id")
rem = rem[rem.town.notna()]
people = risk.groupby("removal_id").people_t100.sum()
rem["people_t100"] = rem.removal_id.map(people).fillna(0)
rem["arpsi"] = rem.removal_id.map(risk.groupby("removal_id").arpsi.first())

# gauge evidence: measured >=5-yr floods within 15 yrs before / any time after (ROEA to Sept 2022)
rem = rem.merge(link[["removal_id", "indroea", "gauge_name"]], on="removal_id", how="left")


def counts(r):
    if pd.isna(r.indroea):
        return pd.Series({"gauge_before_5yr": 0, "gauge_after_5yr": 0})
    e = ev[(ev.indroea == r.indroea) & (ev.return_period_yr >= 5)]
    y = e.peak_date.dt.year
    return pd.Series({"gauge_before_5yr": int(((y < r.year) & (y >= r.year - 15)).sum()),
                      "gauge_after_5yr": int((y > r.year).sum())})


rem = pd.concat([rem, rem.apply(counts, axis=1)], axis=1)

sites = (rem.groupby(["town", "year"])
         .agg(removal_ids=("removal_id", lambda s: " ".join(s)), n_removals=("removal_id", "size"),
              names=("name", lambda s: "; ".join(dict.fromkeys(s))[:120]),
              rivers=("river", lambda s: ", ".join(dict.fromkeys(s.dropna()))),
              place=("place", "first"), prank=("prank", "max"), town_side=("direction", "first"),
              town_river_km=("approx_river_km", "min"), people_t100=("people_t100", "max"),
              arpsi=("arpsi", "first"), upstream_km2=("upstream_km2", "max"),
              barrier=("barrier_type", lambda s: max(s, key=lambda t: BARRIER.get(t, 0.7))),
              max_height_m=("height_m", "max"), gauge=("gauge_name", "first"),
              gauge_before_5yr=("gauge_before_5yr", "max"), gauge_after_5yr=("gauge_after_5yr", "max"),
              snap_check=("snap_ambiguous", "any"), lat=("lat", "mean"), lon=("lon", "mean"))
         .reset_index())

s = sites
s["stakes"] = 0.7 * np.clip(np.log10(1 + s.people_t100) / 4, 0, 1) + 0.3 * s.prank
s["observable"] = np.clip((np.log10(s.upstream_km2.clip(lower=10)) - 1) / 2.7, 0, 1)  # 10 km2 -> 0, ~5000 km2 -> 1
gauge_pair = ((s.gauge_before_5yr > 0) & (s.gauge_after_5yr > 0)).astype(float)
s1_era = s.year.between(2016, 2024).astype(float)
s["evidence"] = np.clip(0.6 * gauge_pair + 0.5 * s1_era + 0.1, 0, 1)
s["barrier_w"] = s.barrier.map(BARRIER).fillna(0.7)
s["score"] = (W["stakes"] * s.stakes + W["observable"] * s.observable
              + W["evidence"] * s.evidence + W["barrier"] * s.barrier_w).round(3)
s["evidence_route"] = np.select([gauge_pair.astype(bool) & s1_era.astype(bool), gauge_pair.astype(bool), s1_era.astype(bool)],
                                ["gauges + Sentinel-1", "gauges (+ Landsat)", "Sentinel-1 + rainfall/model"], "rainfall/model only")
s = s.sort_values("score", ascending=False)
s.round(3).to_csv("data/processed/site_shortlist.csv", index=False)
cols = ["town", "year", "n_removals", "rivers", "people_t100", "upstream_km2", "barrier", "evidence_route", "snap_check", "score"]
print(s[cols].head(20).to_string(index=False, max_colwidth=28))
print(f"\n{len(s)} sites from {len(rem)} dated removals with a settlement on the reach")
