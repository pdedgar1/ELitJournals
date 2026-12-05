#!/usr/bin/env python3
"""Module 2 — network statistics for the E-Lit graph.

Run: python3 m2_stats.py <graph_data.json> <out/venues.csv> <outdir>
Writes stats.json (everything the dashboard + 2D/3D views need) and a few CSVs.
Each block is independent; tweak constants at the top.
"""
import csv, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
import networkx as nx
import community as louvain
import numpy as np
from math import comb

def _table(a, b):
    ia = {x: i for i, x in enumerate(sorted(set(a), key=str))}; ib = {x: i for i, x in enumerate(sorted(set(b), key=str))}
    t = np.zeros((len(ia), len(ib)))
    for x, y in zip(a, b): t[ia[x], ib[y]] += 1
    return t

def nmi(a, b):
    """Normalized mutual information (arithmetic mean normalization, same as scikit-learn's default)."""
    t = _table(a, b); n = t.sum(); pa, pb = t.sum(1) / n, t.sum(0) / n; pij = t / n
    nz = pij > 0; mi = (pij[nz] * np.log(pij[nz] / np.outer(pa, pb)[nz])).sum()
    h = lambda p: -(p[p > 0] * np.log(p[p > 0])).sum(); den = (h(pa) + h(pb)) / 2
    return float(mi / den) if den else 1.0

def ari(a, b):
    """Adjusted Rand index."""
    t = _table(a, b); n = int(t.sum())
    s_ij = sum(comb(int(x), 2) for x in t.ravel()); s_a = sum(comb(int(x), 2) for x in t.sum(1)); s_b = sum(comb(int(x), 2) for x in t.sum(0))
    exp = s_a * s_b / comb(n, 2); mx = (s_a + s_b) / 2
    return float((s_ij - exp) / (mx - exp)) if mx != exp else 1.0

GRAPH, VENUES_CSV, OUT = map(Path, sys.argv[1:4])
RINGS = 5                       # concentric rings = centrality quintiles
SEED = 42
# DIAGRAM: undated volume blocks -> decades (1 volume/year, Vol 1 ~ 2000; PD's instruction)
BLOCK_YEARS = {"DIAGRAM 1-10": (2000, 2009), "DIAGRAM 11-20": (2010, 2019), "DIAGRAM 21-30": (2020, 2029)}

g = json.load(open(GRAPH))
vmeta = {r["venue"]: r for r in csv.DictReader(open(VENUES_CSV, encoding="utf-8"))}
people = g["people"]
# drop "people" that are really venue names (venue-to-venue links picked up as bylines)
import unicodedata
def _k(x): return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", x).encode("ascii","ignore").decode().lower())
_vk = {_k(v) for v in g["venues"]}
dropped_as_venue = sorted(p for p in people if _k(p) in _vk)
people = {p: a for p, a in people.items() if _k(p) not in _vk}

# ---- block: patch undated blocks
for apps in people.values():
    for a in apps:
        stem = a["source_file"].rsplit("/", 1)[-1][:-3]
        if a.get("year_start") is None and stem in BLOCK_YEARS:
            a["year_start"], a["year_end"] = BLOCK_YEARS[stem]
            a["year_assumed"] = True

# ---- block: venue projection graph (weights = shared people, plus Jaccard)
vpeople = defaultdict(set)
for name, apps in people.items():
    for a in apps:
        vpeople[a["venue"]].add(name)
GV = nx.Graph()
for v, r in vmeta.items():
    GV.add_node(v, category=r["category"], people=len(vpeople[v]))
_pair = Counter()
for p, apps in people.items():
    vs = sorted({a["venue"] for a in apps})
    for i in range(len(vs)):
        for j in range(i + 1, len(vs)):
            _pair[(vs[i], vs[j])] += 1
for (s, t), w in _pair.items():
    jac = w / len(vpeople[s] | vpeople[t])
    GV.add_edge(s, t, weight=w, jaccard=jac, dist=1 / w)

# ---- block: venue centrality
deg = dict(GV.degree())
strength = dict(GV.degree(weight="weight"))
btw = nx.betweenness_centrality(GV, weight="dist", seed=SEED)
giant = GV.subgraph(max(nx.connected_components(GV), key=len))
eig = dict.fromkeys(GV, 0.0) | nx.eigenvector_centrality_numpy(giant, weight="jaccard")
# ---- block: communities (Louvain on Jaccard so giant venues don't swallow everything)
part = louvain.best_partition(GV, weight="jaccard", random_state=SEED)
cats = [vmeta[v]["category"] for v in GV]
agree = {"nmi": round(nmi(cats, [part[v] for v in GV]), 3),
         "ari": round(ari(cats, [part[v] for v in GV]), 3),
         "modularity": round(louvain.modularity(part, GV, weight="jaccard"), 3),
         "n_communities": len(set(part.values()))}

