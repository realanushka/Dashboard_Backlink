"""Agent 2 Backlink Creator worker."""
from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from app.db import SessionLocal
from app.models import Job, utcnow
from app.redis_client import wait_for_action
from app.services import jobs as job_service
from app.services.agent2_report import (
    agent2_report_markdown,
    append_live_links_md,
    report_progress,
)
from app.services.blog_content import build_blog_draft
from app.services.browser_helpers.bot_gate import detect_bot_gate, dismiss_banners, dismiss_dialogs, gate_message
from app.services.browser_helpers.buckets import SiteBucket, classify_site
from app.services.browser_helpers.dom_intel import find_listing_link, inspect_page
from app.services.browser_helpers.fields import detect_fields, fill_visible, find_submit
from app.services.browser_helpers.humanize import delay as human_delay, human_type, looks_like_login, proof_screenshot, scroll_through
from app.services.browser_helpers.listing_payload import template_payload
from app.services.browser_helpers.submit_verdict import preflight, verdict_after_submit
from app.services.crypto_box import decrypt_secret
from app.services.publish_playbooks import try_playbook_publish
from app.services.verify_backlink import verify_backlink
from app.config import get_settings

log = logging.getLogger("worker.backlink_creator")

PLACEMENT_LABELS = {
    "Blog Posting": "Blog article",
    "Business Listing": "Listing",
}

# Seconds between sites (simple pacing — not Facebook-style weekly caps)
SITE_PACING_SEC = float(os.environ.get("AGENT2_SITE_PACING_SEC") or "8")


def _demo_base() -> str:
    settings = get_settings()
    return (os.environ.get("DEMO_BASE_URL") or settings.public_base_url).rstrip("/")


def _public_base() -> str:
    return get_settings().public_base_url.rstrip("/")


def _rewrite_demo_url(url: str) -> str:
    """Browser inside Docker must hit the api service, not localhost."""
    public = _public_base()
    demo = _demo_base()
    if url.startswith(public):
        return demo + url[len(public) :]
    if "localhost:8000" in url:
        return url.replace("http://localhost:8000", demo).replace("https://localhost:8000", demo)
    return url


def _is_demo(url: str) -> bool:
    return "/demo/agent2/" in (url or "")


