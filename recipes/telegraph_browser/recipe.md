# Recipe — Telegraph (browser / Playwright + Chrome)

**Status:** Live proven (2026-12-15)  
**Type:** Blog Posting  
**Site:** https://telegra.ph/  
**Method:** Playwright Chromium UI (not Telegraph HTTP API)  
**Pilot Live URL:** https://telegra.ph/Roshan-Connecting-Afghanistan-12-15  

**Backlink:** `<a href="{target_url}">` inside story body (anchor `{anchor}`)

---

## Why this site

- No CAPTCHA / email wall for publish  
- Genuine third-party Live URL on `telegra.ph`  
- Good first **Playwright → recipe → Live** proof for Agent 2 browser path  
- Note: Telegraph has no signup account — **Author** field is the identity. For account+listing sites use Brownbook next.

---

## Selectors (Quill editor)

| Field | CSS |
|---|---|
| Title* | `h1[data-placeholder='Title']` |
| Author | `address[data-placeholder='Your name']` |
| Body* | `p[data-placeholder='Your story...']` |
| Publish | `button.publish_button` / `#_publish_button` text **PUBLISH** |

Do **not** use the hidden duplicate `h1` without `data-placeholder`.

---

## Steps

1. Open `https://telegra.ph/`  
2. Click Title → type `{title}`  
3. Click Author → type `{author}`  
4. Click story → type `{paragraph}` + insert link `{anchor}` → `{target_url}`  
5. Click **PUBLISH**  
6. Wait for URL `https://telegra.ph/{Slug}-{MM}-{DD}`  
7. Verify page HTML contains `{target_url}` → save Live URL  

---

## Run

```bash
cd D:\Market\dashboard
python recipes/telegraph_browser/playwright_recipe.py
```

Script writes `last_live.json`.

---

## Agent 2

Prefer this **browser recipe** when Selenium driver is available; existing HTTP `telegraph` playbook remains fallback without browser.
