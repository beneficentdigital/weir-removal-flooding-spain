"""Parse the Dam Removal Europe Google My Maps KML into a CSV (all countries)."""
import csv, re, sys
src, out = sys.argv[1], sys.argv[2]
t = open(src, encoding="utf-8").read()
rows = []
for folder in re.findall(r"<Folder>(.*?)</Folder>", t, re.S):
    fname = re.search(r"<name>(.*?)</name>", folder).group(1)
    for pm in re.findall(r"<Placemark>(.*?)</Placemark>", folder, re.S):
        g = lambda k: (re.search(rf'<Data name="{re.escape(k)}">\s*<value>(.*?)</value>', pm, re.S) or [None, ""])[1].strip()
        name = re.search(r"<name>(.*?)</name>", pm, re.S)
        m = re.search(r"<coordinates>\s*([-\d.eE]+),([-\d.eE]+)", pm)
        if not m:  # some placemarks lack a point; fall back to the data fields
            m = [None, g("Longitude (WGS84)"), g("Latitiude (WGS84)")]
            if not m[1]: continue
            lon, lat = m[1], m[2]
        else:
            lon, lat = m.groups()
        rows.append(dict(name=name.group(1).strip() if name else "", country=g("Country"),
                         year=g("Year of Removal"), folder=fname, lat=lat, lon=lon))
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
print(len(rows), "rows")
