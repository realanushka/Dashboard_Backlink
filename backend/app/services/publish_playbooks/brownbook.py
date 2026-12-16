"""Brownbook.net listing playbook — recipe-driven (Selenium same session as Remote Screen)."""
from __future__ import annotations

import logging
import time
from typing import Any
from urllib.parse import urlparse

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from app.services.publish_playbooks.base import Playbook, PublishResult, register

log = logging.getLogger("playbook.brownbook")

START = "https://www.brownbook.net/add-business"

# Stable selectors from recipes/brownbook/recipe.json — never use React #_R_* ids
SEL = {
    "business_name": "input[name='name']",
    "category": "input[placeholder='Select category']",
    "category_search": "input[placeholder*='Type to search categories']",
    "address": "textarea[name='address']",
    "city": "input[name='city']",
    "country": "#country-select-input",
    "zip": "input[name='zip_code']",
    "phone": "input[name='phone']",
    "mobile": "input[name='mobile']",
    "email": "input[name='email']",
    "website": "input[name='website']",
    "display_website": "input[name='display_website']",
    "next": "button[type='submit']",
    "register_form": "#register-form",
    "account_email": "#register-form input[name='email']",
    "account_password": "#register-form input[name='password']",
    "account_password_confirm": "#register-form input[name='confirmPassword']",
    "account_name": "#register-form input[name='name']",
    "accept_terms": "input[name='isReadTermsAndConditions']",
}


def _safe_type(driver, el, text: str) -> bool:
    """Type into a field; scroll/JS fallback when Selenium says not interactable."""
    if el is None or text is None:
        return False
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
    except Exception:  # noqa: BLE001
        pass
    try:
        el.click()
    except Exception:  # noqa: BLE001
        try:
            driver.execute_script("arguments[0].click();", el)
        except Exception:  # noqa: BLE001
            pass
    try:
        el.clear()
    except Exception:  # noqa: BLE001
        try:
            el.send_keys(Keys.CONTROL, "a")
            el.send_keys(Keys.DELETE)
        except Exception:  # noqa: BLE001
            pass
    try:
        el.send_keys(text)
        return True
    except Exception:  # noqa: BLE001
        try:
            driver.execute_script(
                "arguments[0].value = arguments[1];"
                "arguments[0].dispatchEvent(new Event('input', {bubbles:true}));"
                "arguments[0].dispatchEvent(new Event('change', {bubbles:true}));",
                el,
                text,
            )
            return True
        except Exception:  # noqa: BLE001
            log.info("Brownbook field type failed")
            return False


def _first(driver, css: str):
    for el in driver.find_elements(By.CSS_SELECTOR, css):
        try:
            if el.is_displayed():
                return el
        except Exception:  # noqa: BLE001
            continue
    return None


def _fill_category(driver, wait: WebDriverWait, query: str) -> bool:
    cat = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, SEL["category"])))
    cat.click()
    time.sleep(0.5)
    search = _first(driver, SEL["category_search"])
    active = search or driver.switch_to.active_element
    # telephone/wireless worked in learn run; cellular often returns empty
    queries = []
    for q in (query, "telephone", "wireless", "telecom", "communication", "cellular"):
        if q and q not in queries:
            queries.append(q)
    for q in queries:
        try:
            active.send_keys(Keys.CONTROL, "a")
            active.send_keys(Keys.DELETE)
        except Exception:  # noqa: BLE001
            try:
                active.clear()
            except Exception:  # noqa: BLE001
                pass
        active.send_keys(q[: max(2, len(q))])
        time.sleep(1.2)
        opts = driver.find_elements(
            By.CSS_SELECTOR, "[role='option'], li[role='option'], .MuiAutocomplete-option"
        )
        for opt in opts:
            txt = (opt.text or "").lower()
            if any(
                k in txt
                for k in ("telecommunication", "wireless", "communication", "telephone", "telecom")
            ):
                opt.click()
                return True
        if opts:
            opts[0].click()
            return True
    log.info("Brownbook category: no options for %s", query)
    return False


def _click_next(driver, wait: WebDriverWait) -> bool:
    # Prefer visible button with text Next (MUI may not mark type=submit clickable)
    try:
        for btn in driver.find_elements(By.CSS_SELECTOR, "button[type='submit'], button"):
            if (btn.text or "").strip().lower() == "next" and btn.is_displayed():
                try:
                    btn.click()
                    return True
                except Exception:  # noqa: BLE001
                    driver.execute_script("arguments[0].click();", btn)
                    return True
        nxt = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, SEL["next"])))
        nxt.click()
        return True
    except Exception:  # noqa: BLE001
        return False


