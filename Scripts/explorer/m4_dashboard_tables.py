#!/usr/bin/env python3
"""Module 4 — the small CSV tables the stats dashboard reads.

Run: python3 m4_dashboard_tables.py <out/stats.json> <dashboard folder>
Writes summary, growth, venues, bridges, pairs_shared, pairs_overlap and clusters CSVs.
"""
import csv, json, sys
from pathlib import Path

STATS, OUT = Path(sys.argv[1]), Path(sys.argv[2])
FIRST_YEAR = 1968     # TWEAKABLE: growth chart starts here (Leonardo's first volume)
OUT.mkdir(parents=True, exist_ok=True)
s = json.load(open(STATS))

def write(name, rows):
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)

S, A = s["summary"], s["category_vs_community"]
big = [c for c, cats in s["communities"].items() if sum(cats.values()) > 1]
write("summary.csv", [{"venues": S["venues"], "people": S["people"], "bridges": S["bridges"],
                       "appearances": S["appearances"], "venue_links": S["venue_edges"],
                       "bridge_share": round(S["bridges"] / S["people"], 4), "clusters": len(big),
                       "isolated_venues": len(S["isolated_venues"]), "nmi": A["nmi"], "modularity": A["modularity"]}])
write("growth.csv", [g for g in s["growth"] if g["year"] >= FIRST_YEAR])
venues = []
for v in s["venues"]:
    r = {k: v[k] for k in ("venue", "category", "people", "start_year", "degree", "betweenness", "eigenvector", "community")}
    r["ring_venue"] = v["ring_venue"] + 1; r["cluster"] = f"C{v['community']}"
    venues.append(r)
write("venues.csv", venues)
write("bridges.csv", [{"person": b["person"], "venues": b["venues"], "betweenness": b["betweenness"],
                       "first_year": b["first_year"]} for b in s["top_bridges"][:50]])
pair = lambda p: {"pair": f"{p['a']} ↔ {p['b']}", "shared": p["shared"], "jaccard": p["jaccard"]}
write("pairs_shared.csv", [pair(p) for p in s["top_pairs_shared"][:20]])
write("pairs_overlap.csv", [pair(p) for p in s["top_pairs_jaccard"][:20]])
write("clusters.csv", [{"cluster": f"C{c}", "category": cat, "venues": n}
                       for c in big for cat, n in s["communities"][c].items()])
print("Wrote 7 dashboard tables to", OUT)
