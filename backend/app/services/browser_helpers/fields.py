"""Smart form field detection (ported from backlinkflow fields.ts → Selenium)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import Select

NAME_RE = re.compile(r"(name|title|product|app.?name|tool.?name|startup|business)", re.I)
URL_RE = re.compile(r"(url|website|link|homepage|site|domain)", re.I)
EMAIL_RE = re.compile(r"(email|e-?mail)", re.I)
DESC_RE = re.compile(r"(desc|description|about|summary|detail|intro|what|content|body)", re.I)
CATEGORY_RE = re.compile(r"(category|categor[ie]s|type|section|list|topic)", re.I)
PRICING_RE = re.compile(r"(pricing|price|tier|plan|free|freemium)", re.I)
EXCLUDE_RE = re.compile(
    r"(password|passwd|pwd|csrf|token|captcha|honeypot|_?wpnonce|_token|remember|zip|postal|area.?code|post.?code)",
    re.I,
)
DATE_RE = re.compile(r"(date|expire|expiry|expires|until)", re.I)

KIND_SELECTORS = (
    'input[type="text"]',
    "input:not([type])",
    'input[type="url"]',
    'input[type="email"]',
    "textarea",
    "select",
    'input[type="radio"]',
)

_COLLECT_JS = """
const selList = arguments[0];
const out = [];
for (const sel of selList) {
  document.querySelectorAll(sel).forEach((el, idx) => {
    const tag = el.tagName.toLowerCase();
    const type = el.type || (tag === 'textarea' ? 'textarea' : tag === 'select' ? 'select' : 'text');
    let label = '';
    if (el.id) {
      const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      if (l) label = (l.textContent || '').trim();
    }
    if (!label) {
      const parent = el.closest('label, .field, .form-group, .form-field, .control, .form-control');
      if (parent) label = (parent.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 120);
    }
    out.push({
      tag, type, kindSelector: sel, index: idx,
      name: el.getAttribute('name') || '',
      placeholder: el.getAttribute('placeholder') || '',
      id: el.id || '',
      label,
      value: el.getAttribute('value') || '',
      options: tag === 'select' ? Array.from(el.options).map(o => o.text.trim()) : [],
    });
  });
}
return out;
"""


@dataclass
class FieldCandidate:
    kind_selector: str
    index: int
    kind: str  # input | textarea | select | radio
    hint: str
    pick_value: str = ""


@dataclass
class DetectedFields:
    name: WebElement | None = None
    url: WebElement | None = None
    email: WebElement | None = None
    description: WebElement | None = None
    submit: WebElement | None = None
    selects: list[tuple[WebElement, str]] = field(default_factory=list)
    radios: list[tuple[WebElement, str]] = field(default_factory=list)
    candidates: list[FieldCandidate] = field(default_factory=list)

    @property
    def field_count(self) -> int:
        n = sum(1 for x in (self.name, self.url, self.email, self.description) if x is not None)
        return n + len(self.selects) + len(self.radios)


def _normalize_placeholder(p: str | None) -> str:
    if not p:
        return ""
    return re.sub(r"^(select|choose|pick|enter|your|a|an|the)\s+", "", p, flags=re.I).replace("…", "").replace("...", "").rstrip(".").strip()


def _element_for(driver, cand: FieldCandidate) -> WebElement | None:
    try:
        els = driver.find_elements(By.CSS_SELECTOR, cand.kind_selector)
        if 0 <= cand.index < len(els):
            el = els[cand.index]
            if el.is_displayed():
                return el
    except Exception:  # noqa: BLE001
        return None
    return None


def collect_candidates(driver) -> list[FieldCandidate]:
    try:
        raw = driver.execute_script(_COLLECT_JS, list(KIND_SELECTORS)) or []
    except Exception:  # noqa: BLE001
        return []

    out: list[FieldCandidate] = []
    seen: set[str] = set()
    for el in raw:
        hint_raw = f"{el.get('label', '')} {el.get('placeholder', '')} {el.get('name', '')}"
        if EXCLUDE_RE.search(hint_raw):
            continue
        hint = hint_raw.lower()
        key = f"{el['kindSelector']}:{el['index']}"
        if key in seen:
            continue
        seen.add(key)

        tag = el.get("tag") or ""
        typ = (el.get("type") or "").lower()

        if tag == "input" and typ in {"hidden", "checkbox", "submit", "button", "file", "password", "radio"}:
            if typ != "radio":
                continue
            norm_ph = _normalize_placeholder(el.get("placeholder") or el.get("label"))
            blob = f"{norm_ph} {hint} {el.get('value', '')}"
            tier_m = re.search(r"(free|basic|hobby|starter|standard|pro|premium|business|enterprise)", blob, re.I)
            if not PRICING_RE.search(hint) and not PRICING_RE.search(norm_ph) and not tier_m:
                continue
            tier = (tier_m.group(1) if tier_m else "free").lower()
            out.append(
                FieldCandidate(
                    kind_selector=el["kindSelector"],
                    index=int(el["index"]),
                    kind="radio",
                    hint=norm_ph or hint,
                    pick_value=tier,
                )
            )
            continue

        if tag == "select":
            if not CATEGORY_RE.search(hint) and not CATEGORY_RE.search(_normalize_placeholder(el.get("placeholder"))):
                continue
            opts = el.get("options") or []
            good = next(
                (o for o in opts if re.search(r"(software|saas|web|app|tool|product|ai|startup|business|other|service)", o, re.I)
                 and not re.match(r"^(select|choose|pick|--|$)", o, re.I)),
                None,
            )
            first = next((o for o in opts if not re.match(r"^(select|choose|pick|--|$)", (o or "").strip(), re.I)), None)
            out.append(
                FieldCandidate(
                    kind_selector=el["kindSelector"],
                    index=int(el["index"]),
                    kind="select",
                    hint=hint,
                    pick_value=good or first or "",
                )
            )
            continue

        norm_ph = _normalize_placeholder(el.get("placeholder"))
        text = f"{el.get('label', '')} {norm_ph} {el.get('name', '')}"
        if DATE_RE.search(text):
            continue
        kind = "textarea" if tag == "textarea" else "input"
        if kind == "textarea" or URL_RE.search(text) or typ == "url" or EMAIL_RE.search(text) or typ == "email" or NAME_RE.search(text) or DESC_RE.search(text) or kind == "input":
            out.append(
                FieldCandidate(
                    kind_selector=el["kindSelector"],
                    index=int(el["index"]),
                    kind=kind,
                    hint=text,
                )
            )
    return out


def detect_fields(driver) -> DetectedFields:
    cands = collect_candidates(driver)
    out = DetectedFields(candidates=cands)

    def take(kind: str, pattern: re.Pattern[str] | None = None) -> FieldCandidate | None:
        for c in cands:
            if c.kind != kind:
                continue
            if pattern is None or pattern.search(c.hint):
                return c
        return None

    url_c = take("input", URL_RE)
    name_c = take("input", NAME_RE) or next(
        (
            c
            for c in cands
            if c.kind == "input"
            and not URL_RE.search(c.hint)
            and not EMAIL_RE.search(c.hint)
            and not DESC_RE.search(c.hint)
        ),
        None,
    )
    email_c = take("input", EMAIL_RE)
    desc_c = take("textarea") or take("input", DESC_RE)

    if url_c:
        out.url = _element_for(driver, url_c)
    if name_c:
        out.name = _element_for(driver, name_c)
    if email_c:
        out.email = _element_for(driver, email_c)
    if desc_c:
        out.description = _element_for(driver, desc_c)

    out.submit = find_submit(driver)
    for c in cands:
        if c.kind == "select":
            el = _element_for(driver, c)
            if el:
                out.selects.append((el, c.pick_value))
        elif c.kind == "radio":
            el = _element_for(driver, c)
            if el:
                out.radios.append((el, c.pick_value))
    return out


def find_submit(driver) -> WebElement | None:
    css_list = [
        'button[type="submit"]',
        'input[type="submit"]',
        "button[id*='publish']",
        "button[name*='publish']",
        "button[id*='submit']",
        "button[name*='submit']",
    ]
    for css in css_list:
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, css):
                if el.is_displayed() and el.is_enabled():
                    return el
        except Exception:  # noqa: BLE001
            continue
    try:
        for el in driver.find_elements(By.XPATH, "//button|//input[@type='submit']|//a"):
            txt = ((el.text or "") + " " + (el.get_attribute("value") or "")).strip().lower()
            if any(w in txt for w in ("publish", "submit", "post", "create", "save", "add", "list", "launch", "next")):
                if el.is_displayed() and el.is_enabled():
                    return el
    except Exception:  # noqa: BLE001
        pass
    return None


def _usable(el: WebElement | None) -> bool:
    if el is None:
        return False
    try:
        return bool(el.is_displayed() and el.is_enabled())
    except Exception:  # noqa: BLE001
        return False


def fill_visible(
    driver,
    fields: DetectedFields,
    data: dict[str, Any],
    *,
    type_fn=None,
) -> list[str]:
    """Fill detected fields. type_fn(el, text) optional — defaults to clear+send_keys."""
    filled: list[str] = []

    def _type(el: WebElement, text: str) -> bool:
        if type_fn:
            return bool(type_fn(el, text))
        try:
            el.clear()
        except Exception:  # noqa: BLE001
            pass
        try:
            el.send_keys(text)
            return True
        except Exception:  # noqa: BLE001
            try:
                driver.execute_script(
                    "arguments[0].value = arguments[1];"
                    "arguments[0].dispatchEvent(new Event('input',{bubbles:true}));"
                    "arguments[0].dispatchEvent(new Event('change',{bubbles:true}));",
                    el,
                    text,
                )
                return True
            except Exception:  # noqa: BLE001
                return False

    if data.get("name") and _usable(fields.name):
        if _type(fields.name, str(data["name"])):
            filled.append("name")
    if data.get("url") and _usable(fields.url):
        if _type(fields.url, str(data["url"])):
            filled.append("url")
    if data.get("email") and _usable(fields.email):
        if _type(fields.email, str(data["email"])):
            filled.append("email")
    if data.get("description") and _usable(fields.description):
        if _type(fields.description, str(data["description"])):
            filled.append("description")

    category = (data.get("category") or "").strip()
    if category and fields.selects:
        want = category.lower()
        for el, pick in fields.selects:
            if not _usable(el):
                continue
            try:
                sel = Select(el)
                opts = [o.text for o in sel.options]
                exact = next((o for o in opts if o.lower().strip() == want), None)
                fuzzy = next(
                    (o for o in opts if want[:5] in o.lower() or o.lower()[:5] in want),
                    None,
                )
                chosen = exact or fuzzy or pick
                if chosen:
                    sel.select_by_visible_text(chosen)
                    filled.append("select")
                    break
            except Exception:  # noqa: BLE001
                continue

    pricing = (data.get("pricing") or "free").lower()
    if fields.radios:
        for el, pick in fields.radios:
            if not _usable(el):
                continue
            try:
                label = driver.execute_script(
                    """
                    const el = arguments[0];
                    const lab = el.closest('label');
                    if (lab) return lab.textContent || '';
                    if (el.parentElement) return el.parentElement.textContent || '';
                    return el.getAttribute('value') || '';
                    """,
                    el,
                ) or pick
                score = 2 if pricing in (label or "").lower() else (1 if re.search(r"(free|basic|hobby|starter)", label or "", re.I) else 0)
                if score >= 1:
                    try:
                        el.click()
                    except Exception:  # noqa: BLE001
                        driver.execute_script("arguments[0].click();", el)
                    filled.append("radio")
                    break
            except Exception:  # noqa: BLE001
                continue

    return filled
