# dashboard reuse copy — Copied from backlink_creation/probe/detect.py for page signals. No CAPTCHA bypass. Original unchanged.
"""Page scanning and route classification for the probe. Pure functions plus one in-page script."""
from __future__ import annotations

import re
from urllib.parse import urlparse

# Runs inside the page. Returns plain data only: clickables, inputs, iframes, title, text sample.
SCAN_JS = r"""
(frameIdx) => {
  // Walks the light DOM and every open shadow root. Marks each visible clickable with
  // data-probe-c="<frame>:<n>" so the probe can click exactly that element later.
  const all = [];
  const walk = root => {
    for (const el of root.querySelectorAll('*')) {
      all.push(el);
      if (el.shadowRoot) walk(el.shadowRoot);
    }
  };
  walk(document);
  const vis = el => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0';
  };
  const label = el => (el.innerText || el.value || el.getAttribute('aria-label') || el.getAttribute('title') || '').trim().replace(/\s+/g, ' ').slice(0, 120);
  const CLICK = 'a, button, [role=button], [role=link], [role=menuitem], input[type=submit], input[type=button], [tabindex="0"]';
  const clickables = [];
  for (const el of all) {
    if (clickables.length >= 800) break;
    if (!el.matches(CLICK) || !vis(el)) continue;
    const key = `${frameIdx}:${clickables.length}`;
    el.setAttribute('data-probe-c', key);
    clickables.push({ key, tag: el.tagName.toLowerCase(), text: label(el), href: el.href || '' });
  }
  const inputs = all.filter(el => el.matches('input, select, textarea') && vis(el)).map(el => ({
    tag: el.tagName.toLowerCase(), type: (el.type || '').toLowerCase(),
    name: el.name || '', id: el.id || '', placeholder: el.placeholder || '',
    autocomplete: el.autocomplete || '', aria: el.getAttribute('aria-label') || '',
  }));
  const iframes = all.filter(el => el.tagName === 'IFRAME').map(f => {
    const r = f.getBoundingClientRect();
    return { src: f.src || '', w: Math.round(r.width), h: Math.round(r.height), visible: vis(f) };
  });
  return {
    title: document.title || '',
    url: location.href,
    text: (document.body ? document.body.innerText : '').slice(0, 6000),
    clickables, inputs, iframes,
  };
}
"""

SIGNUP_TEXT = re.compile(
    r"^(sign ?up|signup|register|create (an |your |free )?account|join( now| free| for free)?|"
    r"get started( free| for free)?|start (for )?free|try (it )?(for )?free|start building|"
    r"create (a )?(free )?(site|website|blog)|start (your|a) (free )?(site|website|blog)|"
    r"(add|list|claim|submit) (your )?(business|company|listing|free listing)|free listing|"
    r"submit (a )?(press release|pr)|new user|create (new )?user|open (an )?account)\b",
    re.I,
)
LOGIN_TEXT = re.compile(r"^(log ?in|sign ?in|login)\b", re.I)

SSO = {
    "google": (re.compile(r"\bgoogle\b", re.I), re.compile(r"accounts\.google\.com|/auth/google|google[_-]?oauth|oauth2?/google|provider=google|/google/?(login|signin|auth)", re.I)),
    "github": (re.compile(r"\bgithub\b", re.I), re.compile(r"github\.com/login/oauth|/auth/github|provider=github", re.I)),
    "microsoft": (re.compile(r"\bmicrosoft\b", re.I), re.compile(r"login\.(microsoftonline|live)\.com|/auth/microsoft|provider=microsoft", re.I)),
    "apple": (re.compile(r"\bapple\b", re.I), re.compile(r"appleid\.apple\.com|/auth/apple|provider=apple", re.I)),
    "facebook": (re.compile(r"\bfacebook\b", re.I), re.compile(r"facebook\.com/(v[\d.]+/)?dialog/oauth|/auth/facebook|provider=facebook", re.I)),
    "linkedin": (re.compile(r"\blinkedin\b", re.I), re.compile(r"linkedin\.com/oauth|/auth/linkedin|provider=linkedin", re.I)),
}
SSO_VERB = re.compile(r"continue|sign|log|join|register|connect|with", re.I)

