#!/usr/bin/env python3
"""Module 6 — neighborhood slices for the polar map at three detail levels.

Run: python3 m6_neighborhood_data.py <graph_data.json> <radial.json> <titles.json|-> <out.json> [members.json]
For each level: Louvain communities (Jaccard weights), small ones (<MIN_SIZE) pooled,
slice order around the ring by community similarity, venue order inside a slice by similarity.
titles.json (optional) maps "level:id" -> title. A slice with no title of its own keeps the title of last
run's slice it most resembles (more than half its venues shared, Jaccard >= CARRY), recorded back into
titles.json; anything still missing gets "Top venue · Top venue" and is flagged for review.
members.json (optional) remembers each slice's venues for that comparison; it is rewritten every run.
"""
import json, re, sys, unicodedata
from collections import defaultdict, Counter
import numpy as np, networkx as nx, community as louvain

GRAPH, RADIAL, TITLES, OUT = sys.argv[1:5]
MEMBERS = sys.argv[5] if len(sys.argv) > 5 else None
CARRY = 0.5                                           # TWEAKABLE: membership overlap needed to keep a title
LEVELS = {"coarse": 1.0, "medium": 2.0, "fine": 3.0}   # TWEAKABLE: Louvain resolution per level
MIN_SIZE = 4                                          # communities smaller than this pool into "Small groups"
SEED = 42

g = json.load(open(GRAPH)); R = json.load(open(RADIAL))
titles = json.load(open(TITLES)) if TITLES != "-" else {}
import os
prev = json.load(open(MEMBERS)) if MEMBERS and os.path.exists(MEMBERS) else {}
titles_changed = False

def inherit(level, m):
    """Best-matching slice from last run (by shared venues), if it shares enough to keep its title."""
    best, bj, s = None, 0.0, set(m)
    for okey, o in prev.get(level, {}).items():
        if okey.endswith(":small"): continue
        ov = set(o["venues"]); j = len(s & ov) / len(s | ov)
        if j > bj: best, bj = o, j
    return (best["title"], round(bj, 2)) if best and bj >= CARRY else (None, round(bj, 2))
def k(x): return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", x).encode("ascii","ignore").decode().lower())
vk = {k(v) for v in g["venues"]}
names = [v["n"] for v in R["venues"]]; idx = {n: i for i, n in enumerate(names)}
vp = defaultdict(set)
for p, apps in g["people"].items():
    if k(p) in vk: continue
    for a in apps:
        if a["venue"] in idx: vp[a["venue"]].add(p)
G = nx.Graph(); G.add_nodes_from(names)
for i, a in enumerate(names):
    for b in names[i+1:]:
        s = len(vp[a] & vp[b])
        if s: G.add_edge(a, b, w=s / len(vp[a] | vp[b]))

def fiedler_order(nodes):
    """Order nodes so similar ones sit together (spectral seriation)."""
    if len(nodes) <= 2: return list(nodes)
    sub = G.subgraph(nodes)
    if sub.number_of_edges() == 0: return sorted(nodes, key=lambda v: -len(vp[v]))
    L = nx.laplacian_matrix(sub, nodelist=list(nodes), weight="w").toarray().astype(float)
    vals, vecs = np.linalg.eigh(L)
    f = vecs[:, 1] if len(vals) > 1 else np.zeros(len(nodes))
    return [n for _, n in sorted(zip(f, nodes))]

# ---- block: similarity between communities = Jaccard of their pooled contributor sets
def pooled(m): return set().union(*(vp[v] for v in m))