def _norm_host(url: str) -> str:
    host = (urlparse(url or "").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _url_path_key(url: str) -> str:
    try:
        p = urlparse((url or "").strip())
    except Exception:  # noqa: BLE001
        return (url or "").strip().rstrip("/").lower()
    path = (p.path or "/").rstrip("/") or "/"
    return f"{_norm_host(url)}{path}".lower()


def _live_equals_target(live_url: str, target_url: str) -> bool:
    """True when pasted Live URL is the Target URL itself (not the site's published page)."""
    if not (live_url or "").strip() or not (target_url or "").strip():
        return False
    return _url_path_key(live_url) == _url_path_key(target_url)


def _placement_label(placement_type: str) -> str:
    return PLACEMENT_LABELS.get(placement_type, placement_type or "Placement")


def _site_types(site: dict) -> list[str]:
    types = list(site.get("types") or [])
    if not types and site.get("type"):
        types = [site["type"]]
    # Preserve order: blog first, then listing
    out: list[str] = []
    for t in ("Blog Posting", "Business Listing"):
        if t in types and t not in out:
            out.append(t)
    for t in types:
        if t not in out and t != "Website Creation":
            out.append(t)
    return out


def _upsert_placement(site: dict, placement: dict[str, Any]) -> None:
    placements = list(site.get("placements") or [])
    ptype = placement.get("type") or ""
    found = False
    for i, existing in enumerate(placements):
        if existing.get("type") == ptype:
            placements[i] = {**existing, **placement}
            found = True
            break
    if not found:
        placements.append(placement)
    site["placements"] = placements
    _sync_site_summary(site)


def _sync_site_summary(site: dict) -> None:
    """Keep top-level fields for older UI tables; prefer first Created placement."""
    placements = list(site.get("placements") or [])
    if not placements:
        return
    created = [p for p in placements if p.get("backlink_status") == "Created" and (p.get("live_url") or "").strip()]
    pick = created[0] if created else placements[-1]
    site["type"] = pick.get("type") or site.get("type")
    site["live_url"] = pick.get("live_url") or ""
    site["backlink_status"] = pick.get("backlink_status") or site.get("backlink_status") or ""
    site["dofollow"] = pick.get("dofollow") or ""
    site["error"] = pick.get("error") or ""
    if any(p.get("account_status") == "Created" for p in placements):
        site["account_status"] = "Created"
    elif placements:
        site["account_status"] = placements[-1].get("account_status") or site.get("account_status") or ""


def _apply_live_result(
    site: dict,
    *,
    placement_type: str,
    live_url: str,
    target_url: str,
    account_status: str = "Created",
    site_url: str = "",
) -> None:
    """Keep Live URL only when the page is a real published post AND backlink verifies."""
    label = _placement_label(placement_type)
    live = (live_url or "").strip()
    site_home = site_url or site.get("url") or ""
    base = {
        "type": placement_type,
        "label": label,
        "account_status": account_status,
        "live_url": "",
        "dofollow": "",
        "error": "",
    }
    if not live:
        _upsert_placement(
            site,
            {
                **base,
                "account_status": "Failed",
                "backlink_status": "Failed",
                "error": f"No published {label.lower()} URL captured",
            },
        )
        return
    if _live_equals_target(live, target_url):
        _upsert_placement(
            site,
            {
                **base,
                "account_status": "Failed",
                "backlink_status": "Failed",
                "error": (
                    f"Captured URL was your Backlink URL — need the published {label.lower()} "
                    f"page on {site.get('site_name') or 'this site'}"
                ),
            },
        )
        return
    if not _looks_like_published_url(live, site_home, target_url):
        _upsert_placement(
            site,
            {
                **base,
                "account_status": "Failed",
                "backlink_status": "Failed",
                "error": (
                    f"Captured URL is not a published {label.lower()} page "
                    f"(homepage/search/login rejected): {live[:120]}"
                ),
            },
        )
        return
    proof = _verify(live, target_url)
    if proof.get("verified"):
        _upsert_placement(
            site,
            {
                **base,
                "account_status": "Created",
                "live_url": live,
                "backlink_status": "Created",
                "dofollow": proof.get("dofollow") or "",
                "error": "",
            },
        )
    else:
        # Do NOT keep junk Live URL when the post/backlink was not verified
        _upsert_placement(
            site,
            {
                **base,
                "account_status": "Failed",
                "backlink_status": "Failed",
                "error": (
                    proof.get("error")
                    or "Published page did not contain your Backlink URL — publish not confirmed"
                ),
            },
        )


def _collect_created_links(sites: list[dict], profile: dict) -> list[dict[str, Any]]:
    target = profile.get("target_url") or ""
    anchor = profile.get("anchor") or ""
    out: list[dict[str, Any]] = []
    for s in sites:
        placements = list(s.get("placements") or [])
        if not placements and s.get("backlink_status") == "Created" and (s.get("live_url") or "").strip():
            placements = [
                {
                    "type": s.get("type") or "",
                    "label": _placement_label(s.get("type") or ""),
                    "live_url": s.get("live_url"),
                    "backlink_status": "Created",
                }
            ]
        for p in placements:
            live = (p.get("live_url") or "").strip()
            if p.get("backlink_status") != "Created" or not live:
                continue
            if _live_equals_target(live, target):
                continue
            ptype = p.get("type") or s.get("type") or ""
            out.append(
                {
                    "site_name": s.get("site_name") or "",
                    "type": ptype,
                    "label": p.get("label") or _placement_label(ptype),
                    "live_url": live,
                    "target_url": target,
                    "anchor": anchor,
                }
            )
    return out


def _save_job(db, job: Job, *, message: str | None = None, status: str | None = None) -> None:
    if message is not None:
        job.message = message
    if status is not None:
        job.status = status
    job.updated_at = utcnow()
    db.commit()


def _wait_flag(db, job: Job, flag: str, *, timeout: int, step: str) -> bool:
    job.status = "waiting_for_user"
    progress = dict(job.progress or {})
    progress["step"] = step
    job.progress = progress
    db.commit()
    end = time.time() + timeout
    while time.time() < end:
        db.refresh(job)
        progress = job.progress or {}
        if progress.get(flag):
            job.status = "running"
            db.commit()
            return True
        if job.status in {"cancelled", "failed", "skipped"}:
            return False
        time.sleep(2)
    return bool((job.progress or {}).get(flag))


def _wait_remote(
    db,
    job: Job,
    driver,
    *,
    reason: str,
    instruction: str,
    panel_fields: dict,
    site_name: str | None = None,
) -> dict[str, Any]:
    action = job_service.create_action_needed(
        db,
        job,
        reason=reason,
        instruction=instruction,
        panel_fields=panel_fields,
        site_name=site_name,
    )
    settings = get_settings()
    timeout_sec = max(60, settings.remote_screen_timeout_min * 60)
    payload = wait_for_action(str(action.id), timeout_sec)
    db.refresh(action)
    db.refresh(job)
    if not payload:
        action.status = "timed_out"
        action.resolved_at = utcnow()
        db.commit()
        return {"decision": "timeout", "values": {}}
    data = json.loads(payload)
    return {"decision": data.get("decision", "done"), "values": data.get("values") or {}}


def _verify(live_url: str, target_url: str) -> dict[str, Any]:
    check_url = _rewrite_demo_url(live_url)
    # verify_backlink SSRF-blocks private hosts; for demo use allow flag + internal URL fetch via httpx bypass
    if _is_demo(live_url):
        import httpx
        from bs4 import BeautifulSoup
        from urllib.parse import urlparse as up

        out = {
            "verified": False,
            "live_url": live_url,
            "target_url": target_url,
            "dofollow": "",
            "anchor_text": "",
            "error": "",
        }
        try:
            with httpx.Client(follow_redirects=True, timeout=20.0) as client:
                r = client.get(check_url)
            if r.status_code >= 400:
                out["error"] = f"HTTP {r.status_code}"
                return out
            soup = BeautifulSoup(r.text or "", "lxml")
            target = target_url.rstrip("/")
            for a in soup.find_all("a", href=True):
                href = (a.get("href") or "").strip().rstrip("/")
                if href == target or href.endswith(up(target).path or ""):
                    rel = a.get("rel") or []
                    if isinstance(rel, str):
                        rel = rel.split()
                    out["verified"] = True
                    out["dofollow"] = "Nofollow" if "nofollow" in {x.lower() for x in rel} else "Dofollow"
                    out["anchor_text"] = a.get_text(" ", strip=True)[:200]
                    return out
            out["error"] = "Target URL not found as a link on the live page"
        except Exception as exc:  # noqa: BLE001
            out["error"] = f"{type(exc).__name__}: {exc}"
        return out
    return verify_backlink(live_url, target_url)


def _run_demo_blog(
    db, job: Job, driver, site: dict, creds: dict, profile: dict, draft: dict, sites: list[dict]
) -> None:
    url = _rewrite_demo_url(site["url"])
    site["account_status"] = "In progress"
    _upsert_placement(
        site,
        {
            "type": "Blog Posting",
            "label": "Blog article",
            "account_status": "In progress",
            "backlink_status": "In progress",
            "live_url": "",
            "error": "",
        },
    )
    _persist_sites(db, job, sites)
    driver.get(url)
    WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.ID, "email")))
    driver.find_element(By.ID, "email").send_keys(creds["email"])
    driver.find_element(By.ID, "password").send_keys(creds["password"])

    remote = _wait_remote(
        db,
        job,
        driver,
        reason="otp",
        site_name=str(site.get("site_name") or "Local Demo Blog"),
        instruction=(
            f"LOCAL DEMO only (not a real site): signup is open for {site['site_name']}. "
            f"Enter OTP {get_settings().demo_otp_code} in the panel (or on screen), then Done. "
            f"For genuine Live links, leave demo unchecked and use real sites + CAPTCHA on Remote Screen."
        ),
        panel_fields={"otp": {"label": "Demo OTP", "type": "text", "required": True}},
    )
    if remote["decision"] != "done":
        _upsert_placement(
            site,
            {
                "type": "Blog Posting",
                "label": "Blog article",
                "account_status": "Skipped" if remote["decision"] == "skip" else "Failed",
                "backlink_status": "Skipped" if remote["decision"] == "skip" else "Failed",
                "live_url": "",
                "error": f"Signup interrupted: {remote['decision']}",
            },
        )
        return

    otp = str(remote["values"].get("otp") or get_settings().demo_otp_code).strip()
    driver.find_element(By.ID, "otp").clear()
    driver.find_element(By.ID, "otp").send_keys(otp)
    driver.find_element(By.ID, "signup-btn").click()
    WebDriverWait(driver, 15).until(EC.presence_of_element_located((By.ID, "title")))
    site["account_status"] = "Created"

    driver.find_element(By.ID, "title").send_keys(draft["title"])
    driver.find_element(By.ID, "body").send_keys(draft["body_html"])
    _upsert_placement(
        site,
        {
            "type": "Blog Posting",
            "label": "Blog article",
            "account_status": "Created",
            "backlink_status": "Publishing",
            "live_url": "",
            "error": "",
        },
    )
    _persist_sites(db, job, sites)
    driver.find_element(By.ID, "publish-btn").click()
    WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.ID, "live-link")))
    live = driver.find_element(By.ID, "live-link").get_attribute("href")
    if live and "/demo/agent2/live/" in live:
        path = urlparse(live).path
        live = _public_base() + path
    _apply_live_result(
        site,
        placement_type="Blog Posting",
        live_url=live or "",
        target_url=profile["target_url"],
        account_status="Created",
        site_url=site.get("url") or "",
    )
    _persist_sites(db, job, sites)