CAPTCHA_NET = {
    "recaptcha": re.compile(r"google\.com/recaptcha|gstatic\.com/recaptcha|recaptcha\.net", re.I),
    "hcaptcha": re.compile(r"hcaptcha\.com", re.I),
    "turnstile": re.compile(r"challenges\.cloudflare\.com", re.I),
    "arkose": re.compile(r"arkoselabs\.com|funcaptcha", re.I),
    "geetest": re.compile(r"geetest\.com", re.I),
    "datadome": re.compile(r"captcha-delivery\.com|datadome", re.I),
    "perimeterx": re.compile(r"px-cdn\.net|px-cloud\.net|perimeterx|px-captcha", re.I),
}
BOTWALL_TITLE = re.compile(
    r"just a moment|attention required|access denied|pardon our interruption|are you a robot|"
    r"security check|request blocked|forbidden|bot verification|please verify|client challenge|"
    r"temporarily unavailable", re.I)
BOTWALL_TEXT = re.compile(
    r"verify you are (a )?human|checking your browser|enable javascript and cookies to continue|"
    r"unusual traffic|press (and|&) hold|complete the security check|blocked by network security|"
    r"you('ve| have) been blocked|access to this page has been denied", re.I)

FIELD = {
    "email": re.compile(r"e-?mail", re.I),
    "password": re.compile(r"password|passwd", re.I),
    "phone": re.compile(r"phone|mobile|\btel\b|msisdn", re.I),
    "dob": re.compile(r"birth|\bdob\b|birthday|bday", re.I),
    "username": re.compile(r"user ?name|login|handle", re.I),
}
TEXT_FLAGS = {
    "asks_card": re.compile(r"credit card|card number|payment details|billing information", re.I),
    "invite_only": re.compile(r"invite code|invitation code|invite[- ]only|by invitation", re.I),
    "passkey": re.compile(r"\bpasskey", re.I),
    "magic_link": re.compile(r"magic link|we('ll| will) (e-?mail|send) you a (link|code)|sign[- ]in link", re.I),
}
GOOGLE_NATIVE_HOSTS = ("accounts.google.com",)
MICROSOFT_NATIVE_HOSTS = ("login.live.com", "login.microsoftonline.com", "signup.live.com")


def host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def same_site(a: str, b: str) -> bool:
    ha, hb = host(a), host(b)
    if not ha or not hb:
        return False
    ra, rb = ".".join(ha.split(".")[-2:]), ".".join(hb.split(".")[-2:])
    return ra == rb


def pick_entry(snap: dict, base_url: str) -> dict | None:
    """Best clickable that leads to signup (preferred) or login. None if nothing plausible."""
    best, best_score = None, 0
    for c in snap["clickables"]:
        t = c["text"].strip()
        if not t or len(t) > 40:
            continue
        score = 0
        if SIGNUP_TEXT.search(t):
            score = 3
        elif LOGIN_TEXT.search(t):
            score = 1
        if not score:
            continue
        href = c.get("href") or ""
        if href.startswith("javascript:") or href.endswith("#"):
            href = ""
        if href and not same_site(href, base_url):
            # off-site links are fine for SSO-ish auth hosts (e.g. users.wix.com) but rank lower
            score -= 0.5
        if score > best_score:
            best, best_score = {**c, "href": href, "kind": "signup" if score >= 2.5 else "login"}, score
    return best


