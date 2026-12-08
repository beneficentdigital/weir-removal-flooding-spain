"""Build the shortlist review page (top N sites on a Duero map + one card per site).

Usage: python src/story/build_review_page.py [N]
Output: reports/shortlist_review.html
"""
import html
import json
import math
import sys

import geopandas as gpd
import pandas as pd

N = int(sys.argv[1]) if len(sys.argv) > 1 else 15
W, H, PAD = 760, 520, 18

sites = pd.read_csv("data/processed/site_shortlist.csv").head(N).reset_index(drop=True)
rem = pd.read_csv("data/processed/duero_removals.csv")
riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_duero_bbox.gpkg")
riv = riv[(riv.UPLAND_SKM > 1500)]
risk_cells = pd.read_csv("data/processed/removal_flood_risk.csv")

# keep the map on the Duero removals' extent
lon0, lon1 = rem.lon.min() - 0.3, rem.lon.max() + 0.3
lat0, lat1 = rem.lat.min() - 0.25, rem.lat.max() + 0.25
kx = math.cos(math.radians((lat0 + lat1) / 2))
sx = (W - 2 * PAD) / ((lon1 - lon0) * kx)
sy = (H - 2 * PAD) / (lat1 - lat0)
s = min(sx, sy)
W = int((lon1 - lon0) * kx * s + 2 * PAD)
H = int((lat1 - lat0) * s + 2 * PAD)


def xy(lon, lat):
    return PAD + (lon - lon0) * kx * s, PAD + (lat1 - lat) * s


riv = riv.cx[lon0:lon1, lat0:lat1]
paths = []
for g, up in zip(riv.geometry.simplify(0.004), riv.UPLAND_SKM):
    lines = [g] if g.geom_type == "LineString" else list(g.geoms)
    w = 0.8 if up < 5000 else (1.4 if up < 20000 else 2.2)
    for ln in lines:
        pts = [xy(x, y) for x, y in ln.coords]
        paths.append(f'<path d="M{" L".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" stroke-width="{w}"/>')

dots = "".join(f'<circle cx="{xy(r.lon, r.lat)[0]:.1f}" cy="{xy(r.lon, r.lat)[1]:.1f}" r="1.8"/>'
               for r in rem.dropna(subset=["lat"]).itertuples())

marks = []
for i, r in sites.iterrows():
    x, y = xy(r.lon, r.lat)
    marks.append(f'<g class="mk" data-i="{i + 1}"><circle cx="{x:.1f}" cy="{y:.1f}" r="9"/>'
                 f'<text x="{x:.1f}" y="{y + 3.6:.1f}">{i + 1}</text></g>')

EVIDENCE_TEXT = {
    "gauges + Sentinel-1": "Measured floods on both sides of the removal, and radar images from both sides.",
    "gauges (+ Landsat)": "Measured floods on both sides. Removed before radar satellites, so older 30 m Landsat images only.",
    "Sentinel-1 + rainfall/model": "Radar images exist before and after. Measured gauge data stops in Sept 2022, so storms after that are sized by rainfall and the flow model.",
    "rainfall/model only": "No measured floods after removal and no radar images before it. Weakest evidence.",
}
BARRIER_TEXT = {"weir": "weir", "weir_assumed": "weir (unnamed)", "dam": "small dam", "gauging_station": "gauging-station weir",
                "bridge": "bridge", "culvert": "culvert", "ford": "ford", "unknown": "barrier (type not recorded)"}


def esc(v):
    return html.escape(str(v)) if pd.notna(v) and v != "" else ""


