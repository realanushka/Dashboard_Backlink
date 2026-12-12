# dashboard reuse copy — Copied from Agent/agent/queue_builder.py for queue/lane helpers. Original unchanged.
"""Build a work queue from ayautomate-backlink-sites.csv (browser-first; no platform API keys)."""
from __future__ import annotations

import csv
import re
from pathlib import Path


def slugify(site: str, url: str) -> str:
    """Build a short filesystem-safe id fragment from site name or URL."""
    base = (site or url or "site").lower()
    base = re.sub(r"^https?://", "", base)
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return base[:60] or "site"


def guess_lane(category: str, notes: str = "") -> str:
    """Map list category text to an agent lane (browser-first; no platform API)."""
    text = f"{category} {notes}".lower()
    if any(
        key in text
        for key in ("guest", "contributor", "journalist", "press release", "editorial")
    ):
        return "directory_email"
    if any(
        key in text
        for key in (
            "directory",
            "listing",
            "citation",
            "business listing",
            "local",
            "saas",
            "startup",
            "product",
        )
    ):
        return "directory"
    if any(
        key in text
        for key in (
            "web 2.0",
            "blog",
            "article",
            "publishing",
            "medium",
            "wordpress",
            "blogger",
        )
    ):
        return "blog_publish"
    if any(
        key in text
        for key in ("host", "builder", "pages", "free site", "neocities", "sites")
    ):
        return "content_page"
    if any(
        key in text
        for key in ("profile", "social", "bookmark", "link-in-bio", "gravatar")
    ):
        return "profile"
    if any(
        key in text
        for key in ("document", "slide", "pdf", "image", "video", "design", "portfolio")
    ):
        return "media_share"
    if any(key in text for key in ("forum", "q&a", "community", "reddit")):
        return "community"
    return "review"


def build_queue(sites_csv: Path, out_csv: Path, limit: int | None = None) -> int:
    """Read the ayautomate CSV and write Agent queue.csv. Returns row count."""
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    output_rows: list[dict] = []
    with sites_csv.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for index, row in enumerate(reader):
            if limit is not None and index >= limit:
                break
            site = (row.get("Site") or "").strip()
            url = (row.get("URL (as on page)") or "").strip()
            if not site and not url:
                continue
            if url and not url.startswith("http"):
                url = "https://" + url
            category = (row.get("Category") or "").strip()
            output_rows.append(
                {
                    "id": f"{index + 1:04d}-{slugify(site, url)}",
                    "site": site,
                    "url": url,
                    "category": category,
                    "da_dr": (row.get("Reported DA/DR") or "").strip(),
                    "follow_claim": (row.get("Follow (page claim)") or "").strip(),
                    "notes": (row.get("Notes") or "").strip()[:300],
                    "method_hint": (
                        row.get("Method to create (not tested)") or ""
                    ).strip()[:300],
                    "guess_lane": guess_lane(category, row.get("Notes") or ""),
                    "status": "queued",
                    "probe_route": "",
                    "live_url": "",
                    "error": "",
                }
            )

    fieldnames = (
        list(output_rows[0].keys())
        if output_rows
        else [
            "id",
            "site",
            "url",
            "category",
            "da_dr",
            "follow_claim",
            "notes",
            "method_hint",
            "guess_lane",
            "status",
            "probe_route",
            "live_url",
            "error",
        ]
    )
    with out_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(output_rows)
    return len(output_rows)
