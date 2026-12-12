"""Detect Cloudflare protection. Agent 1 fetches pages with Obscura (not Chrome)."""
from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlparse

import dns.resolver

from app.services.obscura_client import fetch_page, using_obscura_for_agent1

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

CF_HEADER_KEYS = {"cf-ray", "cf-cache-status", "cf-connecting-ip", "cf-request-id", "cf-apo-via"}
CF_COOKIE_KEYS = {"__cf_bm", "cf_clearance", "__cfruid", "_cfuvid"}
CHALLENGE_MARKERS = [
    "just a moment",
    "cf-challenge",
    "challenge-platform",
    "cdn-cgi/challenge",
    "attention required",
    "checking your browser",
    "cf-browser-verification",
]


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def check_nameservers(host: str) -> dict[str, Any]:
    out: dict[str, Any] = {"nameservers": [], "cloudflare_ns": False, "error": ""}
    if not host:
        out["error"] = "no host"
        return out
    try:
        answers = dns.resolver.resolve(host, "NS")
        ns = sorted({str(r.target).rstrip(".").lower() for r in answers})
        out["nameservers"] = ns
        out["cloudflare_ns"] = any("cloudflare" in n for n in ns)
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def analyze_fetch(
    url: str,
    *,
    body: str = "",
    headers: dict[str, str] | None = None,
    cookies: set[str] | None = None,
    http_status: int | None = None,
    final_url: str | None = None,
    error: str = "",
    via: str = "",
) -> dict[str, Any]:
    host = _host(url)
    ns = check_nameservers(host)
    proof: list[str] = []
    if via:
        proof.append(f"fetched_via={via}")

    headers = {k.lower(): v for k, v in (headers or {}).items()}
    cookies = cookies or set()

    header_hits = sorted(k for k in CF_HEADER_KEYS if k in headers)
    if header_hits:
        proof.append("headers: " + ", ".join(f"{k}={headers.get(k, '')[:40]}" for k in header_hits))
    if headers.get("server", "").lower() == "cloudflare":
        proof.append("server=cloudflare")
        header_hits.append("server")

    cookie_hits = sorted(CF_COOKIE_KEYS & {c.lower() for c in cookies})
    if cookie_hits:
        proof.append("cookies: " + ", ".join(cookie_hits))

    challenge = False
    body_l = (body or "")[:12000].lower()
    title_m = re.search(r"<title[^>]*>(.*?)</title>", body_l, re.I | re.S)
    title = re.sub(r"\s+", " ", title_m.group(1)).strip() if title_m else ""
    if body_l and (
        any(m in body_l for m in CHALLENGE_MARKERS)
        or any(m in title.lower() for m in ("just a moment", "attention required", "cloudflare"))
    ):
        if "cloudflare" in body_l or "cf-" in body_l or "cdn-cgi" in body_l or header_hits or cookie_hits:
            challenge = True
            proof.append(f"challenge_page title={title[:80] or 'n/a'}")

    if ns.get("cloudflare_ns"):
        proof.append("nameservers: " + ", ".join(ns.get("nameservers") or [])[:200])

    status = "unverified"
    got_body = bool(body_l.strip())
    if error and not got_body and not ns.get("nameservers") and not ns.get("cloudflare_ns"):
        status = "unverified"
        proof.append(f"fetch_error: {error}")
    elif header_hits or cookie_hits or challenge or ns.get("cloudflare_ns"):
        status = "protected"
    elif got_body and not error:
        status = "not_protected"
        proof.append("no Cloudflare challenge/NS found on Obscura live page")
    elif got_body and error:
        # Soft TLS/etc note but we still got HTML
        status = "not_protected" if not (header_hits or cookie_hits or challenge or ns.get("cloudflare_ns")) else "protected"
        proof.append(f"note: {error}")
        if status == "not_protected":
            proof.append("no Cloudflare challenge/NS found on Obscura live page")
    else:
        status = "unverified"
        if error:
            proof.append(f"fetch_error: {error}")
        if ns.get("error"):
            proof.append(f"ns_error: {ns['error']}")

    return {
        "cloudflare_status": status,
        "proof": proof,
        "nameservers": ns.get("nameservers") or [],
        "http_status": http_status,
        "final_url": final_url or url,
        "error": error,
    }


def analyze_response(url: str, response: Any, error: str = "") -> dict[str, Any]:
    """Backward-compatible wrapper for httpx-like response objects."""
    headers = {}
    cookies: set[str] = set()
    body = ""
    status = None
    final = url
    if response is not None:
        try:
            headers = {k.lower(): v for k, v in response.headers.items()}
        except Exception:  # noqa: BLE001
            headers = {}
        try:
            cookies = {c.name.lower() for c in response.cookies.jar}
        except Exception:  # noqa: BLE001
            cookies = set()
        try:
            body = response.text or ""
        except Exception:  # noqa: BLE001
            body = ""
        status = getattr(response, "status_code", None)
        try:
            final = str(response.url)
        except Exception:  # noqa: BLE001
            final = url
    return analyze_fetch(
        url,
        body=body,
        headers=headers,
        cookies=cookies,
        http_status=status,
        final_url=final,
        error=error,
    )


def fetch_and_check(url: str, timeout: float = 25.0) -> tuple[dict[str, Any], Any, str]:
    """
    Return (cf_result, response_or_none, body_text).

    Agent 1 default: Obscura only (CLI or CDP). No Chrome / Selenium.
    """
    if using_obscura_for_agent1():
        page = fetch_page(url, timeout=timeout)
        cf = analyze_fetch(
            url,
            body=page.html,
            http_status=page.status,
            final_url=page.final_url or url,
            error=page.error,
            via=page.via or "obscura",
        )
        # Minimal object so callers can read .url / .status_code
        response = None
        if page.html:
            response = SimpleNamespace(
                status_code=page.status or 200,
                url=page.final_url or url,
                text=page.html,
                headers={},
                cookies=SimpleNamespace(jar=[]),
            )
        return cf, response, page.html or ""

    # Explicit override only if AGENT1_BROWSER=httpx (not recommended)
    import httpx

    error = ""
    response = None
    try:
        with httpx.Client(
            follow_redirects=True,
            timeout=timeout,
            headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"},
            verify=True,
        ) as client:
            response = client.get(url)
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
        response = None
    cf = analyze_response(url, response, error=error)
    cf["proof"] = [f"fetched_via=httpx"] + list(cf.get("proof") or [])
    body = response.text if response is not None else ""
    return cf, response, body