def scan_findings(snap: dict, net_urls: list[str]) -> dict:
    """Turn a page snapshot + network request URLs into findings."""
    f: dict = {}
    # SSO: a clickable whose label names the provider and reads like an auth button, or an auth href.
    sso = set()
    for c in snap["clickables"]:
        t, href = c["text"], c.get("href") or ""
        for name, (txt_re, href_re) in SSO.items():
            if href_re.search(href):
                sso.add(name)
            elif txt_re.search(t) and len(t) <= 40 and (SSO_VERB.search(t) or t.strip().lower() == name):
                sso.add(name)
    for fr in snap["iframes"]:
        if "accounts.google.com/gsi/button" in fr["src"] and fr["visible"]:
            sso.add("google")
    f["sso"] = sorted(sso)
    f["google_one_tap_script"] = any("accounts.google.com/gsi/client" in u for u in net_urls)

    # Captcha: script/network presence vs visible challenge on load.
    present = {k for k, r in CAPTCHA_NET.items() if any(r.search(u) for u in net_urls)}
    present |= {k for k, r in CAPTCHA_NET.items() if any(r.search(fr["src"]) for fr in snap["iframes"])}
    visible = set()
    for fr in snap["iframes"]:
        src = fr["src"]
        if not fr["visible"] or fr["w"] < 50 or fr["h"] < 50:
            continue
        if re.search(r"recaptcha/(api2|enterprise)/(anchor|bframe)", src) and "size=invisible" not in src:
            visible.add("recaptcha")
        elif "hcaptcha" in src and ("checkbox" in src or "challenge" in src):
            visible.add("hcaptcha")
        elif "challenges.cloudflare.com" in src:
            visible.add("turnstile")
        elif CAPTCHA_NET["arkose"].search(src) or CAPTCHA_NET["geetest"].search(src):
            visible.add("arkose/geetest")
    f["captcha_present"] = sorted(present)
    f["captcha_evidence"] = sorted({next((u for u in net_urls + [fr["src"] for fr in snap["iframes"]] if CAPTCHA_NET[k].search(u)), "")[:140] for k in present})
    f["captcha_visible"] = sorted(visible)

    title, text = snap["title"], snap["text"]
    f["botwall"] = bool(
        BOTWALL_TITLE.search(title)
        or (len(text) < 1500 and BOTWALL_TEXT.search(text))
        or (({"datadome", "perimeterx"} & present) and not snap["inputs"])
        or ("turnstile" in present and len(text) < 600 and not snap["inputs"])
    )

    fields = set()
    for i in snap["inputs"]:
        if i["type"] in ("hidden", "submit", "button", "checkbox", "radio", "search"):
            continue
        blob = " ".join([i["type"], i["name"], i["id"], i["placeholder"], i["autocomplete"], i["aria"]])
        if i["type"] == "email":
            fields.add("email")
        if i["type"] == "password":
            fields.add("password")
        if i["type"] == "tel":
            fields.add("phone")
        for k, r in FIELD.items():
            if r.search(blob):
                fields.add(k)
    f["fields"] = sorted(fields)
    f["flags"] = sorted(k for k, r in TEXT_FLAGS.items() if r.search(text))
    return f


def route(row_api_ready: bool, platform_id: str, final_url: str, f: dict, error: str | None) -> str:
    """One route per row. Order matters: the first match wins."""
    if row_api_ready:
        return "api_ready"
    if error:
        # a domain that does not resolve is a wrong catalog entry, not a dead site
        if "ERR_NAME_NOT_RESOLVED" in error:
            return "needs_review"
        if "ERR_CERT_AUTHORITY_INVALID" in error:
            return "local_network_block"  # this office network's web filter intercepts TLS; not the site
        if "ERR_HTTP2_PROTOCOL_ERROR" in error or "ERR_HTTP_RESPONSE_CODE_FAILURE" in error:
            return "blocked_botwall"  # edge (Akamai etc.) drops the connection for automated browsers
        return "unreachable"
    if f.get("botwall"):
        return "blocked_botwall"
    h = host(final_url)
    if h in GOOGLE_NATIVE_HOSTS:
        return "google_account"
    if h in MICROSOFT_NATIVE_HOSTS:
        return "microsoft_account"
    if "google" in f["sso"]:
        return "sso_google"
    if f["captcha_visible"]:
        return "sso_other" if f["sso"] else "blocked_challenge"
    if f["sso"]:
        return "sso_other"
    if not ({"email", "password", "username", "phone"} & set(f["fields"])):
        return "needs_review"
    if f["captcha_present"]:
        return "form_invisible_check"
    return "form_clean"
