"""Layer 2 — DOM-based page intelligence (same Selenium session).

Classifies the current page so Agent 2 does not guess Publish on search/home.
No LLM / API keys — heuristics only.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlparse

from selenium.webdriver.common.by import By

PageKind = Literal[
    "listing_form",
    "blog_editor",
    "login",
    "register",
    "captcha",
    "search",
    "published",
    "email_gate",
    "unknown",
]

_COLLECT_JS = """
const url = location.href || '';
const path = (location.pathname || '/').toLowerCase();
const title = (document.title || '').toLowerCase();
const body = (document.body ? document.body.innerText : '').slice(0, 4000).toLowerCase();
const inputs = Array.from(document.querySelectorAll('input, textarea, select'))
  .filter(el => {
    const st = window.getComputedStyle(el);
    return st && st.display !== 'none' && st.visibility !== 'hidden' && el.type !== 'hidden';
  })
  .map(el => ({
    name: (el.getAttribute('name') || '').toLowerCase(),
    ph: (el.getAttribute('placeholder') || '').toLowerCase(),
    type: (el.type || el.tagName || '').toLowerCase(),
    id: (el.id || '').toLowerCase(),
  }));
const hasRecaptcha = !!document.querySelector(
  '.g-recaptcha, iframe[src*="recaptcha"], .h-captcha, iframe[src*="hcaptcha"], .cf-turnstile'
);
const hasSearch = !!document.querySelector(
  'input[type="search"], input[name="q"], input[name="search"], form[role="search"]'
);
const hasEditor = !!document.querySelector(
  '[contenteditable="true"], .CodeMirror, .ProseMirror, textarea[name*="content"], textarea[name*="body"]'
);
const submitTexts = Array.from(document.querySelectorAll('button, input[type="submit"]'))
  .slice(0, 40)
  .map(el => ((el.innerText || el.value || '') + '').trim().toLowerCase());