def _fill_country(driver, wait: WebDriverWait, country: str) -> None:
    if not country:
        return
    try:
        try:
            combo = driver.find_element(
                By.XPATH,
                "//*[@role='combobox' and (contains(., 'Select country') or @aria-label='Select country')]",
            )
            combo.click()
            time.sleep(0.3)
        except Exception:  # noqa: BLE001
            pass
        inp = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, SEL["country"])))
        inp.click()
        try:
            inp.clear()
        except Exception:  # noqa: BLE001
            pass
        inp.send_keys(country)
        time.sleep(0.8)
        for opt in driver.find_elements(By.CSS_SELECTOR, "[role='option'], li[role='option']"):
            if country.lower() in (opt.text or "").lower():
                opt.click()
                return
        inp.send_keys(Keys.ENTER)
    except Exception:  # noqa: BLE001
        log.info("Brownbook country select skipped")


def _is_public_listing(url: str) -> bool:
    path = urlparse(url or "").path or "/"
    if "/business/" not in path:
        return False
    bad = ("add-business", "/add", "/edit", "/login", "/register")
    return not any(b in path.lower() for b in bad)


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
    if placement_type != "Business Listing":
        return PublishResult(ok=False, playbook="brownbook", error="Brownbook playbook is listing-only")
    if driver is None:
        return PublishResult(
            ok=False,
            playbook="brownbook",
            error="Brownbook needs Selenium Chrome driver (recipe replay)",
        )

    biz = business or profile.get("business") or {}
    target = (profile.get("target_url") or biz.get("website") or "").strip()
    name = (biz.get("business_name") or profile.get("product_name") or "Business").strip()
    addr = (biz.get("address") or "").strip()
    city = (biz.get("city") or "").strip()
    country = (biz.get("country") or "").strip()
    pin = (biz.get("pin") or "").strip()
    phone = (biz.get("phone") or "").strip()
    mail = (email or biz.get("contact_email") or profile.get("email") or "").strip()
    category_q = (biz.get("category") or "telephone").strip() or "telephone"
    account_name = (biz.get("contact_name") or profile.get("full_name") or name).strip()

    wait = WebDriverWait(driver, 25)
    try:
        driver.get(START)
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, SEL["business_name"])))

        _safe_type(driver, driver.find_element(By.CSS_SELECTOR, SEL["business_name"]), name)
        if not _fill_category(driver, wait, category_q):
            # Required field — Remote Screen to pick category rather than timeout on Next
            return PublishResult(
                ok=False,
                playbook="brownbook",
                error="Brownbook category autocomplete empty — pick category on Remote Screen",
                meta={
                    "human_gate": True,
                    "gate_type": "verification",
                    "gate_detail": "category required",
                    "current_url": (driver.current_url or "").strip(),
                    "instruction": (
                        "On Brownbook /add-business: pick a Category (try telephone/telecom), "
                        f"confirm Website = {target}, click Next, solve CAPTCHA, then email verify. "
                        "Open public /business/… page and Done."
                    ),
                },
            )

        if addr:
            _safe_type(driver, _first(driver, SEL["address"]), addr)
        if city:
            _safe_type(driver, _first(driver, SEL["city"]), city)
        _fill_country(driver, wait, country)
        if pin:
            _safe_type(driver, _first(driver, SEL["zip"]), pin)
        if phone:
            _safe_type(driver, _first(driver, SEL["phone"]), phone)
            _safe_type(driver, _first(driver, SEL["mobile"]), phone)
        if mail:
            _safe_type(driver, _first(driver, SEL["email"]), mail)
        if target:
            for key in ("website", "display_website"):
                _safe_type(driver, _first(driver, SEL[key]), target)

        if not _click_next(driver, wait):
            return PublishResult(
                ok=False,
                playbook="brownbook",
                error="Brownbook Next not clickable — finish Step 1 on Remote Screen",
                meta={
                    "human_gate": True,
                    "gate_type": "verification",
                    "current_url": (driver.current_url or "").strip(),
                    "instruction": (
                        "Brownbook Step 1 is open. Fill any red/required fields, click Next, "
                        f"complete CAPTCHA/email, leave public listing open (Website={target}), Done."
                    ),
                },
            )
        time.sleep(2.5)

        # Step 2 — create account (CAPTCHA gates Next → human_gate)
        try:
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, SEL["register_form"])))
            if mail:
                _safe_type(driver, driver.find_element(By.CSS_SELECTOR, SEL["account_email"]), mail)
            if password:
                _safe_type(driver, driver.find_element(By.CSS_SELECTOR, SEL["account_password"]), password)
                _safe_type(
                    driver,
                    driver.find_element(By.CSS_SELECTOR, SEL["account_password_confirm"]),
                    password,
                )
            if account_name:
                _safe_type(driver, driver.find_element(By.CSS_SELECTOR, SEL["account_name"]), account_name)
            for t in driver.find_elements(By.CSS_SELECTOR, SEL["accept_terms"]):
                if t.is_displayed() and not t.is_selected():
                    t.click()
                    break
        except Exception:  # noqa: BLE001
            log.info("Brownbook step2 register form not present (maybe already logged in)")

        live = (driver.current_url or "").strip()
        if _is_public_listing(live):
            return PublishResult(ok=True, live_url=live, playbook="brownbook", account_status="Created")

        body = ""
        try:
            body = (driver.find_element(By.TAG_NAME, "body").text or "")[:1200]
        except Exception:  # noqa: BLE001
            pass

        gate_type = "captcha"
        gate_detail = "Solve Brownbook reCAPTCHA, click Next, complete email verify if asked"
        try:
            from app.services.browser_helpers.bot_gate import detect_bot_gate

            gt, detail = detect_bot_gate(driver, check_empty=False)
            if gt != "none":
                gate_type = gt
                gate_detail = detail or gate_detail
        except Exception:  # noqa: BLE001
            pass

        pending_email = any(
            x in body.lower()
            for x in (
                "pending verification",
                "email confirmation",
                "confirm your email",
                "we've sent you an email",
                "we have sent you an email",
            )
        )
        if pending_email:
            gate_type = "email_verification"
            gate_detail = "Confirm Brownbook email, then open the public listing page"

        # Try listing link already on page (post-submit)
        try:
            from app.services.browser_helpers.dom_intel import find_listing_link

            found = find_listing_link(driver, host_hint="brownbook.net")
            if found and _is_public_listing(found):
                return PublishResult(
                    ok=True, live_url=found, playbook="brownbook", account_status="Created"
                )
        except Exception:  # noqa: BLE001
            pass

        return PublishResult(
            ok=False,
            playbook="brownbook",
            error=(
                "Brownbook Step 1+2 filled — solve reCAPTCHA / email on Remote Screen, "
                "leave the public listing page open, then Done"
            ),
            meta={
                "human_gate": True,
                "gate_type": gate_type,
                "gate_detail": gate_detail,
                "current_url": live,
                "pending_email_verify": pending_email,
                "instruction": (
                    "Brownbook Step 2 is open. Solve reCAPTCHA (I'm not a robot). "
                    "When Next enables, click Next. Open the verify link from the account email. "
                    f"Then open the public listing (/business/…) with Website = {target} visible, "
                    "and click Done. Do NOT Done on /add-business or home."
                ),
            },
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("Brownbook playbook failed")
        cur = ""
        try:
            cur = (driver.current_url or "").strip()
        except Exception:  # noqa: BLE001
            pass
        # Prefer form page for Remote Screen (never leave human on bare homepage)
        if "add-business" not in (urlparse(cur).path or "").lower():
            try:
                driver.get(START)
                cur = START
            except Exception:  # noqa: BLE001
                pass
        return PublishResult(
            ok=False,
            playbook="brownbook",
            error=str(exc),
            meta={
                "human_gate": True,
                "gate_type": "verification",
                "gate_detail": str(exc)[:200],
                "current_url": cur,
                "instruction": (
                    f"Brownbook playbook hit an error ({exc}). "
                    f"Finish the listing on Remote Screen with Website = {target}, "
                    "open the public /business/… page, then Done."
                ),
            },
        )


register(
    Playbook(
        id="brownbook",
        name="Brownbook",
        domains=("brownbook.net",),
        placement_types=("Business Listing",),
        api_only=False,
        publish=_publish,
    )
)
