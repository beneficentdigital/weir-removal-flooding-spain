"""Build reports/visual_check_v2.html from reports/visual_check_v2/index.json.

Same 10 events and numbering as visual_check.html, with the clearer panels from visual_check_v2.py.
"""
import html
import json

IDX = "reports/visual_check_v2/index.json"
OUT = "reports/visual_check_v2.html"

# Per-event notes seen when checking the panels (display only)
NOTES = {
    ("N06", "after"): "The radar pass ends partway across this stretch (black area in the middle panel). "
                      "The east side has no data on this date, so flooding there can't be counted.",
}

CAPTIONS = {
    "aerial": "Aerial photo (dry season). Yellow line: the stretch we measure",
    "change": "Radar change since dry weather. Red: land that turned to water. Black: water in both. Grey: no change",
    "outline": "Radar on the flood date (water is dark) with our flood mask traced. Red line: counted. Thin pink line: outside the stretch, not counted",
}

HEAD = """<title>Flood Map Check v2</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;600&family=Space+Grotesk:wght@600&display=swap">
<style>
/* Layout: short instructions and key, then one card per event with three large panels (stacked on phones); click a panel to enlarge */
:root { --bg:#f4f6f7; --surface:#fff; --fg:#17222a; --muted:#56656e; --line:#d6dde1; --accent:#0f6f8f; --before:#5b6ee1; --after:#c2410c;
  --note-bg:#fff6e0; --note-fg:#6b4a00; --scrim:rgba(8,12,15,.88);
  --display:"Space Grotesk",system-ui,sans-serif; --body:"Public Sans",system-ui,sans-serif; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --bg:#0f161b; --surface:#172229; --fg:#e4ecf0; --muted:#9aabb5; --line:#2a3943; --accent:#4fb3d6; --before:#97a5ff; --after:#fb923c; --note-bg:#3a2e12; --note-fg:#f5d68a; color-scheme:dark } }
:root[data-theme="dark"] { --bg:#0f161b; --surface:#172229; --fg:#e4ecf0; --muted:#9aabb5; --line:#2a3943; --accent:#4fb3d6; --before:#97a5ff; --after:#fb923c; --note-bg:#3a2e12; --note-fg:#f5d68a; color-scheme:dark }
body { background:var(--bg); color:var(--fg); font:15px/1.55 var(--body); padding-left:max(16px,env(safe-area-inset-left,0px)); padding-right:max(16px,env(safe-area-inset-right,0px)); padding-block:28px 48px }
main { max-width:1240px; margin:0 auto; display:grid; gap:20px }
h1,h3 { font-family:var(--display); margin:0; text-wrap:balance } h1 { font-size:28px } h3 { font-size:18px }
.intro { max-width:72ch; display:grid; gap:8px } .intro p { margin:0; color:var(--muted) }
.key { display:flex; flex-wrap:wrap; gap:14px; font-size:13px; color:var(--muted) }
.key span::before { content:""; display:inline-block; width:12px; height:12px; margin-right:6px; vertical-align:-2px; border-radius:2px }
.k1::before { background:#ff1a1a } .k2::before { background:#ff9a9a; opacity:.7 } .k3::before { border:2px solid #ffd400 } .k4::before { background:#b4202a }
.card { background:var(--surface); border:1px solid var(--line); border-radius:10px; padding:16px; display:grid; gap:12px }
.card header { display:flex; gap:12px; align-items:flex-start } .card header>div { min-width:0 }
.num { flex:none; width:28px; height:28px; border-radius:50%; background:var(--accent); color:var(--surface); display:grid; place-items:center; font-weight:600; font-size:13px }
.meta { margin:2px 0 0; color:var(--muted); font-size:13px; font-variant-numeric:tabular-nums }
.when.before { color:var(--before) } .when.after { color:var(--after) }
.note { margin:0; background:var(--note-bg); color:var(--note-fg); border-radius:6px; padding:8px 12px; font-size:13px }
.panels { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; align-items:start }
@media (max-width:760px) { .panels { grid-template-columns:minmax(0,1fr) } }
figure { margin:0; display:grid; gap:4px }
figure button { all:unset; cursor:zoom-in; display:block; border-radius:6px }
figure button:focus-visible { outline:3px solid var(--accent); outline-offset:2px }
figure img { display:block; width:100%; border-radius:6px; border:1px solid var(--line); background:#000 }
figcaption { font-size:12px; color:var(--muted) }
.ask { background:var(--surface); border:1px solid var(--line); border-radius:10px; padding:14px 16px; max-width:72ch }
.ask p { margin:0 }
#zoom { position:fixed; inset:0; background:var(--scrim); display:grid; place-items:center; z-index:20; cursor:zoom-out;
  padding:max(16px,env(safe-area-inset-top,0px)) max(16px,env(safe-area-inset-right,0px)) max(16px,env(safe-area-inset-bottom,0px)) max(16px,env(safe-area-inset-left,0px)) }
#zoom img { max-width:100%; max-height:100%; object-fit:contain; border-radius:4px }
</style>
"""

