# dashboard reuse copy — Copied from Two99/build_tracker.py as report-builder reference. Original unchanged.
"""Build backlink-tracker.md from the original list (read-only), link-check-results.csv and work/classify.py."""
import csv, json, re, sys, importlib.util
from urllib.parse import urlparse

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

lc = load("lc", "link_check.py")
cl = load("cl", "work/classify.py")
sh = load("sh", "work/sheet_criteria.py")
SRC = "ayautomate-backlink-sites.md"
OUT = "backlink-tracker.md"
secs = json.load(open("work/sections.json", encoding="utf-8"))
res = {r["url"]: r for r in csv.DictReader(open("link-check-results.csv", encoding="utf-8"))}
orig = open(SRC, encoding="utf-8").read()
preamble = orig.split("\n## ", 1)[0]

V = {"Y": "Yes", "N": "No", "M": "Manual check"}

def key(u):
    p = urlparse(u); h = p.netloc.lower(); h = h[4:] if h.startswith("www.") else h
    return h + p.path.rstrip("/")

def status_text(u):
    if u == "Not found":
        return "Not found", "Not found"
    r = res[u]; s = r["status"]
    if s == "Working":
        return s, "Working (200)"
    if s == "Redirect":
        return s, f"Redirect -> {r['final_url']}"
    if s == "Bot check":
        return s, f"Bot check ({r['code'] or 'challenge page'})"
    return s, f"Dead ({r['error'] or r['code']})"

def is_hold(notes):
    return bool(re.search(r"\bhold\b|blog network", notes, re.I))

def esc(t):
    return str(t).replace("|", "/")

CATS = ["Blog Posting", "Account Upload", "Webpage Creation", "Directory / Listing"]

def derive(c):
    """Turn the Y/N/M classification into one Criteria text."""
    yes = [n for n, v in zip(CATS, c[:4]) if v == "Y"]
    maybe = [n for n, v in zip(CATS, c[:4]) if v == "M"]
    parts = [", ".join(yes)] if yes else [c[4] or "No matching category"]
    if maybe:
        parts.append("Manual check: " + ", ".join(maybe))
    return "; ".join(parts)

def has(r, cat):
    """Does the row's Criteria say Yes to this category (Manual check part ignored)."""
    main = r["crit"].split("Manual check:")[0]
    if cat == "Account Upload":
        return "Account Upload" in main or "Document uploading" in main
    return cat in main

# Build rows
seen = {}
dupes = []
main_rows, hold_rows = {}, []
for si, s in enumerate(secs):
    if s["kind"] != "table":
        continue
    main_rows[si] = []
    for r in s["rows"]:
        u = lc.norm(r["site"], r["url_raw"])
        k = key(u) if u != "Not found" else r["site"].lower()
        st, st_txt = status_text(u)
        hold = is_hold(r["notes"])
        if hold:
            c = cl.HOLD_DEFAULT
            if st != "Working":
                c = ("M", "M", "M", "N", "", "Homepage not readable; network template assumed - check")
        else:
            c = cl.C.get(k)
            if c is None:
                sys.exit(f"missing classification: {k}")
        rr = res.get(u, {})
        basis = ("homepage title/keywords + general knowledge" if st in ("Working", "Redirect") and rr.get("title")
                 else "general knowledge (homepage not readable by script)")
        derived = derive(c)
        if k in sh.SHEET:
            crit, src = sh.SHEET[k], "sheet"
            note = f"Criteria from manual review sheet (Listing - Sheet1.pdf). Earlier script view: {derived}"
        else:
            crit, src = derived, "script"
            note = f"{c[5]}. Basis: {basis}"
        row = {"site": r["site"], "url": u, "status": st, "status_txt": st_txt, "crit": crit, "src": src,
               "c": c, "note": note, "section": s["heading"][3:], "orig_note": r["notes"]}
        if k in seen:
            dupes.append((r["site"], seen[k], s["heading"][3:]))
            continue
        seen[k] = s["heading"][3:]
        (hold_rows if hold else main_rows[si]).append(row)

all_rows = [r for v in main_rows.values() for r in v] + hold_rows