cards = []
for i, r in sites.iterrows():
    flags = []
    g = str(r.gauge) if pd.notna(r.gauge) else ""
    if "EMBALSE" in g.upper():
        flags.append("Gauge is below a reservoir, so flows are partly controlled by dam releases.")
    if r.snap_check:
        flags.append("River match needs a visual check.")
    if r.place == "hamlet":
        flags.append("Settlement is a hamlet; check whether it is the place people would recognise.")
    if pd.isna(r.gauge) or g == "":
        flags.append("No gauge on the same river; rainfall and the flow model carry the flood sizing.")
    people = int(r.people_t100) if pd.notna(r.people_t100) else 0
    stake = (f"{people:,} people live in the official 1-in-100-year flood zone on this stretch."
             if people else "No official 1-in-100-year risk zone on this stretch.")
    side = "at the removal" if r.town_river_km == 0 else f"{r.town_river_km:g} km {r.town_side}"
    gauge_line = (f"{esc(g.title())}: {int(r.gauge_before_5yr)} big floods in the 15 years before, "
                  f"{int(r.gauge_after_5yr)} after (to Sept 2022)." if g else "None linked.")
    cards.append(f"""
<article class="card" id="site-{i + 1}">
  <header><span class="rank">{i + 1}</span><div><h3>{esc(r.town)}</h3>
  <p class="meta">{int(r.year)} · {int(r.n_removals)} × {BARRIER_TEXT.get(r.barrier, r.barrier)}{(' · ' + esc(r.rivers)) if esc(r.rivers) else ''}</p></div>
  <span class="score" title="Ranking score (stakes 40%, evidence 30%, river size 20%, barrier 10%)">{r.score:.2f}</span></header>
  <dl>
    <dt>What was removed</dt><dd>{esc(r.names)}</dd>
    <dt>Town</dt><dd>{esc(r.town)} ({esc(r.place)}), {side}</dd>
    <dt>At stake</dt><dd>{stake}</dd>
    <dt>River size</dt><dd>{int(round(r.upstream_km2)):,} km² drains to this point</dd>
    <dt>Gauge</dt><dd>{gauge_line}</dd>
    <dt>Evidence</dt><dd><span class="route">{esc(r.evidence_route)}</span> {EVIDENCE_TEXT.get(r.evidence_route, '')}</dd>
  </dl>
  {''.join(f'<p class="flag">{esc(f)}</p>' for f in flags)}
  <p class="ids">{esc(r.removal_ids)} · <a href="https://www.google.com/maps/@{r.lat:.5f},{r.lon:.5f},16z/data=!3m1!1e3" target="_blank" rel="noopener">satellite view</a></p>
</article>""")