def circular_order(comms, starts=300, seed=SEED):
    """Order communities around a circle so adjacent ones (last→first too) are as similar as possible."""
    pools = [pooled(m) for m in comms]; n = len(comms)
    S = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            u = len(pools[i] | pools[j]); S[i, j] = S[j, i] = len(pools[i] & pools[j]) / u if u else 0
    score = lambda o: sum(S[o[i], o[(i + 1) % n]] for i in range(n))
    if n <= 3: return list(range(n)), S
    if n <= 9:                                              # exact: try every circle (first element fixed)
        from itertools import permutations
        best = max(([0, *p] for p in permutations(range(1, n))), key=score)
    else:                                                   # 2-opt + relocation from many random starts
        rng = np.random.default_rng(seed); best, bs = None, -1
        for _ in range(starts):
            o = [0, *rng.permutation(np.arange(1, n)).tolist()]; improved = True
            while improved:
                improved = False
                for i in range(1, n - 1):                   # 2-opt: reverse a segment
                    for j in range(i + 1, n):
                        c = o[:i] + o[i:j + 1][::-1] + o[j + 1:]
                        if score(c) > score(o) + 1e-12: o, improved = c, True
                for i in range(1, n):                       # relocate one community
                    for j in range(1, n):
                        if i == j: continue
                        c = o[:i] + o[i + 1:]; c.insert(j, o[i])
                        if score(c) > score(o) + 1e-12: o, improved = c, True
            if score(o) > bs: best, bs = o, score(o)
    return best, S

def orient(inner, prev_c, next_c):
    """Flip a slice's venue order if that puts its first venues next to the previous slice and its last next to the next."""
    if len(inner) < 2: return inner
    pp, pn = pooled(prev_c), pooled(next_c)
    near = lambda v, pool: len(vp[v] & pool) / len(vp[v]) if vp[v] else 0
    k = max(1, len(inner) // 4); a, b = inner[:k], inner[-k:]
    keep = sum(near(v, pp) for v in a) + sum(near(v, pn) for v in b)
    flip = sum(near(v, pp) for v in b) + sum(near(v, pn) for v in a)
    return inner[::-1] if flip > keep else inner

out = {}
for level, res in LEVELS.items():
    part = louvain.best_partition(G, weight="w", resolution=res, random_state=SEED)
    groups = defaultdict(list)
    for v, c in part.items(): groups[c].append(v)
    big = sorted((m for m in groups.values() if len(m) >= MIN_SIZE), key=len, reverse=True)
    small = [v for m in groups.values() if len(m) < MIN_SIZE for v in m]
    comms = [sorted(m, key=lambda v: -len(vp[v])) for m in big]
    if small:
        comms.append(sorted(small, key=lambda v: -len(vp[v])))   # pooled; placed in the circle like the others
    order, S = circular_order(comms)
    out[level] = []
    for pos, ci in enumerate(order):
        m = comms[ci]; is_small = bool(small) and ci == len(comms) - 1
        key = f"{level}:small" if is_small else f"{level}:{m[0]}"
        inner = m if is_small else fiedler_order(m)
        prev_c, next_c = comms[order[pos - 1]], comms[order[(pos + 1) % len(order)]]
        inner = orient(inner, prev_c, next_c)
        terr = [] if is_small else Counter(R["venues"][idx[v]]["g"] for v in m).most_common(3)
        carried = None
        if key in titles: title = titles[key]
        elif is_small: title = "Small groups"
        else:
            title, j = inherit(level, m)
            if title:
                carried = {"overlap": j}; titles[key] = title; titles_changed = True
            else:
                title = " · ".join(m[:2])
        out[level].append({"key": key, "title": title, "auto": key not in titles and not is_small, "carried": carried, "venues": [idx[v] for v in inner], "top": m[:6], "mix": terr,
                           "nextSim": round(float(S[ci, order[(pos + 1) % len(order)]]), 4)})
json.dump(out, open(OUT, "w"), ensure_ascii=False)
if titles_changed and TITLES != "-":
    json.dump(titles, open(TITLES, "w"), ensure_ascii=False, indent=1)
if MEMBERS:
    json.dump({l: {s["key"]: {"title": s["title"], "venues": [names[i] for i in s["venues"]]} for s in sl}
               for l, sl in out.items()}, open(MEMBERS, "w"), ensure_ascii=False)
for level, sl in out.items():
    print(f"\n=== {level}: {len(sl)} slices")
    for s in sl:
        mix = ", ".join(f"{t} {c}" for t, c in s["mix"])
        print(f"  {s['title'][:42]:42s} {len(s['venues']):3d}  → next {s['nextSim']:.3f}")
