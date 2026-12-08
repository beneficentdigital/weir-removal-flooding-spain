"""Find matched before/after storm pairs for each picked site.

Storm = declustered peak of catchment 3-day rainfall (ERA5-Land, catchment average), >= 7 days apart.
Storm size = return period of its 3-day total from a GEV fitted to the site's annual-maximum
3-day rain (1984-now). Antecedent wetness = rain in the 30 days before the storm.

Windows: before = the 12 years before the removal year; after = the year after removal onwards.
The removal year itself is excluded (we only know the year, not the date).

Pairs, best first:
  flow-matched  a gauge measured both storms: both >= 2-yr floods at the gauge, peak flows within +-25%
                (flow is the hazard; a small weir does not change it, so extent can be compared)
  rain-matched  otherwise: both storms >= 2-yr rain, 3-day totals within +-20%, antecedent within x1.5 Pairs are ranked by closeness, preferring pairs where both
storms fall in the Sentinel-1 era (from Oct 2014).

Output: data/processed/storm_pairs.csv (top 5 per site), data/processed/site_storms.csv (all storms)
"""
import numpy as np
import pandas as pd
from scipy.stats import genextreme

S1_START = pd.Timestamp("2014-10-01")
TOP = 5

sites = pd.read_csv("data/processed/picked_sites.csv")
rain = pd.read_csv("data/processed/rain_daily.csv", parse_dates=["date"])
link = pd.read_csv("data/processed/removal_gauge.csv")
gev = pd.read_csv("data/processed/gauges.csv").set_index("indroea")
q = pd.read_csv("data/raw/roea/DUERO/afliq.csv", sep=";", usecols=["indroea", "fecha", "caudal"])
q["fecha"] = pd.to_datetime(q.fecha, format="%d/%m/%Y")


def storms_for(rid):
    r = rain[rain.removal_id == rid].set_index("date").sort_index()
    r3, r1 = r.rain_3d_mm, r.rain_mm
    wy = r3.index.year + (r3.index.month >= 10)
    amax = r3.groupby(wy).max()
    amax = amax[amax.index < amax.index.max()]  # drop the incomplete current water year
    c, loc, sc = genextreme.fit(amax.values)
    p2 = genextreme.ppf(0.5, c, loc, sc)
    # decluster: local maxima of 3-day rain above the 1-yr-ish level, >= 7 days apart
    cand = r3[r3 >= 0.6 * p2].sort_values(ascending=False)
    picked = []
    for d, v in cand.items():
        if all(abs((d - p).days) >= 7 for p in picked):
            picked.append(d)
    end = r3.index.max()
    picked = [d for d in picked if (end - d).days >= 3]  # a "peak" on the last days may still be rising
    st = pd.DataFrame({"peak_date": picked})
    st["rain_3d_mm"] = r3.loc[st.peak_date].values
    st["rain_rp_yr"] = [round(1 / max(1e-9, 1 - genextreme.cdf(v, c, loc, sc)), 1) for v in st.rain_3d_mm]
    st["antecedent_30d_mm"] = [round(r1.loc[d - pd.Timedelta(days=33): d - pd.Timedelta(days=3)].sum(), 1) for d in st.peak_date]
    return st.sort_values("peak_date"), p2


def gauge_peak(indroea, day):
    if pd.isna(indroea):
        return np.nan, np.nan
    s = q[(q.indroea == indroea) & (q.fecha.between(day - pd.Timedelta(days=1), day + pd.Timedelta(days=4)))].caudal
    if s.empty or s.isna().all():
        return np.nan, np.nan
    g = gev.loc[indroea]
    v = s.max()
    return v, round(1 / max(1e-9, 1 - genextreme.cdf(v, g.gev_c, g.gev_loc, g.gev_scale)), 1)


all_storms, pairs = [], []
for st_row in sites.itertuples():
    rid = st_row.removal_ids.split()[0]
    y = int(st_row.year)
    st, p2 = storms_for(rid)
    ind = link.set_index("removal_id").indroea.get(rid, np.nan)
    gq = [gauge_peak(ind, d) for d in st.peak_date]
    st["gauge_peak_q"] = [round(a, 2) if pd.notna(a) else np.nan for a, _ in gq]
    st["gauge_rp_yr"] = [b for _, b in gq]
    st["period"] = np.where(st.peak_date.dt.year < y, "before", np.where(st.peak_date.dt.year > y, "after", "removal_year"))
    st.loc[(st.period == "before") & (st.peak_date.dt.year < y - 12), "period"] = "too_early"
    st.insert(0, "site_id", st_row.site_id)
    all_storms.append(st)

    b = st[(st.period == "before") & (st.rain_rp_yr >= 2)]
    a = st[(st.period == "after") & (st.rain_rp_yr >= 2)]
    cands = []
    for x in a.itertuples():
        for z in b.itertuples():
            rr = x.rain_3d_mm / z.rain_3d_mm
            ar = (x.antecedent_30d_mm + 5) / (z.antecedent_30d_mm + 5)
            both_s1 = z.peak_date >= S1_START
            gauge_both = pd.notna(x.gauge_peak_q) and pd.notna(z.gauge_peak_q)
            if gauge_both:
                # flow-matched: both real floods at the gauge, peaks within +-25%
                qr = x.gauge_peak_q / z.gauge_peak_q if z.gauge_peak_q else np.inf
                if not (x.gauge_rp_yr >= 2 and z.gauge_rp_yr >= 2 and 0.75 <= qr <= 1.33):
                    continue
                match_type = "flow-matched"
                closeness = abs(np.log(qr)) + 0.2 * abs(np.log(rr)) - (0.3 if both_s1 else 0)
            elif 1 / 1.2 <= rr <= 1.2 and 1 / 1.5 <= ar <= 1.5:
                match_type = "rain-matched"
                closeness = abs(np.log(rr)) + 0.5 * abs(np.log(ar)) - (0.3 if both_s1 else 0) + 0.5
            else:
                continue
            if True:
                cands.append({"site_id": st_row.site_id, "town": st_row.town, "removal_year": y,
                              "before_date": z.peak_date.date(), "after_date": x.peak_date.date(),
                              "before_rain_3d": z.rain_3d_mm, "after_rain_3d": x.rain_3d_mm,
                              "before_rain_rp": z.rain_rp_yr, "after_rain_rp": x.rain_rp_yr,
                              "before_antecedent": z.antecedent_30d_mm, "after_antecedent": x.antecedent_30d_mm,
                              "before_gauge_rp": z.gauge_rp_yr, "after_gauge_rp": x.gauge_rp_yr,
                              "before_gauge_q": z.gauge_peak_q, "after_gauge_q": x.gauge_peak_q,
                              "match_type": match_type, "both_sentinel1": both_s1, "closeness": round(closeness, 3)})
    cands = sorted(cands, key=lambda c: c["closeness"])
    used, kept = set(), []
    for c in cands:  # each storm used at most once per site
        if c["before_date"] in used or c["after_date"] in used:
            continue
        kept.append(c)
        used |= {c["before_date"], c["after_date"]}
        if len(kept) == TOP:
            break
    pairs += kept
    print(f"{st_row.site_id} {st_row.town:24s} storms>=2yr before {len(b):2d} after {len(a):2d} -> pairs {len(kept)}")

pd.concat(all_storms).to_csv("data/processed/site_storms.csv", index=False)
pd.DataFrame(pairs).to_csv("data/processed/storm_pairs.csv", index=False)
