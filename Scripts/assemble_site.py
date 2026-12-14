#!/usr/bin/env python3
"""
assemble_site.py — put every E-Lit view into one GitHub Pages site, with a shared nav strip.

Run AFTER the data steps (the workflow does this for you):
    python3 Scripts/refresh_all.py                    # polar map + stats data
    python3 build_graph.py --out _site/borderlands    # Borderlands explorer
    python3 Scripts/assemble_site.py                  # copies the rest in, adds the nav

Source pages are never edited: the nav is inserted into the COPIES inside _site/.
Each block below is independent — tweak one without touching the others.
"""
import re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # .../ELitJournals
SITE = ROOT / "_site"
SITE_NAME = "E-Lit Connections"                         # TWEAKABLE: label at the left of the nav strip

# ---------------------------------------------------------------- block: the pages
# TWEAKABLE: one entry per view, in nav order.
#   path  = where it lives on the site ("" = the site root)
#   label = text in the nav strip
#   src   = folder whose files get copied in (None = an earlier build step already put it there)
#   data  = (optional) pipeline outputs copied in next to the page, e.g. files rebuilt by refresh_all.py
PAGES = [
    {"path": "",            "label": "Polar Map",   "src": "Scripts/explorer/site"},
    {"path": "borderlands", "label": "Borderlands", "src": None},   # built by build_graph.py
    {"path": "atlas",       "label": "Atlas",       "src": "web/atlas", "data": ["Scripts/viz_data.json"]},
    {"path": "stats",       "label": "Stats",       "src": "web/stats", "data": ["Scripts/explorer/out/site_stats.json"]},
]

# ---------------------------------------------------------------- block: copy pages in
def copy_pages():
    for p in PAGES:
        dest = SITE / p["path"]
        if p["src"]:
            shutil.copytree(ROOT / p["src"], dest, dirs_exist_ok=True)
        for f in p.get("data", []):
            shutil.copy2(ROOT / f, dest / Path(f).name)
        if not (dest / "index.html").exists():
            sys.exit(f"Missing {dest / 'index.html'} — did the earlier build step run?")
    shutil.copytree(ROOT / "web" / "shared", SITE / "shared", dirs_exist_ok=True)
    (SITE / ".nojekyll").write_text("")

# ---------------------------------------------------------------- block: nav strip
def nav_html(current):
    up = "../" * len([s for s in current["path"].split("/") if s])   # relative links work on any Pages URL
    links = []
    for p in PAGES:
        href = up + (p["path"] + "/" if p["path"] else "./" if not up else "")
        here = ' aria-current="page"' if p is current else ""
        links.append(f'<a href="{href}"{here}>{p["label"]}</a>')
    search = ('<span class="site-search-wrap"><input class="site-search" type="search" placeholder="Look up a person or venue…" '
              'aria-label="Look up a person or venue" autocomplete="off"><ul class="site-search-results" hidden></ul></span>')
    return (f'<nav class="site-nav" aria-label="Site"><span class="site-name">{SITE_NAME}</span>'
            + "".join(links) + search + "</nav>"), up

def head_tags(up):
    # shared styles + the pop-up cards script (cards.js), wrapped in markers so a rebuild can replace them
    return (f'<!-- site:head -->\n<link rel="stylesheet" href="{up}shared/nav.css">\n<link rel="stylesheet" href="{up}shared/cards.css">\n'
            f'<script src="{up}shared/cards.js" defer></script>\n<!-- /site:head -->\n')

def inject_nav():
    for p in PAGES:
        f = SITE / p["path"] / "index.html"
        html = f.read_text(encoding="utf-8")
        nav, up = nav_html(p)
        html = re.sub(r"<!-- site:head -->.*?<!-- /site:head -->\n", "", html, flags=re.S)       # earlier injection
        html = re.sub(r'<link rel="stylesheet" href="[./]*shared/nav.css">\n', "", html)        # older injection style
        html = html.replace("</head>", head_tags(up) + "</head>", 1)
        if 'class="site-nav"' in html:
            html = re.sub(r'<nav class="site-nav".*?</nav>', lambda m: nav, html, count=1, flags=re.S)
        else:
            html, n = re.subn(r"(<body[^>]*>)", lambda m: m.group(1) + "\n" + nav, html, count=1)
            if n == 0:
                sys.exit(f"No <body> tag in {f}")
        f.write_text(html, encoding="utf-8")

if __name__ == "__main__":
    SITE.mkdir(exist_ok=True)
    copy_pages()
    inject_nav()
    print("Assembled:", ", ".join(f"/{p['path']}" for p in PAGES))
