"""Telegraph (telegra.ph) API playbook — genuine Live URL, no Remote Screen."""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from app.services.blog_content import build_blog_draft
from app.services.publish_playbooks.base import Playbook, PublishResult, register
from app.services.publish_playbooks.html_to_nodes import html_to_telegraph_nodes

log = logging.getLogger("playbook.telegraph")

API = "https://api.telegra.ph"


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
        return PublishResult(ok=False, playbook="telegraph", error="Telegraph playbook is blog-only")

    product = (profile.get("product_name") or "MarkGrid").strip()
    target = (profile.get("target_url") or "").strip()
    anchor = (profile.get("anchor") or product).strip()
    author = (profile.get("full_name") or product or "Author").strip()[:128]

    draft = draft or site.get("draft") or build_blog_draft(
        site_name=site.get("site_name") or "Telegraph",
        product_name=product,
        target_url=target,
        anchor=anchor,
        keywords=profile.get("keywords") or "",
    )
    title = (draft.get("title") or f"How {product} Helps Everyday Workflows").strip()[:256]
    body_html = draft.get("body_html") or ""
    # Ensure backlink appears in content nodes
    if target and target not in body_html:
        body_html += f'<p><a href="{target}">{anchor}</a></p>'

    nodes = html_to_telegraph_nodes(body_html)
    short_name = re.sub(r"[^A-Za-z0-9]+", "", product)[:32] or "MarkGrid"

    try:
        with httpx.Client(timeout=45.0) as client:
            acc = client.post(
                f"{API}/createAccount",
                data={
                    "short_name": short_name,
                    "author_name": author,
                    "author_url": target or "https://telegra.ph/",
                },
            )
            acc.raise_for_status()
            acc_j = acc.json()
            if not acc_j.get("ok"):
                return PublishResult(
                    ok=False,
                    playbook="telegraph",
                    error=f"Telegraph createAccount: {acc_j.get('error')}",
                )
            token = (acc_j.get("result") or {}).get("access_token") or ""
            if not token:
                return PublishResult(ok=False, playbook="telegraph", error="No Telegraph access_token")

            page = client.post(
                f"{API}/createPage",
                data={
                    "access_token": token,
                    "title": title,
                    "author_name": author,
                    "author_url": target or "",
                    "content": json.dumps(nodes, ensure_ascii=False),
                    "return_content": "false",
                },
            )
            page.raise_for_status()
            page_j = page.json()
            if not page_j.get("ok"):
                return PublishResult(
                    ok=False,
                    playbook="telegraph",
                    error=f"Telegraph createPage: {page_j.get('error')}",
                )
            result = page_j.get("result") or {}
            live = (result.get("url") or "").strip()
            if not live and result.get("path"):
                live = f"https://telegra.ph/{result['path']}"
            if not live:
                return PublishResult(ok=False, playbook="telegraph", error="Telegraph returned no page URL")
            log.info("Telegraph published: %s", live)
            return PublishResult(
                ok=True,
                live_url=live,
                playbook="telegraph",
                account_status="Created",
                meta={"path": result.get("path"), "title": result.get("title")},
            )
    except Exception as exc:  # noqa: BLE001
        log.exception("Telegraph publish failed")
        return PublishResult(ok=False, playbook="telegraph", error=str(exc))


register(
    Playbook(
        id="telegraph",
        name="Telegraph",
        domains=("telegra.ph",),
        placement_types=("Blog Posting",),
        api_only=True,
        publish=_publish,
    )
)
