#!/usr/bin/env python3
"""
m8_site_stats.py — one compact JSON for the website's Stats page.

Run: python3 m8_site_stats.py <viz_data.json> <radial.json> <neighborhoods.json> <stats.json> <out.json>
(refresh_all.py runs this for you.)

Every chart on the Stats page reads one key of the output; each block below builds one key.
Territories are the README's folder color groups (radial.json "g").
"""
import json, sys, math, datetime
from collections import Counter, defaultdict

VIZ, RADIAL, HOODS, STATS, OUT = sys.argv[1:6]
viz, rad, hoods, st = (json.load(open(p, encoding="utf-8")) for p in (VIZ, RADIAL, HOODS, STATS))
V = viz["venues"]; PA = viz["people_appearances"]; NAMES = viz["people_names"]
RV = rad["venues"]
assert [v["name"] for v in V] == [v["n"] for v in RV], "viz_data and radial venue order differ"
TERR = [v["g"] for v in RV]                      # territory per venue index
POLE = [v["pole"] for v in RV]
YEAR_MIN, YEAR_MAX = 1960, datetime.date.today().year   # TWEAKABLE: time window for year charts
TAIL_MIN = 11                                    # TWEAKABLE: people with this many venues get named dots
ENTRY_MIN_BRIDGES = 20                           # TWEAKABLE: venues need this many bridge people for an entry rate
out = {"generated": datetime.date.today().isoformat()}

# ---------------------------------------------------------------- block: originals from stats.json
s = dict(st["summary"]); s.pop("isolated_venues", None)
out["summary"] = s | {k: st["category_vs_community"][k] for k in ("nmi", "ari", "modularity", "n_communities")}
out["growth"] = st["growth"]
out["bridges"] = st["top_bridges"][:25]
out["pairs_shared"] = st["top_pairs_shared"][:15]
out["pairs_jaccard"] = st["top_pairs_jaccard"][:15]
terr_by_name = {v["n"]: v["g"] for v in RV}
out["central"] = [{"n": v["venue"], "t": terr_by_name.get(v["venue"], "Unspecified"), "p": v["people"], "d": v["degree"],
                   "b": v["betweenness"], "e": v["eigenvector"]}
                  for v in sorted(st["venues"], key=lambda v: -v["betweenness"])[:25]]

# ---------------------------------------------------------------- block: #1 territory x neighborhood heatmap
terrs = [t for t, _ in Counter(TERR).most_common()]
hm = {}
for level in ("coarse", "medium", "fine"):
    slices = hoods.get(level, [])
    seen = Counter(sl["title"] for sl in slices); n_seen = Counter()
    cols, cells = [], [[0] * len(slices) for _ in terrs]
    for j, sl in enumerate(slices):
        title = sl["title"]
        if seen[title] > 1:                       # duplicate titles get (a), (b)…
            title += f" ({'abcdefgh'[n_seen[title]]})"; n_seen[sl['title']] += 1
        cols.append({"key": sl["key"], "title": title, "n": len(sl["venues"]), "auto": sl.get("auto", False)})
        for vi in sl["venues"]:
            cells[terrs.index(TERR[vi])][j] += 1
    hm[level] = {"cols": cols, "cells": cells}
out["heatmap"] = {"rows": terrs, "levels": hm}

# ---------------------------------------------------------------- block: #2 how many venues per person
nv = [len({a[0] for a in apps}) for apps in PA]
BINS = [(1, 1), (2, 2), (3, 3), (4, 5), (6, 10), (11, 20), (21, 999)]
out["reach"] = {
    "bins": [{"label": f"{a}" if a == b else (f"{a}–{b}" if b < 999 else f"{a}+"), "n": sum(1 for x in nv if a <= x <= b)} for a, b in BINS],
    "tail": sorted(({"n": NAMES[i], "v": x} for i, x in enumerate(nv) if x >= TAIL_MIN), key=lambda r: -r["v"]),
}

# ---------------------------------------------------------------- block: #5 size vs connections
pts = [{"n": v["venue"], "t": terr_by_name.get(v["venue"], "Unspecified"), "p": v["people"], "d": v["degree"]}
       for v in st["venues"] if v["people"] > 0 and v["degree"] > 0]
xs = [math.log10(p["p"]) for p in pts]; ys = [math.log10(p["d"]) for p in pts]
mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
icpt = my - slope * mx
for p, x, y in zip(pts, xs, ys):
    p["r"] = round(y - (icpt + slope * x), 3)       # >0 = more connected than its size predicts
out["size_degree"] = {"points": pts, "fit": {"slope": round(slope, 4), "intercept": round(icpt, 4)}}

# ---------------------------------------------------------------- block: #4 pole closeness by founding year
out["pole_year"] = [{"n": rv["n"], "t": rv["g"], "y": rv["y"], "s": rv["s"], "p": rv["p"]}
                    for rv in RV if rv["y"] and not rv["pole"] and YEAR_MIN - 60 <= rv["y"] <= YEAR_MAX]

# ---------------------------------------------------------------- block: #6 territory mix over time
years = list(range(YEAR_MIN, YEAR_MAX + 1))
apps = {t: [0] * len(years) for t in terrs}
for person in PA:
    for vi, y0, _ in person:
        if y0 and YEAR_MIN <= y0 <= YEAR_MAX:
            apps[TERR[vi]][y0 - YEAR_MIN] += 1
active = {t: [0] * len(years) for t in terrs}
for vi, v in enumerate(V):
    if not v.get("year_start"): continue
    y1 = v.get("year_end") or YEAR_MAX
    for y in range(max(v["year_start"], YEAR_MIN), min(y1, YEAR_MAX) + 1):
        active[TERR[vi]][y - YEAR_MIN] += 1
out["terr_time"] = {"years": years, "terrs": terrs, "appearances": [apps[t] for t in terrs], "venues": [active[t] for t in terrs]}

# ---------------------------------------------------------------- block: #7 entry points for bridge people
first = Counter(); bridges_at = Counter(); flow = defaultdict(Counter); ties = 0; used = 0
for person in PA:
    vs = {a[0] for a in person}
    if len(vs) < 2: continue
    for vi in vs: bridges_at[vi] += 1
    dated = [(a[1], a[0]) for a in person if a[1]]
    if not dated: continue
    y = min(dated)[0]; firsts = {vi for yy, vi in dated if yy == y}; used += 1; ties += len(firsts) > 1
    later = {TERR[vi] for vi in vs - firsts}
    for vi in firsts:
        first[vi] += 1 / len(firsts)
        for t in later: flow[TERR[vi]][t] += 1 / len(firsts)
out["entry"] = {
    "venues": sorted(({"n": V[vi]["name"], "t": TERR[vi], "first": round(c, 1), "bridges": bridges_at[vi],
                       "rate": round(c / bridges_at[vi], 3)} for vi, c in first.items() if bridges_at[vi] >= ENTRY_MIN_BRIDGES),
                     key=lambda r: -r["first"]),
    "flow": {"terrs": terrs, "cells": [[round(flow[a][b], 1) for b in terrs] for a in terrs]},
    "people_used": used, "tied": ties,
}

json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(f"site stats → {OUT}: {len(out['reach']['tail'])} named tail people, {len(out['entry']['venues'])} entry venues, "
      f"{len(out['pole_year'])} dated venues on the pole chart")
