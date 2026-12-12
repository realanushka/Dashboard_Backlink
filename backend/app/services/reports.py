"""Build Agent 1 markdown reports for download."""
from __future__ import annotations

from copy import deepcopy
from typing import Any


def _esc(value: Any) -> str:
    return str(value or "").replace("|", "/").replace("\n", " ").strip()


def _is_blog(row: dict) -> bool:
    return "blog posting" in (row.get("criteria") or "").lower()


def _is_listing(row: dict) -> bool:
    return "business listing" in (row.get("criteria") or "").lower()


def _is_website(row: dict) -> bool:
    return "website creation" in (row.get("criteria") or "").lower()


def _detail_table(rows: list[dict]) -> list[str]:
    """Full extracted research details for .md downloads."""
    lines = [
        "| Site Name | URL | Criteria | Free Backlink | Login Required | Automation Allowed | Cloudflare |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            "| "
            + " | ".join(
                [
                    _esc(r.get("site_name")),
                    _esc(r.get("url")),
                    _esc(r.get("criteria")),
                    _esc(r.get("free_backlink")),
                    _esc(r.get("login_required")),
                    _esc(r.get("automation_allowed")),
                    _esc(r.get("cloudflare_status")),
                ]
            )
            + " |"
        )
    if not rows:
        lines.append("")
        lines.append("_None._")
    return lines


def _extracted_table(rows: list[dict]) -> list[str]:
    lines = [
        "| Site Name | URL | Signals | Status |",
        "|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            "| "
            + " | ".join(
                [
                    _esc(r.get("site_name")),
                    _esc(r.get("url")),
                    _esc(r.get("signals")),
                    _esc(r.get("status")),
                ]
            )
            + " |"
        )
    if not rows:
        lines.append("")
        lines.append("_None._")
    return lines


def criteria_markdown(rows: list[dict], *, title: str, job_id: str = "") -> str:
    lines = [
        f"# {title}",
        "",
        f"Job: `{job_id}`" if job_id else "",
        "",
    ]
    lines = [l for l in lines if l is not None]
    lines.extend(_detail_table(rows))
    lines.append("")
    return "\n".join(lines)


def cf_protected_markdown(rows: list[dict], *, title: str, job_id: str = "") -> str:
    lines = [
        f"# {title}",
        "",
        f"Job: `{job_id}`" if job_id else "",
        "",
        "_Free sites that are Cloudflare-protected._",
        "",
    ]
    lines = [l for l in lines if l is not None]
    lines.extend(_detail_table(rows))
    lines.append("")
    return "\n".join(lines)


def extracted_markdown(rows: list[dict], *, job_id: str = "", total: int | None = None) -> str:
    lines = [
        "# Extracted URLs (Agent 1)",
        "",
        f"Job: `{job_id}`" if job_id else "",
        f"Total unique URLs: {total if total is not None else len(rows)}",
        "",
    ]
    lines = [l for l in lines if l is not None]
    lines.extend(_extracted_table(rows))
    lines.append("")
    return "\n".join(lines)


def free_sites_markdown(rows: list[dict], *, job_id: str = "") -> str:
    return criteria_markdown(rows, title="Free / unclear free sites (Agent 1)", job_id=job_id)


def cloudflare_markdown(cf: dict, *, job_id: str = "") -> str:
    lines = [
        "# Cloudflare report — free sites (Agent 1)",
        "",
        f"Job: `{job_id}`" if job_id else "",
        "",
        "## Not protected",
        "",
    ]
    lines = [l for l in lines if l is not None]
    lines.extend(_detail_table(cf.get("not_protected") or []))
    lines.extend(["", "## Protected", ""])
    lines.extend(_detail_table(cf.get("protected") or []))
    lines.extend(["", "## Unverified", ""])
    lines.extend(_detail_table(cf.get("unverified") or []))
    lines.append("")
    return "\n".join(lines)


def all_reports_markdown(
    *,
    job_id: str,
    filenames: list[str],
    extracted: list[dict],
    extracted_count: int,
    free_sites: list[dict],
    buckets: dict,
    cloudflare: dict,
) -> str:
    """Single combined .md with every Agent 1 separation."""
    parts = [
        "# Agent 1 — full extract report",
        "",
        f"Job: `{job_id}`",
        f"Uploaded files: {', '.join(filenames) if filenames else '(none)'}",
        f"Extracted URLs: {extracted_count}",
        "",
        "## Uploaded file names",
        "",
    ]
    if filenames:
        for name in filenames:
            parts.append(f"- `{name}`")
    else:
        parts.append("_None._")
    parts.extend(["", "## Extracted URLs", ""])
    parts.extend(_extracted_table(extracted))
    parts.extend(["", "## Free / unclear free sites", ""])
    parts.extend(_detail_table(free_sites))
    parts.extend(["", "## Blog Posting — free & not Cloudflare", ""])
    parts.extend(_detail_table(buckets.get("blog_posting") or []))
    parts.extend(["", "## Business Listing — free & not Cloudflare", ""])
    parts.extend(_detail_table(buckets.get("business_listing") or []))
    parts.extend(["", "## Website Creation — free & not Cloudflare", ""])
    parts.extend(_detail_table(buckets.get("website_creation") or []))
    parts.extend(["", "## Not Cloudflare-protected (all free)", ""])
    parts.extend(_detail_table((cloudflare or {}).get("not_protected") or []))
    parts.extend(["", "## Cloudflare-protected (free)", ""])
    parts.extend(_detail_table((cloudflare or {}).get("protected") or []))
    parts.extend(["", "## Blog — Cloudflare-protected (free)", ""])
    parts.extend(_detail_table(buckets.get("blog_cf_protected") or []))
    parts.extend(["", "## Listing — Cloudflare-protected (free)", ""])
    parts.extend(_detail_table(buckets.get("listing_cf_protected") or []))
    parts.extend(["", "## Website Creation — Cloudflare-protected (free)", ""])
    parts.extend(_detail_table(buckets.get("website_cf_protected") or []))
    parts.append("")
    return "\n".join(parts)


def bucket_free_sites(free_sites: list[dict]) -> dict[str, list[dict]]:
    """
    Separations:
      - blog_posting / business_listing / website_creation: free + not Cloudflare
      - *_cf_protected: free + Cloudflare protected
    Dual-criteria sites appear in every matching section.
    """
    blog: list[dict] = []
    listing: list[dict] = []
    website: list[dict] = []
    blog_cf: list[dict] = []
    listing_cf: list[dict] = []
    website_cf: list[dict] = []

    for r in free_sites:
        row = deepcopy(r)
        is_blog = _is_blog(row)
        is_listing = _is_listing(row)
        is_web = _is_website(row)
        status = row.get("cloudflare_status") or "unverified"

        if status == "not_protected":
            if is_blog:
                blog.append(row)
            if is_listing:
                listing.append(row)
            if is_web:
                website.append(row)
        elif status == "protected":
            if is_blog:
                blog_cf.append(row)
            if is_listing:
                listing_cf.append(row)
            if is_web:
                website_cf.append(row)

    not_cf = [r for r in free_sites if r.get("cloudflare_status") == "not_protected"]
    return {
        "blog_posting": blog,
        "business_listing": listing,
        "website_creation": website,
        "blog_cf_protected": blog_cf,
        "listing_cf_protected": listing_cf,
        "website_cf_protected": website_cf,
        "not_cloudflare": not_cf,
        "ready_for_agent2": [
            r
            for r in not_cf
            if _is_blog(r) or _is_listing(r)
        ],
    }
