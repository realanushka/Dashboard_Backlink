"""Agent 1 page fetch via Obscura (not Chrome / not Selenium).

Priority:
1. Host HTTP bridge → `obscura.exe fetch` (Docker-safe: host.docker.internal:9333)
2. Local `obscura.exe fetch` when running on Windows
3. Playwright CDP with **ws://** URL (Obscura rejects plain HTTP on the WS path)

Never launches Google Chrome.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.config import get_settings

log = logging.getLogger("obscura")

DEFAULT_EXE = Path(r"D:\Market\Obscura\dist\bin\obscura.exe")


@dataclass
class ObscuraPage:
    html: str = ""
    final_url: str = ""
    status: int | None = None
    title: str = ""
    error: str = ""
    via: str = ""  # fetch_bridge | fetch_cli | cdp | unavailable


def obscura_exe() -> Path | None:
    settings = get_settings()
    raw = (settings.obscura_exe or os.environ.get("OBSCURA_EXE") or "").strip()
    candidates = []
    if raw:
        candidates.append(Path(raw))
    candidates.append(DEFAULT_EXE)
    candidates.append(Path("/obscura/obscura.exe"))
    for path in candidates:
        if path.is_file():
            return path
    which = shutil.which("obscura")
    return Path(which) if which else None


def obscura_cdp_url() -> str:
    """Return a WebSocket CDP URL. Obscura docs require ws:// not http://."""
    settings = get_settings()
    raw = (settings.obscura_cdp_url or os.environ.get("OBSCURA_CDP_URL") or "ws://127.0.0.1:9222").strip()
    return _to_ws(raw)


def obscura_fetch_bridge_url() -> str:
    settings = get_settings()
    return (
        settings.obscura_fetch_url
        or os.environ.get("OBSCURA_FETCH_URL")
        or "http://host.docker.internal:9333"
    ).rstrip("/")


def using_obscura_for_agent1() -> bool:
    settings = get_settings()
    mode = (settings.agent1_browser or "obscura").strip().lower()
    return mode in {"obscura", "obs", "1", "true", "yes"}


def _to_ws(url: str) -> str:
    u = (url or "").strip().rstrip("/")
    if u.startswith("http://"):
        u = "ws://" + u[len("http://") :]
    elif u.startswith("https://"):
        u = "wss://" + u[len("https://") :]
    elif not u.startswith("ws://") and not u.startswith("wss://"):
        u = "ws://" + u
    # Prefer explicit browser endpoint when using host.docker.internal so Playwright
    # does not follow /json/version's ws://127.0.0.1/... (wrong inside Docker).
    parsed = urlparse(u)
    if parsed.hostname and parsed.hostname not in {"127.0.0.1", "localhost"}:
        if "/devtools/" not in parsed.path:
            u = f"{parsed.scheme}://{parsed.netloc}/devtools/browser"
    return u


def _title_from_html(html: str) -> str:
    if not html or "<title" not in html.lower():
        return ""
    import re

    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    if not m:
        return ""
    return re.sub(r"\s+", " ", m.group(1)).strip()[:200]


def _fetch_bridge(url: str, timeout: float) -> ObscuraPage:
    base = obscura_fetch_bridge_url()
    try:
        with httpx.Client(timeout=max(20.0, timeout + 20)) as client:
            r = client.post(
                f"{base}/fetch",
                json={"url": url, "timeout": int(timeout)},
            )
            data = r.json() if r.content else {}
    except Exception as exc:  # noqa: BLE001
        return ObscuraPage(
            error=f"fetch bridge unreachable ({base}): {type(exc).__name__}: {exc}",
            via="fetch_bridge",
            final_url=url,
        )
    if not data.get("ok"):
        return ObscuraPage(
            error=str(data.get("error") or f"bridge HTTP {r.status_code}"),
            via="fetch_bridge",
            final_url=url,
        )
    html = data.get("html") or ""
    return ObscuraPage(
        html=html,
        final_url=url,
        status=data.get("status") or (200 if html else None),
        title=_title_from_html(html),
        via="fetch_bridge",
    )


