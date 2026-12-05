#!/usr/bin/env python3
"""
extract_vault_data.py

Walks the ELitJournals vault (journals + conferences only) and produces a
structured JSON dataset: for every "venue" (a journal, zine, conference
series, etc.), a list of dated or undated "blocks" of contributors.

Dating strategy per file:
  - parse a date hint from the FILENAME (a decade like "1980s", a range like
    "1968-1979" or "2018 - 2027", or a bare year)
  - walk the file top to bottom tracking a "current date" that starts as the
    filename hint (if any) and is UPDATED whenever a header carries its own
    explicit date (### 2002, ## 1997, "Vol. 13, Issue 1 (Winter 1980)", a
    bare 2-digit header like "## 87" combined with the filename's decade/
    century, etc.) -- a header with no date of its own does not clear the
    most recently established date, so nested/sibling headers (e.g. an
    edition's "## 2001 Buffalo" followed by its own "## Directed by ...")
    still inherit the right year.

Run again any time the vault changes; it only reads files, never writes.

Output: vault_data.json (next to this script) with one entry per venue.
"""
import os, re, json

VAULT = os.environ.get("ELIT_VAULT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the vault is the folder above Scripts/

SCOPE_ROOTS = [
    "Publications - Academic/Decades Journals",
    "Publications - Academic/Solo Journals",
    "Publications - Academic/Electronic Book Review",
    "Publications - Academic/Blogs",
    "Publications - Academic/Books",
    "Publications - Academic/Podcasts",
    "Publications - Academic/Presses",
    "Publications - Lit Mags",
    "Publications - Art Mags",
    "Conferences",
    "Anthologies",
    "Archives",
    "Awards",
    "Organizations",
    "People + Labs",
    "Programs",
]

SKIP_DIR_NAMES = {".obsidian", ".git", ".trash"}
SKIP_FILES = set()

CURRENT_YEAR = 2026

HEADER_RE = re.compile(r'^(#{1,6})\s+(.*)$')
DECADE_RE = re.compile(r'\b((?:1[6-9]|2[0-9])\d)0s\b')
RANGE_RE = re.compile(
    r'\b(1[6-9]\d{2}|20\d{2})\s*(?:[-–—]|to)\s*(1[6-9]\d{2}|20\d{2}|present)(?:ish)?\b',
    re.IGNORECASE,
)
ISSUE_RANGE_RE = re.compile(r'\b\d{1,3}\s*-\s*\d{1,3}\b')
SHORTHAND_DECADE_TAIL_RE = re.compile(r'-\d0s\b')
YEAR_RE = re.compile(r'\b(1[6-9]\d{2}|20\d{2})\b')
TWO_DIGIT_RE = re.compile(r'^#?(\d{2})$')

LINK_RE = re.compile(r'\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]')

LEADING_TAGS = [
    "Journ. - ", "Zine - ", "Directory - ", "Direct. - ", "Press - ", "Workshop - ",
    "PAGE - ", "Book - ", "Documentary - ", "Conf. - ", "Ed. Coll. - ", "Ed. Board - ",
    "Podcast - ", "Blog - ", "The NEXT - ", "R\u00e9pertoire NT2 - ", "Series - ",
]


def parse_filename_date(stem):
    m = RANGE_RE.search(stem)
    if m:
        start = int(m.group(1))
        end_raw = m.group(2)
        end = CURRENT_YEAR if end_raw.lower() == "present" else int(end_raw)
        return (start, end)
    m = DECADE_RE.search(stem)
    if m:
        start = int(m.group(1)) * 10
        return (start, start + 9)
    years = YEAR_RE.findall(stem)
    if years:
        y = int(years[0])
        return (y, y)
    return None


def strip_date_tokens(stem):
    s = RANGE_RE.sub("", stem)
    s = DECADE_RE.sub("", s)
    s = SHORTHAND_DECADE_TAIL_RE.sub("", s)
    s = YEAR_RE.sub("", s)
    if not re.search(r'\d{4}', stem):
        s = ISSUE_RANGE_RE.sub("", s)
    s = re.sub(r'[\(\)]', '', s)
    s = re.sub(r'\s*[-–—]\s*$', '', s)
    s = re.sub(r'\s{2,}', ' ', s).strip(" -–—.,")
    return s.strip()


def venue_name_from_filename(stem):
    s = stem
    tag_name = None  # the matched category tag itself, e.g. "Repertoire NT2"
    for tag in LEADING_TAGS:
        if s.startswith(tag):
            s = s[len(tag):]
            tag_name = tag.rstrip(" -")
            break
    remainder = s  # whatever follows the tag, before date stripping
    s = strip_date_tokens(s)
    if s:
        return s
    # Remainder was pure date content (e.g. an umbrella archive split by
    # decade range, "Repertoire NT2 - 1950s-1995") -- fall back to the tag's
    # own name so the splits merge into one venue, not the date fragment.
    if tag_name:
        return tag_name
    return remainder if remainder else stem


PLAUSIBILITY_WINDOW = 25  # years a header date may drift from the filename hint

def _plausible(candidate_start, filename_date):
    if filename_date is None:
        return True
    lo, hi = filename_date
    return (lo - PLAUSIBILITY_WINDOW) <= candidate_start <= (hi + PLAUSIBILITY_WINDOW)

def parse_header_date(header_text, filename_date):
    m = RANGE_RE.search(header_text)
    if m:
        start = int(m.group(1))
        end_raw = m.group(2)
        end = CURRENT_YEAR if end_raw.lower() == "present" else int(end_raw)
        if _plausible(start, filename_date):
            return (start, end)
        return None
    years = YEAR_RE.findall(header_text)
    if years:
        y = int(years[0])
        if _plausible(y, filename_date):
            return (y, y)
        return None
    m2 = TWO_DIGIT_RE.match(header_text.strip())
    if m2 and filename_date:
        twodigit = int(m2.group(1))
        century_base = (filename_date[0] // 100) * 100
        candidate = century_base + twodigit
        if _plausible(candidate, filename_date):
            return (candidate, candidate)
        return None
    return None


def split_blocks(text, filename_date):
    """Yield (header_text_or_None, effective_date_or_None, body_text) blocks.
    effective_date carries forward from the most recent header that had its
    own date; a dateless header does not clear it."""
    lines = text.split("\n")
    blocks = []
    current_header = None
    current_date = filename_date
    current_body = []
    started = False
    for line in lines:
        hm = HEADER_RE.match(line.strip())
        if hm:
            if started or current_body:
                blocks.append((current_header, current_date, "\n".join(current_body)))
            current_header = hm.group(2).strip()
            new_date = parse_header_date(current_header, filename_date)
            if new_date is not None:
                current_date = new_date
            current_body = []
            started = True
        else:
            current_body.append(line)
    blocks.append((current_header, current_date, "\n".join(current_body)))
    return blocks


def walk_scope():
    files = []
    for root_rel in SCOPE_ROOTS:
        root_abs = os.path.join(VAULT, root_rel)
        if not os.path.isdir(root_abs):
            continue
        for dirpath, dirnames, filenames in os.walk(root_abs):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIR_NAMES]
            for fn in filenames:
                if not fn.endswith(".md"):
                    continue
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, VAULT)
                if rel in SKIP_FILES:
                    continue
                files.append(full)
    return files


