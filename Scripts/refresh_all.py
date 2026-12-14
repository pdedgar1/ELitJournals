#!/usr/bin/env python3
"""
refresh_all.py — rebuild every E-Lit explorer dataset from the vault, in order.

Usage (from anywhere):
    python3 Scripts/refresh_all.py              # full rebuild
    python3 Scripts/refresh_all.py --skip-vault # reuse the current graph_data.json

Steps (each one is its own script, so you can also run any step alone):
    1  extract_vault_data.py      vault notes            -> Scripts/vault_data.json
    2  compute_graph.py           vault_data.json        -> Scripts/graph_data.json
    3  explorer/m1_merge_dates    + venue start years    -> explorer/out/venues.csv, people.csv
    4  explorer/m2_stats          centrality, clusters   -> explorer/out/stats.json (+ CSVs)
    5  explorer/m3_radial_data    polar-map positions    -> explorer/site/radial.json
    6  explorer/m6_neighborhood_data  coarse/medium/fine -> explorer/site/neighborhoods.json
    7  explorer/m7_backlinks      links into notes       -> explorer/site/backlinks.json
    9  explorer/m8_site_stats     Stats page data        -> explorer/out/site_stats.json
    8  explorer/m4_dashboard_tables  dashboard CSVs      -> explorer/dashboard/*.csv

Afterwards it reports what changed since the last run, and lists any neighborhood slice
without an approved title (add those to explorer/titles.json, then rerun with --skip-vault).
Publishing the updated pages is a separate step (ask Claude to republish).

Needs: Python 3.9+, numpy, networkx, python-louvain
    pip3 install numpy networkx python-louvain
"""
import json, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent            # .../ELitJournals/Scripts
EX = HERE / "explorer"
OUT, SITE, DASH = EX / "out", EX / "site", EX / "dashboard"
GRAPH = HERE / "graph_data.json"

STEPS = [
    ("Read the vault",            [HERE / "extract_vault_data.py"]),
    ("Build the graph",           [HERE / "compute_graph.py"]),
    ("Merge venue dates",         [EX / "m1_merge_dates.py", GRAPH, EX / "data" / "venue_dates.csv", OUT]),
    ("Network statistics",        [EX / "m2_stats.py", GRAPH, OUT / "venues.csv", OUT]),
    ("Polar-map positions",       [EX / "m3_radial_data.py", GRAPH, OUT / "venue_stats.csv", SITE / "radial.json"]),
    ("Neighborhoods",             [EX / "m6_neighborhood_data.py", GRAPH, SITE / "radial.json", EX / "titles.json", SITE / "neighborhoods.json", OUT / "neighborhood_members.json"]),
    ("Links into notes",          [EX / "m7_backlinks.py", GRAPH, SITE / "radial.json", SITE / "backlinks.json"]),
    ("Dashboard tables",          [EX / "m4_dashboard_tables.py", OUT / "stats.json", DASH]),
    ("Website stats page data",   [EX / "m8_site_stats.py", HERE / "viz_data.json", SITE / "radial.json", SITE / "neighborhoods.json", OUT / "stats.json", OUT / "site_stats.json"]),
]

# ---- block: check libraries before spending time
def check_libs():
    missing = []
    for mod, pkg in [("numpy", "numpy"), ("networkx", "networkx"), ("community", "python-louvain"), ("scipy", "scipy")]:
        try: __import__(mod)
        except ImportError: missing.append(pkg)
    if missing:
        sys.exit(f"Missing libraries: {', '.join(missing)}\nInstall with:  pip3 install {' '.join(missing)}")

# ---- block: remember the last run, to report what changed
def snapshot():
    snap = {"venues": set(), "slices": {}}
    try: snap["venues"] = {v["n"] for v in json.load(open(SITE / "radial.json"))["venues"]}
    except (OSError, ValueError, KeyError): pass
    try:
        for level, sl in json.load(open(SITE / "neighborhoods.json")).items():
            snap["slices"][level] = {s["key"]: len(s["venues"]) for s in sl}
    except (OSError, ValueError, KeyError): pass
    return snap

def run(steps):
    for n, (label, cmd) in enumerate(steps, 1):
        t = time.time()
        print(f"\n[{n}/{len(steps)}] {label} …", flush=True)
        r = subprocess.run([sys.executable, *map(str, cmd)], capture_output=True, text=True)
        tail = [l for l in r.stdout.strip().splitlines() if l.strip()][-3:]
        for line in tail: print("     " + line[:150])
        if r.returncode:
            print(r.stderr[-2000:]); sys.exit(f"Stopped at step {n} ({label}).")
        print(f"     done in {time.time() - t:.0f}s")

def report(before):
    after = snapshot()
    print("\n=== What changed")
    added, removed = after["venues"] - before["venues"], before["venues"] - after["venues"]
    if before["venues"]:
        print(f"  Venues: {len(after['venues'])} (added {len(added)}, removed {len(removed)})")
        for v in sorted(added): print(f"    + {v}")
        for v in sorted(removed): print(f"    − {v}")
    nb = json.load(open(SITE / "neighborhoods.json"))
    need = []
    for level, sl in nb.items():
        old = before["slices"].get(level, {})
        changed = [s["title"] for s in sl if s["key"] in old and old[s["key"]] != len(s["venues"])]
        gone = sorted(set(old) - {s["key"] for s in sl})
        need += [(level, s["key"], s["top"][:4]) for s in sl if s["auto"]]
        kept = [(s["title"], s["carried"]["overlap"]) for s in sl if s.get("carried")]
        if kept: print(f"  {level.title()}: kept titles by shared venues: " + "; ".join(f"{t} ({o:.0%})" for t, o in kept))
        print(f"  {level.title()}: {len(sl)} slices" + (f"; {len(changed)} changed size" if changed else "") + (f"; {len(gone)} no longer exist: {', '.join(gone)}" if gone else ""))
    if need:
        print("\n=== Slices without an approved title (add to explorer/titles.json):")
        for level, key, top in need: print(f'  "{key}": ""    # {"; ".join(top)}')
    else:
        print("\n  Every slice has an approved title.")

if __name__ == "__main__":
    check_libs()
    steps = STEPS[2:] if "--skip-vault" in sys.argv else STEPS
    before = snapshot()
    run(steps)
    report(before)
    print("\nAll data is rebuilt. Commit and push to rebuild the website.")