def _fetch_cli(url: str, timeout: float) -> ObscuraPage:
    exe = obscura_exe()
    if not exe:
        return ObscuraPage(error="obscura.exe not found", via="unavailable")
    if os.name != "nt" and str(exe).lower().endswith(".exe"):
        return ObscuraPage(error="obscura.exe cannot run inside Linux container", via="unavailable")

    cmd = [
        str(exe),
        "fetch",
        url,
        "--dump",
        "html",
        "--timeout",
        str(max(5, int(timeout))),
        "-q",
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(15.0, timeout + 10),
            check=False,
        )
    except Exception as exc:  # noqa: BLE001
        return ObscuraPage(error=f"obscura fetch failed: {type(exc).__name__}: {exc}", via="fetch_cli")

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "obscura fetch non-zero exit").strip()[:1500]
        return ObscuraPage(error=err, via="fetch_cli", final_url=url)

    html = proc.stdout or ""
    return ObscuraPage(
        html=html,
        final_url=url,
        status=200 if html else None,
        title=_title_from_html(html),
        via="fetch_cli",
    )


def _fetch_cdp(url: str, timeout: float) -> ObscuraPage:
    cdp = obscura_cdp_url()
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # noqa: BLE001
        return ObscuraPage(error=f"playwright missing: {exc}", via="cdp")

    try:
        with sync_playwright() as p:
            # Must be ws:// — http:// causes Obscura: No "Connection: upgrade" header
            browser = p.chromium.connect_over_cdp(cdp)
            try:
                context = browser.contexts[0] if browser.contexts else browser.new_context()
                page = context.new_page()
                resp = page.goto(url, wait_until="domcontentloaded", timeout=int(timeout * 1000))
                html = page.content() or ""
                status = resp.status if resp is not None else None
                final = page.url or url
                title = ""
                try:
                    title = page.title() or ""
                except Exception:  # noqa: BLE001
                    title = ""
                return ObscuraPage(
                    html=html,
                    final_url=final,
                    status=status,
                    title=title[:200],
                    via="cdp",
                )
            finally:
                try:
                    browser.close()
                except Exception:  # noqa: BLE001
                    pass
    except Exception as exc:  # noqa: BLE001
        return ObscuraPage(
            error=(
                f"Obscura CDP connect failed ({cdp}): {type(exc).__name__}: {exc}. "
                "Use ws:// URL and keep obscura serve running."
            ),
            via="cdp",
            final_url=url,
        )


def fetch_page(url: str, timeout: float = 25.0) -> ObscuraPage:
    """Fetch HTML through Obscura only."""
    # 1) Host bridge (works from Docker)
    bridge = _fetch_bridge(url, timeout)
    if bridge.html and not bridge.error:
        log.info("Obscura fetch_bridge ok %s", url)
        return bridge

    # 2) Local CLI (Windows host worker)
    cli = _fetch_cli(url, timeout)
    if cli.html and not cli.error:
        log.info("Obscura fetch_cli ok %s", url)
        return cli

    # 3) CDP over ws://
    cdp_page = _fetch_cdp(url, timeout)
    if cdp_page.html and not cdp_page.error:
        log.info("Obscura cdp ok %s", url)
        return cdp_page

    err_parts = [p for p in (bridge.error, cli.error, cdp_page.error) if p]
    return ObscuraPage(
        html=cdp_page.html or cli.html or bridge.html,
        final_url=cdp_page.final_url or cli.final_url or bridge.final_url or url,
        status=cdp_page.status or cli.status or bridge.status,
        title=cdp_page.title or cli.title or bridge.title,
        error=" | ".join(err_parts) or "Obscura unavailable",
        via=cdp_page.via or cli.via or bridge.via or "unavailable",
    )
