"""Verify a backlink exists on a live page. Never invent success."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.ssrf import UnsafeURLError, assert_safe_public_url

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _norm_host(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _same_target(href: str, target: str) -> bool:
    if not href or not target:
        return False
    try:
        h = urlparse(href)
        t = urlparse(target)
    except Exception:  # noqa: BLE001
        return False
    if _norm_host(href) != _norm_host(target):
        return False
    hp = (h.path or "/").rstrip("/") or "/"
    tp = (t.path or "/").rstrip("/") or "/"
    return hp == tp


def verify_backlink(live_url: str, target_url: str, *, allow_local_demo: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "verified": False,
        "live_url": live_url,
        "target_url": target_url,
        "dofollow": "",
        "anchor_text": "",
        "rel": "",
        "plain_text_only": False,
        "notes": "",
        "error": "",
    }
    try:
        if allow_local_demo and "demo/agent2/live" in (live_url or ""):
            url = live_url
        else:
            url = assert_safe_public_url(live_url)
        target = target_url.strip()
        with httpx.Client(follow_redirects=True, timeout=20.0, headers={"User-Agent": UA}) as client:
            r = client.get(url)
        if r.status_code >= 400:
            out["error"] = f"HTTP {r.status_code}"
            return out
        html = r.text or ""
        soup = BeautifulSoup(html, "lxml")
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            # Resolve relative against live_url lightly
            if href.startswith("/"):
                p = urlparse(url)
                href = f"{p.scheme}://{p.netloc}{href}"
            if not _same_target(href, target) and href.rstrip("/") != target.rstrip("/"):
                continue
            rel = (a.get("rel") or [])
            if isinstance(rel, str):
                rel = rel.split()
            rel_l = {x.lower() for x in rel}
            nofollow = bool(rel_l & {"nofollow", "ugc", "sponsored"})
            out["verified"] = True
            out["dofollow"] = "Nofollow" if nofollow else "Dofollow"
            out["rel"] = " ".join(sorted(rel_l))
            out["anchor_text"] = a.get_text(" ", strip=True)[:200]
            note_bits = ["hyperlink to target found"]
            if "ugc" in rel_l:
                note_bits.append("rel=ugc")
            if "sponsored" in rel_l:
                note_bits.append("rel=sponsored")
            out["notes"] = "; ".join(note_bits)
            out["error"] = ""
            return out
        # Plain-text mention is not success — surface it for the report
        if re.search(re.escape(target.rstrip("/")), html, re.I):
            out["plain_text_only"] = True
            out["notes"] = "target URL appears as plain text, not as a hyperlink"
            out["error"] = "Target URL found as plain text only (not a hyperlink)"
        else:
            out["error"] = "Target URL not found as a link on the live page"
    except UnsafeURLError as exc:
        out["error"] = f"blocked unsafe URL: {exc}"
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out
