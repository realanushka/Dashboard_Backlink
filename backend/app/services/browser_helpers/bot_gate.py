"""Bot / CAPTCHA gate detection (ported from seo-agent — no captcha solvers)."""
from __future__ import annotations

import re
from typing import Literal

from selenium.webdriver.common.by import By

GateType = Literal[
    "captcha",
    "bot_check",
    "email_verification",
    "phone_verification",
    "social_login",
    "payment",
    "blocked",
    "none",
]

COOKIE_HINTS = ("accept", "agree", "got it", "allow", "ok", "consent", "i understand")
DIALOG_BUTTONS = (
    "Use Page",
    "Not now",
    "Not Now",
    "Skip",
    "Skip for now",
    "Maybe later",
    "Got it",
    "OK",
    "Okay",
    "Done",
    "Close",
    "Continue",
    "Dismiss",
    "No thanks",
)

_GATE_JS = """
return {
  turn: !!document.querySelector('input[name=cf-turnstile-response], .cf-turnstile, iframe[src*=challenges]'),
  recap: !!document.querySelector('.g-recaptcha, iframe[src*=recaptcha], .h-captcha, iframe[src*=hcaptcha]'),
  empty: (document.body ? document.body.innerText.trim().length : 0) < 20
};
"""


def detect_bot_gate(driver, *, check_empty: bool = True) -> tuple[GateType, str]:
    """
    Why automation cannot proceed, or ('none', '').
    Caller should open Remote Screen — never solve CAPTCHA automatically.
    """
    try:
        title = (driver.title or "").lower()
        if "just a moment" in title or "attention required" in title or "access denied" in title:
            return "bot_check", "bot challenge page"
        try:
            body = (driver.find_element(By.TAG_NAME, "body").text or "")[:2000].lower()
        except Exception:  # noqa: BLE001
            body = ""
        if "you have been blocked" in body or ("verify you are human" in body and "cloudflare" in body):
            return "blocked", "blocked by the site's firewall"
        if "pending verification" in body or "confirm your email" in body or "email confirmation" in body:
            return "email_verification", "site asks for email verification"
        if re.search(r"(enter (the )?code|otp|one.?time|sms code|verify (your )?phone)", body):
            return "phone_verification", "site asks for SMS / OTP"
        has = driver.execute_script(_GATE_JS) or {}
        if has.get("turn"):
            return "captcha", "Cloudflare Turnstile on the form"
        if has.get("recap"):
            return "captcha", "captcha on the form"
        if has.get("empty") and check_empty:
            return "bot_check", "page rendered empty for an automated browser"
    except Exception:  # noqa: BLE001
        return "none", ""
    return "none", ""


def gate_message(gate: GateType, site: str, detail: str = "") -> str:
    site = site or "This site"
    if gate == "captcha":
        msg = f"{site} shows a captcha — solve it on Remote Screen, then Done."
    elif gate == "bot_check":
        msg = f"{site} blocks automated browsers — clear the check on Remote Screen, then Done."
    elif gate == "email_verification":
        msg = f"{site} sent a verification link/code — confirm email, open the published page, then Done."
    elif gate == "phone_verification":
        msg = f"{site} asks for SMS/OTP — enter it on Remote Screen, then Done."
    elif gate == "social_login":
        msg = f"{site} only signs up via social login — complete it on Remote Screen, then Done."
    elif gate == "payment":
        msg = f"{site} asks for payment — Skip unless you intend to pay on Remote Screen."
    elif gate == "blocked":
        msg = f"{site} refused the request — Skip or try again later."
    else:
        msg = f"{site} needs human help on Remote Screen."
    if detail:
        msg = f"{msg} ({detail})"
    return msg


def dismiss_banners(driver) -> None:
    for hint in COOKIE_HINTS:
        try:
            for el in driver.find_elements(By.XPATH, "//button|//a"):
                txt = (el.text or "").strip().lower()
                if txt.startswith(hint) and el.is_displayed():
                    el.click()
                    return
        except Exception:  # noqa: BLE001
            continue


def dismiss_dialogs(driver, rounds: int = 3) -> list[str]:
    closed: list[str] = []
    for _ in range(rounds):
        hit = False
        for name in DIALOG_BUTTONS:
            try:
                for el in driver.find_elements(By.XPATH, "//button"):
                    if (el.text or "").strip().lower() == name.lower() and el.is_displayed():
                        el.click()
                        closed.append(name)
                        hit = True
                        break
            except Exception:  # noqa: BLE001
                continue
            if hit:
                break
        if not hit:
            try:
                x = driver.find_elements(By.CSS_SELECTOR, "div[role=dialog] [aria-label='Close']")
                for el in x:
                    if el.is_displayed():
                        el.click()
                        closed.append("Close")
                        hit = True
                        break
            except Exception:  # noqa: BLE001
                pass
        if not hit:
            break
    return closed