def _run_demo_listing(
    db, job: Job, driver, site: dict, creds: dict, profile: dict, business: dict, sites: list[dict]
) -> None:
    url = _rewrite_demo_url(site["url"])
    site["account_status"] = "In progress"
    _upsert_placement(
        site,
        {
            "type": "Business Listing",
            "label": "Listing",
            "account_status": "In progress",
            "backlink_status": "In progress",
            "live_url": "",
            "error": "",
        },
    )
    _persist_sites(db, job, sites)
    driver.get(url)
    WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.ID, "email")))
    driver.find_element(By.ID, "email").send_keys(creds["email"])
    driver.find_element(By.ID, "password").send_keys(creds["password"])
    remote = _wait_remote(
        db,
        job,
        driver,
        reason="otp",
        site_name=str(site.get("site_name") or "Local Demo Listing"),
        instruction=(
            f"LOCAL DEMO only (not a real site): listing signup for {site['site_name']}. "
            f"Enter OTP {get_settings().demo_otp_code} in the panel, then Done."
        ),
        panel_fields={"otp": {"label": "Demo OTP", "type": "text", "required": True}},
    )
    if remote["decision"] != "done":
        _upsert_placement(
            site,
            {
                "type": "Business Listing",
                "label": "Listing",
                "account_status": "Skipped" if remote["decision"] == "skip" else "Failed",
                "backlink_status": "Skipped" if remote["decision"] == "skip" else "Failed",
                "live_url": "",
                "error": f"Signup interrupted: {remote['decision']}",
            },
        )
        return
    otp = str(remote["values"].get("otp") or get_settings().demo_otp_code).strip()
    driver.find_element(By.ID, "otp").clear()
    driver.find_element(By.ID, "otp").send_keys(otp)
    driver.find_element(By.ID, "signup-btn").click()
    WebDriverWait(driver, 15).until(EC.presence_of_element_located((By.ID, "business_name")))
    site["account_status"] = "Created"

    driver.find_element(By.ID, "business_name").send_keys(business.get("business_name") or profile["product_name"])
    driver.find_element(By.ID, "city").send_keys(business.get("city") or "")
    driver.find_element(By.ID, "country").send_keys(business.get("country") or "")
    driver.find_element(By.ID, "website").send_keys(profile["target_url"])
    desc = (
        f"{business.get('business_name') or profile['product_name']} — "
        f"{profile.get('keywords') or profile['anchor']}. Visit {profile['target_url']}"
    )
    driver.find_element(By.ID, "description").send_keys(desc)
    _upsert_placement(
        site,
        {
            "type": "Business Listing",
            "label": "Listing",
            "account_status": "Created",
            "backlink_status": "Publishing",
            "live_url": "",
            "error": "",
        },
    )
    _persist_sites(db, job, sites)
    driver.find_element(By.ID, "submit-btn").click()
    WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.ID, "live-link")))
    live = driver.find_element(By.ID, "live-link").get_attribute("href")
    if live and "/demo/agent2/live/" in live:
        live = _public_base() + urlparse(live).path
    _apply_live_result(
        site,
        placement_type="Business Listing",
        live_url=live or "",
        target_url=profile["target_url"],
        account_status="Created",
        site_url=site.get("url") or "",
    )
    _persist_sites(db, job, sites)


def _browser_current_url(driver) -> str:
    try:
        return (driver.current_url or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _safe_type(el, text: str) -> bool:
    try:
        el.clear()
    except Exception:  # noqa: BLE001
        pass
    try:
        el.click()
        el.send_keys(text)
        return True
    except Exception:  # noqa: BLE001
        return False


def _first_clickable(driver, css_list: list[str]):
    for css in css_list:
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, css):
                if el.is_displayed() and el.is_enabled():
                    return el
        except Exception:  # noqa: BLE001
            continue
    return None


def _try_fill_login(driver, email: str, password: str) -> bool:
    """Best-effort: fill visible email/password fields on the current page."""
    email_el = _first_clickable(
        driver,
        [
            "input[type='email']",
            "input[name*='email']",
            "input[id*='email']",
            "input[autocomplete='username']",
            "input[type='text']",
        ],
    )
    pass_el = _first_clickable(
        driver,
        [
            "input[type='password']",
            "input[name*='pass']",
            "input[id*='pass']",
        ],
    )
    ok = False
    if email_el and email:
        ok = _safe_type(email_el, email) or ok
    if pass_el and password:
        ok = _safe_type(pass_el, password) or ok
    return ok


