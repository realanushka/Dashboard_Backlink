"""A/B/C site buckets for Agent 2 walk order."""
from __future__ import annotations

from enum import Enum
from typing import Any
from urllib.parse import urlparse

from app.services.publish_playbooks import is_automation_ready


class SiteBucket(str, Enum):
    A = "A"  # playbook ready
    B = "B"  # unknown UI — try smart fill once / Remote Screen
    C = "C"  # hard wall — Skip until recipe exists


HARD_WALL_HINTS = (
    "cloudflare",
    "captcha",
    "recaptcha",
    "turnstile",
    "google-only",
    "social login only",
    "payment required",
    "paid",
)


def _host(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:  # noqa: BLE001
        return ""
    return host[4:] if host.startswith("www.") else host


def classify_site(site: dict[str, Any], *, placement_type: str | None = None) -> SiteBucket:
    """
    Bucket before opening Chrome:
      A = recipe / playbook exists
      C = manual terms, paid, or known hard wall
      B = everything else (generic form attempt)
    """
    url = (site.get("url") or "").strip()
    pt = placement_type or site.get("type") or "Blog Posting"
    if site.get("manual") or site.get("automation_allowed") == "No":
        return SiteBucket.C
    err = (site.get("error") or "").lower()
    blob = f"{err} {site.get('notes') or ''} {site.get('cloudflare_status') or ''}".lower()
    if any(h in blob for h in HARD_WALL_HINTS):
        return SiteBucket.C
    if site.get("automation_ready") or is_automation_ready(url, placement_type=pt):
        return SiteBucket.A
    if site.get("source") == "playbook":
        return SiteBucket.A
    return SiteBucket.B


def sort_by_bucket(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Playbook-ready (A) first, then B, then C. Mutates rows with bucket + label."""
    for r in rows:
        bucket = classify_site(r)
        r["bucket"] = bucket.value
        if bucket == SiteBucket.A:
            r["bucket_label"] = "Auto (playbook)"
        elif bucket == SiteBucket.C:
            r["bucket_label"] = "Skip / hard wall"
        else:
            r["bucket_label"] = "Needs human / Skip"
    rank = {SiteBucket.A.value: 0, SiteBucket.B.value: 1, SiteBucket.C.value: 2}
    rows.sort(
        key=lambda r: (
            rank.get(r.get("bucket") or "B", 1),
            0 if r.get("source") == "playbook" else 1,
            0 if r.get("free_backlink") == "Yes" else 1,
            (r.get("site_name") or "").lower(),
            r.get("url") or "",
        )
    )
    for i, r in enumerate(rows, start=1):
        r["index"] = i
    return rows