page = f"""<title>Duero Removal Shortlist</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600&family=Space+Grotesk:wght@500;600&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
/* Layout: intro, then map beside a ranked list on wide screens, stacked on phones */
:root {{
  --bg: #f5f7f8; --surface: #ffffff; --fg: #18232b; --muted: #55656f; --line: #d5dde2;
  --river: #4d8fb3; --dot: #9aa9b2; --accent: #0f6f8f; --accent-fg: #ffffff; --warn: #9a5b00; --warn-bg: #fff3df;
  --display: "Space Grotesk", system-ui, sans-serif; --body: "Public Sans", system-ui, sans-serif; --mono: "IBM Plex Mono", ui-monospace, monospace;
}}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{
  --bg: #0f171c; --surface: #16222a; --fg: #e3ebef; --muted: #9bacb6; --line: #2a3a44;
  --river: #5fa7cf; --dot: #5d6f7a; --accent: #4fb3d6; --accent-fg: #0b1418; --warn: #f0b562; --warn-bg: #2e2412; color-scheme: dark }} }}
:root[data-theme="dark"] {{
  --bg: #0f171c; --surface: #16222a; --fg: #e3ebef; --muted: #9bacb6; --line: #2a3a44;
  --river: #5fa7cf; --dot: #5d6f7a; --accent: #4fb3d6; --accent-fg: #0b1418; --warn: #f0b562; --warn-bg: #2e2412; color-scheme: dark }}
body {{ background: var(--bg); color: var(--fg); font: 15px/1.55 var(--body);
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); padding-block: 28px 48px; }}
main {{ max-width: 1180px; margin: 0 auto; display: grid; gap: 28px; }}
h1, h2, h3 {{ font-family: var(--display); text-wrap: balance; margin: 0; }}
h1 {{ font-size: 30px; line-height: 1.15; }}
h2 {{ font-size: 13px; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); font-weight: 600; }}
.intro {{ display: grid; gap: 10px; max-width: 68ch; }}
.intro p {{ margin: 0; color: var(--muted); }}
.layout {{ display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: 28px; align-items: start; }}
@media (max-width: 900px) {{ .layout {{ grid-template-columns: minmax(0, 1fr); }} }}
.mapwrap {{ position: sticky; top: calc(env(safe-area-inset-top, 0px) + 12px); background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 12px; display: grid; gap: 8px; }}
@media (max-width: 900px) {{ .mapwrap {{ position: static; }} }}
svg {{ width: 100%; height: auto; display: block; }}
.rivers path {{ fill: none; stroke: var(--river); stroke-linecap: round; stroke-linejoin: round; opacity: .75; }}
.dots circle {{ fill: var(--dot); }}
.mk circle {{ fill: var(--accent); stroke: var(--surface); stroke-width: 2; }}
.mk text {{ fill: var(--accent-fg); font: 600 10px var(--mono); text-anchor: middle; }}
.mk {{ cursor: pointer; }}
.legend {{ display: flex; flex-wrap: wrap; gap: 14px; font-size: 12px; color: var(--muted); }}
.legend span::before {{ content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; vertical-align: -1px; }}
.legend .l1::before {{ background: var(--accent); }} .legend .l2::before {{ background: var(--dot); width: 6px; height: 6px; }}
.legend .l3::before {{ background: var(--river); border-radius: 0; height: 2px; vertical-align: 3px; }}
.list {{ display: grid; gap: 14px; min-width: 0; }}
.card {{ background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 16px 18px; display: grid; gap: 10px; scroll-margin-top: 16px; }}
.card:target, .card.hl {{ border-color: var(--accent); box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 35%, transparent); }}
.card header {{ display: flex; gap: 12px; align-items: flex-start; }}
.card header > div {{ flex: 1; min-width: 0; }}
.rank {{ font: 600 13px var(--mono); background: var(--accent); color: var(--accent-fg); border-radius: 50%; width: 26px; height: 26px; display: grid; place-items: center; flex: none; }}
h3 {{ font-size: 19px; }}
.meta {{ margin: 2px 0 0; color: var(--muted); font-size: 13px; }}
.score {{ font: 500 13px var(--mono); color: var(--muted); font-variant-numeric: tabular-nums; }}
dl {{ display: grid; grid-template-columns: 8.5em minmax(0, 1fr); gap: 6px 12px; margin: 0; font-size: 14px; }}
@media (max-width: 480px) {{ dl {{ grid-template-columns: minmax(0, 1fr); }} dt {{ margin-top: 4px; }} }}
dt {{ color: var(--muted); font-size: 12px; letter-spacing: .04em; text-transform: uppercase; padding-top: 2px; }}
dd {{ margin: 0; }}
.route {{ font: 500 12px var(--mono); border: 1px solid var(--line); border-radius: 4px; padding: 1px 6px; margin-right: 4px; white-space: nowrap; }}
.flag {{ margin: 0; font-size: 13px; color: var(--warn); background: var(--warn-bg); border-radius: 6px; padding: 6px 10px; }}
.ids {{ margin: 0; font: 12px var(--mono); color: var(--muted); }}
a {{ color: var(--accent); }}
a:focus-visible, .mk:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
.method {{ max-width: 72ch; color: var(--muted); font-size: 14px; display: grid; gap: 8px; }}
.method p {{ margin: 0; }}
</style>
<main>
  <section class="intro">
    <h2>Duero basin · dam and weir removals</h2>
    <h1>Which towns should the flood story focus on?</h1>
    <p>These are the top {N} of {len(pd.read_csv("data/processed/site_shortlist.csv"))} sites where a removed weir or dam has a settlement on the same river within 5 km. They are ranked only on what is at stake and how good the data is. No flood results were used, so this list does not favour any answer.</p>
    <p>Pick 5 to 8 to take forward. Mix the evidence types if you can: recent removals have radar images, while older ones have measured gauge floods on both sides.</p>
  </section>
  <div class="layout">
    <div class="mapwrap">
      <svg viewBox="0 0 {W} {H}" role="img" aria-label="Map of the Duero basin with all {len(rem)} removals and the top {N} sites numbered">
        <g class="rivers">{''.join(paths)}</g>
        <g class="dots">{dots}</g>
        <g>{''.join(marks)}</g>
      </svg>
      <div class="legend"><span class="l1">Shortlisted site</span><span class="l2">Other removal</span><span class="l3">River (over 1,500 km²)</span></div>
    </div>
    <div class="list">{''.join(cards)}</div>
  </div>
  <section class="method">
    <h2>How the ranking works</h2>
    <p>At stake (40%): people living in MITECO's official 1-in-100-year flood-risk zones on the 5 km stretch, plus settlement size. Evidence (30%): measured floods of 1-in-5-year size or bigger at a gauge on the same river both before and after removal, and whether the removal falls in the Sentinel-1 radar era (2016–2024). River size (20%): bigger catchments flood wider and show up better from space. Barrier (10%): weirs and dams count more than bridges or gauging-station weirs.</p>
    <p>Sources: Dam Removal Europe map, MITECO ENRR demolished weirs (to March 2022), MITECO/CEDEX gauge yearbook (to Sept 2022), SNCZI T100 population-risk zones, HydroRIVERS, OpenStreetMap places.</p>
  </section>
</main>
<script>
document.querySelectorAll('.mk').forEach(function (m) {{
  m.setAttribute('tabindex', '0');
  function go() {{
    var c = document.getElementById('site-' + m.dataset.i);
    if (!c) return;
    document.querySelectorAll('.card.hl').forEach(function (x) {{ x.classList.remove('hl'); }});
    c.classList.add('hl');
    c.scrollIntoView({{ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' }});
  }}
  m.addEventListener('click', go);
  m.addEventListener('keydown', function (e) {{ if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); go(); }} }});
}});
</script>
"""
import os
os.makedirs("reports", exist_ok=True)
open("reports/shortlist_review.html", "w").write(page)
print("wrote reports/shortlist_review.html", round(len(page) / 1024), "KB")