def table(rows, start=1):
    out = ["| # | Site | URL | Link Status | Criteria | Notes |",
           "|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, start):
        out.append(f"| {i} | {esc(r['site'])} | {r['url']} | {esc(r['status_txt'])} | {esc(r['crit'])} | {esc(r['note'])} |")
    return out

def misfit(rows):
    m = [r for r in rows if not any(has(r, c) for c in CATS)]
    out = ["", "**Does not fit any category**", ""]
    if not m:
        return out + ["None - every site in this section matches at least one category."]
    out += ["| Site | URL | Site type |", "|---|---|---|"]
    for r in m:
        t = r["crit"]
        out.append(f"| {esc(r['site'])} | {r['url']} | {esc(t)} |")
    return out

def count(rows):
    from collections import Counter
    c = Counter(r["status"] for r in rows)
    return c

def todo_for(r):
    if r["src"] == "sheet":
        return [f"manual sheet says: {r['crit']}"] if any(p.lower() in r["crit"].lower() for p in sh.PROBLEM) else []
    todo = []
    if r["status"] == "Bot check": todo.append("open in browser (blocked our script)")
    if r["status"] == "Dead": todo.append(f"confirm site is down ({r['status_txt'][6:-1]})")
    if r["status"] == "Not found": todo.append("find official URL")
    if "Manual check:" in r["crit"]:
        todo.append("confirm " + r["crit"].split("Manual check:")[1].strip().lower())
    return todo

# Summary
tot = sum(len(s["rows"]) for s in secs if s["kind"] == "table")
sc = count(all_rows)
yes = lambda f, rows: sum(1 for r in rows if has(r, f))
mrows = [r for v in main_rows.values() for r in v]
summary = [
    "# Backlink tracker",
    "",
    f"Built from `{SRC}` (original not edited) on 2026-12-08. Link check: `link-check-results.csv` (script `link_check.py`, re-run skips URLs already checked).",
    "No sign-up, login or form submit was done; only public homepages were fetched.",
    "**Criteria column:** for sites in the manual review sheet `Listing - Sheet1.pdf` the sheet's value is used (marked in Notes). For all other sites it comes from the script check (homepage title/keywords + general knowledge) and lists the matching categories: Blog Posting, Account Upload, Webpage Creation, Directory / Listing. Anything not confirmable is shown as *Manual check*.",
    "",
    "## Summary (table sections)",
    "",
    "| Metric | All table sites | Main tables | Hold (blog network) |",
    "|---|---|---|---|",
    f"| Total sites | {tot} | {len(mrows)} | {len(hold_rows)} |",
]
for st in ["Working", "Redirect", "Bot check", "Dead", "Not found"]:
    summary.append(f"| {st} | {sc.get(st,0)} | {count(mrows).get(st,0)} | {count(hold_rows).get(st,0)} |")
summary.append(f"| Criteria from manual review sheet | {sum(1 for r in all_rows if r['src']=='sheet')} | {sum(1 for r in mrows if r['src']=='sheet')} | 0 |")
for f, n in [(c, "Criteria includes " + c) for c in CATS]:
    summary.append(f"| {n} | {yes(f, all_rows)} | {yes(f, mrows)} | {yes(f, hold_rows)} |")
nm = sum(1 for r in all_rows if todo_for(r))
summary += [f"| Rows in Manual check list | {nm} | | |", f"| Duplicates removed | {len(dupes)} | | |", "",
            "Note: Bot check usually means the site blocks scripts (403/429), not that it is down; open it in a browser.", "",
            "---", "", "_Original intro:_", "", preamble.split("\n", 1)[1].strip(), ""]

with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(summary) + "\n")

def append(lines):
    with open(OUT, "a", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

for si, s in enumerate(secs):
    if s["kind"] == "roshan":
        continue  # moved to end of file (Step 6)
    if s["kind"] in ("copy", "comma"):
        append([s["heading"] + "\n" + s["body"].rstrip("\n"), ""])
        continue
    rows = main_rows[si]
    lines = [s["heading"], ""] + table(rows) + misfit(rows) + [""]
    if any(is_hold(r["notes"]) for r in s["rows"]):
        lines.insert(2, f"_{len(s['rows']) - len(rows)} hold / blog-network sites moved to the 'Hold - possible blog network' section at the end._\n")
    append(lines)
    print("saved section:", s["heading"][3:60], len(rows))

# Step 6
lines = ["## Hold - possible blog network", "",
         "Original notes said 'hold' / 'blog network' (same title and page layout across many domains). Checked and classified, kept out of the main tables.", ""]
lines += table(hold_rows) + misfit(hold_rows) + [""]
append(lines)
ros = next(s for s in secs if s["kind"] == "roshan")
append([ros["heading"].replace("## Roshan audit — fix no-clickable links (42)", "## Roshan audit - fix queue (42)"),
        "", "_Copied exactly from the original section \"" + ros["heading"][3:] + "\"; not classified._", ros["body"].rstrip("\n"), ""])
lines = ["## Duplicates", ""]
if dupes:
    lines += ["| Site | First section (kept) | Also in |", "|---|---|---|"] + [f"| {a} | {b} | {c} |" for a, b, c in dupes]
else:
    lines += ["No site appears more than once across the table sections (same URL/host). The original file had already merged three: GitHub Pages (also under Design and developer showcases), Pinterest (also as Pinterest Business Profile under App and platform profile pages) and Reddit (also under Q&A and community platforms) - see their original notes.",
              "", "Not counted as duplicates: different products on the same parent domain (google.com: Business Profile / Play / Chrome Web Store / Sites; github.com vs pages.github.com). Comma sections and the Roshan queue were not compared, as instructed."]
append(lines + [""])
lines = ["## Manual check list", "", "Sites already reviewed in the manual sheet are left out unless the sheet says they could not be opened.", "", "| Site | URL | Section | What to check |", "|---|---|---|---|"]
for r in all_rows:
    todo = todo_for(r)
    if todo:
        lines.append(f"| {esc(r['site'])} | {r['url']} | {esc(r['section'])} | {esc('; '.join(todo))} |")
append(lines + [""])
print("main", len(mrows), "hold", len(hold_rows), "dupes", len(dupes), "manual", len(lines) - 6, "sheet", sum(1 for r in all_rows if r["src"]=="sheet"))