def _try_fill_blog_fields(driver, draft: dict) -> bool:
    title = (draft.get("title") or "").strip()
    # Prefer plain text for contenteditable / textarea sites
    body_html = draft.get("body_html") or ""
    body_text = (
        body_html.replace("</p>", "\n\n")
        .replace("<p>", "")
        .replace("<br>", "\n")
        .replace("<br/>", "\n")
        .replace("<br />", "\n")
    )
    # Keep the backlink as readable text + URL for non-HTML editors
    body_text = re.sub(r"<a\s+[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", r"\2 (\1)", body_text, flags=re.I)
    body_text = re.sub(r"<[^>]+>", "", body_text).strip()

    filled = False
    title_el = _first_clickable(
        driver,
        [
            "input[name*='title']",
            "input[id*='title']",
            "input[placeholder*='title']",
            "input[placeholder*='Title']",
            "textarea[name*='title']",
        ],
    )
    if title_el and title:
        filled = _safe_type(title_el, title) or filled

    body_el = _first_clickable(
        driver,
        [
            "textarea[name*='body']",
            "textarea[name*='content']",
            "textarea[id*='body']",
            "textarea[id*='content']",
            "textarea[placeholder*='write']",
            "textarea[placeholder*='Write']",
            "textarea",
            "[contenteditable='true']",
        ],
    )
    if body_el and body_text:
        try:
            tag = (body_el.tag_name or "").lower()
            if tag == "textarea" or body_el.get_attribute("contenteditable") != "true":
                filled = _safe_type(body_el, body_text) or filled
            else:
                driver.execute_script(
                    "arguments[0].innerText = arguments[1]; arguments[0].dispatchEvent(new Event('input',{bubbles:true}));",
                    body_el,
                    body_text,
                )
                filled = True
        except Exception:  # noqa: BLE001
            filled = _safe_type(body_el, body_text) or filled
    return filled


def _try_click_publish(driver) -> bool:
    btn = _first_clickable(
        driver,
        [
            "button[type='submit']",
            "input[type='submit']",
            "button[id*='publish']",
            "button[name*='publish']",
            "a[id*='publish']",
            "button[id*='submit']",
            "button[name*='submit']",
        ],
    )
    if not btn:
        # Text match fallback
        try:
            for el in driver.find_elements(By.XPATH, "//button|//input[@type='submit']|//a"):
                txt = ((el.text or "") + " " + (el.get_attribute("value") or "")).strip().lower()
                if any(w in txt for w in ("publish", "submit", "post", "create", "save")):
                    if el.is_displayed() and el.is_enabled():
                        btn = el
                        break
        except Exception:  # noqa: BLE001
            btn = None
    if not btn:
        return False
    try:
        btn.click()
        return True
    except Exception:  # noqa: BLE001
        try:
            driver.execute_script("arguments[0].click();", btn)
            return True
        except Exception:  # noqa: BLE001
            return False


def _looks_like_published_url(url: str, site_url: str, backlink: str) -> bool:
    """True only for a plausible published post/listing page — not home/search/login/form."""
    if not url or not url.startswith("http"):
        return False
    if _live_equals_target(url, backlink):
        return False
    if _url_path_key(url) == _url_path_key(site_url):
        return False
    try:
        p = urlparse(url)
    except Exception:  # noqa: BLE001
        return False
    path = (p.path or "/").lower()
    query = (p.query or "").lower()
    # Junk / form / auth — never treat as Live
    junk_bits = (
        "/search",
        "/login",
        "/signin",
        "/signup",
        "/register",
        "/account",
        "/auth",
        "/pricing",
        "/case-studies",
        "/features",
        "/about",
        "/contact",
        "/add-business",
        "/add-listing",
        "/create-account",
        "/new-post",
        "/dashboard",
        "/my-business",
        "/settings",
        "/forgot",
        "/password",
        "/404",
    )
    if any(b in path for b in junk_bits):
        return False
    # Form endpoints (path segment exact-ish)
    segs = [s for s in path.split("/") if s]
    if segs and segs[-1] in {"add", "new", "edit", "create", "submit"}:
        return False
    if len(segs) >= 2 and segs[0] in {"new", "edit", "create", "add"}:
        return False
    if "q=" in query or "cx=" in query or "s=" == query[:2] or "search" in query:
        return False
    # Bare root or near-root is not a published post
    clean = path.rstrip("/") or "/"
    if clean == "/":
        return False
    if _norm_host(url) and _norm_host(backlink) and _norm_host(url) == _norm_host(backlink):
        return False
    return True


