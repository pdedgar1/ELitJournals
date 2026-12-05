#!/usr/bin/env python3
"""Module 1 — merge venue dates from the project CSV into the vault graph.

Input : graph_data.json (from Scripts/compute_graph.py in the vault)
        E-Lit_venue_dates_export.csv (project doc)
Output: venues.csv  — one row per venue, with the final start year and where it came from
        people.csv  — one row per person: venue count, first/last year seen
Run   : python3 m1_merge_dates.py <graph_data.json> <dates.csv> <outdir>
"""
import csv, json, re, sys, unicodedata
from collections import defaultdict
from pathlib import Path

GRAPH, DATES, OUT = map(Path, sys.argv[1:4])
OUT.mkdir(parents=True, exist_ok=True)

def key(s):  # loose name match: no accents/case/punctuation
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)

g = json.load(open(GRAPH))
venues, people = g["venues"], g["people"]

# ---- block: CSV dates
csv_dates = {}
for r in csv.DictReader(open(DATES, encoding="utf-8")):
    if r["start_year"].strip():
        csv_dates[key(r["venue"])] = (r["venue"], int(float(r["start_year"])), r["confidence"] or "")
used = set()

# ---- block: unique people per venue + per-person years
vpeople = defaultdict(set)
for name, apps in people.items():
    for a in apps:
        vpeople[a["venue"]].add(name)

# ---- block: venues table
rows = []
for name, v in venues.items():
    k = key(name)
    src, start, conf = "none", None, ""
    if v.get("dated") and v.get("year_start"):
        src, start = "vault", v["year_start"]
    elif k in csv_dates:
        src, start, conf = "csv", csv_dates[k][1], csv_dates[k][2]
    if k in csv_dates:
        used.add(k)
    rows.append({"venue": name, "category": v["category"], "people": len(vpeople[name]),
                 "start_year": start, "end_year": v.get("year_end") if src == "vault" else None,
                 "date_source": src, "csv_confidence": conf})
with open(OUT / "venues.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)

# ---- block: people table
prow = []
for name, apps in people.items():
    ys = [a["year_start"] for a in apps if a.get("year_start")]
    prow.append({"person": name, "venues": len({a["venue"] for a in apps}),
                 "appearances": len(apps), "first_year": min(ys) if ys else None,
                 "last_year": max(ys) if ys else None})
with open(OUT / "people.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=prow[0].keys()); w.writeheader(); w.writerows(prow)

# ---- block: report
from collections import Counter
c = Counter(r["date_source"] for r in rows)
print("venues:", len(rows), dict(c))
print("CSV rows with a year that matched no vault venue:")
for k, (n, y, _) in sorted(csv_dates.items()):
    if k not in used:
        print("   ", n, y)
print("still undated (top 15 by people):")
for r in sorted((r for r in rows if r["date_source"] == "none"), key=lambda r: -r["people"])[:15]:
    print("   ", r["venue"], r["people"])
