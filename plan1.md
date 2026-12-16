# Agent 2 — Plan 1 (working reference)

**Deadline today:** 1 site (Brownbook) → then next 10 listing recipes.  
**Source plan:** `agent2_browser_reuse_4bfa71b3.plan.md`  
**Constraints:** No publish API keys · Selenium + Remote Screen runtime · Cursor for learn/heal (no Ollama/OpenRouter) · Playwright only for learn/`storage_state` later — **not** a second browser during Remote Screen.

## Status (2026-12-15 ~15:25) — Hashnode blog (account + publish)

| Item | State |
|---|---|
| CSV | `data/samples/hashnode-only.csv` |
| Playbook | `publish_playbooks/hashnode.py` + `recipes/hashnode/recipe.md` |
| Agent1 | `5b5e79bc-…` — CF=protected, playbook allow |
| Agent2 | `1aafb0ff-…` **Waiting for you** — Bucket A |
| Next | Signup/login → draft → Publish + Backlink → `*.hashnode.dev/…` → **Done** |

---

## Status (2026-12-15 ~15:10) — Medium blog (your account)

| Item | State |
|---|---|
| CSV | `data/samples/medium-only.csv` (Medium only) |
| Playbook | `publish_playbooks/medium.py` + `recipes/medium/recipe.md` |
| Agent1 | `9741965d-…` — 1 URL, CF=protected, playbook allow |
| Agent2 | `184ef8cf-…` **Waiting for you** — Bucket A |
| Chrome URL | `https://medium.com/m/signin` |
| Remote Screen | http://localhost:8000/remote/aWpzR7G5bgGWEXe5y3RWonN2OGvaYBsl |
| Next | Log in YOUR Medium → new-story → Publish + Backlink → public `/@…` or `/p/…` → **Done** |

---

## Status (2026-12-15 ~14:30)

| Fix | Detail |
|---|---|
| Rentry on Brownbook CSV | **Fixed** — Agent 2 no longer injects playbook sites not in the Agent 1 file |
| Brownbook + Cloudflare tag | Allowed when playbook exists for that **same** file URL |
| Verify | `listing` → only `brownbook.net`; `blog` → empty (no Rentry) |

---

## Status (2026-12-15 ~13:25)

| Item | State |
|---|---|
| Remote Screen wrong homepage bug | **Fixed** — now opens `/add-business` |
| Genuine Live + backlink verified | **YES** `https://rentry.co/e8dfzdc3` → `https://www.roshan.af/` |
| Brownbook account+listing | Job `2c414da8-52ef-4754-b758-7c8b430dfa9f` **Waiting for you** |
| Chrome URL on Remote Screen | `https://www.brownbook.net/add-business` |
| Next 10 sites | After Brownbook Live Done |

**Brownbook Remote Screen (abhi kholo):**  
http://localhost:8000/remote/dr5cSZ7FkX4DDGLghuXzY7GYgq_28p_8  
→ Category/Next → CAPTCHA → email verify → public `/business/…` → **Done**.

---

## Architecture (lock)

```text
Layer 1 (rules)     → classify site A/B/C + blog/listing/skip
Layer 2 (DOM)       → inspect page: form / login / captcha / search / published
Playbook (recipe)   → Bucket A: exact selectors + steps
Smart fill          → Bucket B: fields.py + template payload (once)
Remote Screen       → CAPTCHA / email / OTP on SAME Selenium Chrome
Verify              → Live URL only if real <a href> to Backlink URL
```

| Bucket | Meaning | Action |
|---|---|---|
| **A** | Playbook/recipe exists | Run recipe on Selenium |
| **B** | Unknown form | Layer2 detect → fill once → submit or Remote |
| **C** | Hard wall / terms No | Skip |

**Do not:** browser-use LLM loop · second Chromium · captcha solvers · wholesale seo-agent/backlinkflow.

---

## Today’s path (ordered)

