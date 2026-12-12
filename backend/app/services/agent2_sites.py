"""Select Agent 1 sites that Agent 2 is allowed to use."""
from __future__ import annotations

from typing import Any


def _is_blog(criteria: str) -> bool:
    return "blog posting" in (criteria or "").lower()


def _is_listing(criteria: str) -> bool:
    return "business listing" in (criteria or "").lower()


def _is_website(criteria: str) -> bool:
    return "website creation" in (criteria or "").lower()


def _free_ok(row: dict) -> bool:
    """Match Agent 1 free sections: Yes or Unclear (exclude clear No)."""
    return row.get("free_backlink") in {"Yes", "Unclear"}


def _not_cf(row: dict) -> bool:
    return row.get("cloudflare_status") == "not_protected"


def list_eligible_agent2_sites(
    agent1_result: dict | None,
    *,
    criteria: str = "blog",
) -> list[dict[str, Any]]:
    """
    All free (Yes/Unclear) + not-Cloudflare sites for the chosen criteria.

    criteria: blog | listing | website | all
      - all = Blog + Listing (not Website), for mixed runs
    """
    result = agent1_result or {}
    buckets = result.get("by_criteria") or {}
    mode = (criteria or "blog").strip().lower()

    rows_in: list[dict] = []
    if mode in {"blog", "all"}:
        rows_in.extend(buckets.get("blog_posting") or [])
    if mode in {"listing", "all"}:
        rows_in.extend(buckets.get("business_listing") or [])
    if mode == "website":
        rows_in.extend(buckets.get("website_creation") or [])

    # Fallback for older Agent 1 jobs without by_criteria
    if not rows_in:
        free = result.get("free_sites") or []
        for r in free:
            if not _free_ok(r) or not _not_cf(r):
                continue
            c = r.get("criteria") or ""
            if mode == "blog" and _is_blog(c):
                rows_in.append(r)
            elif mode == "listing" and _is_listing(c):
                rows_in.append(r)
            elif mode == "website" and _is_website(c):
                rows_in.append(r)
            elif mode == "all" and (_is_blog(c) or _is_listing(c)):
                rows_in.append(r)

    by_url: dict[str, dict] = {}
    for row in rows_in:
        url = (row.get("url") or "").strip()
        if not url:
            continue
        if not _free_ok(row):
            continue
        if row.get("cloudflare_status") and not _not_cf(row):
            continue

        types: list[str] = []
        if _is_blog(row.get("criteria") or ""):
            types.append("Blog Posting")
        if _is_listing(row.get("criteria") or ""):
            types.append("Business Listing")
        if _is_website(row.get("criteria") or ""):
            types.append("Website Creation")
        if not types:
            continue

        # Respect selected criteria lane
        if mode == "blog" and "Blog Posting" not in types:
            continue
        if mode == "listing" and "Business Listing" not in types:
            continue
        if mode == "website" and "Website Creation" not in types:
            continue
        if mode == "all" and not ({"Blog Posting", "Business Listing"} & set(types)):
            continue

        existing = by_url.get(url)
        if existing:
            for t in types:
                if t not in existing["types"]:
                    existing["types"].append(t)
            continue

        auto = row.get("automation_allowed") or "Not stated"
        if mode == "blog":
            primary = "Blog Posting"
        elif mode == "listing":
            primary = "Business Listing"
        elif mode == "website":
            primary = "Website Creation"
        else:
            primary = "Blog Posting" if "Blog Posting" in types else "Business Listing"

        by_url[url] = {
            "site_name": row.get("site_name") or url,
            "url": url,
            "criteria": row.get("criteria") or ", ".join(types),
            "types": types,
            "type": primary,
            "free_backlink": row.get("free_backlink") or "Unclear",
            "automation_allowed": auto,
            "manual": auto == "No",
            "source": "agent1",
            "account_status": "Manual" if auto == "No" else "Not started",
            "backlink_status": "Not started",
            "live_url": "",
            "dofollow": "",
            "error": "Terms disallow automation" if auto == "No" else "",
            "draft": None,
        }

    rows = list(by_url.values())
    rows.sort(
        key=lambda r: (
            0 if r.get("free_backlink") == "Yes" else 1,
            0 if not r.get("manual") else 1,
            (r.get("site_name") or "").lower(),
            r.get("url") or "",
        )
    )
    # Stable 1-based index for range batches
    for i, r in enumerate(rows, start=1):
        r["index"] = i
    return rows


def slice_sites(
    rows: list[dict[str, Any]],
    *,
    range_from: int = 1,
    range_to: int | None = None,
) -> list[dict[str, Any]]:
    """1-based inclusive range, e.g. 1–7 then 8–27."""
    if not rows:
        return []
    start = max(1, int(range_from or 1))
    end = int(range_to) if range_to is not None else len(rows)
    end = max(start, min(end, len(rows)))
    return rows[start - 1 : end]


def select_agent2_sites(
    agent1_result: dict | None,
    *,
    site_limit: int = 10,
    criteria: str = "all",
    range_from: int = 1,
    range_to: int | None = None,
) -> list[dict[str, Any]]:
    """
    Back-compat wrapper: eligible sites for criteria, then range (or first site_limit).
    """
    rows = list_eligible_agent2_sites(agent1_result, criteria=criteria)
    if range_to is None and site_limit:
        range_to = range_from + int(site_limit) - 1
    return slice_sites(rows, range_from=range_from, range_to=range_to)


def demo_sites(*, public_base: str) -> list[dict[str, Any]]:
    base = public_base.rstrip("/")
    return [
        {
            "site_name": "Local Demo Blog",
            "url": f"{base}/demo/agent2/blog",
            "criteria": "Blog Posting",
            "types": ["Blog Posting"],
            "type": "Blog Posting",
            "index": 0,
            "free_backlink": "Yes",
            "automation_allowed": "Yes",
            "manual": False,
            "source": "demo",
            "account_status": "Not started",
            "backlink_status": "Not started",
            "live_url": "",
            "dofollow": "",
            "error": "",
            "draft": None,
        },
        {
            "site_name": "Local Demo Listing",
            "url": f"{base}/demo/agent2/listing",
            "criteria": "Business Listing",
            "types": ["Business Listing"],
            "type": "Business Listing",
            "index": 0,
            "free_backlink": "Yes",
            "automation_allowed": "Yes",
            "manual": False,
            "source": "demo",
            "account_status": "Not started",
            "backlink_status": "Not started",
            "live_url": "",
            "dofollow": "",
            "error": "",
            "draft": None,
        },
    ]