def _try_agent_publish(
    driver,
    *,
    site: dict,
    profile: dict,
    placement_type: str,
    email: str,
    password: str,
    business: dict | None = None,
    proof_dir: str | Path | None = None,
) -> str:
    """
    Best-effort Agent 2 automation on a real site (bucket B):
    smart field detect + template payload, then submit.
    Returns published URL guess, or "" when human help is needed.
    Never clicks a random Publish when zero fields / login wall / bot gate.
    """
    site_url = site.get("url") or ""
    backlink = profile.get("target_url") or ""
    start = _browser_current_url(driver) or site_url

    try:
        dismiss_banners(driver)
        dismiss_dialogs(driver)
        scroll_through(driver)
    except Exception:  # noqa: BLE001
        pass

    # Layer 2 — DOM page kind before any fill
    try:
        intel = inspect_page(driver)
        log.info("DOM intel on %s: %s (%s)", site_url, intel.kind, intel.detail)
        if intel.kind == "published" and _looks_like_published_url(
            _browser_current_url(driver) or "", site_url, backlink
        ):
            return _browser_current_url(driver) or ""
        if intel.kind == "search":
            log.info("Search page on %s — skip auto publish", site_url)
            if proof_dir:
                proof_screenshot(driver, site.get("site_name") or "search", proof_dir)
            return ""
        if intel.needs_human:
            log.info("DOM gate %s on %s — Remote Screen", intel.kind, site_url)
            return ""
    except Exception as exc:  # noqa: BLE001
        log.info("DOM intel skipped on %s: %s", site_url, exc)

    gate, gate_detail = detect_bot_gate(driver, check_empty=False)
    if gate != "none":
        log.info("Bot gate on %s before fill: %s (%s)", site_url, gate, gate_detail)
        return ""

    body = ""
    try:
        body = (driver.find_element(By.TAG_NAME, "body").text or "")
    except Exception:  # noqa: BLE001
        pass
    if looks_like_login(body, start):
        # Try login once; if still a wall, Remote Screen
        _try_fill_login(driver, email, password)
        human_delay(600)
        try:
            body2 = (driver.find_element(By.TAG_NAME, "body").text or "")
        except Exception:  # noqa: BLE001
            body2 = body
        if looks_like_login(body2, _browser_current_url(driver) or start):
            log.info("Login wall on %s — defer to Remote Screen", site_url)
            return ""

    fields_filled: list[str] = []
    was_on_form = True

    if placement_type == "Blog Posting":
        draft = site.get("draft") or build_blog_draft(
            site_name=site.get("site_name") or "",
            product_name=profile.get("product_name") or "",
            target_url=backlink,
            anchor=profile.get("anchor") or "",
            keywords=profile.get("keywords") or "",
        )
        if _try_fill_blog_fields(driver, draft):
            fields_filled.append("blog")
        else:
            # Fallback: smart field detect for title/body-ish forms
            detected = detect_fields(driver)
            if detected.field_count == 0:
                log.info("No fillable fields on %s — Remote Screen", site_url)
                if proof_dir:
                    proof_screenshot(driver, site.get("site_name") or "unknown", proof_dir)
                return ""
            payload = template_payload(
                site_name=site.get("site_name") or "",
                product_name=profile.get("product_name") or "",
                target_url=backlink,
                email=email,
                description=(draft.get("title") or "") + "\n\n" + backlink,
                business=business,
            )
            fields_filled = fill_visible(
                driver,
                detected,
                payload.fields,
                type_fn=lambda el, text: human_type(driver, el, text),
            )
    else:
        detected = detect_fields(driver)
        if detected.field_count == 0:
            # Legacy CSS pairs as last resort, then bail if still empty
            biz = business or {}
            pairs = [
                (["input[name*='business']", "input[id*='business']", "input[name*='company']"], biz.get("business_name") or profile.get("product_name") or ""),
                (["input[name*='phone']", "input[id*='phone']", "input[type='tel']"], biz.get("phone") or ""),
                (["input[name*='city']", "input[id*='city']"], biz.get("city") or ""),
                (["input[name*='country']", "input[id*='country']"], biz.get("country") or ""),
                (["input[name*='website']", "input[id*='website']", "input[type='url']"], backlink),
                (["textarea[name*='desc']", "textarea[id*='desc']", "textarea"], (biz.get("description") or f"{profile.get('product_name')} — {backlink}")),
            ]
            for selectors, value in pairs:
                if not value:
                    continue
                el = _first_clickable(driver, selectors)
                if el and _safe_type(el, str(value)):
                    fields_filled.append("legacy")
            if not fields_filled:
                log.info("No listing fields on %s — Remote Screen", site_url)
                if proof_dir:
                    proof_screenshot(driver, site.get("site_name") or "unknown", proof_dir)
                return ""
        else:
            payload = template_payload(
                site_name=site.get("site_name") or "",
                product_name=profile.get("product_name") or "",
                target_url=backlink,
                email=email,
                business=business,
            )
            fields_filled = fill_visible(
                driver,
                detected,
                payload.fields,
                type_fn=lambda el, text: human_type(driver, el, text),
            )
            if not fields_filled:
                log.info("Detected fields but none filled on %s — Remote Screen", site_url)
                return ""

    gate, gate_detail = detect_bot_gate(driver, check_empty=False)
    if gate != "none":
        log.info("Bot gate on %s before submit: %s", site_url, gate_detail)
        return ""

    btn = find_submit(driver)
    clicked = False
    if btn:
        try:
            btn.click()
            clicked = True
        except Exception:  # noqa: BLE001
            try:
                driver.execute_script("arguments[0].click();", btn)
                clicked = True
            except Exception:  # noqa: BLE001
                clicked = _try_click_publish(driver)
    else:
        clicked = _try_click_publish(driver)

    if clicked:
        human_delay(2000)

    live = _browser_current_url(driver)
    try:
        body_after = (driver.find_element(By.TAG_NAME, "body").text or "")[:3000]
    except Exception:  # noqa: BLE001
        body_after = ""
    was_on_form = live == start or live == site_url
    verdict = verdict_after_submit(
        body_after,
        live or "",
        was_on_form=was_on_form,
        fields_filled=len(fields_filled),
    )
    log.info("Submit verdict on %s: %s", site_url, verdict.get("note"))

    if proof_dir:
        proof_screenshot(driver, site.get("site_name") or "submit", proof_dir)

    gate, _ = detect_bot_gate(driver, check_empty=False)
    if gate != "none":
        return ""

    if _looks_like_published_url(live, start, backlink):
        return live
    if _looks_like_published_url(live, site_url, backlink):
        return live
    # Form accepted but Live URL not clear yet — Remote Screen to finish
    if verdict.get("ok"):
        return ""
    return ""


