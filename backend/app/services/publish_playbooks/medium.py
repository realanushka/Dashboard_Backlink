"""Medium.com blog playbook — Selenium + Remote Screen (your Medium account).

Medium has no free public publish API for Agent 2. Flow:
  open /new-story → login if needed (human) → fill title/body with Backlink →
  Publish (human if needed) → capture published URL → verify.
"""
from __future__ import annotations

import logging
import time
from typing import Any
from urllib.parse import urlparse

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from app.services.blog_content import build_blog_draft
from app.services.publish_playbooks.base import Playbook, PublishResult, register
from app.services.publish_playbooks.html_to_nodes import html_to_plain_markdown

log = logging.getLogger("playbook.medium")

START = "https://medium.com/new-story"
SIGNIN = "https://medium.com/m/signin"


def _looks_published(url: str) -> bool:
    if not url or "medium.com" not in url.lower():
        return False
    path = (urlparse(url).path or "").lower()
    if any(x in path for x in ("/new-story", "/signin", "/m/signin", "/login", "/plans")):
        return False
    # Published stories: /p/… or /@user/slug
    if "/p/" in path:
        return True
    if path.startswith("/@") and path.count("/") >= 2:
        return True
    return False


def _body_text(driver) -> str:
    try:
        return (driver.find_element(By.TAG_NAME, "body").text or "")[:2500]
    except Exception:  # noqa: BLE001
        return ""


def _needs_login(driver) -> bool:
    url = (driver.current_url or "").lower()
    if "signin" in url or "/m/signin" in url or "login" in url:
        return True
    body = _body_text(driver).lower()
    if "sign in" in body and ("google" in body or "email" in body or "continue with" in body):
        # On new-story while logged out Medium often redirects or shows gate
        if "new-story" not in url and "medium.com" in url:
            return True
    return False


def _try_fill_editor(driver, title: str, body: str, target: str) -> bool:
    """Best-effort Medium editor fill (contenteditable). Returns True if something was typed."""
    filled = False
    wait = WebDriverWait(driver, 12)
    # Title: often first contenteditable or h1/h3 placeholder
    title_selectors = [
        '[data-testid="editorTitleParagraph"]',
        'h1[data-testid]',
        '[contenteditable="true"][data-contents="true"]',
        'h1[contenteditable="true"]',
        '[aria-label*="Title"]',
        '[data-placeholder*="Title"]',
    ]
    for css in title_selectors:
        try:
            els = driver.find_elements(By.CSS_SELECTOR, css)
            for el in els:
                if not el.is_displayed():
                    continue
                el.click()
                time.sleep(0.2)
                el.send_keys(Keys.CONTROL, "a")
                el.send_keys(title[:180])
                filled = True
                break
            if filled:
                break
        except Exception:  # noqa: BLE001
            continue

    # Body paragraph
    try:
        paras = driver.find_elements(
            By.CSS_SELECTOR,
            '[data-testid="editorParagraphText"], p[data-testid], [contenteditable="true"]',
        )
        # Prefer a paragraph that is not the title we just filled
        for el in paras:
            try:
                if not el.is_displayed():
                    continue
                tag = (el.tag_name or "").lower()
                if tag in {"h1", "h2", "h3"}:
                    continue
                el.click()
                time.sleep(0.2)
                text = body
                if target and target not in text:
                    text = f"{text}\n\n{target}\n"
                # Medium contenteditable: type in chunks
                el.send_keys(text[:3500])
                filled = True
                break
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        pass

    # Fallback: active element after clicking page center
    if not filled:
        try:
            driver.execute_script("window.scrollTo(0, 200);")
            body_el = wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
            body_el.click()
            active = driver.switch_to.active_element
            active.send_keys(title + Keys.ENTER + Keys.ENTER)
            active.send_keys((body + "\n\n" + target)[:3500])
            filled = True
        except Exception:  # noqa: BLE001
            log.info("Medium editor fill fallback failed")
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
        return PublishResult(ok=False, playbook="medium", error="Medium playbook is blog-only")
    if driver is None:
        return PublishResult(
            ok=False,
            playbook="medium",
            error="Medium needs Selenium Chrome (login + editor on Remote Screen)",
        )

    product = (profile.get("product_name") or "MarkGrid").strip()
    target = (profile.get("target_url") or "").strip()
    anchor = (profile.get("anchor") or product).strip()
    draft = draft or site.get("draft") or build_blog_draft(
        site_name="Medium",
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

    try:
        driver.get(START)
        time.sleep(2.5)
        cur = (driver.current_url or "").strip()

        if _looks_published(cur):
            return PublishResult(ok=True, live_url=cur, playbook="medium", account_status="Created")

        if _needs_login(driver) or "signin" in cur.lower():
            # Stay on sign-in / go to sign-in for clear Remote Screen
            try:
                if "signin" not in (driver.current_url or "").lower():
                    driver.get(SIGNIN)
                    time.sleep(1.5)
            except Exception:  # noqa: BLE001
                pass
            return PublishResult(
                ok=False,
                playbook="medium",
                error="Medium login required — use your Medium account on Remote Screen",
                meta={
                    "human_gate": True,
                    "gate_type": "verification",
                    "current_url": (driver.current_url or "").strip(),
                    "instruction": (
                        "Log in to YOUR Medium account (Google/email — same account you want the post under). "
                        "After login go to https://medium.com/new-story if not already there. "
                        f"Title idea: “{title}”. Put Backlink URL in the story: {target} (anchor “{anchor}”). "
                        "Click Publish → publish now. Leave the browser on the public story URL "
                        "(medium.com/@…/… or /p/…), then Done. Do NOT Done on sign-in or new-story."
                    ),
                },
            )

        # Logged in — try fill editor
        _try_fill_editor(driver, title, body, target)
        time.sleep(1.0)
        cur = (driver.current_url or "").strip()
        if _looks_published(cur):
            return PublishResult(ok=True, live_url=cur, playbook="medium", account_status="Created")

        # Publish usually needs human (Medium UI / confirm modal)
        return PublishResult(
            ok=False,
            playbook="medium",
            error="Medium story draft open — Publish on Remote Screen, then Done on public URL",
            meta={
                "human_gate": True,
                "gate_type": "verification",
                "current_url": cur,
                "instruction": (
                    "Medium editor should be open with your draft (or finish title/body). "
                    f"Ensure Backlink {target} is in the story as a real link. "
                    "Click Publish → Publish now. Leave the public story page open, then Done."
                ),
            },
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("Medium playbook failed")
        try:
            driver.get(START)
        except Exception:  # noqa: BLE001
            pass
        return PublishResult(
            ok=False,
            playbook="medium",
            error=str(exc),
            meta={
                "human_gate": True,
                "gate_type": "verification",
                "current_url": (getattr(driver, "current_url", None) or START),
                "instruction": (
                    f"Medium playbook error ({exc}). Log in with YOUR Medium account, "
                    f"write the post with Backlink {target}, Publish, leave public URL open, Done."
                ),
            },
        )


register(
    Playbook(
        id="medium",
        name="Medium",
        domains=("medium.com",),
        placement_types=("Blog Posting",),
        api_only=False,
        publish=_publish,
    )
)
