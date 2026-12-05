#!/usr/bin/env python3
"""
from_to_csv.py — export every [[wikilink]] in the vault as a From/To edge list.

Usage (from the vault root or anywhere):
    python3 Scripts/from_to_csv.py                 # -> Claude outputs/From_To.csv
    python3 Scripts/from_to_csv.py --out edges.csv

Columns: Source (note name), Target (link target), Category (top folder of Source).
Headers follow Gephi's 'Edges table' format so Category imports as an edge attribute, not a node.
One row per link occurrence — repeats are kept, so counts = how often a name appears.
Link parsing reuses build_graph.py, so this matches the web explorer exactly.
"""
import argparse, csv, sys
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
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "Claude outputs" / "From_To.csv"))
    out = Path(ap.parse_args().out)
    rows = list(edge_rows(ROOT))
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["Source", "Target", "Category"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows from {len({r['Source'] for r in rows})} notes -> {out}")

if __name__ == "__main__":
    main()