def main():
    files = walk_scope()
    venues = {}
    parse_notes = []

    for fpath in files:
        fn = os.path.basename(fpath)
        stem = fn[:-3]
        fdate = parse_filename_date(stem)
        venue = venue_name_from_filename(stem)

        try:
            with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except Exception as e:
            parse_notes.append(f"READ ERROR {fpath}: {e}")
            continue

        blocks = split_blocks(text, fdate)

        v = venues.setdefault(venue, {"blocks": [], "source_files": set()})
        v["source_files"].add(os.path.relpath(fpath, VAULT))

        any_block_dated = False
        for header, date, body in blocks:
            people = sorted(set(m.group(1).strip() for m in LINK_RE.finditer(body) if m.group(1).strip()))
            if not people:
                continue
            if date:
                any_block_dated = True
            v["blocks"].append({
                "header": header,
                "year_start": date[0] if date else None,
                "year_end": date[1] if date else None,
                "people": people,
                "source_file": os.path.relpath(fpath, VAULT),
            })

        if not any_block_dated and fdate is None:
            parse_notes.append(f"UNDATED: {os.path.relpath(fpath, VAULT)} (venue='{venue}')")

    out = {}
    for venue, data in venues.items():
        out[venue] = {
            "source_files": sorted(data["source_files"]),
            "blocks": data["blocks"],
        }

    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vault_data.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)

    print(f"Scanned {len(files)} files -> {len(venues)} venues")
    print(f"Wrote {out_path}")
    print(f"\n{len(parse_notes)} parse notes (undated files, read errors):")
    for n in parse_notes[:50]:
        print(" -", n)
    if len(parse_notes) > 50:
        print(f"   ...and {len(parse_notes) - 50} more")


if __name__ == "__main__":
    main()
