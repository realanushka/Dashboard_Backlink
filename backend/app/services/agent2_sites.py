"""Select Agent 1 sites that Agent 2 is allowed to use.

Rule: only URLs from the chosen Agent 1 job (uploaded file). Never inject
extra playbook hosts (Rentry/Telegraph/Brownbook) that were not researched.
If a researched URL has a playbook, it may run even when Cloudflare-tagged —
Remote Screen handles CAPTCHA on the same Selenium Chrome.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from app.services.browser_helpers.buckets import sort_by_bucket
from app.services.publish_playbooks import is_automation_ready


def _is_blog(criteria: str) -> bool:
    return "blog posting" in (criteria or "").lower()


def _norm_host(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:  # noqa: BLE001
        return ""
    return host[4:] if host.startswith("www.") else host


def _is_listing(criteria: str) -> bool:
    return "business listing" in (criteria or "").lower()


def _is_website(criteria: str) -> bool:
    return "website creation" in (criteria or "").lower()


def _free_ok(row: dict) -> bool:
    """Match Agent 1 free sections: Yes or Unclear (exclude clear No)."""
    return row.get("free_backlink") in {"Yes", "Unclear"}


def _not_cf(row: dict) -> bool:
    return row.get("cloudflare_status") == "not_protected"


def _types_for_row(row: dict) -> list[str]:
    types: list[str] = []
    c = row.get("criteria") or ""
    if _is_blog(c):
        types.append("Blog Posting")
    if _is_listing(c):
        types.append("Business Listing")
    if _is_website(c):
        types.append("Website Creation")
    return types


def _primary_for_mode(mode: str, types: list[str]) -> str:
    if mode == "blog":
        return "Blog Posting"
    if mode == "listing":
        return "Business Listing"
    if mode == "website":
        return "Website Creation"
    return "Blog Posting" if "Blog Posting" in types else "Business Listing"


def _allow_row(row: dict, *, primary: str) -> bool:
    """
    Free Yes/Unclear required.
    Prefer not-Cloudflare; CF-protected allowed only when a playbook exists
    for this exact URL (file URL + recipe — not a random injected site).
    """
    if not _free_ok(row):
        return False
    url = (row.get("url") or "").strip()
    if not url:
        return False
    if not row.get("cloudflare_status") or _not_cf(row):
        return True
    return is_automation_ready(url, placement_type=primary)


def list_eligible_agent2_sites(
    agent1_result: dict | None,
    *,
    criteria: str = "blog",
) -> list[dict[str, Any]]:
    """
    Sites from the Agent 1 job only (uploaded CSV/file URLs).

    criteria: blog | listing | website | all
      - all = Blog + Listing (not Website)
    """
    result = agent1_result or {}
    buckets = result.get("by_criteria") or {}
    mode = (criteria or "blog").strip().lower()

    rows_in: list[dict] = []
    if mode in {"blog", "all"}:
        rows_in.extend(buckets.get("blog_posting") or [])
        rows_in.extend(buckets.get("blog_cf_protected") or [])
    if mode in {"listing", "all"}:
        rows_in.extend(buckets.get("business_listing") or [])
        rows_in.extend(buckets.get("listing_cf_protected") or [])
    if mode == "website":
        rows_in.extend(buckets.get("website_creation") or [])
        rows_in.extend(buckets.get("website_cf_protected") or [])

    # Fallback for older Agent 1 jobs / free_sites list
    if not rows_in:
        free = result.get("free_sites") or []
        for r in free:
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

        types = _types_for_row(row)
        if not types:
            continue

        if mode == "blog" and "Blog Posting" not in types:
            continue
        if mode == "listing" and "Business Listing" not in types:
            continue
        if mode == "website" and "Website Creation" not in types:
            continue
        if mode == "all" and not ({"Blog Posting", "Business Listing"} & set(types)):
            continue

        primary = _primary_for_mode(mode, types)
        if not _allow_row(row, primary=primary):
            continue

        existing = by_url.get(url)
        if existing:
            for t in types:
                if t not in existing["types"]:
                    existing["types"].append(t)
            continue

        auto = row.get("automation_allowed") or "Not stated"
        ready = is_automation_ready(url, placement_type=primary)
        cf = row.get("cloudflare_status") or ""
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
            "automation_ready": ready,
            "cloudflare_status": cf,
            "account_status": "Manual" if auto == "No" else "Not started",
            "backlink_status": "Not started",
            "live_url": "",
            "dofollow": "",
            "error": "Terms disallow automation" if auto == "No" else "",
            "draft": None,
            "playbook": "ready" if ready else "",
        }

    # No known_playbook_sites() injection — only file URLs from this Agent 1 job.
    return sort_by_bucket(list(by_url.values()))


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


def lane_totals(agent1_result: dict | None) -> dict[str, int]:
    """How many Agent-1-file URLs are eligible per criteria lane."""
    return {
        "blog": len(list_eligible_agent2_sites(agent1_result, criteria="blog")),
        "listing": len(list_eligible_agent2_sites(agent1_result, criteria="listing")),
        "website": len(list_eligible_agent2_sites(agent1_result, criteria="website")),
    }


def pick_best_criteria(agent1_result: dict | None, preferred: str | None = None) -> str:
    """
    Choose a criteria lane that actually has sites from this Agent 1 file.
    Prefer `preferred` when it has rows; else first non-empty among blog → listing → website.
    """
    totals = lane_totals(agent1_result)
    pref = (preferred or "").strip().lower()
    if pref in {"blog", "listing", "website"} and totals.get(pref, 0) > 0:
        return pref
    if pref == "all" and (totals["blog"] + totals["listing"]) > 0:
        return "all"
    for key in ("blog", "listing", "website"):
        if totals.get(key, 0) > 0:
            return key
    return pref if pref in {"blog", "listing", "website", "all"} else "blog"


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
