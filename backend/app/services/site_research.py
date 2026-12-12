"""Research a site: criteria, free backlink fit, login, automation terms."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.ssrf import UnsafeURLError, assert_safe_public_url
from app.services.cloudflare_check import UA, fetch_and_check

CRITERIA = (
    "Blog Posting",
    "Business Listing",
    "Website Creation",
    "Other",
)

BLOG_RE = re.compile(
    r"\b(blog|write a post|start writing|publish (an )?article|create a blog|guest post|medium|wordpress)\b",
    re.I,
)
LISTING_RE = re.compile(
    r"\b(add (your )?(business|listing|company)|list your (business|company|product)|"
    r"claim (your )?(business|listing)|submit (your )?(site|product|tool|startup)|"
    r"free listing|business directory|directories)\b",
    re.I,
)
BUILDER_RE = re.compile(
    r"\b(website builder|build (a|your) (website|site)|create (a|your) (website|site|page)|"
    r"landing page builder|free website)\b",
    re.I,
)
FREE_YES_RE = re.compile(
    r"\b(free (to )?(join|sign ?up|register|listing|plan|forever)|start for free|free forever|"
    r"no credit card|free account|publish for free|free blog)\b",
    re.I,
)
FREE_NO_RE = re.compile(
    r"\b(paid only|premium only|subscription required|pricing starts|from \$\d|"
    r"credit card required|no free plan|enterprise only)\b",
    re.I,
)
LOGIN_RE = re.compile(r"\b(log ?in|sign ?in|sign ?up|register|create (an )?account)\b", re.I)
AUTO_NO_RE = re.compile(
    r"\b(no bots|automated (access|sign ?ups?|registrations?) (are )?(not |prohibited|forbidden)|"
    r"scraping (is )?(not )?allowed|bot(s)? (are )?(not )?allowed|"
    r"you may not use (any )?(automated|bots)|prohibited.*automat)\b",
    re.I,
)
AUTO_YES_RE = re.compile(
    r"\b(api (access|key|token)|developers? welcome|automation (is )?allowed|"
    r"official api|programmatic access)\b",
    re.I,
)


def _title_and_text(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html or "", "lxml")
    title = (soup.title.string or "").strip() if soup.title else ""
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(" ", strip=True)
    return title[:200], text[:20000]


def classify_criteria(title: str, text: str, url: str, seed: str = "") -> str:
    blob = f"{seed} {title} {text} {url}"
    hits = []
    if BLOG_RE.search(blob):
        hits.append("Blog Posting")
    if LISTING_RE.search(blob):
        hits.append("Business Listing")
    if BUILDER_RE.search(blob):
        hits.append("Website Creation")
    if not hits:
        return "Other"
    # Prefer primary category for Agent 2 routing later
    if "Blog Posting" in hits and "Business Listing" in hits:
        return "Blog Posting, Business Listing"
    return hits[0] if len(hits) == 1 else ", ".join(hits)


def free_backlink_status(text: str, title: str) -> str:
    blob = f"{title}\n{text}"
    yes = bool(FREE_YES_RE.search(blob))
    no = bool(FREE_NO_RE.search(blob))
    # Free alone is not enough — need publish/list signal
    publishish = bool(BLOG_RE.search(blob) or LISTING_RE.search(blob) or BUILDER_RE.search(blob))
    if no and not yes:
        return "No"
    if yes and publishish:
        return "Yes"
    if publishish and not no:
        return "Unclear"
    return "Unclear"


def login_required(text: str) -> str:
    return "Yes" if LOGIN_RE.search(text) else "Unclear"


def automation_allowed(text: str, terms_text: str = "") -> str:
    blob = f"{text}\n{terms_text}"
    if AUTO_NO_RE.search(blob):
        return "No"
    if AUTO_YES_RE.search(blob):
        return "Yes"
    return "Not stated"


def _find_terms_url(html: str, base_url: str) -> str | None:
    soup = BeautifulSoup(html or "", "lxml")
    for a in soup.find_all("a", href=True):
        label = (a.get_text(" ", strip=True) or "").lower()
        href = a["href"]
        if any(k in label for k in ("terms", "conditions", "acceptable use", "aup")) or any(
            k in href.lower() for k in ("/terms", "tos", "acceptable-use", "aup")
        ):
            return urljoin(base_url, href)
    return None


def _fetch_text(url: str, timeout: float = 15.0) -> str:
    """Terms/pages for Agent 1 — Obscura first (same browser policy as homepage fetch)."""
    try:
        from app.services.obscura_client import fetch_page, using_obscura_for_agent1

        if using_obscura_for_agent1():
            page = fetch_page(url, timeout=timeout)
            return (page.html or "")[:30000]
    except Exception:  # noqa: BLE001
        pass
    try:
        with httpx.Client(follow_redirects=True, timeout=timeout, headers={"User-Agent": UA}) as client:
            r = client.get(url)
            if r.status_code >= 400:
                return ""
            return r.text[:30000]
    except Exception:  # noqa: BLE001
        return ""


def research_site(site_name: str, url: str, notes: str = "") -> dict[str, Any]:
    """Full Agent 1 research for one URL. Never raises — errors go into the row."""
    row: dict[str, Any] = {
        "site_name": site_name,
        "url": url,
        "criteria": "Other",
        "free_backlink": "Unclear",
        "login_required": "Unclear",
        "automation_allowed": "Not stated",
        "proof_url": url,
        "notes": notes or "",
        "cloudflare_status": "unverified",
        "cloudflare_proof": [],
        "http_status": None,
        "error": "",
        "title": "",
    }
    try:
        try:
            url = assert_safe_public_url(url)
            row["url"] = url
        except UnsafeURLError as exc:
            row["error"] = str(exc)
            row["notes"] = (row["notes"] + f" | blocked unsafe URL: {exc}").strip(" |")
            row["cloudflare_status"] = "unverified"
            row["cloudflare_proof"] = [f"ssrf_block: {exc}"]
            return row

        cf, response, body = fetch_and_check(url)
        row["cloudflare_status"] = cf["cloudflare_status"]
        row["cloudflare_proof"] = cf["proof"]
        row["http_status"] = cf.get("http_status")
        if cf.get("final_url"):
            row["proof_url"] = cf["final_url"]
        if cf.get("error") and not body:
            row["error"] = cf["error"]
            row["notes"] = (row["notes"] + " | " + cf["error"]).strip(" |")
            return row

        via = ""
        for p in cf.get("proof") or []:
            if str(p).startswith("fetched_via="):
                via = str(p).split("=", 1)[-1]
                break
        if via:
            row["notes"] = (row["notes"] + f" | browser={via}").strip(" |")

        title, text = _title_and_text(body)
        row["title"] = title
        row["criteria"] = classify_criteria(title, text, url, seed=notes)
        row["free_backlink"] = free_backlink_status(text, title)
        row["login_required"] = login_required(text)

        base = str(response.url) if response is not None else url
        terms_url = _find_terms_url(body, base)
        terms_text = _fetch_text(terms_url) if terms_url else ""
        if terms_url:
            row["notes"] = (row["notes"] + f" | terms: {terms_url}").strip(" |")
        row["automation_allowed"] = automation_allowed(text, terms_text)

        status = getattr(response, "status_code", None) if response is not None else cf.get("http_status")
        if status and int(status) >= 400 and not body:
            row["error"] = f"HTTP {status}"
    except Exception as exc:  # noqa: BLE001
        row["error"] = f"{type(exc).__name__}: {exc}"
        row["notes"] = (row["notes"] + " | " + row["error"]).strip(" |")
        row["cloudflare_status"] = "unverified"
    return row
