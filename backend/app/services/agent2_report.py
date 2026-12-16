"""Agent 2 markdown report."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

# Fixed path: all verified Live URLs also append here (easy to find).
LIVE_LINKS_MD = Path(__file__).resolve().parents[3] / "data" / "live-links.md"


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


def _count_attempted_placements(sites: list[dict]) -> int:
    """How many blog/listing placements this job tried (or planned)."""
    n = 0
    for s in sites:
        placements = list(s.get("placements") or [])
        if placements:
            n += len(placements)
            continue
        types = list(s.get("types") or [])
        if types:
            n += sum(1 for t in types if t in ("Blog Posting", "Business Listing"))
        elif s.get("type"):
            n += 1
    return n


def report_progress(
    sites: list[dict],
    created_links: list[dict] | None = None,
    *,
    report_filename: str = "",
) -> dict[str, Any]:
    """
    Name — Status summary for UI + markdown.
    Status is created/total like 7/7 or All/All when every site succeeded.
    """
    created = _iter_created(sites, created_links)
    live_urls = [(_esc(c.get("live_url"))) for c in created if (_esc(c.get("live_url")))]
    sites_total = len(sites)
    sites_with_live: set[str] = set()
    for c in created:
        if (_esc(c.get("live_url"))):
            sites_with_live.add(_esc(c.get("site_name")) or _esc(c.get("live_url")))
    sites_created = len(sites_with_live)
    placements_total = _count_attempted_placements(sites) or sites_total
    placements_created = len(live_urls)

    # Prefer site-level N/N; fall back to placements if no sites list
    total = sites_total or placements_total
    done = sites_created if sites_total else placements_created
    complete = bool(total and done >= total)
    # User-facing Status: "7/7", "20/20", or "All/All" when every site succeeded
    if complete:
        status_label = "All/All"
        status_numeric = f"{total}/{total}"
    else:
        status_label = f"{done}/{total}" if total else f"{done}/0"
        status_numeric = status_label

    filename = report_filename or "agent2-report.md"
    return {
        "filename": filename,
        "status": status_label,
        "status_numeric": status_numeric,
        "status_all": "All/All" if complete else status_label,
        "sites_created": sites_created,
        "sites_total": sites_total,
        "live_count": placements_created,
        "placements_total": placements_total,
        "live_urls": live_urls,
        "complete": complete,
    }


def agent2_report_markdown(
    sites: list[dict],
    *,
    job_id: str = "",
    profile: dict | None = None,
    created_links: list[dict] | None = None,
    report_filename: str = "",
) -> str:
    profile = profile or {}
    created = _iter_created(sites, created_links)
    fname = report_filename or (f"agent2-report-{job_id}.md" if job_id else "agent2-report.md")
    progress = report_progress(sites, created, report_filename=fname)

    lines = [
        "# Agent 2 — Backlink Creator report",
        "",
        f"Job: `{job_id}`" if job_id else "",
        f"Product: {_esc(profile.get('product_name'))}",
        f"Target URL: {_esc(profile.get('target_url'))}",
        f"Anchor: {_esc(profile.get('anchor'))}",
        "",
        "## Name — Status",
        "",
        "| Name | Status |",
        "|---|---|",
        f"| {_esc(progress['filename'])} | **{progress['status']}**"
        + (
            f" ({progress.get('status_numeric')})"
            if progress.get("complete") and progress.get("status_numeric")
            else ""
        )
        + " |",
        "",
        f"_Backlinks created: **{progress['sites_created']}/{progress['sites_total']}** sites"
        f" · **{progress['live_count']}** verified Live URL(s). "
        "Status is All/All when every site in this run has a created backlink._",
        "",
        "## All Live URLs",
        "",
        "_Saari verified Live links is Agent 2 run se — Download .md isi list ko save karta hai._",
        "",
    ]
    lines = [l for l in lines if l is not None]

    if progress["live_urls"]:
        for i, live in enumerate(progress["live_urls"], 1):
            lines.append(f"{i}. {live}")
        lines.append("")
        lines.append("| # | Site | Type | Live URL | Points to |")
        lines.append("|---|---|---|---|---|")
        for i, item in enumerate(created, 1):
            live = _esc(item.get("live_url"))
            if not live:
                continue
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(i),
                        _esc(item.get("site_name")),
                        _esc(_placement_label(item.get("type") or "", item.get("label"))),
                        live,
                        _esc(item.get("target_url") or profile.get("target_url")),
                    ]
                )
                + " |"
            )
        lines.append("")
    else:
        lines.append("_No verified Live URLs in this run yet._")
        lines.append("")

    lines.extend(
        [
            "## Created backlinks (by site)",
            "",
            "_Live URL = page on that site (blog article or listing). Points to = your Backlink URL._",
            "",
        ]
    )
    if created:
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


def append_live_links_md(
    created_links: list[dict],
    *,
    job_id: str = "",
    profile: dict | None = None,
    path: Path | None = None,
) -> Path:
    """Append verified Live URLs to the shared data/live-links.md file."""
    out = path or LIVE_LINKS_MD
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        out.write_text(
            "# Verified Live links (Agent 2)\n\n"
            "Yeh file Agent 2 har successful verify ke baad update karti hai.\n"
            "Har row = genuine published page URL (backlink verified), "
            "local demo nahi — jab tak demo mode on na ho.\n\n"
            "| When (UTC) | Job | Site | Type | Live URL | Points to (Backlink URL) |\n"
            "|---|---|---|---|---|---|\n",
            encoding="utf-8",
        )
    if not created_links:
        return out
    profile = profile or {}
    target = _esc(profile.get("target_url"))
    when = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
    rows: list[str] = []
    for item in created_links:
        live = _esc(item.get("live_url"))
        if not live:
            continue
        label = _placement_label(item.get("type") or "", item.get("label"))
        rows.append(
            "| "
            + " | ".join(
                [
                    when,
                    _esc(job_id)[:8],
                    _esc(item.get("site_name")),
                    _esc(label),
                    live,
                    target,
                ]
            )
            + " |"
        )
    if rows:
        with out.open("a", encoding="utf-8") as f:
            f.write("\n".join(rows) + "\n")
    return out
