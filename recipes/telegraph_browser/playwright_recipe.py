"""
Telegraph (telegra.ph) — Playwright + Chromium recipe (browser UI, not API).

Usage:
  python recipes/telegraph_browser/playwright_recipe.py
  python recipes/telegraph_browser/playwright_recipe.py --headed
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

START_URL = "https://telegra.ph/"
OUT_JSON = Path(__file__).with_name("last_live.json")


def default_payload() -> dict[str, str]:
    return {
        "title": "Roshan Connecting Afghanistan",
        "author": "MarkGrid",
        "paragraph": "Roshan is a leading telecommunications brand. Official site: ",
        "target_url": "https://www.roshan.af/",
        "anchor": "Roshan",
    }


def run(payload: dict[str, str] | None = None, *, headless: bool = True) -> dict[str, Any]:
    data = {**default_payload(), **(payload or {})}
    target = data["target_url"].rstrip("/") + "/"
    out: dict[str, Any] = {
        "ok": False,
        "live_url": "",
        "error": "",
        "site": "telegra.ph",
        "method": "playwright_chrome",
        "has_backlink": False,
    }

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        try:
            page.goto(START_URL, wait_until="domcontentloaded", timeout=90000)
            page.wait_for_selector('h1[data-placeholder="Title"]', timeout=30000)
            page.wait_for_timeout(800)

            page.click('h1[data-placeholder="Title"]')
            page.keyboard.type(data["title"], delay=20)

            page.click('address[data-placeholder="Your name"]')
            page.keyboard.type(data["author"], delay=15)

            page.click('p[data-placeholder="Your story..."]')
            page.keyboard.type(data["paragraph"], delay=10)
            page.evaluate(
                """({ href, anchor }) => {
                  const p = document.querySelector('p[data-placeholder="Your story..."]');
                  if (!p) return;
                  const a = document.createElement('a');
                  a.setAttribute('href', href);
                  a.textContent = anchor;
                  p.appendChild(a);
                  p.appendChild(document.createTextNode('.'));
                  p.classList.remove('empty');
                  document.querySelector('.ql-editor')?.dispatchEvent(new Event('input', { bubbles: true }));
                }""",
                {"href": target, "anchor": data["anchor"]},
            )
            page.wait_for_timeout(400)

            page.locator("#_publish_button, button.publish_button").first.click(timeout=10000)
            page.wait_for_timeout(800)

            live = ""
            for _ in range(40):
                page.wait_for_timeout(400)
                u = page.url.split("?")[0]
                if u.startswith("https://telegra.ph/") and u.rstrip("/") != "https://telegra.ph":
                    live = u
                    break

            if not live:
                out["error"] = f"No article URL (still {page.url})"
                page.screenshot(path=str(Path(__file__).with_name("debug.png")), full_page=True)
                return out

            html = page.content()
            out["live_url"] = live
            out["has_backlink"] = "roshan.af" in html.lower()
            out["ok"] = True
            if not out["has_backlink"]:
                out["error"] = "Live URL ok; backlink host not seen in HTML"
        except Exception as exc:  # noqa: BLE001
            out["error"] = str(exc)
            try:
                page.screenshot(path=str(Path(__file__).with_name("debug.png")), full_page=True)
            except Exception:  # noqa: BLE001
                pass
        finally:
            browser.close()

    OUT_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    headless = "--headed" not in sys.argv
    result = run(headless=headless)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result.get("ok") and result.get("live_url") else 1)