def _run_assisted(
    db,
    job: Job,
    driver,
    site: dict,
    profile: dict,
    sites: list[dict],
    *,
    placement_type: str,
    email: str = "",
    password: str = "",
    business: dict | None = None,
) -> None:
    """
    Real third-party sites:
    1) Agent 2 tries to create/login + publish and capture the browser URL itself.
    2) If CAPTCHA / unknown UI blocks it, Remote Screen opens — user helps on screen,
       then clicks Done; Agent 2 reads driver.current_url (no URL paste field).
    """
    label = _placement_label(placement_type)
    target = profile.get("target_url") or ""
    anchor = profile.get("anchor") or ""
    site_name = site.get("site_name") or site.get("url") or "this site"
    site_url = site.get("url") or ""

    site["account_status"] = "In progress"
    _upsert_placement(
        site,
        {
            "type": placement_type,
            "label": label,
            "account_status": "In progress",
            "backlink_status": "Publishing",
            "live_url": "",
            "error": "",
        },
    )
    _persist_sites(db, job, sites)
    # --- Playbook / automation recipe first (genuine site, often API — no Remote Screen) ---
    draft = site.get("draft") or None
    if placement_type == "Blog Posting" and not draft:
        draft = build_blog_draft(
            site_name=site.get("site_name") or "",
            product_name=profile.get("product_name") or "",
            target_url=target,
            anchor=anchor,
            keywords=profile.get("keywords") or "",
        )
        site["draft"] = draft

    # Bucket C → Skip without opening Chrome
    bucket = classify_site(site, placement_type=placement_type)
    site["bucket"] = bucket.value
    if bucket == SiteBucket.C:
        _upsert_placement(
            site,
            {
                "type": placement_type,
                "label": label,
                "account_status": "Skipped",
                "backlink_status": "Skipped",
                "live_url": "",
                "error": "Bucket C — hard wall / terms disallow automation until a recipe exists",
                "bucket": "C",
            },
        )
        return

    # Preflight — skip dead hosts before taking a browser slot
    pf = preflight(site_url)
    if not pf.get("ok"):
        _upsert_placement(
            site,
            {
                "type": placement_type,
                "label": label,
                "account_status": "Failed",
                "backlink_status": "Failed",
                "live_url": "",
                "error": pf.get("note") or "preflight failed",
            },
        )
        return

    human_gate_meta: dict[str, Any] = {}
    try:
        pb = try_playbook_publish(
            site=site,
            profile=profile,
            placement_type=placement_type,
            draft=draft,
            email=email,
            password=password,
            business=business,
            driver=driver,
        )
    except Exception as exc:  # noqa: BLE001
        log.info("Playbook error on %s: %s", site_url, exc)
        pb = None

    if pb and pb.ok and (pb.live_url or "").strip() and not _live_equals_target(pb.live_url, target):
        log.info("Playbook %s published %s → %s", pb.playbook, site_name, pb.live_url)
        _apply_live_result(
            site,
            placement_type=placement_type,
            live_url=pb.live_url.strip(),
            target_url=target,
            account_status=pb.account_status or "Created",
            site_url=site_url,
        )
        after = {
            p.get("type"): p
            for p in (site.get("placements") or [])
        }.get(placement_type) or {}
        if after.get("backlink_status") == "Created" and (after.get("live_url") or "").strip():
            after["error"] = ""
            after["playbook"] = pb.playbook
            _upsert_placement(site, after)
            return
        # verify failed — continue to browser/Remote Screen

    if pb and not pb.ok and isinstance(pb.meta, dict) and pb.meta.get("human_gate"):
        human_gate_meta = dict(pb.meta)
        log.info(
            "Playbook %s needs human_gate (%s) on %s",
            pb.playbook,
            human_gate_meta.get("gate_type"),
            site_name,
        )

    # Open site in Selenium for generic attempt / human help (skip navigate if playbook already did)
    if not human_gate_meta:
        # If a browser playbook already left us on a form page (e.g. /add-business),
        # do NOT navigate back to the homepage — that breaks Remote Screen.
        cur = _browser_current_url(driver) or ""
        already_on_site = bool(cur) and _norm_host(cur) == _norm_host(site_url) and (
            "/add" in (urlparse(cur).path or "").lower()
            or "register" in (urlparse(cur).path or "").lower()
            or "login" in (urlparse(cur).path or "").lower()
            or "business" in (urlparse(cur).path or "").lower()
        )
        if not already_on_site:
            try:
                driver.get(site_url)
            except Exception as exc:  # noqa: BLE001
                _upsert_placement(
                    site,
                    {
                        "type": placement_type,
                        "label": label,
                        "account_status": "Failed",
                        "backlink_status": "Failed",
                        "live_url": "",
                        "error": f"Could not open site: {exc}",
                    },
                )
                return
        else:
            log.info("Keeping playbook session on %s (skip homepage reload)", cur)

        # --- Smart form fill (bucket B) — no random Publish on empty forms ---
        auto_live = ""
        proof_dir = Path("data") / "jobs" / str(job.id) / "proofs"
        try:
            auto_live = _try_agent_publish(
                driver,
                site=site,
                profile=profile,
                placement_type=placement_type,
                email=email,
                password=password,
                business=business,
                proof_dir=proof_dir,
            )
        except Exception as exc:  # noqa: BLE001
            log.info("Auto publish attempt failed on %s: %s", site_url, exc)

        if auto_live and not _live_equals_target(auto_live, target):
            _apply_live_result(
                site,
                placement_type=placement_type,
                live_url=auto_live,
                target_url=target,
                account_status="Created",
                site_url=site_url,
            )
            after = {
                p.get("type"): p
                for p in (site.get("placements") or [])
            }.get(placement_type) or {}
            if after.get("backlink_status") == "Created" and (after.get("live_url") or "").strip():
                return

        gate, gate_detail = detect_bot_gate(driver, check_empty=False)
        if gate != "none":
            human_gate_meta = {
                "human_gate": True,
                "gate_type": gate,
                "gate_detail": gate_detail,
                "instruction": gate_message(gate, site_name, gate_detail),
            }

    # --- Human help only when needed; Done = capture current browser URL ---
    site["account_status"] = "Waiting for user"
    _upsert_placement(
        site,
        {
            "type": placement_type,
            "label": label,
            "account_status": "Waiting for user",
            "backlink_status": "Waiting for user",
            "live_url": "",
            "error": "",
        },
    )
    _persist_sites(db, job, sites)

    draft = site.get("draft") or {}
    draft_hint = ""
    if placement_type == "Blog Posting":
        draft_hint = (
            f" Title idea: “{draft.get('title') or ''}”. "
            f"Put Backlink URL in the content: {target} (anchor: “{anchor}”)."
        )

    gate_type = str(human_gate_meta.get("gate_type") or "verification")
    typed_for_msg = gate_type if gate_type in {
        "captcha", "bot_check", "email_verification", "phone_verification",
        "social_login", "payment", "blocked",
    } else "bot_check"
    gate_instruction = str(
        human_gate_meta.get("instruction")
        or gate_message(typed_for_msg, site_name)  # type: ignore[arg-type]
    )

    # Remote Screen must show the real form — never bare homepage wallpaper.
    prefer = str(human_gate_meta.get("current_url") or "").strip()
    host = _norm_host(site_url)
    if host == "brownbook.net":
        prefer = prefer if "add-business" in prefer or "/business/" in prefer else (
            "https://www.brownbook.net/add-business"
        )
    if prefer.startswith("http"):
        try:
            cur_now = _browser_current_url(driver) or ""
            if _url_path_key(cur_now) != _url_path_key(prefer) and (
                not cur_now
                or _url_path_key(cur_now) in {"/", ""}
                or "add-business" in prefer
            ):
                log.info("Remote Screen: navigating Chrome to %s", prefer)
                driver.get(prefer)
                human_delay(1200)
        except Exception as exc:  # noqa: BLE001
            log.info("Remote Screen navigate failed: %s", exc)
    # Persist what the human will see
    try:
        prog = dict(job.progress or {})
        prog["current_url"] = _browser_current_url(driver) or prefer or site_url
        job.progress = prog
        from sqlalchemy.orm.attributes import flag_modified

        flag_modified(job, "progress")
        db.commit()
    except Exception:  # noqa: BLE001
        pass

    remote = _wait_remote(
        db,
        job,
        driver,
        reason=gate_type if gate_type in {
            "captcha", "bot_check", "email_verification", "phone_verification",
            "social_login", "payment", "blocked", "verification",
        } else "verification",
        site_name=site_name,
        instruction=(
            f"{gate_instruction} "
            f"GENUINE SITE is open in Remote Screen: {site_name} "
            f"({_browser_current_url(driver) or prefer or site_url}). "
            f"This is NOT the local demo. "
            f"Solve CAPTCHA / OTP / login on THIS real site if asked. "
            f"Publish the {label.lower()} with YOUR account."
            f"{draft_hint} "
            f"When the published post page is open (your content + Backlink {target} visible), "
            f"click Done — Agent 2 saves that real-site URL after verify. "
            "Do NOT stay on homepage/search. Skip = skip this site. "
            "Tip: playbook-ready sites (Bucket A) run first — Telegraph/Rentry/Brownbook."
        ),
        panel_fields={
            "otp": {
                "label": f"OTP from {site_name} (only if that site asks)",
                "type": "text",
                "required": False,
                "placeholder": "Leave empty if none",
            }
        },
    )
    if remote["decision"] != "done":
        status = "Skipped" if remote["decision"] == "skip" else "Failed"
        _upsert_placement(
            site,
            {
                "type": placement_type,
                "label": label,
                "account_status": status,
                "backlink_status": status,
                "live_url": "",
                "error": f"User decision: {remote['decision']}",
            },
        )
        return

    # If user typed OTP in panel, try to apply it then continue
    otp = str(remote["values"].get("otp") or "").strip()
    if otp:
        otp_el = _first_clickable(
            driver,
            ["input[name*='otp']", "input[id*='otp']", "input[autocomplete='one-time-code']", "input[type='tel']"],
        )
        if otp_el:
            _safe_type(otp_el, otp)
            _try_click_publish(driver)
            time.sleep(1.5)

    live = _browser_current_url(driver)
    # Brownbook / listing: pick /business/{id}/… link if Done landed on dashboard
    if (not live or not _looks_like_published_url(live, site_url, target)) and placement_type == "Business Listing":
        found = find_listing_link(driver, host_hint=_norm_host(site_url))
        if found and _looks_like_published_url(found, site_url, target):
            live = found
            try:
                driver.get(live)
                human_delay(800)
            except Exception:  # noqa: BLE001
                pass

    if not live or _live_equals_target(live, target) or not _looks_like_published_url(live, site_url, target):
        # One more publish click after human help, then re-read URL
        _try_agent_publish(
            driver,
            site=site,
            profile=profile,
            placement_type=placement_type,
            email=email,
            password=password,
            business=business,
        )
        live = _browser_current_url(driver)
        if placement_type == "Business Listing":
            found = find_listing_link(driver, host_hint=_norm_host(site_url))
            if found and _looks_like_published_url(found, site_url, target):
                live = found

    if not live or _live_equals_target(live, target) or not _looks_like_published_url(live, site_url, target):
        _upsert_placement(
            site,
            {
                "type": placement_type,
                "label": label,
                "account_status": "Failed",
                "backlink_status": "Failed",
                "live_url": "",
                "error": (
                    f"Could not capture a published {label.lower()} page URL. "
                    f"Open the actual post/listing (content + backlink visible), "
                    f"not /add-business or home, then Done."
                ),
            },
        )
        return

    _apply_live_result(
        site,
        placement_type=placement_type,
        live_url=live,
        target_url=target,
        account_status="Created",
        site_url=site_url,
    )


