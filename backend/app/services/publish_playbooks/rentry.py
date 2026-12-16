"""Rentry.co playbook — markdown paste → genuine public URL (no account)."""
from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urljoin

import httpx

from app.services.blog_content import build_blog_draft
from app.services.publish_playbooks.base import Playbook, PublishResult, register
from app.services.publish_playbooks.html_to_nodes import html_to_plain_markdown

log = logging.getLogger("playbook.rentry")

BASE = "https://rentry.co"


def _publish(
    *,
    site: dict[str, Any],
    profile: dict[str, Any],
    placement_type: str,
    draft: dict[str, Any] | None = None,
    email: str = "",
    password: str = "",
    business: dict[str, Any] | None = None,
    driver=None,
) -> PublishResult:
    if placement_type != "Blog Posting":
        return PublishResult(ok=False, playbook="rentry", error="Rentry playbook is blog-only")

    product = (profile.get("product_name") or "MarkGrid").strip()
    target = (profile.get("target_url") or "").strip()
    anchor = (profile.get("anchor") or product).strip()

    draft = draft or site.get("draft") or build_blog_draft(
        site_name=site.get("site_name") or "Rentry",
        product_name=product,
        target_url=target,
        anchor=anchor,
        keywords=profile.get("keywords") or "",
    )
    title = (draft.get("title") or f"How {product} Helps Everyday Workflows").strip()
    body_html = draft.get("body_html") or ""
    text = html_to_plain_markdown(body_html, title=title, target_url=target, anchor=anchor)
    if target and target not in text:
        text += f"\n\n[{anchor}]({target})\n"

    try:
        with httpx.Client(timeout=45.0, follow_redirects=False) as client:
            # CSRF cookie required by rentry
            home = client.get(BASE + "/")
            home.raise_for_status()
            csrf = home.cookies.get("csrftoken") or ""
            if not csrf:
                # Some responses set cookie with different casing
                for k, v in home.cookies.items():
                    if k.lower() == "csrftoken":
                        csrf = v
                        break
            if not csrf:
                m = re.search(r'name=["\']csrfmiddlewaretoken["\']\s+value=["\']([^"\']+)', home.text or "")
                if m:
                    csrf = m.group(1)
            if not csrf:
                return PublishResult(ok=False, playbook="rentry", error="Rentry CSRF token missing")

            resp = client.post(
                BASE + "/api/new",
                data={
                    "csrfmiddlewaretoken": csrf,
                    "text": text,
                },
                headers={
                    "Referer": BASE + "/",
                    "Cookie": f"csrftoken={csrf}",
                },
            )
            # API may return JSON or redirect
            live = ""
            edit_code = ""
            try:
                data = resp.json()
                if isinstance(data, dict):
                    if data.get("url"):
                        live = data["url"]
                    elif data.get("url_full"):
                        live = data["url_full"]
                    edit_code = str(data.get("edit_code") or "")
                    if live and live.startswith("/"):
                        live = urljoin(BASE + "/", live.lstrip("/"))
            except Exception:  # noqa: BLE001
                data = None

            if not live and resp.status_code in {301, 302, 303, 307, 308}:
                loc = resp.headers.get("location") or ""
                if loc:
                    live = urljoin(BASE + "/", loc)

            if not live:
                # Fallback: parse HTML for new url hint
                m = re.search(r"https://rentry\.co/[A-Za-z0-9_-]+", resp.text or "")
                if m:
                    live = m.group(0)

            if not live:
                return PublishResult(
                    ok=False,
                    playbook="rentry",
                    error=f"Rentry publish failed (HTTP {resp.status_code})",
                )

            live = live.rstrip("/")
            log.info("Rentry published: %s", live)
            return PublishResult(
                ok=True,
                live_url=live,
                playbook="rentry",
                account_status="Created",
                meta={"edit_code": edit_code} if edit_code else {},
            )
    except Exception as exc:  # noqa: BLE001
        log.exception("Rentry publish failed")
        return PublishResult(ok=False, playbook="rentry", error=str(exc))


register(
    Playbook(
        id="rentry",
        name="Rentry",
        domains=("rentry.co", "rentry.org"),
        placement_types=("Blog Posting",),
        api_only=True,
        publish=_publish,
    )
)
