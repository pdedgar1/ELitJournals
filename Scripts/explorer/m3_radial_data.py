#!/usr/bin/env python3
"""Module 3 data — positions for the 2D concentric explorer.

Run: python3 m3_radial_data.py <graph_data.json> <out/venue_stats.csv> <out/radial.json>
"Nearness" to the pole = share of a venue's contributors who also appear at any pole venue.
"""
import csv, json, re, sys, unicodedata
from collections import defaultdict
GRAPH, VSTATS, OUTF = sys.argv[1:4]

# TWEAKABLE: the pole. Every venue whose name contains "ELO", plus E-Poetry.
POLE_RE = re.compile(r"\bELO\b")
POLE_EXTRA = {"E-Poetry"}
MIN_VENUES_FOR_PERSON = 2   # bridges only

g = json.load(open(GRAPH))
vs = {r["venue"]: r for r in csv.DictReader(open(VSTATS, encoding="utf-8"))}
def k(x): return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().lower())
vkeys = {k(v) for v in g["venues"]}
people = {p: a for p, a in g["people"].items() if k(p) not in vkeys}   # same cleaning as module 2

pole = sorted(v for v in vs if POLE_RE.search(v) or v in POLE_EXTRA)
vp = defaultdict(set)
for p, apps in people.items():
    for a in apps:
        vp[a["venue"]].add(p)
pole_people = set().union(*(vp[v] for v in pole))

# ---- block: README territories (folder -> group, matching the README's Obsidian color groups)
TERRITORY = {"Publications - Lit Mags": "Literary Magazines", "Awards": "Awards", "Conferences": "Conferences",
             "Organizations": "Organizations", "Publications - Academic": "Academic Publications",
             "Anthologies": "Anthologies", "People + Labs": "People + Labs", "Archives": "Archives",
             "Publications - Art Mags": "Art Magazines"}
def territory(v):
    top = g["venues"][v]["source_files"][0].split("/")[0]
    if top == "Conferences" and "ELO Conference" in v:
        return "ELO Conference"
    return TERRITORY.get(top, "Unspecified")

names = sorted(vs)
idx = {v: i for i, v in enumerate(names)}
venues = []
for v in names:
    r = vs[v]
    n = len(vp[v])
    share = 1.0 if v in pole else (len(vp[v] & pole_people) / n if n else 0.0)
    venues.append({"n": v, "g": territory(v), "c": r["category"], "k": int(r["community"]), "p": n,
                   "b": float(r["betweenness"]), "e": float(r["eigenvector"]),
                   "s": round(share, 4), "pole": v in pole,
                   "y": int(float(r["start_year"])) if r["start_year"] else None})

persons = []
for p, apps in people.items():
    vv = sorted({idx[a["venue"]] for a in apps if a["venue"] in idx})
    if len(vv) < MIN_VENUES_FOR_PERSON:
        continue
    ys = [a["year_start"] for a in apps if a.get("year_start")]
    persons.append({"n": p, "v": vv, "a": p in pole_people, "y": min(ys) if ys else None})

out = {"pole": pole, "polePeople": len(pole_people), "venues": venues, "people": persons}
json.dump(out, open(OUTF, "w"), ensure_ascii=False, separators=(",", ":"))
print("pole:", pole)
print("pole people:", len(pole_people), "| venues:", len(venues), "| bridges:", len(persons))