def _persist_sites(db, job: Job, sites: list[dict[str, Any]]) -> None:
    """Save the in-memory sites list. Do not re-read job.result — OTP/refresh can stale it."""
    from sqlalchemy.orm.attributes import flag_modified

    result = dict(job.result or {})
    result["sites"] = sites
    job.result = result
    flag_modified(job, "result")
    db.commit()


def _run_site_placements(
    db,
    job: Job,
    driver,
    site: dict,
    *,
    email: str,
    password: str,
    profile: dict,
    business: dict,
    sites: list[dict],
) -> None:
    """For each site, run Blog article and/or Listing placements when types allow."""
    placement_types = _site_types(site)
    if not placement_types:
        site["account_status"] = "Failed"
        site["backlink_status"] = "Failed"
        site["error"] = "No blog/listing type on this site"
        return

    url = site.get("url") or ""
    for placement_type in placement_types:
        db.refresh(job)
        if job.status in {"cancelled", "skipped"}:
            break
        site["type"] = placement_type
        job.message = (
            f"{site.get('site_name')}: {_placement_label(placement_type)} "
            f"({placement_types.index(placement_type) + 1}/{len(placement_types)})"
        )
        db.commit()

        try:
            if _is_demo(url) and placement_type == "Blog Posting":
                draft = (site.get("draft") or {}) if site.get("draft") else build_blog_draft(
                    site_name=site.get("site_name") or "",
                    product_name=profile.get("product_name") or "",
                    target_url=profile.get("target_url") or "",
                    anchor=profile.get("anchor") or "",
                    keywords=profile.get("keywords") or "",
                )
                _run_demo_blog(
                    db,
                    job,
                    driver,
                    site,
                    {"email": email, "password": password},
                    profile,
                    draft,
                    sites,
                )
            elif _is_demo(url) and placement_type == "Business Listing":
                _run_demo_listing(
                    db,
                    job,
                    driver,
                    site,
                    {"email": email, "password": password},
                    profile,
                    business,
                    sites,
                )
            elif _is_demo(url):
                _run_assisted(
                    db,
                    job,
                    driver,
                    site,
                    profile,
                    sites,
                    placement_type=placement_type,
                    email=email,
                    password=password,
                    business=business,
                )
            else:
                _run_assisted(
                    db,
                    job,
                    driver,
                    site,
                    profile,
                    sites,
                    placement_type=placement_type,
                    email=email,
                    password=password,
                    business=business,
                )
        except Exception as exc:  # noqa: BLE001
            log.exception("Placement failed: %s %s", site.get("url"), placement_type)
            _upsert_placement(
                site,
                {
                    "type": placement_type,
                    "label": _placement_label(placement_type),
                    "account_status": "Failed",
                    "backlink_status": "Failed",
                    "live_url": "",
                    "error": f"{type(exc).__name__}: {exc}",
                },
            )
        _persist_sites(db, job, sites)


