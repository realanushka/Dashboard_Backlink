"""
Brownbook listing recipe — Selenium (Chrome).

DevTools-mapped selectors (2026-12-14). React #_R_* ids are UNSTABLE;
use name= / placeholder only.

Usage (local Chrome):
  pip install selenium
  python recipes/brownbook/selenium_recipe.py

Usage (dashboard browser grid):
  set SELENIUM_URL=http://localhost:4444/wd/hub
  python recipes/brownbook/selenium_recipe.py
"""
from __future__ import annotations

import os
import time
from typing import Any

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

START_URL = "https://www.brownbook.net/add-business"

# Stable CSS from CDP DevTools dump — do NOT use #_R_* react ids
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
    # Step 2 — create account (after Next from step 1)
    "register_form": "#register-form",
    "account_email": "#register-form input[name='email']",
    "account_password": "#register-form input[name='password']",
    "account_password_confirm": "#register-form input[name='confirmPassword']",
    "account_name": "#register-form input[name='name']",
    "accept_terms": "input[name='isReadTermsAndConditions']",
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


def _driver() -> webdriver.Remote | webdriver.Chrome:
    url = (os.environ.get("SELENIUM_URL") or "").strip()
    opts = Options()
    opts.add_argument("--window-size=1280,900")
    opts.add_argument("--disable-dev-shm-usage")
    if url:
        return webdriver.Remote(command_executor=url, options=opts)
    return webdriver.Chrome(options=opts)


def _type(el, value: str) -> None:
    el.click()
    el.clear()
    el.send_keys(value)


def _fill_category(driver, wait: WebDriverWait, query: str, pick_contains: str = "Telecom") -> None:
    el = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, SEL["category"])))
    el.click()
    time.sleep(0.4)
    # MUI autocomplete often needs keys on the focused input
    active = driver.switch_to.active_element
    active.send_keys(query[: max(2, len(query))])
    time.sleep(1.2)
    options = driver.find_elements(By.CSS_SELECTOR, "[role='option'], li[role='option'], .MuiAutocomplete-option")
    for opt in options:
        txt = (opt.text or "").strip()
        if pick_contains.lower() in txt.lower() or query.lower() in txt.lower():
            opt.click()
            return
    if options:
        options[0].click()
        return
    # fallback queries
    for q in ("telephone", "wireless", "communication"):
        active = driver.switch_to.active_element
        active.send_keys(Keys.CONTROL, "a")
        active.send_keys(q)
        time.sleep(1.0)
        options = driver.find_elements(By.CSS_SELECTOR, "[role='option'], li[role='option'], .MuiAutocomplete-option")
        if options:
            options[0].click()
            return
    raise RuntimeError("Brownbook category: no autocomplete options")


def _fill_country(driver, wait: WebDriverWait, country: str) -> None:
    # Open combobox then type in #country-select-input
    try:
        combo = wait.until(
            EC.element_to_be_clickable((By.XPATH, "//*[@role='combobox' and contains(., 'Select country') or @aria-label='Select country']"))
        )
        combo.click()
    except Exception:
        pass
    inp = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, SEL["country"])))
    inp.click()
    inp.clear()
    inp.send_keys(country)
    time.sleep(0.8)
    opts = driver.find_elements(By.CSS_SELECTOR, "[role='option'], li")
    for opt in opts:
        if country.lower() in (opt.text or "").lower():
            opt.click()
            return
    inp.send_keys(Keys.ENTER)


def run_step1(payload: dict[str, str] | None = None, *, pause_for_human: bool = True) -> dict[str, Any]:
    """
    Replay Step 1 of 2. Returns {ok, url, needs_human, error}.
    Step 2 (register/CAPTCHA) is a human_gate — Remote Screen / manual.
    """
    data = {**default_payload(), **(payload or {})}
    driver = _driver()
    wait = WebDriverWait(driver, 25)
    out: dict[str, Any] = {"ok": False, "url": "", "needs_human": False, "error": ""}
    try:
        driver.get(START_URL)
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, SEL["business_name"])))

        _type(driver.find_element(By.CSS_SELECTOR, SEL["business_name"]), data["business_name"])
        _fill_category(driver, wait, data["category_query"])
        _type(driver.find_element(By.CSS_SELECTOR, SEL["address"]), data["address"])
        _type(driver.find_element(By.CSS_SELECTOR, SEL["city"]), data["city"])
        _fill_country(driver, wait, data["country"])
        _type(driver.find_element(By.CSS_SELECTOR, SEL["zip"]), data["pin"])
        _type(driver.find_element(By.CSS_SELECTOR, SEL["phone"]), data["phone"])
        _type(driver.find_element(By.CSS_SELECTOR, SEL["email"]), data["email"])
        _type(driver.find_element(By.CSS_SELECTOR, SEL["website"]), data["target_url"])
        _type(driver.find_element(By.CSS_SELECTOR, SEL["display_website"]), data["target_url"])

        nxt = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, SEL["next"])))
        nxt.click()
        time.sleep(2.0)

        out["url"] = driver.current_url
        out["needs_human"] = True  # step 2 register / captcha
        out["ok"] = True
        if pause_for_human:
            print("HUMAN GATE: finish Sign in / Register / CAPTCHA.")
            print("Leave public listing page open (Website shows target_url), then press Enter…")
            input()
            out["url"] = driver.current_url
            out["live_url"] = driver.current_url
        return out
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)
        out["url"] = getattr(driver, "current_url", "") or ""
        return out
    finally:
        if not pause_for_human:
            driver.quit()
        else:
            try:
                driver.quit()
            except Exception:
                pass


if __name__ == "__main__":
    result = run_step1(pause_for_human=True)
    print(result)
