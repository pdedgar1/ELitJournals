#!/usr/bin/env python3
"""Module 7 — inbound links ("backlinks") to notes, for the polar map to apply in the browser.

Run: python3 m7_backlinks.py <graph_data.json> <radial.json> <out/backlinks.json>
graph_data.json lists a link to another note as if it were a person. The page drops those
as people; this file keeps them so the page can count them both ways (Obsidian-style).
Output: [{"n": note venue index, "f": [indices of venues whose notes link to it]}]
"""
import json, re, sys, unicodedata
from collections import defaultdict
GRAPH, RADIAL, OUT = sys.argv[1:4]
g = json.load(open(GRAPH)); R = json.load(open(RADIAL))
def k(x): return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().lower())
idx = {k(v["n"]): i for i, v in enumerate(R["venues"])}
vidx = {v["n"]: i for i, v in enumerate(R["venues"])}
back = defaultdict(set)
for name, apps in g["people"].items():
    if k(name) in idx:                       # a "person" that is really a note
        for a in apps:
            if a["venue"] in vidx:
                back[idx[k(name)]].add(vidx[a["venue"]])
out = [{"n": n, "f": sorted(f)} for n, f in sorted(back.items())]
json.dump(out, open(OUT, "w"), separators=(",", ":"))
print(len(out), "notes with inbound links;", sum(len(o["f"]) for o in out), "links")
