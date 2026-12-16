# Recipe — Brownbook.net (listing)

**Status:** Step 1 + Step 2 mapped · Agent 2 playbook wired · **awaiting email verify → Live URL**  
**Type:** Business Listing  
**Site:** https://www.brownbook.net/  
**Start URL:** https://www.brownbook.net/add-business  
**Backlink field:** `website` (+ `display_website`) → `{target_url}`

---

## Pilot run (2026-12-14)

| Step | Result |
|---|---|
| Step 1 form | Filled Roshan / Kabul / AF / website=`https://www.roshan.af/` |
| Category | Search `cellular` / `telecom` → **All Other Telecommunications** (NAICS API) |
| Next | `POST /app/api/v1/business/validate` OK |
| Step 2 register | `#register-form` · email/password/name · terms · reCAPTCHA v2 |
| Submit | `POST /app/api/v1/businesses/resource` → **pending email confirmation** |
| Account | `media.relations@roshan.af` (logged in OK after signup) |
| Live URL | Blocked until verify link in email is clicked |

**Message after submit:** “The business is pending verification and requires email confirmation… We've sent you an email.”

**My Businesses** stays empty until email verify activates the listing.

---

## Process (how this recipe was built)

1. Open real site in browser (Cursor browser / Chrome).  
2. **DevTools / CDP** `Runtime.evaluate` → dump every `input/textarea/button` (`name`, `id`, `placeholder`).  
3. Mark **stable** selectors (`name=…`, placeholder) vs **unstable** React ids (`#_R_*` — ignore).  
4. Encode steps in `recipe.json`.  
5. Replay with **Playwright** and **Selenium** scripts (same selectors).  
6. Step 2 CAPTCHA + email verify = **human_gate** → Remote Screen / manual → capture Live URL.

---

## DevTools findings

### Step 1

| Field | Stable selector | Notes |
|---|---|---|
| Business name* | `input[name='name']` | placeholder `Enter business name` |
| Category* | `input[placeholder='Select category']` | MUI · type ≥2 chars in search input · pick `[role=option]` |
| Category search API | `GET api.brownbook.net/app/api/v1/naics/autocomplete?q=` | |
| Address | `textarea[name='address']` | |
| City | `input[name='city']` | |
| Country* | `#country-select-input` + combobox `Select country` | search then pick option |
| Zip | `input[name='zip_code']` | |
| Phone | `input[name='phone']` | |
| Email | `input[name='email']` | |
| Website | `input[name='website']` | **Backlink URL goes here** |
| Display Website | `input[name='display_website']` | same as Website |
| Next | `button[type='submit']` text `Next` | Step 1 → Step 2 |

### Step 2 (Create account)

| Field | Stable selector |
|---|---|
| Form | `#register-form` |
| Email* | `input[name='email']` placeholder `Email*` |
| Password* | `input[name='password']` |
| Confirm* | `input[name='confirmPassword']` |
| Name* | `input[name='name']` placeholder `Name*` |
| Terms | `input[name='isReadTermsAndConditions']` |
| reCAPTCHA | iframe `recaptcha/api2/anchor` · sitekey `6LfzIrQZAAAAALusKUu0L9Tk6luGAja7DK_NnQCn` |
| Next | enabled only after CAPTCHA solved in **register** widget |

**Do not use:** `#_R_…-form-item` — React regenerates these every load.  
Wrong URL `/business/add` → 404. Correct = `/add-business`.

---

## User / agent steps

1. Open `https://www.brownbook.net/add-business`.  
2. Fill Step 1 (see table). Category: try `cellular` / `wireless` / `telecom`.  
3. Website + Display Website = `{target_url}`.  
4. Click **Next**.  
5. Step 2: register (or Login), accept terms, solve **reCAPTCHA** (Remote Screen).  
6. Click **Next** → email confirmation sent.  
7. Open verify link in `{account_email}` inbox → listing activates.  
8. Open public listing (`/business/{id}/{slug}`) with `{target_url}` visible → save **Live URL**.

---

## Scripts (Selenium & Playwright)

| File | Tool |
|---|---|
| `selenium_recipe.py` | Selenium Chrome / Remote WebDriver |
| `playwright_recipe.py` | Playwright Chromium |
| `recipe.json` | Machine-readable step list + selectors |

```bash
# Playwright
pip install playwright && playwright install chromium
python recipes/brownbook/playwright_recipe.py

# Selenium (local Chrome)
pip install selenium
python recipes/brownbook/selenium_recipe.py

# Selenium vs dashboard Grid
set SELENIUM_URL=http://localhost:4444/wd/hub
python recipes/brownbook/selenium_recipe.py
```

Scripts pause for CAPTCHA + email verify human gates, then print `live_url`.

---

## Placeholders

`{business_name}` `{category_query}` `{address}` `{city}` `{country}` `{pin}` `{phone}` `{email}` `{target_url}` `{account_email}` `{account_password}` `{account_name}`

---

## Agent 2 hook

When Agent 2 hits `brownbook.net` → run playbook Step 1+2 → Remote Screen for reCAPTCHA → wait email verify → verify backlink → save Live URL to report + `data/live-links.md`.