### Phase 0 — Brownbook = site #1 (must pass Live)

1. Recipe already mapped: `recipes/brownbook/recipe.json` + `recipe.md`.  
2. Playbook: `publish_playbooks/brownbook.py` uses **stable `name=` selectors** (not React `#_R_*`).  
3. Flow: Step 1 fill → Step 2 register → `human_gate` (reCAPTCHA + email) on Remote Screen → public `/business/{id}/{slug}` → `verify_backlink` → save Live.  
4. Reject junk URLs: `/add-business`, `/login`, home, search.  
5. **Success criterion:** one genuine `https://www.brownbook.net/business/...` in report + `data/live-links.md`.

### Phase 1 — Break-flow fixes (dashboard)

| Break | Fix |
|---|---|
| Done on form/home treated as Live | Expand junk paths in `_looks_like_published_url` |
| Placeholder-only Brownbook fill | Prefer `input[name=…]` from recipe |
| Generic guess on wrong page type | Layer2 `dom_intel` before fill |
| Bucket C / dead hosts waste Chrome | `classify_site` + `preflight` (already wired) |
| Email verify stall | Typed gate `email_verification` + clear Remote instruction (IMAP later) |

### Phase 2 — After Brownbook Live: next 10 listings

Walk **top-500 listing** one recipe at a time (Cursor learn → `recipes/{site}/` → playbook stub → Agent 2 range 1).  
Prefer free + dofollow + no Google-only login. Grow Bucket A; do not batch 10 unknown UIs.

### Phase 3 — Ported helpers (already under `browser_helpers/`)

- `fields.py` · `humanize.py` · `submit_verdict.py` · `bot_gate.py` · `listing_payload.py` · `buckets.py` · `dom_intel.py`  
Wire only into worker + playbooks — **no new Compose browser**.

---

## Layer 1 — Rule intelligence

- Inputs: URL, Agent 1 type, `automation_allowed`, Cloudflare notes, playbook registry.  
- Outputs: Bucket A/B/C + sort playbook-ready first (`sort_by_bucket`).  
- Misclassified directories (e.g. search-as-blog) → treat as C or force listing lane when recipe says so.

## Layer 2 — DOM intelligence

- Inputs: current Selenium page.  
- Outputs: `page_kind` = `listing_form` | `blog_editor` | `login` | `register` | `captcha` | `search` | `published` | `unknown`.  
- If `search` / `unknown` with 0 fields → Remote or Skip — **never** random Publish.  
- If `captcha` / email text → `_wait_remote` same session.

---

## Run checklist (1 site)

1. Start Docker Desktop → `docker compose up -d` in `dashboard/`.  
2. Agent 2: criteria **listing**, demo **off**, range covering Brownbook (or playbook-only).  
3. Profile: target `https://www.roshan.af/`, real email/password for Brownbook account.  
4. When Action Needed: Remote Screen → solve reCAPTCHA → Next → open email verify link → open public listing → **Done**.  
5. Confirm Live host is `brownbook.net`, verify pass, Download report.

---

## Non-goals (this plan)

- Full Playwright runtime swap / Remote Screen redesign  
- IMAP mailbox automation (document only; human email gate for pilot)  
- Integrating browser-use / whole seo-agent / whole backlinkflow  
- Promising Live for all top-500 without recipes  

---

## File map

| Piece | Path |
|---|---|
| Worker spine | `worker/backlink_creator.py` |
| Brownbook playbook | `backend/app/services/publish_playbooks/brownbook.py` |
| Recipe | `recipes/brownbook/` |
| Helpers | `backend/app/services/browser_helpers/` |
| Site pick / sort | `backend/app/services/agent2_sites.py` |
| Verify | `backend/app/services/verify_backlink.py` |
| Docs | `agent2.md`, `prb.md`, `failure.md`, this file |

*Update this file when Phase 0 Live passes or when site #2 recipe starts.*
