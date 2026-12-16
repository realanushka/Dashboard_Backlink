"""Hashnode.com blog playbook — Selenium + Remote Screen (account + publish).

Genuine blog platform: create/login account → write article with Backlink →
Publish → public hashnode.dev (or custom) URL → verify.
"""
from __future__ import annotations

import logging
import time
from typing import Any
from urllib.parse import urlparse

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from app.services.blog_content import build_blog_draft
from app.services.publish_playbooks.base import Playbook, PublishResult, register
from app.services.publish_playbooks.html_to_nodes import html_to_plain_markdown

log = logging.getLogger("playbook.hashnode")

START = "https://hashnode.com/draft"
SIGNUP = "https://hashnode.com/onboard"
LOGIN = "https://hashnode.com/login"


def _host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except Exception:  # noqa: BLE001
        return ""


def _looks_published(url: str) -> bool:
    host = _host(url)
    if not host:
        return False
    path = (urlparse(url).path or "").strip("/").lower()
    # Draft / auth walls
    if any(
        x in (url or "").lower()
        for x in ("/draft", "/login", "/onboard", "/signup", "/signin", "/settings")
    ):
        return False
    # Public posts: *.hashnode.dev/slug or hashnode.com/@user/slug
    if host.endswith(".hashnode.dev") and path and path not in {"", "blog"}:
        return True
    if "hashnode.com" in host and path.startswith("@") and path.count("/") >= 1:
        return True
    if host.endswith(".hashnode.com") and path:
        return True
    return False


def _needs_login(driver) -> bool:
    url = (driver.current_url or "").lower()
    if any(x in url for x in ("/login", "/onboard", "/signup", "/signin", "auth.")):
        return True
    try:
        body = (driver.find_element(By.TAG_NAME, "body").text or "").lower()[:2000]
    except Exception:  # noqa: BLE001
        body = ""
    if "log in" in body or "sign up" in body or "continue with google" in body:
        if "/draft" in url or "hashnode.com" in url:
            # Editor sometimes shows for guests briefly; treat auth CTAs as gate
            if "write" not in body and ("create account" in body or "sign up" in body):
                return True
            if "log in to continue" in body or "sign in to continue" in body:
                return True
    return False


def _try_fill_editor(driver, title: str, body: str, target: str) -> bool:
    filled = False
    # Title
    for css in (
        'textarea[placeholder*="Title"]',
        'input[placeholder*="Title"]',
        '[data-placeholder*="Title"]',
        'h1[contenteditable="true"]',
        '[contenteditable="true"][data-placeholder*="title" i]',
    ):
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, css):
                if not el.is_displayed():
                    continue
                el.click()
                time.sleep(0.15)
                try:
                    el.clear()
                except Exception:  # noqa: BLE001
                    el.send_keys(Keys.CONTROL, "a")
                el.send_keys(title[:180])
                filled = True
                break
            if filled:
                break
        except Exception:  # noqa: BLE001
            continue

    text = body
    if target and target not in text:
        text = f"{text}\n\n{target}\n"

    for css in (
        'div.ProseMirror',
        '[contenteditable="true"].ProseMirror',
        '[data-placeholder*="Start writing"]',
        '[contenteditable="true"]',
    ):
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, css):
                if not el.is_displayed():
                    continue
                tag = (el.tag_name or "").lower()
                if tag in {"h1", "h2"}:
                    continue
                el.click()
                time.sleep(0.2)
                el.send_keys(text[:3500])
                filled = True
                return filled
        except Exception:  # noqa: BLE001
            continue
    return filled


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
        return PublishResult(ok=False, playbook="hashnode", error="Hashnode playbook is blog-only")
    if driver is None:
        return PublishResult(
            ok=False,
            playbook="hashnode",
            error="Hashnode needs Selenium Chrome (signup + editor on Remote Screen)",
        )

    product = (profile.get("product_name") or "MarkGrid").strip()
    target = (profile.get("target_url") or "").strip()
    anchor = (profile.get("anchor") or product).strip()
    draft = draft or site.get("draft") or build_blog_draft(
        site_name="Hashnode",
        product_name=product,
        target_url=target,
        anchor=anchor,
        keywords=profile.get("keywords") or "",
    )
    title = (draft.get("title") or f"How {product} Helps Everyday Workflows").strip()
    body_html = draft.get("body_html") or ""
    body = html_to_plain_markdown(body_html, title="", target_url=target, anchor=anchor)
    if not body.strip():
        body = f"{product} — learn more at {target}" if target else product

    email_hint = (email or profile.get("email") or "").strip()

    try:
        driver.get(START)
        time.sleep(2.5)
        cur = (driver.current_url or "").strip()

        if _looks_published(cur):
            return PublishResult(ok=True, live_url=cur, playbook="hashnode", account_status="Created")

        if _needs_login(driver) or any(
            x in cur.lower() for x in ("/login", "/onboard", "/signup", "/signin")
        ):
            try:
                if "/login" not in cur.lower() and "/onboard" not in cur.lower():
                    driver.get(SIGNUP if not email_hint else LOGIN)
                    time.sleep(1.5)
            except Exception:  # noqa: BLE001
                pass
            return PublishResult(
                ok=False,
                playbook="hashnode",
                error="Hashnode account required — signup/login on Remote Screen",
                meta={
                    "human_gate": True,
                    "gate_type": "verification",
                    "current_url": (driver.current_url or "").strip(),
                    "instruction": (
                        "Create or log in to YOUR Hashnode account (email/Google/GitHub). "
                        "Finish onboard / create a blog if asked. Then open "
                        "https://hashnode.com/draft (or Write). "
                        f"Title idea: “{title}”. Put Backlink URL in the article: {target} "
                        f"(anchor “{anchor}”). "
                        f"Profile email hint: {email_hint or '(use any email you control)'}. "
                        "Click Publish. Leave the browser on the public post URL "
                        "(*.hashnode.dev/… or hashnode.com/@…/…), then Done. "
                        "Do NOT Done on login/onboard/draft."
                    ),
                },
            )

        _try_fill_editor(driver, title, body, target)
        time.sleep(1.0)
        cur = (driver.current_url or "").strip()
        if _looks_published(cur):
            return PublishResult(ok=True, live_url=cur, playbook="hashnode", account_status="Created")

        return PublishResult(
            ok=False,
            playbook="hashnode",
            error="Hashnode draft open — Publish on Remote Screen, then Done on public URL",
            meta={
                "human_gate": True,
                "gate_type": "verification",
                "current_url": cur,
                "instruction": (
                    "Hashnode editor should be open (or finish title/body). "
                    f"Ensure Backlink {target} is in the article as a real link. "
                    "Click Publish. Leave the public post page open (*.hashnode.dev/…), then Done."
                ),
            },
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("Hashnode playbook failed")
        try:
            driver.get(SIGNUP)
        except Exception:  # noqa: BLE001
            pass
        return PublishResult(
            ok=False,
            playbook="hashnode",
            error=str(exc),
            meta={
                "human_gate": True,
                "gate_type": "verification",
                "current_url": (getattr(driver, "current_url", None) or SIGNUP),
                "instruction": (
                    f"Hashnode playbook error ({exc}). Sign up / log in, write the post with "
                    f"Backlink {target}, Publish, leave public URL open, Done."
                ),
            },
        )


register(
    Playbook(
        id="hashnode",
        name="Hashnode",
        domains=("hashnode.com", "hashnode.dev"),
        placement_types=("Blog Posting",),
        api_only=False,
        publish=_publish,
    )
)
