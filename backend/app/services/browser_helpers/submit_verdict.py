"""Preflight + post-submit verdict (ported from backlinkflow submit.ts).

Verdict means 'form accepted' — NOT Live URL success. Live still needs verify_backlink.
"""
from __future__ import annotations

import re
import time
from typing import Any

import httpx

SUCCESS_RE = re.compile(
    r"(thank you|thanks for|submitted|submission received|we'?ve received|we'll review|"
    r"we will review|got it|in review|under review|pending review|"
    r"successfully (added|submitted)|your (site|tool|product|listing) (has been )?(added|submitted)|"
    r"added successfully)",
    re.I,
)
SOFT_ERROR_RE = re.compile(
    r"(error|failed|invalid|missing|required|try again|something went wrong|recaptcha|captcha)",
    re.I,
)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Agent2/1.0"


def preflight(url: str, *, timeout: float = 12.0) -> dict[str, Any]:
    """HTTP check before opening Chrome. Returns {ok, status?, note?}."""
    out: dict[str, Any] = {"ok": False, "status": None, "note": ""}
    if not (url or "").strip().startswith("http"):
        out["note"] = "invalid url"
        return out
    try:
        with httpx.Client(follow_redirects=True, timeout=timeout, headers={"User-Agent": UA}) as client:
            r = client.get(url)
        out["status"] = r.status_code
        if r.status_code == 404:
            out["note"] = "preflight HTTP 404"
            return out
        if r.status_code >= 500:
            out["note"] = f"preflight HTTP {r.status_code}"
            return out
        out["ok"] = True
        out["note"] = f"HTTP {r.status_code}"
        return out
    except Exception as exc:  # noqa: BLE001
        out["note"] = f"preflight unreachable: {type(exc).__name__}"
        return out


def verdict_after_submit(
    body_text: str,
    url: str,
    *,
    was_on_form: bool,
    fields_filled: int,
) -> dict[str, Any]:
    """Intermediate status only — thank-you ≠ Live URL."""
    body = body_text or ""
    if SUCCESS_RE.search(body):
        return {"ok": True, "note": "success message detected", "status": "pending"}
    if not was_on_form and fields_filled > 0:
        return {"ok": True, "note": "redirected off the form", "status": "pending"}
    if SOFT_ERROR_RE.search(body):
        return {"ok": False, "note": "soft error text on page", "status": "failed"}
    return {"ok": False, "note": "no success signal detected", "status": "unverified"}


def backoff_sleep(attempt: int) -> None:
    ms = min(3000 * (2 ** max(0, attempt)), 60000)
    time.sleep(ms / 1000.0)
