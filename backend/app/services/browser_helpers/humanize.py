"""Humanized Selenium helpers (ported from backlinkflow browser.ts — no launchBrowser)."""
from __future__ import annotations

import random
import re
import time
from pathlib import Path

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys


def delay(ms: float = 400) -> None:
    time.sleep((ms + random.random() * 500) / 1000.0)


def human_type(driver, element, text: str) -> bool:
    """Type with small per-key delays. Falls back to JS set if send_keys fails."""
    if not text:
        return False
    try:
        element.click()
    except Exception:  # noqa: BLE001
        pass
    try:
        element.clear()
    except Exception:  # noqa: BLE001
        try:
            element.send_keys(Keys.CONTROL, "a")
            element.send_keys(Keys.BACKSPACE)
        except Exception:  # noqa: BLE001
            pass
    try:
        for ch in text:
            element.send_keys(ch)
            time.sleep((20 + random.random() * 40) / 1000.0)
        return True
    except Exception:  # noqa: BLE001
        try:
            driver.execute_script(
                "arguments[0].value = arguments[1];"
                "arguments[0].dispatchEvent(new Event('input',{bubbles:true}));"
                "arguments[0].dispatchEvent(new Event('change',{bubbles:true}));",
                element,
                text,
            )
            return True
        except Exception:  # noqa: BLE001
            return False


def scroll_through(driver) -> None:
    try:
        driver.execute_script(
            """
            const h = document.body ? document.body.scrollHeight : 0;
            return new Promise((resolve) => {
              let y = 0;
              const step = () => {
                if (y >= h) { window.scrollTo(0, 0); resolve(true); return; }
                window.scrollTo(0, y);
                y += 300;
                setTimeout(step, 120);
              };
              step();
            });
            """
        )
        time.sleep(0.8)
    except Exception:  # noqa: BLE001
        try:
            ActionChains(driver).send_keys(Keys.PAGE_DOWN).perform()
        except Exception:  # noqa: BLE001
            pass


def looks_like_login(body_text: str, page_url: str) -> bool:
    b = (body_text or "").lower()[:1000]
    has_login = bool(re.search(r"(log ?in|sign ?in|create account|register)", b))
    has_submit = bool(
        re.search(r"(submit|add (your )?(tool|site|product|app|business)|get listed|list your|publish)", b)
    )
    return has_login and not has_submit


def proof_screenshot(driver, name: str, directory: str | Path) -> str:
    """Save a PNG proof of the current page. Returns path or ''."""
    try:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^a-z0-9]+", "-", (name or "proof").lower()).strip("-") or "proof"
        path = d / f"{safe}.png"
        driver.save_screenshot(str(path))
        return str(path)
    except Exception:  # noqa: BLE001
        return ""