INTRO = """<section class="intro">
<h1>Is the red really floodwater?</h1>
<p>Same ten floods as the first check, with clearer pictures. For each site you see the biggest flood before the weir was removed and the biggest after. Left: an aerial photo so you can tell fields, trees and gravel pits apart. Middle: what the radar saw change between dry weather and the flood. Right: the radar on the flood date, where water looks dark, with the area our method counted traced around it. Click any picture to enlarge it.</p>
<div class="key"><span class="k1">Red line: counted as flooded</span><span class="k2">Pink line: detected outside the stretch (not counted)</span><span class="k3">The river stretch we measure</span><span class="k4">Radar: new water</span></div>
</section>
<div class="ask"><p>For each numbered card, reply in chat with one word: <strong>correct</strong> (red sits on real flooding), <strong>over</strong> (red on land that looks dry or just wet), or <strong>missed</strong> (new water in the middle panel without red on the right).</p></div>
"""

SCRIPT = """<div id="zoom" hidden><img alt=""></div>
<script>
const z = document.getElementById('zoom'), zi = z.querySelector('img');
document.querySelectorAll('figure button').forEach(b => b.addEventListener('click', () => {
  const i = b.querySelector('img'); zi.src = i.src; zi.alt = i.alt; z.hidden = false; }));
z.addEventListener('click', () => { z.hidden = true; });
document.addEventListener('keydown', e => { if (e.key === 'Escape') z.hidden = true; });
</script>
"""


def card(n, e):
    site, when = html.escape(e["site"]), e["when"]
    label = "before removal" if when == "before" else "after removal"
    lag = e["lag_days"]
    meta = (f"Flood peak {e['peak_date']} · image {e['image_date']} ({lag} day{'' if lag == 1 else 's'} later)"
            f" · modelled flow {round(e['peak_q_m3s'])} m³/s · counted {round(e['flooded_ha'])} ha")
    note = NOTES.get((e["site_id"], when))
    figs = "".join(
        f'<figure><button type="button" aria-label="Enlarge: {CAPTIONS[k]}">'
        f'<img src="visual_check_v2/{e["files"][k]}" alt="{CAPTIONS[k]}, {site}, {label}" loading="lazy"></button>'
        f"<figcaption>{CAPTIONS[k]}</figcaption></figure>"
        for k in ("aerial", "change", "outline"))
    return (f'<article class="card"><header><span class="num">{n}</span><div>'
            f'<h3>{site} · <span class="when {when}">{label}</span></h3><p class="meta">{meta}</p></div></header>'
            + (f'<p class="note">{html.escape(note)}</p>' if note else "")
            + f'<div class="panels">{figs}</div></article>\n')


idx = json.load(open(IDX))
body = "".join(card(i + 1, e) for i, e in enumerate(idx))
open(OUT, "w").write(HEAD + "<main>\n" + INTRO + body + "</main>\n" + SCRIPT)
print(OUT, len(idx), "cards")