def rings(score):  # quintile -> ring 0 (center, most central) .. RINGS-1 (outer)
    order = sorted(score, key=score.get, reverse=True)
    n = len(order)
    return {k: min(RINGS - 1, i * RINGS // n) for i, k in enumerate(order)}
v_ring = rings(btw)   # rings by betweenness (ELO Conferences at the pole)

# ---- block: people (bridge) bipartite graph
bridges = {p for p, apps in people.items() if len({a["venue"] for a in apps}) >= 2}
GB = nx.Graph()
GB.add_nodes_from((("v", v) for v in GV.nodes), kind="venue")
for p in bridges:
    GB.add_node(("p", p), kind="person")
    for v in {a["venue"] for a in people[p]}:
        GB.add_edge(("p", p), ("v", v))
# exact and repeatable: for every pair of venues, the share of their shortest paths that run through each node
_venue_nodes = [n for n in GB if n[0] == "v"]
_pairs = len(_venue_nodes) * (len(_venue_nodes) - 1) / 2
p_btw = {n: x / _pairs for n, x in nx.betweenness_centrality_subset(GB, sources=_venue_nodes, targets=_venue_nodes).items()}
p_deg = dict(GB.degree())
b_ring = rings({n: p_btw[n] for n in GB})

# ---- block: growth by year (counted at year_start; ranges not spread)
first_seen = {}
per_year_people, per_year_venues, per_year_bridges = defaultdict(set), defaultdict(set), defaultdict(set)
for p, apps in people.items():
    ys = [a["year_start"] for a in apps if a.get("year_start")]
    if ys:
        first_seen[p] = min(ys)
    for a in apps:
        y = a.get("year_start")
        if y:
            per_year_people[y].add(p); per_year_venues[y].add(a["venue"])
            if p in bridges: per_year_bridges[y].add(p)
new_per_year = Counter(first_seen.values())
years = sorted(y for y in per_year_people if 1960 <= y <= 2026)
growth = [{"year": y, "active_people": len(per_year_people[y]), "new_people": new_per_year[y],
           "active_venues": len(per_year_venues[y]), "active_bridges": len(per_year_bridges[y])} for y in years]

# ---- block: tables
venue_rows = [{"venue": v, "category": vmeta[v]["category"], "people": GV.nodes[v]["people"],
               "start_year": vmeta[v]["start_year"] or None, "degree": deg[v],
               "strength": strength[v], "betweenness": round(btw[v], 5), "eigenvector": round(eig[v], 5),
               "community": part[v], "ring_venue": v_ring[v], "ring_bridge": b_ring[("v", v)], "betweenness_bridge": round(p_btw[("v", v)], 5)} for v in GV]
person_rows = sorted(({"person": p, "venues": p_deg[("p", p)], "betweenness": round(p_btw[("p", p)], 6),
                       "first_year": first_seen.get(p), "ring_bridge": b_ring[("p", p)]} for p in bridges),
                     key=lambda r: -r["betweenness"])
pairs = sorted(({"a": s, "b": t, "shared": d["weight"], "jaccard": round(d["jaccard"], 3)}
                for s, t, d in GV.edges(data=True)), key=lambda r: -r["shared"])
cross = defaultdict(Counter)
for v in GV:
    cross[part[v]][vmeta[v]["category"]] += 1

stats = {
    "summary": {"venues": GV.number_of_nodes(), "venue_edges": GV.number_of_edges(),
                "people": len(people), "bridges": len(bridges),
                "appearances": sum(map(len, people.values())),
                "density": round(nx.density(GV), 4),
                "components": nx.number_connected_components(GV),
                "isolated_venues": [v for v in GV if deg[v] == 0],
                "dropped_venue_named_people": len(dropped_as_venue)},
    "category_vs_community": agree,
    "communities": {c: dict(cnt.most_common()) for c, cnt in sorted(cross.items())},
    "growth": growth,
    "top_bridges": person_rows[:50],
    "top_pairs_shared": pairs[:30],
    "top_pairs_jaccard": sorted((p for p in pairs if p["shared"] >= 10), key=lambda r: -r["jaccard"])[:30],
    "venues": venue_rows,
}
OUT.mkdir(parents=True, exist_ok=True)
json.dump(stats, open(OUT / "stats.json", "w"), ensure_ascii=False)
for name, rows in [("venue_stats.csv", venue_rows), ("bridge_stats.csv", person_rows), ("growth.csv", growth)]:
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
print(json.dumps(stats["summary"] | {"agree": agree}, indent=1)[:1500])
