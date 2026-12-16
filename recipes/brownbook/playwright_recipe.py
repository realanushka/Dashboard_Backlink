"""
Brownbook listing recipe — Playwright (Chromium).

Same DevTools-mapped selectors as selenium_recipe.py.
React #_R_* ids are UNSTABLE; use name= / placeholder only.

Usage:
  pip install playwright
  playwright install chromium
  python recipes/brownbook/playwright_recipe.py
"""
from __future__ import annotations

import time
from typing import Any

from playwright.sync_api import Page, sync_playwright

START_URL = "https://www.brownbook.net/add-business"

SEL = {
    "business_name": "input[name='name']",
    "category": "input[placeholder='Select category']",
    "address": "textarea[name='address']",
    "city": "input[name='city']",
    "country": "#country-select-input",
    "zip": "input[name='zip_code']",
    "phone": "input[name='phone']",
    "email": "input[name='email']",
    "website": "input[name='website']",
    "display_website": "input[name='display_website']",
    "next": "button[type='submit']",
}


def default_payload() -> dict[str, str]:
    return {
        "business_name": "MarkGrid Demo Listing",
        "category_query": "telephone",
        "address": "1 Demo Street",
        "city": "London",
        "country": "United Kingdom",
        "pin": "SW1A 1AA",
        "phone": "+442079460958",
        "email": "demo@markgrid.example",
        "target_url": "https://www.roshan.af/",
    }


def _fill_category(page: Page, query: str, pick_contains: str = "Telecom") -> None:
    page.locator(SEL["category"]).click()
    page.keyboard.type(query, delay=40)
    page.wait_for_timeout(1000)
    options = page.locator("[role='option'], .MuiAutocomplete-option")
    count = options.count()
    for i in range(count):
        txt = (options.nth(i).inner_text() or "").strip()
        if pick_contains.lower() in txt.lower() or query.lower() in txt.lower():
            options.nth(i).click()
            return
    if count:
        options.first.click()
        return
    for q in ("telephone", "wireless", "communication"):
        page.keyboard.press("Control+A")
        page.keyboard.type(q, delay=40)
        page.wait_for_timeout(900)
        options = page.locator("[role='option'], .MuiAutocomplete-option")
        if options.count():
            options.first.click()
            return
    raise RuntimeError("Brownbook category: no autocomplete options")


def _fill_country(page: Page, country: str) -> None:
    combo = page.get_by_role("combobox", name="Select country")
    if combo.count():
        combo.first.click()
    page.locator(SEL["country"]).fill(country)
    page.wait_for_timeout(700)
    opt = page.get_by_role("option", name=country)
    if opt.count():
        opt.first.click()
    else:
        page.keyboard.press("Enter")


def run_step1(
    payload: dict[str, str] | None = None,
    *,
    headless: bool = False,
    pause_for_human: bool = True,
) -> dict[str, Any]:
    """
    Replay Step 1 of 2. Returns {ok, url, needs_human, live_url?, error}.
    """
    data = {**default_payload(), **(payload or {})}
    out: dict[str, Any] = {"ok": False, "url": "", "needs_human": False, "error": ""}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        try:
            page.goto(START_URL, wait_until="domcontentloaded")
            page.wait_for_selector(SEL["business_name"], timeout=25000)

            page.fill(SEL["business_name"], data["business_name"])
            _fill_category(page, data["category_query"])
            page.fill(SEL["address"], data["address"])
            page.fill(SEL["city"], data["city"])
            _fill_country(page, data["country"])
            page.fill(SEL["zip"], data["pin"])
            page.fill(SEL["phone"], data["phone"])
            page.fill(SEL["email"], data["email"])
            page.fill(SEL["website"], data["target_url"])
            page.fill(SEL["display_website"], data["target_url"])

            page.locator(SEL["next"]).filter(has_text="Next").click()
            page.wait_for_timeout(2000)

            out["url"] = page.url
            out["needs_human"] = True
            out["ok"] = True
            if pause_for_human:
                print("HUMAN GATE: finish Sign in / Register / CAPTCHA in the opened browser.")
                print("Leave public listing page open, then press Enter here…")
                input()
                out["url"] = page.url
                out["live_url"] = page.url
            return out
        except Exception as exc:  # noqa: BLE001
            out["error"] = str(exc)
            try:
                out["url"] = page.url
            except Exception:
                pass
            return out
        finally:
            browser.close()


if __name__ == "__main__":
    print(run_step1(headless=False, pause_for_human=True))