def run_backlink_creator(job: Job, make_driver) -> None:
    db = SessionLocal()
    driver = None
    try:
        job = db.query(Job).filter(Job.id == job.id).one()
        job.status = "running"
        job.started_at = job.started_at or utcnow()
        progress = dict(job.progress or {})
        result = dict(job.result or {})
        sites: list[dict] = list(result.get("sites") or [])
        profile = dict(result.get("profile") or {})
        business = dict(result.get("business_details") or profile.get("business") or {})

        creds_enc = progress.get("creds_enc") or ""
        creds = decrypt_secret(creds_enc)
        # Never put password into job.result
        email = creds.get("email") or profile.get("email")
        password = creds.get("password") or ""
        if not email or not password:
            job.status = "failed"
            job.error = "Missing encrypted credentials"
            job.message = "Agent 2 credentials missing"
            job.finished_at = utcnow()
            db.commit()
            return

        job.message = "Preparing Agent 2 sites"
        progress["step"] = "prepare"
        job.progress = progress
        job.result = result
        db.commit()

        # Manual sites stay as Manual
        for s in sites:
            if s.get("manual"):
                s["account_status"] = "Manual"
                s["backlink_status"] = "Skipped"
                s["error"] = s.get("error") or "Terms disallow automation"

        # Pause for business details when any site will run a Listing placement
        has_listing = any(
            (not s.get("manual")) and ("Business Listing" in _site_types(s)) for s in sites
        )
        if has_listing and not progress.get("business_confirmed"):
            details = dict(business)
            details.setdefault("website", profile.get("target_url"))
            details.setdefault(
                "description",
                details.get("description")
                or f"{profile.get('product_name')} — {profile.get('anchor')}",
            )
            details.setdefault("contact_email", profile.get("email") or "")
            if not details.get("business_name"):
                details["business_name"] = profile.get("product_name") or ""
            result["business_details"] = details
            result["business_fields_needed"] = [
                "business_name",
                "phone",
                "category",
                "website",
                "address",
                "area",
                "city",
                "state",
                "country",
                "pin",
                "description",
                "hours",
                "contact_email",
            ]
            job.result = result
            _save_job(db, job, message="Confirm business listing details")
            ok = _wait_flag(
                db,
                job,
                "business_confirmed",
                timeout=max(60, get_settings().remote_screen_timeout_min * 60),
                step="awaiting_business_confirm",
            )
            db.refresh(job)
            progress = dict(job.progress or {})
            result = dict(job.result or {})
            business = dict(result.get("business_details") or {})
            sites = list(result.get("sites") or [])
            if not ok:
                job.status = "waiting_for_user"
                job.message = "Timed out waiting for business confirmation"
                db.commit()
                return

        # Blog drafts + batch approval
        drafts = []
        for s in sites:
            if s.get("manual"):
                continue
            if "Blog Posting" not in _site_types(s):
                continue
            draft = build_blog_draft(
                site_name=s.get("site_name") or "",
                product_name=profile.get("product_name") or "",
                target_url=profile.get("target_url") or "",
                anchor=profile.get("anchor") or "",
                keywords=profile.get("keywords") or "",
            )
            s["draft"] = {**draft, "approved": False}
            s["backlink_status"] = "Waiting approval"
            drafts.append({"site_name": s.get("site_name"), "url": s.get("url"), **draft})
        if drafts:
            for s in sites:
                if s.get("draft"):
                    s["draft"]["approved"] = True
                    if s.get("backlink_status") == "Waiting approval":
                        s["backlink_status"] = "Approved"
            progress["drafts_approved"] = True
            progress["auto_approved_drafts"] = True
        result["drafts"] = drafts
        result["sites"] = sites
        job.result = result
        job.progress = progress
        db.commit()
        if drafts and not progress.get("drafts_approved"):
            _save_job(db, job, message="Approve blog drafts")
            ok = _wait_flag(
                db,
                job,
                "drafts_approved",
                timeout=max(60, get_settings().remote_screen_timeout_min * 60),
                step="awaiting_draft_approval",
            )
            db.refresh(job)
            progress = dict(job.progress or {})
            result = dict(job.result or {})
            sites = list(result.get("sites") or [])
            business = dict(result.get("business_details") or {})
            if not ok:
                job.status = "waiting_for_user"
                job.message = "Timed out waiting for draft approval"
                db.commit()
                return

        progress = dict(job.progress or {})
        progress["step"] = "execute"
        job.progress = progress
        job.status = "running"
        job.message = "Creating accounts and backlinks"
        db.commit()

        driver = make_driver()
        for index, site in enumerate(sites, start=1):
            db.refresh(job)
            if job.status in {"cancelled", "skipped"}:
                break
            if site.get("manual"):
                continue
            job.message = f"Site {index}/{len(sites)}: {site.get('site_name')}"
            progress = dict(job.progress or {})
            progress["current_url"] = site.get("url")
            progress["checked"] = index
            job.progress = progress
            db.commit()

            _run_site_placements(
                db,
                job,
                driver,
                site,
                email=email,
                password=password,
                profile=profile,
                business=business,
                sites=sites,
            )
            _persist_sites(db, job, sites)
            if index < len(sites) and SITE_PACING_SEC > 0:
                time.sleep(SITE_PACING_SEC)

        # Report
        result = dict(job.result or {})
        sites = list(result.get("sites") or [])
        out_dir = Path(__file__).resolve().parents[1] / "data" / "jobs" / str(job.id)
        out_dir.mkdir(parents=True, exist_ok=True)
        report_name = f"agent2-report-{job.id}.md"
        report_path = out_dir / report_name
        created_links = _collect_created_links(sites, profile)
        progress_summary = report_progress(
            sites, created_links, report_filename=report_name
        )
        report_path.write_text(
            agent2_report_markdown(
                sites,
                job_id=str(job.id),
                profile=profile,
                created_links=created_links,
                report_filename=report_name,
            ),
            encoding="utf-8",
        )
        live_links_path = append_live_links_md(
            created_links, job_id=str(job.id), profile=profile
        )
        result["created_links"] = created_links
        result["report_summary"] = progress_summary
        result["reports"] = {
            "report_md": str(report_path),
            "report_filename": report_name,
            "live_links_md": str(live_links_path),
        }
        result["report_ready"] = True
        if "password" in (result.get("profile") or {}):
            result["profile"] = {k: v for k, v in result["profile"].items() if k != "password"}
        job.result = result
        progress = dict(job.progress or {})
        progress["step"] = "completed"
        job.progress = progress
        job.status = "completed"
        created = len(created_links)
        job.message = f"Done. Verified backlinks: {created}"
        job.finished_at = utcnow()
        db.commit()
    except Exception as exc:  # noqa: BLE001
        log.exception("Backlink Creator failed")
        job = db.query(Job).filter(Job.id == job.id).one()
        job.status = "failed"
        job.error = str(exc)
        job.message = "Agent 2 error"
        job.finished_at = utcnow()
        db.commit()
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:  # noqa: BLE001
                pass
        db.close()
