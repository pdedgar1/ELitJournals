#!/usr/bin/env python3
"""
compute_graph.py

Second-stage processor. Reads vault_data.json (produced by
extract_vault_data.py) and computes the data the interactive
timeline/network visualization needs:

  - venues: one entry per venue with its overall active date range
    (min/max year seen across all its blocks), whether it's dated at
    all, and its total unique-contributor count.
  - edges: every venue-pair that shares 1+ contributors, with a
    weight (shared-contributor count) and the actual shared names,
    so the front end can apply an adjustable threshold slider rather
    than a value baked in here.
  - people: a person -> list of appearances index, each appearance
    carrying venue, year_start/year_end, header and source_file, so
    clicking a person can highlight their specific involvement across
    venue tracks over time at full (block-level) granularity.

Run again any time vault_data.json is regenerated. Output:
graph_data.json (next to this script).
"""
import json, os
from itertools import combinations
from collections import defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
IN_PATH = os.path.join(SCRIPT_DIR, "vault_data.json")
OUT_PATH = os.path.join(SCRIPT_DIR, "graph_data.json")


def main():
    with open(IN_PATH, encoding="utf-8") as f:
        vault = json.load(f)

    venues = {}
    venue_people = {}  # venue -> set of people (for edge computation)
    people_index = defaultdict(list)  # person -> list of appearances

    for venue, vdata in vault.items():
        years = []
        people_set = set()
        for b in vdata["blocks"]:
            if b["year_start"] is not None:
                years.append(b["year_start"])
            if b["year_end"] is not None:
                years.append(b["year_end"])
            for person in b["people"]:
                people_set.add(person)
                people_index[person].append({
                    "venue": venue,
                    "year_start": b["year_start"],
                    "year_end": b["year_end"],
                    "header": b["header"],
                    "source_file": b["source_file"],
                })

        dated = len(years) > 0
        # Category = a friendly label derived from the venue's first source
        # file's folder -- used by the front end for facet filtering and card
        # accents. Publications - Academic gets split by its subfolder
        # (journals / blogs / books / podcasts / presses) since those are
        # meaningfully different kinds of work; everything else uses its
        # top-level folder as-is.
        first_file = sorted(vdata["source_files"])[0] if vdata["source_files"] else ""
        parts = first_file.split("/") if first_file else []
        if parts and parts[0] == "Publications - Academic" and len(parts) > 1:
            sub = parts[1]
            category = {
                "Decades Journals": "Academic Journals",
                "Solo Journals": "Academic Journals",
                "Electronic Book Review": "Academic Journals",
                "Blogs": "Blogs",
                "Books": "Books",
                "Podcasts": "Podcasts",
                "Presses": "Presses",
            }.get(sub, sub)
        elif parts and parts[0] == "Publications - Lit Mags":
            category = "Lit Mags"
        elif parts and parts[0] == "Publications - Art Mags":
            category = "Art Mags"
        elif parts:
            category = parts[0]
        else:
            category = "Other"
        venues[venue] = {
            "year_start": min(years) if dated else None,
            "year_end": max(years) if dated else None,
            "dated": dated,
            "category": category,
            "source_files": vdata["source_files"],
            "block_count": len(vdata["blocks"]),
            "people_count": len(people_set),
        }
        venue_people[venue] = people_set

    # Pairwise shared-contributor edges across ALL venue pairs (no
    # threshold applied here -- the front end's slider filters at
    # render time). Only keep pairs with weight >= 1.
    edges = []
    venue_names = sorted(venue_people.keys())
    for a, b in combinations(venue_names, 2):
        shared = venue_people[a] & venue_people[b]
        if shared:
            edges.append({
                "source": a,
                "target": b,
                "weight": len(shared),
                "shared_people": sorted(shared),
            })
    edges.sort(key=lambda e: -e["weight"])

    out = {
        "venues": venues,
        "edges": edges,
        "people": dict(people_index),
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)

    dated_count = sum(1 for v in venues.values() if v["dated"])
    print(f"Venues: {len(venues)} ({dated_count} dated, {len(venues) - dated_count} undated)")
    print(f"Edges (weight >= 1): {len(edges)}")
    weight_counts = defaultdict(int)
    for e in edges:
        weight_counts[e["weight"]] += 1
    for w in sorted(weight_counts, reverse=True)[:15]:
        print(f"  weight {w}: {weight_counts[w]} pairs")
    print(f"Edges with weight >= 5: {sum(1 for e in edges if e['weight'] >= 5)}")
    print(f"Unique people: {len(people_index)}")
    print(f"Wrote {OUT_PATH}")

    # --- Compact export for the HTML visualization -------------------
    # graph_data.json above keeps full provenance (header/source_file per
    # appearance) for inspection. The browser page only needs venue id +
    # year range per appearance to plot a person's dots on venue tracks,
    # so this trims ~20MB down to a size that is safe to embed inline.
    venue_order = sorted(venues.keys())
    venue_id = {name: i for i, name in enumerate(venue_order)}

    viz_venues = [
        {
            "name": name,
            "year_start": venues[name]["year_start"],
            "year_end": venues[name]["year_end"],
            "dated": venues[name]["dated"],
            "category": venues[name]["category"],
            "people_count": venues[name]["people_count"],
        }
        for name in venue_order
    ]
    viz_edges = [
        [venue_id[e["source"]], venue_id[e["target"]], e["weight"]]
        for e in edges
    ]
    people_names = sorted(people_index.keys())
    people_appearances = [
        [
            [venue_id[a["venue"]], a["year_start"], a["year_end"]]
            for a in people_index[name]
        ]
        for name in people_names
    ]

    viz_out = {
        "venues": viz_venues,
        "edges": viz_edges,
        "people_names": people_names,
        "people_appearances": people_appearances,
    }
    viz_path = os.path.join(SCRIPT_DIR, "viz_data.json")
    with open(viz_path, "w", encoding="utf-8") as f:
        json.dump(viz_out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote {viz_path} ({os.path.getsize(viz_path)/1e6:.2f} MB) -- compact data for the HTML viz")


if __name__ == "__main__":
    main()