return { url, path, title, body, inputs, hasRecaptcha, hasSearch, hasEditor, submitTexts };
"""


@dataclass
class DomIntel:
    kind: PageKind
    detail: str = ""
    path: str = ""
    input_count: int = 0
    has_url_field: bool = False
    has_email_field: bool = False

    @property
    def can_auto_fill(self) -> bool:
        return self.kind in {"listing_form", "blog_editor", "register", "login"}

    @property
    def needs_human(self) -> bool:
        return self.kind in {"captcha", "email_gate"}


def _path(url: str) -> str:
    try:
        return (urlparse(url).path or "/").lower()
    except Exception:  # noqa: BLE001
        return "/"


def inspect_page(driver) -> DomIntel:
    """Inspect current DOM; never navigates."""
    try:
        raw = driver.execute_script(_COLLECT_JS) or {}
    except Exception as exc:  # noqa: BLE001
        return DomIntel(kind="unknown", detail=f"dom inspect failed: {exc}")

    path = str(raw.get("path") or _path(str(raw.get("url") or "")))
    title = str(raw.get("title") or "")
    body = str(raw.get("body") or "")
    inputs = list(raw.get("inputs") or [])
    submit_texts = list(raw.get("submitTexts") or [])
    has_recaptcha = bool(raw.get("hasRecaptcha"))
    has_search = bool(raw.get("hasSearch"))
    has_editor = bool(raw.get("hasEditor"))

    blob = " ".join(
        f"{i.get('name','')} {i.get('ph','')} {i.get('id','')}" for i in inputs
    )
    has_url = bool(
        any(
            k in blob
            for k in ("website", "url", "homepage", "display_website", "link")
        )
    )
    has_email = bool(any("email" in (i.get("name") or "") or i.get("type") == "email" for i in inputs))
    has_password = bool(any(i.get("type") == "password" or "password" in (i.get("name") or "") for i in inputs))
    has_business = bool(
        any(k in blob for k in ("business", "company", "address", "city", "zip", "phone", "category"))
    )
    has_title_field = bool(any(k in blob for k in ("title", "subject", "headline")))

    # Published listing/post hints in URL
    if "/business/" in path and "add" not in path and "edit" not in path:
        return DomIntel(
            kind="published",
            detail="public business listing path",
            path=path,
            input_count=len(inputs),
            has_url_field=has_url,
            has_email_field=has_email,
        )
    if any(x in path for x in ("/post/", "/posts/", "/p/", "/entry/", "/blog/")) and len(path.strip("/").split("/")) >= 2:
        if "login" not in path and "new" not in path:
            return DomIntel(
                kind="published",
                detail="likely published content path",
                path=path,
                input_count=len(inputs),
                has_url_field=has_url,
                has_email_field=has_email,
            )

    if "pending verification" in body or "confirm your email" in body or "email confirmation" in body:
        return DomIntel(
            kind="email_gate",
            detail="page asks for email confirmation",
            path=path,
            input_count=len(inputs),
            has_url_field=has_url,
            has_email_field=has_email,
        )

    if has_recaptcha or "recaptcha" in body or "i'm not a robot" in body:
        return DomIntel(
            kind="captcha",
            detail="captcha / bot check visible",
            path=path,
            input_count=len(inputs),
            has_url_field=has_url,
            has_email_field=has_email,
        )

    # Search-heavy pages with few form fields
    if has_search and not has_business and not has_editor and len(inputs) <= 3:
        if "search" in path or "search" in title or any("search" in t for t in submit_texts):
            return DomIntel(
                kind="search",
                detail="search UI — do not auto-publish",
                path=path,
                input_count=len(inputs),
            )

    if has_password and has_email and not has_business and not has_editor:
        if any(t in ("sign up", "create account", "register") for t in submit_texts) or "register" in path:
            return DomIntel(
                kind="register",
                detail="account registration form",
                path=path,
                input_count=len(inputs),
                has_email_field=True,
            )
        return DomIntel(
            kind="login",
            detail="login form",
            path=path,
            input_count=len(inputs),
            has_email_field=True,
        )

    if has_business or (
        has_url and any(t in ("next", "submit", "add business", "create listing", "save") for t in submit_texts)
    ):
        return DomIntel(
            kind="listing_form",
            detail="business / listing fields detected",
            path=path,
            input_count=len(inputs),
            has_url_field=has_url,
            has_email_field=has_email,
        )

    if has_editor or (has_title_field and any(i.get("type") == "textarea" for i in inputs)):
        return DomIntel(
            kind="blog_editor",
            detail="blog / article editor signals",
            path=path,
            input_count=len(inputs),
            has_url_field=has_url,
            has_email_field=has_email,
        )

    if len(inputs) == 0:
        return DomIntel(kind="unknown", detail="no visible inputs", path=path, input_count=0)

    return DomIntel(
        kind="unknown",
        detail=f"{len(inputs)} inputs, no strong pattern",
        path=path,
        input_count=len(inputs),
        has_url_field=has_url,
        has_email_field=has_email,
    )


def find_listing_link(driver, *, host_hint: str = "") -> str:
    """Best-effort: find a public /business/… link on the current page."""
    try:
        hrefs = driver.execute_script(
            """
            const host = (arguments[0] || '').toLowerCase();
            const out = [];
            document.querySelectorAll('a[href]').forEach(a => {
              const h = a.href || '';
              if (!h) return;
              try {
                const u = new URL(h);
                if (host && !(u.hostname || '').toLowerCase().includes(host.replace(/^www\\./,''))) return;
                if (/\\/business\\/\\d+\\//i.test(u.pathname)) out.push(h);
              } catch (e) {}
            });
            return out;
            """,
            host_hint,
        ) or []
    except Exception:  # noqa: BLE001
        return ""
    for h in hrefs:
        if isinstance(h, str) and h.startswith("http"):
            return h
    return ""
