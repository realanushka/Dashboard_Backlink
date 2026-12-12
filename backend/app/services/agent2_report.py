"""Agent 2 markdown report."""
from __future__ import annotations

from typing import Any


def _esc(value: Any) -> str:
    return str(value or "").replace("|", "/").replace("\n", " ").strip()


def _placement_label(placement_type: str, label: str | None = None) -> str:
    if label:
        return label
    if placement_type == "Blog Posting":
        return "Blog article"
    if placement_type == "Business Listing":
        return "Listing"
    return placement_type or "Placement"


def _iter_created(
    sites: list[dict],
    created_links: list[dict] | None,
) -> list[dict[str, Any]]:
    if created_links:
        return list(created_links)
    out: list[dict[str, Any]] = []
    for s in sites:
        placements = list(s.get("placements") or [])
        if placements:
            for p in placements:
                if p.get("backlink_status") == "Created" and (p.get("live_url") or "").strip():
                    out.append(
                        {
                            "site_name": s.get("site_name"),
                            "type": p.get("type"),
                            "label": _placement_label(p.get("type") or "", p.get("label")),
                            "live_url": p.get("live_url"),
                        }
                    )
        elif s.get("backlink_status") == "Created" and (s.get("live_url") or "").strip():
            out.append(
                {
                    "site_name": s.get("site_name"),
                    "type": s.get("type"),
                    "label": _placement_label(s.get("type") or ""),
                    "live_url": s.get("live_url"),
                }
            )
    return out


def agent2_report_markdown(
    sites: list[dict],
    *,
    job_id: str = "",
    profile: dict | None = None,
    created_links: list[dict] | None = None,
) -> str:
    profile = profile or {}
    created = _iter_created(sites, created_links)
    lines = [
        "# Agent 2 — Backlink Creator report",
        "",
        f"Job: `{job_id}`" if job_id else "",
        f"Product: {_esc(profile.get('product_name'))}",
        f"Target URL: {_esc(profile.get('target_url'))}",
        f"Anchor: {_esc(profile.get('anchor'))}",
        "",
        "## Created backlinks (published pages on each site)",
        "",
        "_Live URL = page on that site (blog article or listing). Points to = your Target URL._",
        "",
    ]
    lines = [l for l in lines if l is not None]
    if created:
        # Group by site for clearer blog + listing pairs
        by_site: dict[str, list[dict]] = {}
        for item in created:
            key = _esc(item.get("site_name")) or "Site"
            by_site.setdefault(key, []).append(item)
        i = 0
        for site_name, items in by_site.items():
            i += 1
            lines.append(f"{i}. **{site_name}**")
            for item in items:
                label = _placement_label(item.get("type") or "", item.get("label"))
                live = _esc(item.get("live_url"))
                lines.append(f"   - **{label} — link:** [{live}]({live})" if live else f"   - **{label} — link:** —")
            lines.append(f"   - Points to: `{_esc(profile.get('target_url'))}`")
        lines.append("")
    else:
        lines.append("_No verified live backlinks in this run._")
        lines.append("")

    lines.extend(
        [
            "## Full site table",
            "",
            "| Site | Type | Account Status | Backlink Status | Live URL | Dofollow/Nofollow | Error or Reason |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for s in sites:
        placements = list(s.get("placements") or [])
        if placements:
            for p in placements:
                lines.append(
                    "| "
                    + " | ".join(
                        [
                            _esc(s.get("site_name")),
                            _esc(_placement_label(p.get("type") or "", p.get("label"))),
                            _esc(p.get("account_status") or s.get("account_status")),
                            _esc(p.get("backlink_status")),
                            _esc(p.get("live_url")),
                            _esc(p.get("dofollow")),
                            _esc(p.get("error")),
                        ]
                    )
                    + " |"
                )
        else:
            lines.append(
                "| "
                + " | ".join(
                    [
                        _esc(s.get("site_name")),
                        _esc(s.get("type")),
                        _esc(s.get("account_status")),
                        _esc(s.get("backlink_status")),
                        _esc(s.get("live_url")),
                        _esc(s.get("dofollow")),
                        _esc(s.get("error")),
                    ]
                )
                + " |"
            )
    if not sites:
        lines.append("")
        lines.append("_No sites in this run._")
    lines.append("")
    lines.append(
        "_A backlink is marked created only after live-page verification. "
        "Live URL must be the published page on that site — never the Target URL itself._"
    )
    lines.append("")
    return "\n".join(lines)
