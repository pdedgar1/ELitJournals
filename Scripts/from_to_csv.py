#!/usr/bin/env python3
"""
from_to_csv.py — export every [[wikilink]] in the vault as a From/To edge list.

Usage (from the vault root or anywhere):
    python3 Scripts/from_to_csv.py                 # -> Claude outputs/From_To.csv
    python3 Scripts/from_to_csv.py --outdir somewhere/
(writes From_To.csv, From_To.gexf for Gephi, From_To.json for D3/web tools)

Columns: Source (note name), Target (link target), Category (top folder of Source).
Headers follow Gephi's 'Edges table' format so Category imports as an edge attribute, not a node.
One row per link occurrence — repeats are kept, so counts = how often a name appears.
Link parsing reuses build_graph.py, so this matches the web explorer exactly.
"""
import argparse, csv, json, sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from build_graph import find_notes, parse_note  # same note list + link parser as the explorer

# TWEAKABLE: extra folders / root notes left out as sources (on top of build_graph's SKIP_DIRS + EXCLUDE_NOTES)
EXTRA_SKIP_DIRS = {"Scripts", "Claude outputs"}
EXTRA_SKIP_ROOT_NOTES = {"README"}

# ---------------------------------------------------------------- block: pick source notes
def source_notes(root):
    for rel in find_notes(root):
        if rel.parts[0] in EXTRA_SKIP_DIRS:
            continue
        if len(rel.parts) == 1 and rel.stem in EXTRA_SKIP_ROOT_NOTES:
            continue
        yield rel

# ---------------------------------------------------------------- block: build rows
def edge_rows(root):
    for rel in source_notes(root):
        text = (root / rel).read_text(encoding="utf-8", errors="replace")
        links, _embeds, _tags = parse_note(text)   # embeds (![[img]]) are skipped
        category = rel.parts[0] if len(rel.parts) > 1 else "(root)"
        for target in links:
            yield {"Source": rel.stem, "Target": target, "Category": category}

# ---------------------------------------------------------------- block: write csv
def write_csv(rows, out):
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["Source", "Target", "Category"])
        w.writeheader()
        w.writerows(rows)

# ---------------------------------------------------------------- block: nodes + weighted edges
def graph(rows):
    """Merge repeat links into a weight; a target matching a note name (any case) joins that note's node."""
    note_cat = {}
    for r in rows:
        note_cat.setdefault(r["Source"], r["Category"])
    canon = {n.lower(): n for n in note_cat}
    nodes, edges = dict(note_cat), Counter()
    for r in rows:
        t = canon.get(r["Target"].lower(), r["Target"])
        nodes.setdefault(t, "Linked name")   # TWEAKABLE: label for non-note targets
        edges[(r["Source"], t)] += 1
    return nodes, edges

# ---------------------------------------------------------------- block: write gexf (Gephi XML)
def write_gexf(nodes, edges, out):
    ids = {n: str(i) for i, n in enumerate(nodes)}
    g = ET.Element("gexf", xmlns="http://gexf.net/1.3", version="1.3")
    gr = ET.SubElement(g, "graph", defaultedgetype="directed")
    attrs = ET.SubElement(gr, "attributes", {"class": "node"})
    ET.SubElement(attrs, "attribute", id="0", title="category", type="string")
    ns = ET.SubElement(gr, "nodes")
    for n, cat in nodes.items():
        el = ET.SubElement(ns, "node", id=ids[n], label=n)
        ET.SubElement(ET.SubElement(el, "attvalues"), "attvalue", {"for": "0", "value": cat})
    es = ET.SubElement(gr, "edges")
    for i, ((a, b), w) in enumerate(edges.items()):
        ET.SubElement(es, "edge", id=str(i), source=ids[a], target=ids[b], weight=str(w))
    ET.ElementTree(g).write(out, encoding="utf-8", xml_declaration=True)

# ---------------------------------------------------------------- block: write json (D3-style)
def write_json(nodes, edges, out):
    data = {"nodes": [{"id": n, "category": c} for n, c in nodes.items()],
            "links": [{"source": a, "target": b, "weight": w} for (a, b), w in edges.items()]}
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

# ---------------------------------------------------------------- block: run
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default=str(ROOT / "Claude outputs"))
    outdir = Path(ap.parse_args().outdir)
    rows = list(edge_rows(ROOT))
    nodes, edges = graph(rows)
    write_csv(rows, outdir / "From_To.csv")
    write_gexf(nodes, edges, outdir / "From_To.gexf")
    write_json(nodes, edges, outdir / "From_To.json")
    print(f"{len(rows)} links from {len({r['Source'] for r in rows})} notes -> "
          f"{len(nodes)} nodes, {len(edges)} weighted edges -> {outdir}/From_To.csv/.gexf/.json")

if __name__ == "__main__":
    main()
