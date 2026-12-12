# dashboard reuse copy — Copied from Two99/parse_sections.py for MD table URL extraction. Original unchanged.
"""Parse ayautomate-backlink-sites.md into sections (read-only). Writes sections.json."""
import json, re, sys

SRC = "ayautomate-backlink-sites.md"
lines = open(SRC, encoding="utf-8").read().split("\n")

sections = []
cur = None
for i, ln in enumerate(lines):
    if ln.startswith("## "):
        cur = {"heading": ln, "start": i, "lines": []}
        sections.append(cur)
    elif cur is not None:
        cur["lines"].append(ln)

out = []
for s in sections:
    h = s["heading"]
    body = s["lines"]
    if "Start here" in h or "Methods saved" in h:
        kind = "copy"
    elif "Roshan audit" in h:
        kind = "roshan"
    elif "(500 batch)" in h:
        kind = "comma"
    elif any(l.startswith("|") for l in body):
        kind = "table"
    else:
        kind = "copy"
    rows = []
    if kind == "table":
        tbl = [l for l in body if l.startswith("|")]
        header = [c.strip() for c in tbl[0].strip("|").split("|")]
        for l in tbl[2:]:
            cells = [c.strip() for c in l.strip().strip("|").split("|")]
            d = dict(zip(header, cells))
            site = d.get("Site", "")
            url = d.get("URL (as on page)", d.get("URL", ""))
            rows.append({"site": site, "url_raw": url, "notes": d.get("Notes", ""), "cells": d})
    out.append({"heading": h, "kind": kind, "body": "\n".join(body), "rows": rows})

json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else "sections.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
for s in out:
    print(s["kind"], len(s["rows"]), s["heading"][:70])
print("TOTAL table rows:", sum(len(s["rows"]) for s in out if s["kind"] == "table"))
